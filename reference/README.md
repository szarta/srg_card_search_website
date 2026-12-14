# reference/

Retired code, kept to read. Nothing here is built, tested, linted or
deployed, and nothing outside this folder may import from it. The old
FastAPI server is deleted and Run It Back moved to `srg_sim`:
[decision 0004](../docs/decisions/0004-run-it-back-retired.md).

| Folder | What it was |
|---|---|
| `mobile-scripts/` | Standalone mobile-sync scripts (image and DB manifests, mobile image conversion, an older SQLite builder) and their last outputs, plus an older `cards_without_rules.py`. `site/build.py` and `tools/convert_images.py` do this work now. |

The tag `pre-static-migration` (on `main`) marks the code before the migration removed anything.
