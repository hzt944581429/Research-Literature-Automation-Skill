import json
import time
import threading
import urllib.request
import urllib.parse
import urllib.error

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime


class HTTPClientError(RuntimeError):
    pass



class NoRedirectHandler(urllib.request.HTTPRedirectHandler):

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class HTTPClient:

    RETRYABLE_STATUS_CODES = {
        408, 429, 500, 502, 503, 504
    }

    def __init__(
        self,
        timeout=60,
        max_retries=3,
        minimum_interval=1.0,
        maximum_retry_wait=120
    ):

        self.timeout = timeout
        self.max_retries = max_retries
        self.minimum_interval = minimum_interval
        self.maximum_retry_wait = maximum_retry_wait

        self.last_request_time = 0.0
        self.lock = threading.Lock()


    def _wait_for_rate_limit(self):

        with self.lock:

            elapsed = time.monotonic() - self.last_request_time

            remaining = self.minimum_interval - elapsed

            if remaining > 0:
                time.sleep(remaining)

            self.last_request_time = time.monotonic()


    def _retry_delay(self, headers, attempt):

        retry_after = (
            headers.get("Retry-After")
            if headers is not None else None
        )

        if retry_after:

            try:
                delay = float(retry_after)

            except ValueError:

                try:
                    retry_time = parsedate_to_datetime(retry_after)

                    if retry_time.tzinfo is None:
                        retry_time = retry_time.replace(
                            tzinfo=timezone.utc
                        )

                    delay = (
                        retry_time - datetime.now(timezone.utc)
                    ).total_seconds()

                except (TypeError, ValueError, OverflowError):
                    delay = 2 ** attempt

        else:
            delay = 2 ** attempt

        delay = max(0.0, delay)

        if delay > self.maximum_retry_wait:
            raise HTTPClientError(
                "Server retry interval exceeds permitted waiting time"
            )

        return delay


    def get(self, url, params=None, headers=None):

        parsed_url = urllib.parse.urlsplit(url)

        if parsed_url.scheme != "https":
            raise HTTPClientError(
                "Only HTTPS requests are permitted"
            )

        if params:

            query = urllib.parse.urlencode(
                params,
                doseq=True
            )

            separator = "&" if "?" in url else "?"
            url = url + separator + query

        request_headers = {
            "Accept": "application/json",
            "User-Agent": "Research-Literature-Automation/1.0"
        }

        if headers:
            request_headers.update(headers)

        for attempt in range(self.max_retries + 1):

            self._wait_for_rate_limit()

            request = urllib.request.Request(
                url,
                headers=request_headers,
                method="GET"
            )

            try:

                with urllib.request.build_opener(NoRedirectHandler()).open(
                    request,
                    timeout=self.timeout
                ) as response:

                    return (
                        response.read(),
                        response.headers
                    )

            except urllib.error.HTTPError as error:

                status = error.code

                if (
                    status not in self.RETRYABLE_STATUS_CODES
                    or attempt >= self.max_retries
                ):
                    error.close()
                    raise HTTPClientError(
                        f"HTTP request failed: status={status}"
                    ) from None

                try:
                    delay = self._retry_delay(
                        error.headers,
                        attempt
                    )
                finally:
                    error.close()

                time.sleep(delay)

            except (urllib.error.URLError, TimeoutError, OSError):

                if attempt >= self.max_retries:
                    raise HTTPClientError(
                        "Network request failed after retries"
                    ) from None

                time.sleep(2 ** attempt)

        raise HTTPClientError(
            "Unexpected HTTP request termination"
        )


    def get_json(self, url, params=None, headers=None):

        content, response_headers = self.get(
            url,
            params=params,
            headers=headers
        )

        try:
            data = json.loads(
                content.decode("utf-8-sig")
            )

        except (UnicodeDecodeError, json.JSONDecodeError):

            raise HTTPClientError(
                "Response is not valid UTF-8 JSON"
            ) from None

        return data, response_headers

