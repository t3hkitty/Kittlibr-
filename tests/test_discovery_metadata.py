import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.daemon import anymd_daemon
from src.extensions.librmanage.engine.discovery_metadata import (
    DeclarativeMetadataScraper,
    MetadataSourceError,
    OpenLibraryMetadataSource,
    identify_file,
    LNREADER_METADATA_ADAPTER_V1_SCHEMA,
    normalize_webtoepub_metadata_rules,
    normalize_lnreader_metadata_adapter,
    parse_opds_catalog,
    resolve_acquisition_handoff,
    WEBTOEPUB_METADATA_RULE_V1_SCHEMA,
)
from src.extensions.librmanage.engine.plugin_registry import (
    SubPluginRegistry,
)

FIXTURE_DIR = Path(__file__).parent / "fixtures" / "metadata_compatibility"
SCHEMA_DIR = Path(__file__).parent.parent / "src" / "extensions" / "librmanage" / "schemas"


class TestDiscoveryMetadata(unittest.TestCase):
    def test_versioned_rule_and_adapter_schemas_match_runtime_models(self):
        webtoepub_schema = json.loads(
            (SCHEMA_DIR / "webtoepub_metadata_rule_v1.schema.json").read_text(encoding="utf-8")
        )
        lnreader_schema = json.loads(
            (SCHEMA_DIR / "lnreader_metadata_adapter_v1.schema.json").read_text(encoding="utf-8")
        )
        self.assertEqual(webtoepub_schema, WEBTOEPUB_METADATA_RULE_V1_SCHEMA)
        self.assertEqual(lnreader_schema, LNREADER_METADATA_ADAPTER_V1_SCHEMA)

    def test_versioned_webtoepub_rule_fixture_normalizes_to_metadata_only_contract(self):
        rule = json.loads(
            (FIXTURE_DIR / "webtoepub_metadata_rule_v1.json").read_text(encoding="utf-8")
        )
        normalized = normalize_webtoepub_metadata_rules(rule)
        self.assertEqual(normalized["schema_version"], 1)
        self.assertEqual(normalized["id"], "public-domain-catalog")
        self.assertEqual(normalized["metadata_selectors"]["author"], ".author-name")
        self.assertFalse(normalized["content_extraction"])

    def test_webtoepub_rules_reject_unsupported_fields_and_versions(self):
        unsupported = json.loads(
            (FIXTURE_DIR / "webtoepub_unsupported_chapter_rule.json").read_text(encoding="utf-8")
        )
        with self.assertRaisesRegex(ValueError, "Unsupported rule fields"):
            normalize_webtoepub_metadata_rules(unsupported)

        invalid_selector = json.loads(
            (FIXTURE_DIR / "webtoepub_invalid_selector_rule.json").read_text(encoding="utf-8")
        )
        with self.assertRaisesRegex(ValueError, "Invalid WebToEpub metadata rule v1"):
            normalize_webtoepub_metadata_rules(invalid_selector)

        valid = json.loads(
            (FIXTURE_DIR / "webtoepub_metadata_rule_v1.json").read_text(encoding="utf-8")
        )
        with self.assertRaisesRegex(ValueError, "schema version 1 is required"):
            normalize_webtoepub_metadata_rules({**valid, "schemaVersion": 2})
        for unsupported_field in ("script", "executable", "chapterSelector"):
            with self.subTest(unsupported_field=unsupported_field):
                with self.assertRaisesRegex(ValueError, "Unsupported rule fields"):
                    normalize_webtoepub_metadata_rules({**valid, unsupported_field: "must-not-run"})
        with self.assertRaisesRegex(ValueError, "Content extraction is unsupported"):
            normalize_webtoepub_metadata_rules({**valid, "content_extraction": True})
        with self.assertRaisesRegex(ValueError, "Unsupported metadata selector fields"):
            normalize_webtoepub_metadata_rules({
                **valid,
                "metadataSelectors": {"title": "h1", "chapter": ".chapter"},
            })
        with self.assertRaisesRegex(ValueError, "Invalid WebToEpub metadata rule v1"):
            normalize_webtoepub_metadata_rules({
                **valid,
                "metadataSelectors": {"title": {"selector": "h1", "chapters": ".chapter"}},
            })

    def test_webtoepub_rule_rejects_page_host_mismatch_fixture(self):
        sample = json.loads(
            (FIXTURE_DIR / "webtoepub_source_host_mismatch.json").read_text(encoding="utf-8")
        )
        with self.assertRaisesRegex(ValueError, "Page host does not match"):
            DeclarativeMetadataScraper().extract_metadata(
                sample["html"], sample["pageUrl"], sample["rules"]
            )

    def test_lnreader_adapter_fixture_validates_version_role_host_and_fields(self):
        adapter = json.loads(
            (FIXTURE_DIR / "lnreader_metadata_adapter_v1.json").read_text(encoding="utf-8")
        )
        normalized = normalize_lnreader_metadata_adapter(adapter)
        self.assertEqual(normalized["schema_version"], 1)
        self.assertEqual(normalized["role"], "metadata_source")
        self.assertEqual(normalized["permitted_hosts"], ["books.example"])
        self.assertEqual(normalized["capabilities"], ["metadata_lookup"])

        invalid_host = json.loads(
            (FIXTURE_DIR / "lnreader_invalid_host_adapter.json").read_text(encoding="utf-8")
        )
        with self.assertRaisesRegex(ValueError, "Invalid LNReader metadata adapter v1"):
            normalize_lnreader_metadata_adapter(invalid_host)
        with self.assertRaisesRegex(ValueError, "Invalid LNReader metadata adapter v1"):
            normalize_lnreader_metadata_adapter({**adapter, "schemaVersion": 2})
        with self.assertRaisesRegex(ValueError, "Invalid LNReader metadata adapter v1"):
            normalize_lnreader_metadata_adapter({
                **adapter,
                "capabilities": ["metadata_only"],
            })
        with self.assertRaisesRegex(ValueError, "Invalid LNReader metadata adapter v1"):
            normalize_lnreader_metadata_adapter({
                **adapter,
                "supportedFields": ["title", "chapter"],
            })

    def test_file_identity_uses_content_evidence_and_reports_mismatch(self):
        pdf = identify_file("scan.pdf", b"%PDF-1.7", 80)
        self.assertEqual(pdf["media_type"], "application/pdf")
        self.assertEqual(pdf["status"], "identified")

        renamed_pdf = identify_file("scan.epub", b"%PDF-1.7", 80)
        self.assertEqual(renamed_pdf["status"], "extension_mismatch")
        self.assertEqual(renamed_pdf["media_type"], "application/pdf")

        text = identify_file("notes.md", b"---\ntitle: Notes\n", 18)
        self.assertEqual(text["media_type"], "text/markdown")
        self.assertEqual(text["status"], "identified")

    def test_metadata_rule_extracts_only_declared_metadata(self):
        rules = {
            "id": "public-catalog-rule",
            "host": "books.example",
            "metadataSelectors": {
                "title": "h1.book-title",
                "author": ".author",
                "description": "meta[name='description']",
                "cover": ".cover img",
            },
        }
        html = """
        <html><head><meta name="description" content="A public-domain story"></head>
        <body><h1 class="book-title">The Example</h1><p class="author">A. Reader</p>
        <div class="cover"><img src="/covers/example.jpg"></div>
        <script>window.secret = 'must not execute';</script>
        <article class="chapter">Chapter text must not be extracted.</article></body></html>
        """

        result = DeclarativeMetadataScraper().extract_metadata(
            html, "https://books.example/work/1", rules
        )
        self.assertEqual(result["status"], "candidate")
        self.assertEqual(result["metadata"]["title"], "The Example")
        self.assertEqual(result["metadata"]["author"], "A. Reader")
        self.assertEqual(result["metadata"]["description"], "A public-domain story")
        self.assertEqual(result["metadata"]["cover"], "https://books.example/covers/example.jpg")
        self.assertNotIn("chapter", result["metadata"])

    def test_metadata_rules_reject_wrong_hosts_and_invalid_selectors(self):
        rules = {
            "id": "public-catalog-rule",
            "host": "books.example",
            "metadataSelectors": {"title": "h1"},
        }
        with self.assertRaises(ValueError):
            DeclarativeMetadataScraper().extract_metadata(
                "<h1>Title</h1>", "https://not-books.example/work/1", rules
            )
        with self.assertRaises(ValueError):
            DeclarativeMetadataScraper().extract_metadata(
                "<h1>Title</h1>",
                "https://books.example/work/1",
                {**rules, "metadataSelectors": {"title": "h1:contains("}},
            )

    def test_normalized_metadata_rules_can_be_normalized_again_for_extraction(self):
        rules = {
            "id": "public-catalog-rule",
            "host": "books.example",
            "metadataSelectors": {"title": "h1.book-title"},
        }
        normalized = normalize_webtoepub_metadata_rules(rules)
        result = DeclarativeMetadataScraper().extract_metadata(
            "<h1 class='book-title'>The Example</h1>",
            "https://books.example/work/1",
            normalized,
        )
        self.assertEqual(normalized["metadata_selectors"], {"title": "h1.book-title"})
        self.assertEqual(result["metadata"]["title"], "The Example")

    def test_opds_parser_separates_metadata_from_secure_acquisition_links(self):
        feed = """<?xml version="1.0"?>
        <feed xmlns="http://www.w3.org/2005/Atom">
          <entry>
            <id>urn:example:1</id><title>Open Story</title>
            <author><name>Example Writer</name></author>
            <summary>A catalog description.</summary>
            <link rel="alternate" href="https://catalog.example/book/1"/>
            <link rel="http://opds-spec.org/acquisition/open-access" href="https://catalog.example/book/1.epub"/>
            <link rel="http://opds-spec.org/acquisition" href="http://unsafe.example/book.epub"/>
          </entry>
        </feed>"""
        entries = parse_opds_catalog(feed)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["status"], "candidate")
        self.assertEqual(entries[0]["metadata"]["title"], "Open Story")
        self.assertEqual(entries[0]["metadata"]["author"], "Example Writer")
        self.assertEqual(entries[0]["source"], "https://catalog.example/book/1")
        self.assertEqual(entries[0]["acquisition_urls"], ["https://catalog.example/book/1.epub"])

    def test_opds_parser_rejects_entity_declarations(self):
        with self.assertRaises(ValueError):
            parse_opds_catalog("""<!DOCTYPE feed [<!ENTITY x "x">]><feed>&x;</feed>""")

    @patch("src.extensions.librmanage.engine.discovery_metadata.requests.get")
    def test_openlibrary_source_returns_metadata_candidates_without_content(self, get):
        class Response:
            status_code = 200

            @staticmethod
            def json():
                return {
                    "docs": [
                        {
                            "key": "/works/OL123W",
                            "title": "Open Story",
                            "author_name": ["Example Writer"],
                            "first_publish_year": 1928,
                            "edition_count": 4,
                        },
                        {"key": "https://invalid.example/work", "title": "Ignored"},
                    ]
                }

        get.return_value = Response()
        candidates = OpenLibraryMetadataSource().search(title="Open Story", author="Example Writer")
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["status"], "candidate")
        self.assertEqual(candidates[0]["source"], "https://openlibrary.org/works/OL123W")
        self.assertEqual(candidates[0]["metadata"]["author"], "Example Writer")
        self.assertNotIn("content", candidates[0])
        self.assertEqual(get.call_args.kwargs["allow_redirects"], False)
        self.assertEqual(get.call_args.args[0], "https://openlibrary.org/search.json")

    @patch("src.extensions.librmanage.engine.discovery_metadata.requests.get")
    def test_openlibrary_source_surfaces_http_failures(self, get):
        get.return_value.status_code = 429
        with self.assertRaises(MetadataSourceError):
            OpenLibraryMetadataSource().search(title="Open Story")

    def test_registry_keeps_roles_distinct(self):
        registry = SubPluginRegistry()
        with self.assertRaises(ValueError):
            registry.register_metadata_source(
                {"id": "bad-role", "role": "web_scraper"},
                OpenLibraryMetadataSource(),
            )
        registry.register_metadata_source(
            {"id": "openlibrary", "role": "metadata_source"},
            OpenLibraryMetadataSource(),
        )
        self.assertIn("openlibrary", registry.metadata_sources)

    def test_acquisition_handoff_is_device_aware_and_uses_explicit_fallback(self):
        manifest = {
            "id": "reader-link",
            "role": "acquisition",
            "allowed_uri_schemes": ["kittlibr"],
            "targets": {
                "android": {
                    "uri": "kittlibr://open/OL123W",
                    "label": "Open in Kittlibr",
                }
            },
            "web_fallback": "https://store.example/books/OL123W",
        }
        android = resolve_acquisition_handoff(manifest, "android")
        self.assertEqual(android["outcome"], "ready")
        self.assertEqual(android["uri"], "kittlibr://open/OL123W")

        web = resolve_acquisition_handoff(manifest, "web")
        self.assertEqual(web["outcome"], "web_fallback")

        bad_manifest = {**manifest, "targets": {"web": {"uri": "javascript:alert(1)"}}}
        with self.assertRaises(ValueError):
            resolve_acquisition_handoff(bad_manifest, "web")

    def test_anymd_persists_identity_and_candidates_in_separate_fields(self):
        original_engine = anymd_daemon.engine
        with tempfile.TemporaryDirectory() as temp_dir:
            anymd_daemon.engine = anymd_daemon.AnyMDEngine(Path(temp_dir))
            client = TestClient(anymd_daemon.app)
            payload = {
                "file_identity": {"status": "identified", "media_type": "application/pdf"},
                "verified_metadata": {"title": "Confirmed by user"},
                "metadata_candidates": [
                    {"status": "candidate", "metadata": {"title": "Possible title"}}
                ],
            }
            try:
                written = client.post("/api/metadata/records/file-abc", json=payload)
                self.assertEqual(written.status_code, 200)

                loaded = client.get("/api/metadata/records/file-abc")
                self.assertEqual(loaded.status_code, 200)
                record = loaded.json()["record"]
                self.assertEqual(record["file_identity"]["status"], "identified")
                self.assertEqual(record["verified_metadata"]["title"], "Confirmed by user")
                self.assertEqual(record["metadata_candidates"][0]["status"], "candidate")

                rejected_path = client.post("/api/metadata/records/../outside", json=payload)
                self.assertNotEqual(rejected_path.status_code, 200)
                self.assertTrue((Path(temp_dir) / ".anymd" / "metadata_records" / "file-abc.md").exists())
            finally:
                anymd_daemon.engine = original_engine


if __name__ == "__main__":
    unittest.main()
