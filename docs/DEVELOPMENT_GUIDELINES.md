# Language and Coding Guidelines

Kittlibr uses different languages at different boundaries. Keep user-interface behavior, metadata processing, persistence, and extension configuration in their intended layers.

## PWA interface

**File:** `app/index.html`  
**Languages:** HTML, CSS, and vanilla JavaScript

- Use semantic HTML controls and headings. Keep labels, keyboard focus, and status announcements alongside interactive behavior.
- Follow the existing inline-script and CSS-variable patterns. Do not introduce a frontend framework or build step without updating the deployment workflow.
- Render external metadata with `textContent` and DOM methods such as `createElement`. Do not interpolate untrusted values into `innerHTML`.
- Keep metadata requests credential-free, reject redirects, enforce HTTPS and permitted-host checks, and collect metadata only. Do not add chapter extraction, access-control bypass, or cookie handling.

## Local metadata service

**File:** `src/extensions/librmanage/engine/librmanage_service.py`  
**Language:** Python

- Keep HTTP and JSON request handling here; put source-specific parsing and domain rules in `discovery_metadata.py`.
- Validate request types, lengths, and allowed values before processing. Return explicit client errors rather than silently substituting data.
- Keep requests bounded by timeouts and size limits. Use fixed, permitted endpoints for built-in metadata sources.
- Preserve the loopback service boundary and existing JSON response conventions.

## Metadata, file identity, and extension registry

**Files:** `src/extensions/librmanage/engine/discovery_metadata.py` and `src/extensions/librmanage/engine/plugin_registry.py`  
**Language:** Python

- Use type hints and the existing abstract plugin interfaces.
- Keep the four roles distinct: `metadata_source`, `web_scraper`, `file_download`, and `acquisition`.
- Validate manifests before registration. Keep file identity, confirmed metadata, and unconfirmed metadata candidates as separate data.
- Raise clear validation or source errors. Do not execute code supplied by an extension manifest or scraper rule.

## AnyMD persistence

**Files:** `src/daemon/anymd_daemon.py` and the mirrored root file `anymd_daemon.py`  
**Language:** Python with FastAPI; Markdown/YAML sidecars

- Store records through the existing AnyMD sidecar and atomic-write helpers rather than adding a second database for this feature.
- Preserve the separate `file_identity`, `verified_metadata`, and `metadata_candidates` fields.
- Keep the root daemon copy synchronized with `src/daemon/anymd_daemon.py`.
- Constrain record identifiers and paths to the configured vault, and report persistence errors explicitly.

## Extension manifests and scraper rules

**Formats:** JSON manifests and declarative CSS selectors

- Use the role identifiers exactly as defined by the Python registry.
- Metadata rule JSON declares a source host and a `metadataSelectors` object. Supported fields are `title`, `author`, `description`, `cover`, `language`, and `identifier`.
- Treat selectors as CSS, not JavaScript. Do not add executable parsers, chapter selectors, or implicit downloads to metadata rules.
- Keep acquisition links as links or handoff data. A metadata result must never be treated as a downloaded or verified file.

## Tests and dependencies

**Languages:** Python for service and domain tests; JavaScript for the browser interface

- Add deterministic Python `unittest` cases for validation, metadata parsing, file identification, role registration, and AnyMD persistence. Mock external HTTP responses in unit tests.
- Run the focused suite with `python -m unittest discover -s tests -p test_discovery_metadata.py`.
- Check inline browser JavaScript with Node and exercise user flows in a browser. Tests that invoke `npx tsx` require a working Node.js and `npx` setup.
- Add Python runtime dependencies to `requirements.txt`. Avoid new frontend dependencies unless the project gains a corresponding build and deployment step.
