import html
import re
import unicodedata

from collections import defaultdict
from difflib import SequenceMatcher
from urllib.parse import unquote


def clean_text(value):

    if value is None:
        return ""

    value = html.unescape(str(value))

    value = re.sub(r"<[^>]+>", " ", value)

    value = unicodedata.normalize("NFKC", value)

    value = "".join(
        char for char in value
        if unicodedata.category(char) != "Cf"
    )

    return re.sub(r"\s+", " ", value).strip()


def normalize_doi(value):

    value = unquote(clean_text(value)).lower()

    value = re.sub(
        r"^(https?://(?:dx\.)?doi\.org/|doi:\s*)",
        "",
        value
    ).strip()

    if not re.fullmatch(r"10\.\d{4,9}/\S+", value):
        return ""

    return value


def normalize_pmid(value):

    value = clean_text(value)

    value = re.sub(
        r"^PMID\s*:\s*",
        "",
        value,
        flags=re.I
    )

    return value if value.isdigit() else ""


def normalize_pmcid(value):

    value = clean_text(value).upper()

    value = re.sub(r"^PMCID\s*:\s*", "", value)

    if re.fullmatch(r"PMC\d+", value):
        return value

    return ""


def normalize_title(value):

    value = clean_text(value).casefold()

    return "".join(
        char for char in value
        if char.isalnum()
    )


def normalize_author(value):

    return normalize_title(value)


def extract_year(value):

    match = re.search(
        r"\b(?:18|19|20|21)\d{2}\b",
        clean_text(value)
    )

    return match.group(0) if match else ""


def extract_extra_field(extra, field):

    pattern = rf"(?im)^\s*{re.escape(field)}\s*:\s*(.+)$"

    match = re.search(
        pattern,
        str(extra or "")
    )

    return match.group(1).strip() if match else ""


def zotero_first_author(data):

    creators = data.get("creators") or []

    authors = [
        creator for creator in creators
        if creator.get("creatorType") == "author"
    ]

    if not authors:
        return ""

    creator = authors[0]

    return (
        creator.get("lastName")
        or creator.get("name")
        or ""
    )


def normalize_zotero_record(item):

    data = item.get("data") or {}

    extra = data.get("extra") or ""

    return {
        "key": item.get("key", ""),
        "title": clean_text(data.get("title")),
        "normalized_title": normalize_title(data.get("title")),
        "doi": normalize_doi(
            data.get("DOI")
            or extract_extra_field(extra, "DOI")
        ),
        "pmid": normalize_pmid(
            data.get("PMID")
            or extract_extra_field(extra, "PMID")
        ),
        "pmcid": normalize_pmcid(
            data.get("PMCID")
            or extract_extra_field(extra, "PMCID")
        ),
        "first_author": normalize_author(
            zotero_first_author(data)
        ),
        "year": extract_year(data.get("date")),
        "item_type": data.get("itemType", ""),
        "is_preprint": data.get("itemType") == "preprint"
    }


def normalize_candidate(record):

    authors = record.get("authors") or []

    first_author = ""

    if authors:

        first_author = (
            authors[0].get("last_name")
            or authors[0].get("full_name")
            or ""
        )

    publication_types = record.get("publication_types") or []

    if isinstance(publication_types, str):
        publication_types = [publication_types]

    is_preprint = (
        record.get("source") == "PPR"
        or any(
            "preprint" in str(value).lower()
            for value in publication_types
        )
    )

    return {
        "title": clean_text(record.get("title")),
        "normalized_title": normalize_title(record.get("title")),
        "doi": normalize_doi(record.get("doi")),
        "pmid": normalize_pmid(record.get("pmid")),
        "pmcid": normalize_pmcid(record.get("pmcid")),
        "first_author": normalize_author(first_author),
        "year": extract_year(record.get("year")),
        "is_preprint": is_preprint
    }


