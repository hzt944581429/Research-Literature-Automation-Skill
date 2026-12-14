import html
import re
import unicodedata

from src.http_client import HTTPClient


class EuropePMCError(RuntimeError):
    pass


class EuropePMCClient:

    ENDPOINT = (
        "https://www.ebi.ac.uk/"
        "europepmc/webservices/rest/search"
    )

    def __init__(self, http_client=None):

        self.http = http_client or HTTPClient()


    @staticmethod
    def clean_text(value):

        if value is None:
            return ""

        value = html.unescape(str(value))

        value = re.sub(r"<[^>]+>", " ", value)

        value = unicodedata.normalize("NFKC", value)

        value = re.sub(r"\s+", " ", value)

        return value.strip()


    @classmethod
    def normalize_record(cls, record):

        journal_info = record.get("journalInfo") or {}

        journal = journal_info.get("journal") or {}

        journal_title = (
            record.get("journalTitle")
            or journal.get("title")
            or journal.get("medlineAbbreviation")
            or ""
        )

        author_list = record.get("authorList") or {}

        authors = []

        for author in author_list.get("author", []):

            authors.append({
                "first_name": author.get("firstName", ""),
                "last_name": author.get("lastName", ""),
                "full_name": cls.clean_text(
                    author.get("fullName", "")
                )
            })

        publication_types = (
            record.get("pubTypeList") or {}
        ).get("pubType", [])

        return {
            "database": "Europe PMC",
            "source": record.get("source", ""),
            "source_id": record.get("id", ""),
            "title": cls.clean_text(
                record.get("title")
            ),
            "abstract": cls.clean_text(
                record.get("abstractText")
            ),
            "journal": cls.clean_text(
                journal_title
            ),
            "year": record.get("pubYear"),
            "doi": record.get("doi"),
            "pmid": record.get("pmid"),
            "pmcid": record.get("pmcid"),
            "authors": authors,
            "author_string": cls.clean_text(
                record.get("authorString")
            ),
            "publication_types": publication_types,
            "first_publication_date": record.get(
                "firstPublicationDate"
            ),
            "first_index_date": record.get(
                "firstIndexDate"
            ),
            "is_open_access": record.get(
                "isOpenAccess"
            ),
            "has_pdf": record.get("hasPDF"),
            "cited_by_count": record.get(
                "citedByCount"
            ),
            "metadata_status": "source_retrieved",
            "independently_verified": False
        }


    @staticmethod
    def build_query(concept_groups, field="TITLE_ABS"):

        if field not in {"TITLE_ABS", None}:
            raise EuropePMCError(
                "Unsupported search field"
            )

        if not concept_groups:
            raise EuropePMCError(
                "Empty concept groups"
            )

        groups = []

        for group in concept_groups:

            if not isinstance(group, list) or not group:
                raise EuropePMCError(
                    "Invalid concept group"
                )

            terms = []

            for term in group:

                term = str(term).strip()

                if not term:
                    continue

                term = term.replace('"', '')

                if field:
                    terms.append(
                        f'{field}:"{term}"'
                    )
                else:
                    terms.append(
                        f'"{term}"'
                    )

            if not terms:
                raise EuropePMCError(
                    "Empty search group"
                )

            groups.append(
                "(" + " OR ".join(terms) + ")"
            )

        return " AND ".join(groups)


    def search(
        self,
        query,
        maximum_records=50,
        page_size=25
    ):

        if maximum_records < 1:
            raise ValueError(
                "maximum_records must be positive"
            )

        if page_size < 1:
            raise ValueError(
                "page_size must be positive"
            )

        cursor = "*"

        records = []

        total_hits = None

        seen_ids = set()

        while len(records) < maximum_records:

            current_page_size = min(
                page_size,
                maximum_records - len(records),
                1000
            )

            data, headers = self.http.get_json(
                self.ENDPOINT,
                params={
                    "query": query,
                    "format": "json",
                    "resultType": "core",
                    "pageSize": current_page_size,
                    "cursorMark": cursor
                }
            )

            if "hitCount" not in data:
                raise EuropePMCError(
                    "Missing hitCount"
                )

            if "resultList" not in data:
                raise EuropePMCError(
                    "Missing resultList"
                )

            if total_hits is None:
                total_hits = data["hitCount"]

            page_records = data["resultList"].get(
                "result", []
            )

            if not page_records:
                break

            for raw_record in page_records:

                record = self.normalize_record(
                    raw_record
                )

                source_id = record["source_id"]

                identity = (
                    record["source"],
                    source_id
                )

                if source_id:

                    if identity in seen_ids:
                        continue

                    seen_ids.add(identity)

                records.append(record)

                if len(records) >= maximum_records:
                    break

            next_cursor = data.get(
                "nextCursorMark"
            )

            if not next_cursor:
                break

            if next_cursor == cursor:
                break

            cursor = next_cursor

        return {
            "database": "Europe PMC",
            "query": query,
            "total_hits": total_hits,
            "returned_records": len(records),
            "truncated": (
                total_hits is not None
                and len(records) < total_hits
            ),
            "records": records
        }

