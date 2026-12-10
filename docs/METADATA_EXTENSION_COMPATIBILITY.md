# Metadata Extension Compatibility

Kittlibr accepts a versioned, declarative metadata subset. The schemas describe accepted inputs; they do not enable arbitrary extension code.

- [WebToEpub metadata rule v1 schema](../src/extensions/librmanage/schemas/webtoepub_metadata_rule_v1.schema.json)
- [LNReader metadata adapter v1 schema](../src/extensions/librmanage/schemas/lnreader_metadata_adapter_v1.schema.json)

The schemas are generated from Pydantic models in `src/extensions/librmanage/engine/discovery_metadata.py`. Runtime validation also checks CSS syntax, hostname normalization, duplicate entries, and role/capability compatibility.

## WebToEpub-compatible metadata rules

Version 1 requires `schemaVersion: 1`, a stable `id`, one permitted source `host`, and at least one selector in `metadataSelectors`. The supported metadata fields are `title`, `author`, `description`, `cover`, `language`, and `identifier`. A selector may be a CSS string or an object containing only a `selector` string.

```json
{
  "schemaVersion": 1,
  "id": "public-domain-catalog",
  "host": "books.example",
  "metadataSelectors": {
    "title": "h1.book-title",
    "author": {
      "selector": ".author-name"
    }
  }
}
```

For backwards compatibility, the runtime also normalizes the earlier unversioned shape and its `sourceId`, `urlPattern`, `metadata`, and `metadata_selectors` aliases. It assigns those rules schema version 1. The published schema is the canonical form; new rules should include `schemaVersion`.

Unknown top-level fields, unknown metadata fields, invalid CSS, invalid hosts, and unsupported schema versions fail explicitly. Chapter selectors, chapter/content extraction, JavaScript, and executable extension payloads are not part of this contract. A rule can only create metadata candidates; it cannot confirm metadata or acquire a file.

## LNReader adapter interface

An adapter manifest declares `schemaVersion: 1`, a stable lowercase `id`, display `name`, one role, permitted hostnames, supported metadata fields, and the role's single metadata capability:

- `metadata_source` uses `metadata_lookup`.
- `web_scraper` uses `metadata_only`.

The adapter implementation must be a Kittlibr-maintained typed Python plugin implementing the existing `MetadataSourcePlugin` or `WebScraperPlugin` interface. LNReader extension JavaScript is not imported or executed. The manifest is a contract for curated adapters, not a way to install arbitrary extension packages. Curated source implementations are not included in this compatibility-contract milestone.

Metadata-source search results use the existing candidate envelope:

```json
{
  "id": "source-record-id",
  "metadata": {
    "title": "Example title"
  },
  "source": "https://books.example/work/123",
  "status": "candidate",
  "source_id": "lnreader-example-catalog"
}
```

`metadata` may contain only fields declared by the adapter. `source` must be a credential-free HTTPS URL on a permitted host, and `status` remains `candidate` until the user explicitly confirms it. Results must not include chapter text or report a download/acquisition.
