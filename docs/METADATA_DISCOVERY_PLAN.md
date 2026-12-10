# Kittlibr Sources, Files, and Metadata

## Plan status: locked baseline

Approved as the completion baseline on 2026-12-10. Milestone scope and exit criteria are frozen; any scope or acceptance change requires an explicit amendment. Implementation details and evidence may be updated without changing the agreed outcome. M0 and M1 are delivered; M2 is next.

## Resume point for future agents

Start with M2, “Curated metadata sources.” Implement at least three maintained LNReader metadata adapters within the v1 contracts below; keep tests fixture-based and offline, preserve candidate provenance, and do not execute imported extension code. Use the M2 exit criteria and testing process as the acceptance gate. Update this document's milestone status and evidence as work lands, without broadening the locked scope.

## Locked design decisions

1. **PWA first.** Implement the first vertical slice in the canonical PWA and its existing service/backend path. Do not expand Android UI in this change.
2. **Four distinct extension roles.**
   - `metadata_source`: returns catalog metadata and provenance; an OPDS catalog is a supported metadata source.
   - `web_scraper`: applies supported declarative rules to permitted web sources for metadata only.
   - `file_download`: resolves/downloads an identified file from a permitted source, separately from metadata lookup.
   - `acquisition`: provides a device-aware URI/handoff to a permitted store or installed reader app; it must report whether it launched the app or fell back to a web URL.
3. **Identity is not a guess.** Persist observed/verified file identity and metadata separately from candidate matches, inferred values, and acquisition actions. A candidate only becomes verified after an explicit acceptance or a well-defined verification step.
4. **AnyMD is the persistence direction.** Inspect and reuse AnyMD's Markdown/YAML sidecar and extension contracts where compatible. Do not design a parallel SQL database. Resolve any unavoidable compatibility gap before implementation rather than silently adding a second source of truth.
5. **Explicit compatibility boundaries.** The design target is WebToEpub-compatible metadata-only rules and a curated set of maintained LNReader sources, not arbitrary extension execution. The current slice implements the validated Kittlibr declarative rule subset; curated LNReader adapters remain future work.

## As-built implementation status

This section records the concrete implementation and supersedes future-tense statements below where they conflict. The approved safety and data-separation decisions remain authoritative.

### Delivered components

- **PWA:** `app/index.html` is the deployed interface. It now searches Open Library, renders metadata as unverified candidates, and requires explicit confirmation or rejection. It does not create a book or claim that a file was acquired.
- **Local LibrManage service:** `src/extensions/librmanage/engine/librmanage_service.py` listens on loopback port `5820`. The PWA uses:
  - `POST /api/metadata/search` for Open Library search.
  - `POST /api/files/identify` for local file-signature identification.
  - `POST /api/opds/parse` for local OPDS/Atom feed files.
  - `POST /api/metadata/rules/normalize` and `POST /api/metadata/rules/extract` for declarative metadata rules.