class DeduplicationEngine:

    EXCLUDED_TYPES = {
        "attachment",
        "note",
        "annotation"
    }

    IDENTIFIERS = (
        "doi",
        "pmid",
        "pmcid"
    )

    def __init__(self, zotero_items):

        self.records = []

        self.index = {
            field: defaultdict(list)
            for field in self.IDENTIFIERS
        }

        self.title_index = defaultdict(list)

        for item in zotero_items:

            data = item.get("data") or {}

            if data.get("itemType") in self.EXCLUDED_TYPES:
                continue

            record = normalize_zotero_record(item)

            self.records.append(record)

            for field in self.IDENTIFIERS:

                value = record[field]

                if value:
                    self.index[field][value].append(record)

            title = record["normalized_title"]

            if title:
                self.title_index[title].append(record)


    def statistics(self):

        return {
            "indexed_records": len(self.records),
            "unique_dois": len(self.index["doi"]),
            "unique_pmids": len(self.index["pmid"]),
            "unique_pmcids": len(self.index["pmcid"]),
            "unique_titles": len(self.title_index),
            "duplicate_doi_groups": sum(
                len(records) > 1
                for records in self.index["doi"].values()
            )
        }


    @staticmethod
    def result(status, reason, matches=None):

        return {
            "status": status,
            "reason": reason,
            "matches": matches or []
        }


    def find(self, candidate):

        candidate = normalize_candidate(candidate)

        identifier_matches = {}

        for field in self.IDENTIFIERS:

            value = candidate[field]

            if value:

                matches = self.index[field].get(value, [])

                if matches:
                    identifier_matches[field] = matches

        if identifier_matches:

            matched_records = {}

            key_sets = []

            for field, records in identifier_matches.items():

                keys = set()

                for record in records:

                    key = record["key"]

                    keys.add(key)

                    matched_records[key] = record

                key_sets.append(keys)

            matches = list(matched_records.values())

            common_keys = set.intersection(*key_sets)

            if len(key_sets) > 1 and not common_keys:

                return self.result(
                    "IDENTIFIER_CONFLICT",
                    "Different identifiers match different records",
                    matches
                )

            for record in matches:

                for field in self.IDENTIFIERS:

                    if (
                        candidate[field]
                        and record[field]
                        and candidate[field] != record[field]
                    ):

                        return self.result(
                            "IDENTIFIER_CONFLICT",
                            f"Conflicting {field.upper()}",
                            matches
                        )

            return self.result(
                "DUPLICATE",
                "Identifier match: "
                + ", ".join(identifier_matches),
                matches
            )

        title = candidate["normalized_title"]

        if not title:

            return self.result(
                "INSUFFICIENT_METADATA",
                "Missing usable title"
            )

        exact_matches = self.title_index.get(title, [])

        if exact_matches:

            version_matches = [
                record
                for record in exact_matches
                if record["is_preprint"] != candidate["is_preprint"]
            ]

            if version_matches:

                return self.result(
                    "RELATED_VERSION",
                    "Exact title with different publication type",
                    exact_matches
                )

            return self.result(
                "POSSIBLE_DUPLICATE",
                "Exact normalized title",
                exact_matches
            )

        fuzzy_matches = []

        if len(title) >= 30:

            for record in self.records:

                existing_title = record["normalized_title"]

                if len(existing_title) < 30:
                    continue

                length_ratio = (
                    min(len(title), len(existing_title))
                    / max(len(title), len(existing_title))
                )

                if length_ratio < 0.85:
                    continue

                similarity = SequenceMatcher(
                    None,
                    title,
                    existing_title,
                    autojunk=False
                ).ratio()

                if similarity >= 0.94:

                    match = dict(record)

                    match["title_similarity"] = round(
                        similarity, 4
                    )

                    fuzzy_matches.append(match)

        if fuzzy_matches:

            fuzzy_matches.sort(
                key=lambda record: record["title_similarity"],
                reverse=True
            )

            return self.result(
                "POSSIBLE_DUPLICATE",
                "High title similarity",
                fuzzy_matches[:5]
            )

        return self.result(
            "NEW_CANDIDATE",
            "No matching identifier or title found"
        )

