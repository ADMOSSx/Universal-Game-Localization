# Changelog

## Unreleased
- PO/gettext adapter: `_textio.py` now parses gettext `.po` files, with extract/inject wiring in `extract_text.py` / `inject_text.py`.
- XML and YAML adapters: text extraction/injection now covers `.xml` and `.yaml` / `.yml` files.
- New read-only `unity_assets.py` helper (UnityPy optional): lists TextAssets inside `.assets` files without modifying them.
- `validate_translations.py` accepts `--glossary templates/GLOSSARY_TEMPLATE.json` to enforce required glossary terms.
- New `pyproject.toml` and `ugl` CLI dispatcher (`scripts/cli.py`): helpers can be run as `python scripts/<name>.py` or via `ugl` (`python scripts/cli.py <name>`).
- Ruff lint config added.
- New demo-game fixture for synthetic testing.
- Docs drift fixes: README install-link text corrected; `VERIFICATION.md` and `docs/SUPPORTED_GAMES.md` now record two real-game reports (Hollow Knight 1.5 and Librerama 0.7.0).
- New `SECURITY.md`.
- Dependabot config added.

## 1.4.0 — 2026-11-25
- Fix: `arabic_lint.py` reported a literal `\n` before Arabic as `mixed-latin` (bad lookbehind).
- Fix: `arabic_lint.py` now uses the validator's token regex (`%1$s`, `%.2f`, `[NAME]`, `${x}`, BBCode).
- Fix: `validate_translations.py --source` takes `original` from the source for compact replies.
- Fix: `verify_manifest.py` ignores `__pycache__` / `*.pyc`.
- Fix: `extract_text.py` no longer treats `Textures/` or `Context/` as localization paths.
- Fix: `make_handoff.py` no longer aborts when game dialogue looks like a credential.
- CI: publishing skips (instead of failing) when the release exists; notes come from CHANGELOG.
- Docs: README gets a quick start (with a verified 8-command pipeline), project status, FAQ, a flow diagram and a complete nav; collapsed sections lose their duplicate headings.
- Batches are slim and compact by default (`--full` / `--pretty` to opt out): on 100 real Hollow Knight strings the batch went from 50.4 to 15.4 KB and the compact return is 82% smaller than echoing every field.
- New `status.py`: progress and the next command in a few lines (resume after a limit runs out).
- `SKILL.md` shortened from 7.3 to 5.3 KB; `--token-budget` removed from the default example (a small budget on a 5000-string game gave 625 batches instead of 50).
- Fix: deduplication compared the whole `metadata` object, so entries carrying a per-entry key (as an extractor for Unity sheets does) never matched: 0 of 2119 real Hollow Knight entries collapsed, although 215 exact repeats exist among the translatable ones. Only `metadata.max_*` limits now count, as documented. Maps made by the old code must be regenerated (the fingerprint changed).
- Token efficiency: translator returns are now compact (`id` + `translation`, optional review fields); merge restores unchanged metadata from the normalized source.
- Token budgeting: `split_batches.py` estimates prompt overhead + input + a configurable response reserve; the manifest records each component.
- Duplicate reuse: `deduplicate_strings.py` collapses exact repeats only when context, speaker, notes, placeholders, tags, formatting and metadata match; unknown context stays scoped to its source file, and missing source-file information prevents cross-entry reuse.
- Safe expansion: `expand_translations.py` restores every original ID, verifies the source SHA-256 against the dedupe map, and reuses translations only within mapped groups.
- Tests: self-test covers response-aware budgets, context-safe deduplication, expansion, source tampering and overwrite protection.
- New `unity_fonts.py` (optional, needs UnityPy + fonttools): lists Font assets inside `.assets` files and the characters each lacks. `inventory.py` cannot see Unity fonts. Tested on one real `resources.assets`; not part of CI.
- Docs: Arabic guide now has a Unity legacy-Text section and a donor-font licensing warning; Hollow Knight run recorded in `docs/SUPPORTED_GAMES.md` (partial).
- Fix: `100% completion` was read as the printf placeholder `% c`, so the validator rejected correct translations (seen on a real Hollow Knight run). Space is no longer accepted as a printf flag.
- Fix: multi-round work could silently lose finished translations (a round-2 file named `batch_0002.json` overwrote round 1). `merge_translations.py` and `resume_batches.py` now accept several returned folders; later rounds override earlier ones, and a blank later entry never erases text.
- Fix: the markup-nesting check failed entries whose original already had the same shape (e.g. a key hint `<E>`). It now flags only problems the translation added.
- Security: handoff packaging now rejects workspace/ancestor output paths, only replaces verified generated packages, skips symlinks, and redacts local paths / likely embedded credentials.
- Security: extraction refuses output inside the source game and refuses overwriting existing extraction JSON unless `--force`; injection checks source SHA-256, path containment and symlinks, and refuses overwriting patch files/manifests unless `--force` is supplied.
- Reliability: JSON IDs use escaped JSON Pointers; CSV IDs are made unique when source ID columns contain duplicates; INI key collisions receive deterministic disambiguators.
- QA: validator now checks tag nesting and avoids rebuilding the source-ID set for every entry; merge rejects malformed entries and non-string translations.
- Batching: added serialized-size and heuristic token budgets with per-batch estimates; estimates are explicitly not exact tokenizer counts.
- Resume: added `resume_batches.py` to emit only untranslated / `needs_review` entries while preserving original entry IDs and batch filenames; merge ignores its manifest.
- Token estimate: raised the UTF-8 byte heuristic to be more conservative for multilingual text; counts remain estimates, not tokenizer output.
- Reliability: extraction output writes are staged atomically; JSON top-level string values can now be injected correctly.
- Tests: expanded synthetic self-tests for JSON/CSV ID collisions, markup nesting, source integrity, safe output paths and overwrite protection.
- Fix: manifest verification now rejects symlinked directories instead of accidentally skipping them as directories.
- Fix: auto-detected return folders are sorted naturally, so returned_10 correctly comes after returned_2.