- **Metadata and identity logic:** `src/extensions/librmanage/engine/discovery_metadata.py` contains `OpenLibraryMetadataSource`, `identify_file`, `parse_opds_catalog`, `normalize_webtoepub_metadata_rules`, and `extract_webtoepub_metadata`. File identification examines a 512-byte sample and returns `file_name`, `extension`, `media_type`, `size_bytes`, `status`, and `evidence`. Its status distinguishes `identified`, `extension_mismatch`, `ambiguous`, and `unknown`.
- **Candidate shape and limits:** metadata results use `status: "candidate"`, a `metadata` object, `source`, and `source_id`; OPDS may also include separate `acquisition_urls`. Open Library search is capped at 10 results and query length is bounded. OPDS input is limited to 1 MB and 500 entries; metadata HTML is limited to 2 MB.
- **Permitted page extraction:** the PWA can request a user-selected HTTPS page only after explicit permission confirmation. Browser requests omit credentials, refuse redirects, and reject local/private hosts. The page must allow cross-origin access; otherwise the user can supply a saved HTML file. Extraction is limited to declared metadata selectors and never collects chapters.
- **AnyMD records:** both `src/daemon/anymd_daemon.py` and the synchronized root `anymd_daemon.py` expose `GET` and `POST /api/metadata/records/{record_id}`. Record IDs must match `[a-zA-Z0-9][a-zA-Z0-9_-]{0,127}`. Records are atomically written as Markdown/YAML sidecars under `.anymd/metadata_records/`, with `record_type`, `record_id`, `file_identity`, `verified_metadata`, `metadata_candidates`, and `updated_at`. When the daemon is unreachable, the PWA reports that the record is saved only in browser storage.
- **Extension roles:** `src/extensions/librmanage/engine/plugin_registry.py` has distinct registries for `metadata_source`, `web_scraper`, `file_download`, and `acquisition`; the PWA groups extensions by these roles. The new declarative metadata adapter is not an executable LNReader or WebToEpub runtime.
- **Compatibility contract:** `src/extensions/librmanage/schemas/` contains versioned WebToEpub metadata-rule and LNReader adapter JSON Schemas generated from Pydantic models in `discovery_metadata.py`. Runtime normalization accepts the documented legacy WebToEpub aliases as v1, rejects unknown/chapter/executable fields, validates CSS and hosts, and validates LNReader role/capability manifests. Fixtures and focused regression tests cover valid, malformed, unsupported, and host-mismatch cases; `docs/METADATA_EXTENSION_COMPATIBILITY.md` documents the supported boundary.
- **Tests and docs:** `tests/test_discovery_metadata.py` covers identification, rule extraction, OPDS parsing, Open Library results, role validation, handoffs, and AnyMD persistence. `docs/DEVELOPMENT_GUIDELINES.md` records language boundaries and coding conventions; `README.md` links to it.

### Language boundaries

- `app/index.html`: semantic HTML, CSS, and vanilla JavaScript; render external values with DOM APIs and `textContent`.
- LibrManage service, metadata primitives, plugin registry, and AnyMD daemon: Python; use typed interfaces, request-size validation, explicit errors, and the existing sidecar persistence path.
- Extension manifests and importable metadata rules: JSON; selectors are CSS. No JavaScript or Kotlin extension payloads are evaluated.
- AnyMD persisted records: Markdown/YAML sidecars, not a parallel SQL database.
- Tests: Python `unittest` for domain and service behavior; use Node/browser checks for the inline PWA JavaScript and UI.

### Remaining work and explicit limits

- Curated LNReader source adapters and arbitrary external extension packages are not implemented. Compatibility is limited to the validated Kittlibr JSON subset containing a source host and `metadataSelectors`.
- The `file_download` role is a separate registry contract, not a PWA downloader. Discovery does not open OPDS acquisition URLs.
- Acquisition role types and a resolver exist in the backend, but a full device-aware acquisition user flow is not implemented in the PWA.
- The PWA imports EPUB, Markdown, and text files after identity checks. Other recognized formats are identified and reported only.
- No Android UI, full-text/chapter extraction, piracy-source integration, Cloudflare cookie/session handling, automated challenge solving, or access-control bypass is included.

### Validation record

- The focused metadata/AnyMD suite passed: 16 tests, including the versioned rule/adapter contract and rejection fixtures.
- LibrManage metadata-rule, extraction, and file-identification endpoints passed a local smoke test; the browser flow completed a live Open Library search and explicit candidate confirmation.
- Inline JavaScript syntax, Python compilation, unique HTML IDs, ARIA references, and the single-page H1 check passed.
- The complete Python suite ran 29 tests; four existing tests could not launch `npx tsx` through Python's Windows subprocess launcher. The remaining tests passed.
- Playwright axe and keyboard scans were unavailable because Playwright is not installed. The form-label scan and Markdown scans of the changed documentation passed.
- M1 verification passed: all 16 focused metadata tests, Python compilation of changed modules, and `git diff --check`.

## Milestone checklist and definition of done

