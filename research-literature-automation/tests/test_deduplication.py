import unittest

from src.zotero.deduplication import (
    DeduplicationEngine,
    normalize_doi,
    normalize_title
)


class TestDeduplication(unittest.TestCase):

    def setUp(self):

        self.items = [
            {
                "key": "TEST0001",
                "data": {
                    "itemType": "journalArticle",
                    "title": "Epidermal differentiation in fish skin",
                    "DOI": "10.1234/test.001",
                    "date": "2025",
                    "extra": "PMID: 12345678",
                    "creators": [
                        {
                            "creatorType": "author",
                            "lastName": "Smith"
                        }
                    ]
                }
            },
            {
                "key": "TEST0002",
                "data": {
                    "itemType": "journalArticle",
                    "title": "Evolution of adhesive organs in catfishes",
                    "DOI": "10.1234/test.002",
                    "date": "2024",
                    "extra": "PMID: 87654321"
                }
            }
        ]

        self.engine = DeduplicationEngine(self.items)


    def test_doi_normalization(self):

        self.assertEqual(
            normalize_doi(
                "https://doi.org/10.1234/TEST.001"
            ),
            "10.1234/test.001"
        )


    def test_title_normalization(self):

        self.assertEqual(
            normalize_title(
                "\ufeff&lt;i&gt;Fish&lt;/i&gt; skin."
            ),
            "fishskin"
        )


    def test_doi_duplicate(self):

        result = self.engine.find({
            "doi": "10.1234/test.001"
        })

        self.assertEqual(
            result["status"],
            "DUPLICATE"
        )


    def test_pmid_duplicate(self):

        result = self.engine.find({
            "pmid": "12345678"
        })

        self.assertEqual(
            result["status"],
            "DUPLICATE"
        )


    def test_identifier_conflict(self):

        result = self.engine.find({
            "doi": "10.1234/test.001",
            "pmid": "87654321"
        })

        self.assertEqual(
            result["status"],
            "IDENTIFIER_CONFLICT"
        )


    def test_exact_title(self):

        result = self.engine.find({
            "title": "Epidermal differentiation in fish skin."
        })

        self.assertEqual(
            result["status"],
            "POSSIBLE_DUPLICATE"
        )


    def test_related_preprint(self):

        result = self.engine.find({
            "title": "Epidermal differentiation in fish skin",
            "source": "PPR"
        })

        self.assertEqual(
            result["status"],
            "RELATED_VERSION"
        )


    def test_new_candidate(self):

        result = self.engine.find({
            "title": "Chromosome evolution in mountain torrent fishes"
        })

        self.assertEqual(
            result["status"],
            "NEW_CANDIDATE"
        )


    def test_missing_metadata(self):

        result = self.engine.find({})

        self.assertEqual(
            result["status"],
            "INSUFFICIENT_METADATA"
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)

