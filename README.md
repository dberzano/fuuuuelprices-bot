# fuuuuel

Fuel price tracker for France and Switzerland with EUR→CHF conversion. Fetches live prices, displays in terminal with Rich tables, and optionally sends formatted updates to Telegram.

## Installation

Requires Python ≥3.10.

```bash
uv sync
```

This creates a `.venv` virtual environment in the project root and installs all dependencies (including the project itself in editable mode). The venv is auto-created by `uv` if it doesn't exist.

To also install dev tools (e.g. ruff):

```bash
uv sync --extra dev
```

## Configuration

Create a `config.json` in the working directory:

```json
{
  "stations": [
    {"id": "31000012", "label": "Leclerc Toulouse", "country": "FR"},
    {"id": "ch-1200", "label": "Migrol Genève", "country": "CH"}
  ],
  "fuels": ["diesel", "sp95"],
  "exchange_api": {
    "base_url": "https://api.frankfurter.app"
  },
  "maps_url_template": "https://www.google.com/maps?q={lat},{lon}",
  "telegram": {
    "bot_token": "123456:ABC...",
    "chat_id": "987654321"
  }
}
```

### Maps URL template

The `maps_url_template` field supports any map provider. The placeholders `{lat}` and `{lon}` are replaced with station coordinates.

Examples:

| Provider       | Template                                                       |
|----------------|----------------------------------------------------------------|
| Google Maps    | `https://www.google.com/maps?q={lat},{lon}`                    |
| Apple Maps     | `https://maps.apple.com/?ll={lat},{lon}`                       |
| OpenStreetMap  | `https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=16/{lat}/{lon}` |

## Commands

### `fuuuuel me [type] [--tg] [--top N]`

Show fuel prices for configured stations. Lowest price on top. Outdated info is clearly displayed in red.

- `type` — optional fuel filter: `diesel`, `sp95`, `sp98`, `e10`, `e85`, `gplc`, `gazole`. Omit for all configured fuels.
- `--tg` — also send results to Telegram
- `--top N` — show only the N cheapest stations

Example output:

```
┌──────────────────────────────────────────────────────────────────────┐
│              DIESEL prices (EUR→CHF rate: 0.9385)                     │
├───────┬───────┬─────┬───────┬────────────────────────────────────────┤
│   EUR │   CHF │ Age │    Δ% │ Station                                │
├───────┼───────┼─────┼───────┼────────────────────────────────────────┤
│ 1.459 │ 1.369 │  1h │     — │ [FR] Leclerc Toulouse                  │
│ 1.479 │ 1.388 │  3h │ +1.4% │ [FR] Intermarché Blagnac               │
│ 1.519 │ 1.426 │  2d │ +4.1% │ [CH] Migrol Genève                     │
└───────┴───────┴─────┴───────┴────────────────────────────────────────┘
```

### `fuuuuel add --country fr|ch [--postcode CODE] [--city NAME]`

Search for stations and interactively add them to config. Provide at least `--postcode` or `--city`.

### `fuuuuel tglink`

Helper to configure `chat_id` for Telegram notifications. Either send a direct message to your bot, or create a group chat and add the bot. The command polls for messages and proposes saving the discovered `chat_id` to `config.json`.

## Telegram

1. Create a bot via [@BotFather](https://t.me/BotFather) and get the token
2. Add `telegram.bot_token` to `config.json`
3. Run `fuuuuel tglink` — either DM your bot or add it to a group, then select the chat to save
4. Use `fuuuuel me --tg` to send price updates

Messages are formatted in MarkdownV2 with map links for each station.

## Development

### Install dev dependencies

```bash
uv sync --extra dev
```

### Lint

```bash
ruff check .
```

### Lint with autofix

```bash
ruff check --fix .
```

### Format

```bash
ruff format .
```

### Pre-commit hook

To run ruff automatically before each commit, install a git pre-commit hook:

```bash
echo '#!/bin/sh
ruff check --fix . && ruff format .' > .git/hooks/pre-commit
chmod +x .git/hooks/pre-commit
```

This ensures all committed code passes lint and formatting checks.