The checklist below separates the delivered metadata foundation from the remaining work. “Complete” means every item in that milestone is checked and its evidence is recorded; the overall project is complete only when M1–M5 and the final acceptance gate pass. Compatibility means the documented, safe metadata subset—not execution parity with arbitrary third-party extension code.

### M0 — Metadata discovery foundation (complete)

- [x] Open Library search returns attributed candidates, with explicit confirmation/rejection and no false claim of acquisition.
- [x] OPDS parsing, local file identification, declarative metadata-rule extraction, and AnyMD metadata-record persistence are implemented.
- [x] Extension roles are distinct; language boundaries and current exclusions are documented.
- [x] Focused tests and local smoke checks pass; known full-suite and accessibility-tool limitations are recorded above.

### M1 — Rule compatibility contract (complete)

- [x] Publish a versioned, validated Kittlibr rule schema for supported WebToEpub metadata fields and the LNReader adapter interface.
- [x] Add representative fixtures for supported rules, malformed rules, unsupported fields, and source-host mismatches; verify normalization and extraction results.
- [x] Document the compatibility boundary: metadata selectors only; no arbitrary JavaScript/Kotlin execution, chapter extraction, or implicit permission expansion.
- [x] Add regression tests proving unsupported executable/content-harvesting rules fail explicitly rather than being ignored or partially executed.

**Exit criteria:** schema and fixtures are checked in, supported/unsupported fields are documented, and all rule-validation tests pass.

### M2 — Curated metadata sources

- [ ] Add at least three named, maintained LNReader metadata adapters; each has a permitted host, supported fields, provenance, and an owner/update note.
- [ ] Verify WebToEpub-compatible rules and each curated LNReader adapter produce candidates only, with stable source attribution and no candidate-to-verified promotion.
- [ ] Cover no-match, malformed response, blocked/CORS failure, and source/network failure with visible, actionable results.
- [ ] Keep Open Library and OPDS behavior covered by regression tests.

**Exit criteria:** every shipped source has a fixture or test, source attribution survives persistence, and failures are visible without creating books or acquired-file records.

### M3 — File intake and permitted acquisition

- [ ] Define and test supported local-library inputs, including folder selection where the browser/device permits it; show explicit unsupported-capability errors elsewhere.
- [ ] Implement the separate `file_download` role only for declared, permitted sources and user-initiated transfers; surface blocked, failed, and unsupported outcomes.
- [ ] Complete `acquisition` handoff with allowlisted URI schemes, supported reader/store detection, explicit launch action, web fallback, and observable outcome.
- [ ] Persist file identity, verified metadata, candidates, and acquisition outcome as distinct data; never mark a candidate or catalog listing as an acquired file.
- [ ] Keep human verification in the source’s ordinary browser. Do not solve challenges, transfer cookies/sessions, or bypass paywalls/DRM.

**Exit criteria:** local intake and supported handoffs have positive, negative, and fallback tests; all outcomes are accurately represented in AnyMD/PWA state.

### M4 — Complete PWA workflow and accessibility

- [ ] Present discovery candidates, verified metadata, file identity, source permissions, downloads, and handoffs as distinct states and actions.
- [ ] Provide clear loading, empty, unsupported, blocked, and error states; preserve provenance and confirmation/rejection controls.
- [ ] Complete keyboard, focus, labels/status announcements, contrast, responsive, and reduced-motion checks against the project’s accessibility target.
- [ ] Exercise the end-to-end flow in supported browsers/devices, including candidate confirmation, local file identification, and acquisition fallback.

**Exit criteria:** the documented supported workflows work end to end, and required accessibility checks have recorded results with no unresolved critical/serious findings.

### M5 — Release gate

- [ ] Run focused unit/integration tests, the relevant full test suite, and applicable lint/build/type checks; resolve failures or document unrelated environment blockers with evidence.
- [ ] Update user/developer documentation with supported sources, compatibility limits, permissions, persistence semantics, and failure behavior.
- [ ] Confirm no code path or test adds piracy-source integration, chapter harvesting, automated challenge solving, cookie/session harvesting, or access-control bypass.
- [ ] Record the release evidence and mark each milestone complete only after its exit criteria are met.

