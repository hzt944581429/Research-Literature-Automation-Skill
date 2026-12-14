import os
import re

from src.http_client import HTTPClient


class ZoteroError(RuntimeError):
    pass


class ZoteroClient:

    API_BASE = "https://api.zotero.org"

    def __init__(
        self,
        http_client=None,
        api_key=None,
        user_id=None
    ):

        self.http = http_client or HTTPClient()

        self.api_key = (
            api_key or os.environ.get("ZOTERO_API_KEY", "")
        ).strip().lstrip("\ufeff").strip()

        self.user_id = str(
            user_id or os.environ.get("ZOTERO_USER_ID", "")
        ).strip()

        if not self.api_key:
            raise ZoteroError("ZOTERO_API_KEY is missing")

        if not re.fullmatch(r"\d+", self.user_id):
            raise ZoteroError("Invalid ZOTERO_USER_ID")

        self.library_path = f"/users/{self.user_id}"


    def _headers(self):

        return {
            "Zotero-API-Key": self.api_key,
            "Zotero-API-Version": "3"
        }


    def _get(self, path, params=None):

        if not path.startswith("/") or path.startswith("//"):
            raise ZoteroError("Invalid API path")

        return self.http.get_json(
            self.API_BASE + path,
            params=params,
            headers=self._headers()
        )


    def test_connection(self):

        data, headers = self._get("/keys/current")

        returned_user_id = str(
            data.get("userID", "")
        )

        if returned_user_id != self.user_id:
            raise ZoteroError("Zotero user ID mismatch")

        access = (
            data.get("access") or {}
        ).get("user") or {}

        if not access.get("library"):
            raise ZoteroError("Library access is unavailable")

        # Never return the complete key response.
        return {
            "user_id": returned_user_id,
            "username": data.get("username"),
            "library_access": bool(access.get("library")),
            "files_access": bool(access.get("files")),
            "notes_access": bool(access.get("notes")),
            "write_permission": bool(access.get("write")),
            "client_write_enabled": False
        }


    def _paginate(
        self,
        path,
        params=None,
        page_size=100
    ):

        if not 1 <= page_size <= 100:
            raise ZoteroError("Invalid Zotero page size")

        records = []
        seen_keys = set()
        start = 0
        expected_total = None
        library_version = None

        while True:

            request_params = dict(params or {})

            request_params.update({
                "limit": page_size,
                "start": start,
                "format": "json"
            })

            data, headers = self._get(
                path,
                params=request_params
            )

            if not isinstance(data, list):
                raise ZoteroError(
                    "Unexpected paginated response"
                )

            total = headers.get("Total-Results")

            if total is None:
                raise ZoteroError(
                    "Missing Total-Results header"
                )

            total = int(total)

            version = headers.get(
                "Last-Modified-Version"
            )

            if expected_total is None:
                expected_total = total
                library_version = version

            elif total != expected_total:
                raise ZoteroError(
                    "Library record count changed during pagination"
                )

            elif (
                library_version is not None
                and version != library_version
            ):
                raise ZoteroError(
                    "Library version changed during pagination"
                )

            for record in data:

                key = record.get("key")

                if not key:
                    raise ZoteroError(
                        "Record without Zotero key"
                    )

                if key in seen_keys:
                    raise ZoteroError(
                        "Duplicate key during pagination"
                    )

                seen_keys.add(key)
                records.append(record)

            start += len(data)

            if start >= expected_total:
                break

            if not data:
                raise ZoteroError(
                    "Incomplete pagination"
                )

        if len(records) != expected_total:
            raise ZoteroError(
                "Fetched record count does not match API total"
            )

        return records


    def get_collections(self):

        return self._paginate(
            self.library_path + "/collections"
        )


    def get_top_level_items(self):

        return self._paginate(
            self.library_path + "/items/top"
        )


    def get_all_items(self):

        return self._paginate(
            self.library_path + "/items"
        )


