# get-diced.com

Fast card search for [SRG Supershow](https://supershowthegame.com), modelled
after [Scryfall](https://scryfall.com): mobile-friendly search, a page for
every card, and the card data behind the get-diced mobile apps, the Discord
bot and [decks.get-diced.com](https://decks.get-diced.com).

get-diced.com is a static site. Everything is built from one file,
`backend/app/cards.yaml`, and served as plain files from OpenBSD `httpd`.
Accounts, decks and shared lists live on decks.get-diced.com, which has its
own repository.

## Quick start

    python -m venv ~/data/srg_venv
    ~/data/srg_venv/bin/pip install -r static_build/requirements.txt
    ~/data/srg_venv/bin/invoke build     # cards.yaml + SPA -> static_build/out
    cd frontend && npm run dev           # preview (Node >= 20.19)

## Docs

- [Architecture](docs/architecture.md): both sites, the apps, the bot, and
  how card data flows between them.
- [Development](docs/development.md): setup, layout, the `invoke` tasks,
  checks and deploys.
- [Procedures](docs/procedures/): updating card data, adding card images.
- [Mobile sync contract](docs/mobile-sync-contract.md): what the apps depend
  on. Read it before changing anything the build outputs.
- [Decisions](docs/decisions/README.md): why things are the way they are.

## Thanks

Thanks to [SRGPC](https://www.srgpc.net), whose card pages get-diced links to
wherever it can.