**Final definition of done:** M1–M5 are complete, all exit criteria are evidenced, and the supported discovery-to-file/reader workflow is usable without treating metadata candidates as verified facts or reporting unsuccessful acquisition as success.

## Testing tools and process by milestone

Use the repository's existing Python `unittest` suite as the backend baseline. Keep normal tests deterministic and offline: use checked-in fixtures and mocked network responses, not live third-party sites. Record commands, pass/fail counts, and any environment limitation with the milestone evidence. Live-source checks are supplemental smoke tests and never replace fixtures.

### M0 — Metadata discovery foundation

- **Tools:** Python 3.12 `unittest`; local LibrManage service; browser preview for PWA smoke testing.
- **Process:** run `python -m unittest discover -s tests -p test_discovery_metadata.py -v`; start the local service and exercise metadata search, file identification, OPDS parsing, and rule normalize/extract routes; in the browser, search Open Library and confirm a candidate.
- **Evidence:** retain test output and endpoint/browser results. This milestone's existing focused tests and smoke checks are recorded in the validation section above.

### M1 — Rule compatibility contract

- **Tools:** Python `unittest`, existing Pydantic dependency, JSON rule fixtures, and the rule-normalize/extract service endpoints.
- **Process:** test valid rules and expected normalized output; test malformed JSON, unknown fields, unsupported executable/content fields, invalid hosts, and selector misses. Assert exact error/status behavior and that no unsupported payload is executed.
- **Evidence:** each supported rule fixture has an expected metadata result; each invalid fixture has an expected explicit rejection. Run the focused discovery tests plus the new rule tests.

### M2 — Curated metadata sources

- **Tools:** Python `unittest` with `unittest.mock` network responses; saved HTML/JSON fixtures; local service endpoint tests.
- **Process:** test each LNReader adapter and WebToEpub-compatible rule offline for a match, no match, malformed response, and source/network failure. Verify provenance and candidate state across AnyMD save/reload. Run a small manual smoke against each permitted live source only when available; do not make CI depend on that source.
- **Evidence:** one fixture/test set per shipped source, persistence round-trip results, and a concise record of any live smoke failures without substituting them for deterministic tests.

### M3 — File intake and permitted acquisition

- **Tools:** Python `unittest`, temporary local files/directories, mocked transfer/network responses, and browser/device testing for handoff behavior.
- **Process:** test known, unknown, malformed, mismatched-extension, and inaccessible files; test folder-picker unsupported states; simulate allowed downloads, denied hosts, HTTP/network errors, and partial failures. Test URI allowlists and launch-unavailable/web-fallback outcomes without launching arbitrary external applications in unit tests. Verify persisted identity, metadata, and acquisition outcomes remain separate.
- **Evidence:** positive, rejection, and fallback test results; manual handoff matrix for each declared supported browser/device. Never use a real restricted source or transfer browser cookies during tests.

### M4 — Complete PWA workflow and accessibility

- **Tools:** add a minimal pinned Playwright test harness and axe-core integration as development-only tooling when this milestone begins; Chromium is the required automated browser. Use manual keyboard and screen-reader checks as a complement.
- **Process:** automate candidate search/confirmation/rejection, file identification, visible errors, and handoff fallback. Check keyboard-only operation, focus order/visibility, and status announcements; run axe-core on the main workflow states. Perform a manual NVDA + Chrome screen-reader smoke when available. Run responsive checks at the project's supported viewport sizes.
- **Evidence:** repeatable browser test output, axe results with no unresolved critical/serious findings, and a short manual assistive-technology/viewport record. Playwright is not currently installed; its setup and CI integration are planned work, not an existing validation capability.

### M5 — Release gate

