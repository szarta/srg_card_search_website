# reference/

Retired code, kept to read. Nothing here is built, tested, linted or
deployed, and nothing outside this folder may import from it. Why:
[decision 0004](../docs/decisions/0004-run-it-back-retired.md).

| Folder | What it was |
|---|---|
| `run-it-back/` | Run It Back: web gameplay, PvP and game records (frontend, backend routers, the engine's WASM build, design notes). Gameplay now belongs to the mobile apps. |
| `fastapi-server/` | The old get-diced.com server: FastAPI app, routers, SQLAlchemy models, Postgres loaders, the deploy script it used, and its SEO notes. Replaced by the static build. |
| `mobile-scripts/` | Standalone mobile-sync scripts (image and DB manifests, mobile image conversion, an older SQLite builder) and their last outputs, plus an older `cards_without_rules.py`. `site/build.py` and `tools/convert_images.py` do this work now. |

The tag `pre-static-migration` (on `main`) marks the code before the migration removed anything.
