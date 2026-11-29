# Demo Game (synthetic fixture)

A tiny, **fully synthetic** demo game for trying the localization pipeline
without touching a real game. Every string here was invented for this fixture;
none of it comes from any real game.

## Files

- `Localization/demo.json` — 5 synthetic UI strings (JSON)
- `Localization/demo.ini` — 4 synthetic menu strings (INI, `[Menu]`)
- `Localization/demo.po` — 4 synthetic strings (gettext PO, one multiline)

## Try the pipeline (8 commands)

Run from the installed skill folder. `<ws>` is a **separate** workspace folder —
never the game folder. Use `python3` instead of `python` on Linux/macOS.
Target language: Arabic (`ar`).

```bash
# 1-2. Look around (read-only)
python scripts/inventory.py "demo-game" --out "<ws>/reports"
python scripts/engine_adapters.py "demo-game" --out "<ws>/reports/ENGINE_ADAPTERS.json"

# 3. Extract supported plain-text strings (target language: ar)
python scripts/extract_text.py "demo-game" --out "<ws>/normalized/strings.json" --target-lang ar

# 4. Split into small, ID-stable batches
python scripts/split_batches.py "<ws>/normalized/strings.json" --out "<ws>/translation_batches" --size 100

# 5. Manual Handoff only: build a ZIP for an external chat AI.
#    Skip this command when the current agent is doing the translation.
#    Save each return round in its own folder: <ws>/returned_1, returned_2, ...
python scripts/make_handoff.py "<ws>"

# 6-7. Merge the replies, then validate placeholders, markup, encoding and Arabic/RTL issues
python scripts/merge_translations.py "<ws>/normalized/strings.json" "<ws>/returned_1" --out "<ws>/merged.json" --require-complete
python scripts/validate_translations.py "<ws>/merged.json" --source "<ws>/normalized/strings.json" --require-complete

# 8. Write translated COPIES into a patch folder (the game is never touched)
python scripts/inject_text.py "<ws>/merged.json" --files "<ws>/normalized/files.json" --out "<ws>/patch"
```

A clean run ends with `Errors 0` from validation and a `patch/` folder holding
the translated copies plus `PATCH_MANIFEST.json`.