- **Tools:** GitHub Actions, Python 3.12, Node.js 22 for existing `tsx`-based tests and the planned browser harness, and the milestone-specific test commands above.
- **Process:** run `python -m unittest discover tests -v` on CI and locally, then the focused suites, Python compilation, JavaScript syntax checks, and Playwright/axe checks. Make CI install Python dependencies from `requirements.txt`; when Node test tooling is added, commit its manifest/lockfile and use a lockfile-based install. Resolve the known Windows inability to launch `npx tsx` from four Python tests with a platform-safe invocation or test harness; do not count those as passing merely because other tests pass.
- **Evidence:** retain CI run links/results and local focused-test output; record any known environment-dependent limitation and its resolution or explicit follow-up. Confirm the full release gate and each milestone exit criterion before checking the milestone complete.

## Human testing playbook

These are short, behavior-based test sessions for outcomes that automation cannot reliably judge across real browsers, devices, assistive technology, live sources, and user expectations. Run a card only when that feature exists in the build; otherwise record **Not yet implemented**, not a failure. Use synthetic or public-domain metadata and permitted sources. Never enter personal credentials, transfer cookies, solve a site's challenge, or test against a source the tester is not authorized to use.

For every session, record the build/commit, date, tester, browser and version, operating system/device, zoom or text-size setting, assistive technology if used, card result, and any concise reproduction steps. Use **Pass**, **Pass with note**, **Fail**, or **Blocked**. A blocked live source or unavailable device capability is not itself a product failure if the app clearly communicates the limitation; test the corresponding offline/error state separately where possible.

### Card A — Search, candidate review, and confirmation

- **Do:** Search for a known public-domain title, inspect its source/provenance, reject one candidate, then accept another. Reload and revisit the record.
- **Expect:** Results are labeled as candidates until accepted; source attribution remains visible; rejection and acceptance are explicit; only the accepted values appear as verified. Search alone must not create an acquired-book claim.
- **Pass with note:** A live catalog returns different ranking, cover art, or candidate order than a prior run, as long as attribution and candidate/verified state remain correct. A slow or unavailable service is acceptable only when loading/failure is visible and the UI remains usable.
- **Fail if:** An unconfirmed candidate is presented as fact, a rejected result returns as accepted, provenance is lost, or the UI says a file was acquired when none was.

### Card B — Local file identification and persistence

- **Do:** Import a harmless sample in each supported format, then a renamed/mismatched-extension sample and an unknown or unsupported file. Reload the app and inspect the saved record.
- **Expect:** The app explains the detected type and evidence/status, distinguishes unsupported from identified, and keeps file identity separate from candidate metadata. Supported imports remain available after reload through the configured persistence path.
- **Pass with note:** A browser/device does not expose folder selection or a file type; the app reports that limitation and still allows supported single-file selection. An unsupported format may be identified without being imported.
- **Fail if:** The app silently changes a user's file, treats a filename guess as verified metadata, loses a successful save without warning, or gives an unsupported file a success-shaped import result.

### Card C — Rule behavior and source failures

- **Do:** Load one documented supported metadata rule, then try a malformed rule, an unsupported executable/content-extraction field, a wrong source host, and a source page that is offline or does not permit browser access.
- **Expect:** Supported selectors produce only declared metadata candidates. Invalid rules and host mismatches are rejected clearly. A blocked/CORS/network case explains the problem and offers only documented safe alternatives, such as a saved HTML file when supported.
- **Pass with note:** A live site's page structure or availability has changed since its fixture was captured; record the drift and compare the fixture-based result. A source may legitimately return no match.
- **Fail if:** Unsupported code is executed, undeclared hosts are contacted, a failure is silently swallowed, or chapter/body content is extracted by a metadata-only rule.

### Card D — Download and reader/store handoff

- **Do:** When this milestone is implemented, use only a permitted test source and a supported reader/store. Start a transfer or handoff explicitly, then repeat with network disabled and with the reader/store unavailable.
- **Expect:** The app identifies the destination, starts nothing before the user's action, and reports success only after confirmed completion/launch. Failure or unsupported capability is visible; a documented web fallback is offered where available.
- **Pass with note:** A device cannot confirm whether an external reader launched; the app reports an uncertain/unavailable outcome rather than claiming success. The fallback can vary by platform.
- **Fail if:** A catalog listing is called a download, an action launches without consent, a failed transfer is reported as successful, or the app bypasses access controls or transfers browser cookies.