## 1.3.0 — 2026-11-25
- Added a translator-choice step: current agent/model or provider-neutral Manual Handoff.
- Hardened handoff preflight against missing, modified, incomplete or mismatched translation batches and source hashes.
- Improved handoff privacy by redacting the batch manifest's local source path and excluding files not listed in the verified batch manifest.
- Added provider-neutral instructions, upload/return/resume guidance, rendered language metadata and an automatic translator guide fallback. The ZIP excludes normalized full-source files, reports and local scripts.
- Clarified that Godot .po files are detectable but are not yet supported by the core text extractor.
- Added end-to-end regression tests for handoff validation, ZIP contents, path redaction and placeholder rendering.


## 1.2.0 — 2026-11-25

- Structured read-only adapters for Unity, Unreal Engine 3/4/5 and Godot.
- Engine-specific localization candidates, runtime clues, safe next steps and regression tests.
- Checksum-manifest verification and automated installable release packaging.

## 0.3.3
- Docs: new README with banner, pipeline diagram, real terminal output and size chart (SVGs in `docs/images/`).

## 0.3.2
- Fix: `inject_text.py` re-wrote CRLF JSON files with LF endings; line endings are now preserved. Self-test fixtures are now byte-exact (Windows text mode had altered them).

## 0.3.1
- Fix: batch file detection used a case-insensitive glob on Windows and picked up `BATCH_MANIFEST.json` as a batch (caught by CI). Now matched with an exact `batch_NNNN.json` pattern.
- CI: pinned `ubuntu-24.04`, Python 3.10 and 3.12; minimum documented Python is 3.10.

## 0.3.0 (lean / low-token)
- SKILL.md cut from ~10 KB to ~4 KB; short description (it is loaded every session); references load only on a trigger table.
- Token rules: terse replies, never print big files, no translation unless asked, max 3 web searches, one notes file (`reports/PROJECT.md`) instead of ~12 reports.
- New `extract_text.py` + `inject_text.py`: plain-text formats go strings.json -> patched copies with no custom code (UTF-16/BOM, CRLF, quoted values, duplicate keys handled; identity round trip tested byte-for-byte).
- `inventory.py` summary is compact (dirs/counts instead of long file lists); `validate_translations.py` prints a short summary (full report goes to a file).
- Templates merged: `GUIDE_TEMPLATE.md` (style + glossary) replaces separate style/glossary/profile files.

## 0.2.0
Fixes
- translation-schema.md: JSON example had missing opening quotes (`notes"`, `tags"`, ...) - now valid JSON.
- README/INSTALL: removed doubled backslashes in Windows paths and commands; invocation uses "Use the skill" wording instead of relying on `@` autocomplete.
- Placeholder detection now covers `%1$s`, `%.2f`, `%%`, `{{x}}`, `${x}`, `{}`, BBCode-style tags.
- Scripts no longer crash on Arabic IDs in Windows consoles (UTF-8 stdout), on fenced ```json replies, or on list-shaped batch files.
- SKILL.md promised "context-aware" batches but the splitter only counted entries - now supports `--group-by` and `--max-chars`.
Improvements
- New helpers: `inventory.py`, `make_handoff.py`, `selftest.py`.
- merge: refuses changed originals, reports never-returned/blank IDs, writes `.report.json`, keeps `needs_review`.
- validate: `--source` check, mojibake, whitespace/newline, untranslated-looking, pre-shaped Arabic, bidi controls, length ratio / `max_chars`, `--strict`.
- split: manifest SHA-256 hashes, refuses to overwrite existing batches without `--force`.
- SKILL.md: quick start, PROGRESS.md resume, personal-use note on extracted text, script references at the right steps, agnostic wording for AI upload limits.
- New references: Arabic localization guide (register, 3-layer model, rendering pipelines, failure table); expanded Arabic test cases; engine tool leads (to verify) and more engine signatures.
- New templates: README_FIRST, STYLE_GUIDE, GLOSSARY; master prompt now covers logical-order Arabic and `needs_review`.

## 0.1.0
- Initial reusable skill package