### Card E — Keyboard, touch, and text entry

- **Do:** Complete a search and candidate decision using only a physical keyboard; repeat on a touch device with its on-screen keyboard. Check tab order, visible focus, activation, editing, and submit behavior.
- **Expect:** Every essential action is reachable and operable, focus stays visible, and entered text can be reviewed and corrected before submission. A single deliberate activation performs the intended action once.
- **Pass with note:** Mobile operating systems may convert a quick double-space into a period followed by a space (or a locale-specific equivalent). Treat that as normal keyboard behavior, not an app defect, if the user can see/edit the query and the app does not unexpectedly submit or corrupt it. Key-repeat or platform-specific focus visuals may also differ while remaining perceivable.
- **Fail if:** Text is lost or changed by the app, keyboard focus becomes trapped, an essential action requires pointer/touch only, a repeated key event causes duplicate downloads/records, or focus location is not perceivable.

### Card F — Screen reader and status comprehension

- **Do:** With NVDA + Chrome when available, navigate the core search-to-confirmation flow without looking at the screen. Listen to labels, candidate status, errors, and confirmation feedback.
- **Expect:** Controls have understandable names; the tester can identify candidate versus verified state, reach the main actions, and learn whether an operation succeeded or failed. Exact spoken wording and announcement timing may differ by browser/screen-reader version.
- **Pass with note:** Equivalent wording is acceptable if the control purpose and state are unambiguous. Record minor verbosity or timing differences that do not block task completion.
- **Fail if:** An unlabeled control blocks the flow, a status change is not conveyed, color is the only way to distinguish states, or the tester cannot determine whether a candidate was confirmed.

### Card G — Layout, zoom, and reduced motion

- **Do:** Inspect the primary flow at a narrow mobile viewport and desktop width; zoom to 200% (and 400% where practical), enlarge text, and enable reduced motion. Check dialogs, messages, and long titles/URLs.
- **Expect:** Core content and actions remain available without overlapping or clipped controls; long values wrap or have a usable alternate presentation; motion is reduced when requested.
- **Pass with note:** Nonessential decoration may reflow or disappear, and exact line wrapping can vary across fonts/platforms, provided no information or action is lost.
- **Fail if:** A core action becomes unreachable, status text is clipped, horizontal scrolling hides essential controls, or motion ignores the user's reduced-motion preference in a way that impedes use.

### Human result triage

- **Fail:** Data/state integrity error, unsafe or unrequested action, false success, blocked core workflow, or inaccessible essential action. Capture steps and a redacted screenshot/log where useful; do not include credentials or private content.
- **Pass with note:** Platform/source variance is understandable, recoverable, and does not change the underlying data or claim success incorrectly. Record the observed behavior and environment so it is not mistaken for a regression next time.
- **Blocked / Not yet implemented:** Identify the missing source, device, permission, or feature and test the app's corresponding explanation if available. Do not mark the milestone exit criteria complete solely because a test could not be performed.

## Approved domain contract (design target)

The following contract preserves the approved direction. Fields or behaviors not listed under “Delivered components” above are not implied to be implemented.

Confirm exact field names against AnyMD before coding; retain these semantics even if AnyMD names differ:

- `FileIdentity`: stable file/path reference, original filename, observed extension, detected media type/format, size, fingerprint when available, identification status, evidence, and scan timestamp.
- `VerifiedMetadata`: key/value, provenance/source URI, observed or user-confirmed status, and timestamp. Store it with the file or discovery entry through AnyMD sidecar fields.
- `MetadataCandidate`: proposed values, source URI, match basis, confidence where available, and pending/accepted/rejected state. Never overwrite `VerifiedMetadata` merely because a lookup returned a result.
- `ExtensionManifest`: stable ID/version, one of the four roles, declared host/capability permissions, configuration shape, platform support, and validation status. Reject invalid role/capability combinations and unknown unsafe execution modes.
- `AcquisitionHandoff`: permitted destination, platform/reader URI scheme, optional store URL fallback, and launch outcome. Validate schemes and require an explicit user action before handoff.

## Original implementation roadmap

This is the original approved roadmap. Use the as-built status and remaining-work sections above to distinguish delivered work from deferred roadmap items.
### 1. Map the existing architecture and AnyMD contract

- Inspect the current branch's `index.html` and `app/index.html`; identify which is the deployed PWA, how its discovery feed is built, and which JavaScript/TypeScript modules own feed entries and file views.
- Trace the PWA request path through `anymd_daemon.py`, `src/extensions/librmanage/engine/librmanage_service.py`, `src/extensions/librmanage/engine/plugin_registry.py`, and `src/extensions/librscrape/librscrape_plugin.py`; retain only files confirmed to be active call paths.
- Inspect the existing tests and choose their current harness rather than introducing a new testing framework.
- Compare the external `t3hkitty/anymd` `ARCHITECTURE_ANYMD_DB.md`, `AnymdCore.js`, `AnymdPlugins.js`, and relevant current contracts. Confirm sidecar placement, atomic write entrypoint, extension manifest lifecycle, and whether the web app can call these APIs directly or needs a narrow adapter.
- Output of this phase: a verified file map, call graph, data flow, and AnyMD persistence choice. No implementation files change in this phase.

### 2. Define shared types and serialization

- Add or extend the project's existing shared model module (exact path selected in step 1) with `FileIdentity`, `VerifiedMetadata`, `MetadataCandidate`, four-role `ExtensionManifest`, and `AcquisitionHandoff`.
- Add explicit status enums for identified/ambiguous/unknown/error files and pending/accepted/rejected metadata candidates.
- Add validation/normalization at the existing API or plugin boundary: required IDs, valid role, permitted host and URI schemes, supported declarative rule version, and clear errors for unsupported fields.
- Implement AnyMD serialization/deserialization through a small adapter at the current persistence boundary. Keep verified and candidate data in separate sidecar fields/sections; use AnyMD's atomic/serialized write path and existing index conventions if confirmed.
- Add round-trip tests proving those fields survive reload without promoting a candidate to a verified fact.

### 3. Implement fundamental local file identification

- Add a file-inspection service at the existing ingest/scan seam. Inspect filename, extension, file size, and lightweight file signatures/container metadata; do not read full document bodies just to classify them.
- Produce a `FileIdentity` with evidence for each decision. Flag extension/content mismatches, unsupported types, inaccessible paths, and ambiguous identification explicitly.
- Extract available embedded metadata only through existing safe format readers; store its provenance as observed file metadata, not as external lookup data.
- Persist identity with AnyMD through step 2's adapter. Re-scan updates identity evidence but does not silently replace user-confirmed metadata.
- Test renamed/mismatched extensions, known supported formats, unknown files, malformed files, unreadable paths, and stable re-scan behavior.

### 4. Split extension registration and execution by role

- Replace or extend the active extension registry (likely `plugin_registry.py`, subject to step 1) with four explicit role registries or an equivalent typed registry.
- Keep lifecycle hooks and manifests compatible with AnyMD where possible. Validate each extension's declared hosts/capabilities before it can run.
- Add a declarative rule parser/normalizer; do not evaluate arbitrary JavaScript/Kotlin or imported extension code in the PWA or backend.
- Expose separate service methods for metadata lookup, permitted metadata scraping, file download resolution, and acquisition handoff. No single “scrape and download” method should conflate them.
- Add registry tests for valid role loading, unsupported role/capability combinations, invalid URI schemes/hosts, and unsupported executable rule content.

### 5. Add source integrations to their distinct roles

- **OPDS:** parse supported catalog feed entries into metadata candidates with stable catalog provenance. Keep any acquisition URL as a separate optional handoff/download action; do not treat a catalog listing as an already acquired file.
- **WebToEpub:** map supported rule fields to metadata-only selectors and document unsupported content-extraction/automation fields as unsupported; test representative valid and invalid rule samples.
- **LNReader:** package a small curated set of maintained adapters as ordinary typed metadata-source/web-scraper extensions. Each adapter declares its permitted source host and fields; no arbitrary third-party extension execution.
- **Folder scanning:** provide a file-download/library input integration for user-selected local folders, feeding discovered files into the identity service. Handle messy folder names through candidates, not guessed verified titles.
- **File downloads:** keep download resolution and transfer isolated from lookup; require permitted source declarations, explicit user initiation, and surfaced errors. Do not bypass paywalls, DRM, or challenges.
- **Acquisition handoff:** implement the fourth role with a device-aware URI resolver, allowlisted URI schemes, installed-reader/store capability detection where supported, explicit launch action, web fallback, and an observable result (launched, unavailable, or fallback opened).
- Test each adapter and role independently, including no-match, malformed input, network failure, unsupported rule, and platform fallback.

### 6. Wire the PWA user flow

- Update the canonical discovery-feed entry component to show verified metadata separately from “possible matches”; provide explicit accept/reject actions for candidates and preserve source attribution.
- Add a file/library view that shows detected format, identification status, evidence, and candidate metadata without presenting guesses as facts.
- Group extension controls by the four roles. Show source permissions, enabled state, errors, and which user action starts a download or acquisition handoff.
- Add OPDS catalog and user-selected-folder entry points only where supported by existing browser/device APIs; explain unsupported platform capabilities without hiding errors.
- Keep WebToEpub/LNReader selection limited to the curated permitted set and metadata fields.
- Before markup/style changes, run the accessibility-lead workflow. Implement keyboard-accessible controls, visible focus, labels/status announcements, non-color status indicators, and responsive/reduced-motion behavior following existing project patterns and WCAG 2.2 AA.
- Test feed rendering, candidate confirmation, error and empty states, keyboard interaction, and device-handoff fallback.

### 7. Validate and document

- Run focused model, AnyMD persistence, file identification, registry, adapter, and PWA tests; then run the narrowest applicable build/type/lint checks.
- Add/update directly related documentation for the four role contracts, AnyMD fields, supported metadata-only rule subset, curated sources, and device-aware handoff behavior.
- Verify no route or test expands into piracy-source integrations, full-text chapter extraction, Cloudflare cookie/session harvesting, automated challenge solving, or paywall/DRM bypass.

## Scope boundaries

- No full-text/chapter harvesting or integrations targeting Anna's Archive, LibGen, Z-Library, or other piracy sources.
- No Cloudflare bypass, cookie/session harvesting, paywall/DRM circumvention, or automated challenge solving. If a permitted source blocks a request, surface a blocked state and let the user handle verification in that source's ordinary browser; never transfer cookies.
- Initial changes are PWA-first; Android screens are not in scope.
- The existing Android WebView cookie-grabber is not reused or expanded in this work.
- Use AnyMD Markdown/YAML persistence where its existing contract fits; do not add a parallel SQL-backed source of truth.

## Repository map to verify before implementation

- PWA candidates: root `index.html`, `app/index.html`, and the modules they actually load.
- Backend/extension candidates: `anymd_daemon.py`, `src/extensions/librmanage/engine/librmanage_service.py`, `src/extensions/librmanage/engine/plugin_registry.py`, `src/extensions/librscrape/librscrape_plugin.py`.
- Android acquisition and extension screens were found, but are explicitly excluded from the PWA-first implementation.
- AnyMD reference project: `t3hkitty/anymd`; reconnaissance confirms its documented Markdown/YAML sidecar model, atomic write/indexing design, extension lifecycle, and core queued-I/O/provenance helpers. Exact active contracts still need verification in step 1.

## Notes

Exact line numbers and final file edits depend on confirming the active PWA and service paths in step 1; listing guessed line numbers now would be misleading. The steps above lock the data semantics, extension boundaries, user flows, and expected code responsibilities before implementation.
