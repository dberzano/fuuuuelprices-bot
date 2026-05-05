"""CLI for fuuuuel."""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx
import questionary
from rich.console import Console
from rich.table import Table

from fuuuuel.models import (
    ConfigStation,
    Country,
    Currency,
    FuelPrice,
    FuelType,
    Station,
)
from fuuuuel.providers import FranceProvider, SwitzerlandProvider
from fuuuuel.utils import api_get, country_flag

console = Console()

CONFIG_PATH = Path.cwd() / "config.json"

OUTDATED_DAYS = 3

DEFAULT_MAPS_TEMPLATE = "https://www.google.com/maps?q={lat},{lon}"


def make_maps_url(lat: float | None, lon: float | None, config: dict) -> str | None:
    """Build maps URL from coordinates using configurable template."""
    if not lat or not lon:
        return None
    template = config.get("maps_url_template", DEFAULT_MAPS_TEMPLATE)
    return template.format(lat=lat, lon=lon)


PROVIDERS = {
    Country.FR: FranceProvider(),
    Country.CH: SwitzerlandProvider(),
}


def load_config() -> tuple[dict, list[ConfigStation]]:
    """Load config and return raw dict + parsed station list."""
    with open(CONFIG_PATH) as f:
        raw = json.load(f)
    stations = []
    for s in raw.get("stations", []):
        stations.append(
            ConfigStation(
                id=str(s["id"]),
                label=s["label"],
                country=Country(s.get("country", "FR").upper()),
            )
        )
    return raw, stations


def get_exchange_rate(config: dict, from_cur: str = "EUR", to_cur: str = "CHF") -> float:
    base = config["exchange_api"]["base_url"]
    url = f"{base}/latest?from={from_cur}&to={to_cur}"
    data = api_get(url)
    return data["rates"][to_cur]


def format_age(dt: datetime | None) -> tuple[str, bool]:
    """Format time since update. Returns (formatted, is_outdated)."""
    if not dt:
        return "?", False
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    delta = now - dt
    days = delta.days
    hours = delta.seconds // 3600
    if days > 0:
        age = f"{days}d {hours}h"
    else:
        age = f"{hours}h"
    return age, days >= OUTDATED_DAYS


def get_price(station: Station, fuel: FuelType) -> FuelPrice | None:
    for p in station.prices:
        if p.fuel == fuel:
            return p
    return None


def price_to_chf(fp: FuelPrice, eur_to_chf: float) -> float:
    if fp.currency == Currency.CHF:
        return fp.price
    return fp.price * eur_to_chf


def price_to_eur(fp: FuelPrice, eur_to_chf: float) -> float:
    if fp.currency == Currency.EUR:
        return fp.price
    return fp.price / eur_to_chf


def build_fuel_rows(
    fuel: FuelType,
    stations: list[Station],
    labels: dict[str, str],
    eur_to_chf: float,
    config: dict,
) -> list[dict]:
    """Build sorted rows for a fuel type. Shared between terminal and telegram output."""
    rows = []
    for st in stations:
        fp = get_price(st, fuel)
        if not fp:
            continue
        age, outdated = format_age(fp.updated_at)
        label = labels.get(st.id, st.name or st.address or st.id)
        maps_url = make_maps_url(st.latitude, st.longitude, config)
        rows.append(
            {
                "label": label,
                "country": st.country.value,
                "price_eur": price_to_eur(fp, eur_to_chf),
                "price_chf": price_to_chf(fp, eur_to_chf),
                "age": age,
                "outdated": outdated,
                "maps_url": maps_url,
            }
        )

    if not rows:
        return []

    rows.sort(key=lambda x: x["price_chf"])
    return rows


def show_fuel_table(fuel: FuelType, rows: list[dict], eur_to_chf: float) -> bool:
    """Display price table for one fuel type. Returns True if printed."""
    if not rows:
        return False

    cheapest = rows[0]["price_chf"]
    has_outdated = False

    title = f"{fuel.value.upper()} prices (EUR→CHF rate: {eur_to_chf:.4f})"
    table = Table(title=title, caption="[italic]lowest price on top[/italic]", show_edge=True)
    table.add_column("EUR", justify="right")
    table.add_column("CHF", justify="right")
    table.add_column("Age", justify="right")
    table.add_column("Δ%", justify="right")
    table.add_column("Station")

    for i, p in enumerate(rows):
        star = "*" if p["outdated"] else ""
        if p["outdated"]:
            has_outdated = True
        if i == 0:
            diff_str = "—"
        else:
            pct = ((p["price_chf"] - cheapest) / cheapest) * 100
            diff_str = f"+{pct:.1f}%"

        prefix = f"\\[{p['country']}]"
        label = p["label"]
        maps_url = p.get("maps_url")
        if maps_url:
            station_str = f"{prefix} [link={maps_url}]{label}[/link]"
        else:
            station_str = f"{prefix} {label}"

        # Row style: red if outdated, green if cheapest (outdated wins)
        if p["outdated"]:
            style = "red"
        elif i == 0:
            style = "green"
        else:
            style = None

        table.add_row(
            f"{p['price_eur']:.3f}{star}",
            f"{p['price_chf']:.3f}{star}",
            p["age"],
            diff_str,
            station_str,
            style=style,
        )

    console.print(table)
    if has_outdated:
        console.print(
            f"  [red]*[/red] [dim]price outdated (>{OUTDATED_DAYS} days since last update)[/dim]"
        )
    return True


def _tg_station_name(label: str, maps_url: str | None) -> str:
    """Format station name as a Telegram link if maps_url available."""
    if maps_url:
        # MarkdownV2 link: [text](url) — text must be escaped, url must not
        return f"[{_tg_escape(label)}]({maps_url})"
    return _tg_escape(label)


def format_telegram_fuel(fuel: FuelType, rows: list[dict]) -> str:
    """Format one fuel type as a Telegram message (MarkdownV2)."""
    if not rows:
        return ""

    cheapest = rows[0]["price_chf"]
    lines = [f"*{_tg_escape(fuel.value.upper())}*", f"_{_tg_escape('lowest price on top')}_", ""]

    for i, p in enumerate(rows):
        flag = country_flag(p["country"])
        price_str = f"{p['price_eur']:.3f} EUR / {p['price_chf']:.3f} CHF"

        if i == 0:
            pct_str = ""
        else:
            pct = ((p["price_chf"] - cheapest) / cheapest) * 100
            pct_str = f" \\- \\+{_tg_escape(f'{pct:.1f}')}%"

        if p["outdated"]:
            age_str = f"\\(⚠️ {_tg_escape(p['age'])}\\)"
        else:
            age_str = f"\\({_tg_escape(p['age'])}\\)"

        lines.append(f"{flag} {_tg_station_name(p['label'], p.get('maps_url'))}")
        lines.append(f"     {_tg_escape(price_str)}{pct_str} {age_str}")
        lines.append("")

    return "\n".join(lines)


def _tg_escape(text: str) -> str:
    """Escape special characters for Telegram MarkdownV2."""
    special = r"_[]()~`>#+-=|{}.!"
    result = []
    for c in text:
        if c in special:
            result.append(f"\\{c}")
        else:
            result.append(c)
    return "".join(result)


def send_telegram(config: dict, message: str):
    """Send a message via Telegram Bot API."""
    tg_config = config.get("telegram")
    if not tg_config:
        print("Error: 'telegram' section missing from config.json")
        sys.exit(1)

    token = tg_config["bot_token"]
    chat_id = tg_config["chat_id"]

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    resp = httpx.post(
        url,
        json={
            "chat_id": chat_id,
            "text": message,
            "parse_mode": "MarkdownV2",
        },
        timeout=15,
    )
    result = resp.json()

    if not result.get("ok"):
        print(f"Telegram error: {result}")
        sys.exit(1)


def cmd_me(args, config: dict, config_stations: list[ConfigStation]):
    """Show fuel prices for configured stations."""
    if args.type:
        fuel_types = [FuelType.parse(args.type)]
    else:
        fuel_types = [FuelType.parse(f) for f in config.get("fuels", [])]
        if not fuel_types:
            print("No fuel types configured. Specify type or add 'fuels' to config.json")
            sys.exit(1)

    # Build label map
    labels = {s.id: s.label for s in config_stations}

    # Fetch from all providers
    all_stations: list[Station] = []
    for country, provider in PROVIDERS.items():
        entries = [s for s in config_stations if s.country == country]
        if entries:
            all_stations.extend(provider.fetch_stations(entries))

    eur_to_chf = get_exchange_rate(config)

    any_shown = False
    for fuel in fuel_types:
        rows = build_fuel_rows(fuel, all_stations, labels, eur_to_chf, config)
        if not rows:
            continue
        if args.top:
            rows = rows[: args.top]
        any_shown = True

        # Terminal output
        show_fuel_table(fuel, rows, eur_to_chf)
        print()

        # Telegram output
        if args.tg:
            msg = format_telegram_fuel(fuel, rows)
            send_telegram(config, msg)

    if args.tg and any_shown:
        print("  Sent to Telegram ✓")

    if not any_shown:
        print("No prices found at configured stations.")
        sys.exit(1)


def display_add_results(
    results: list[Station], config: dict, config_stations: list[ConfigStation], country: Country
):
    """Display search results and add selected stations to config."""
    existing_ids = {s.id for s in config_stations if s.country == country}

    # Build choices for questionary
    choices = []
    for i, st in enumerate(results, 1):
        parts = [f"{i}."]
        if st.brand:
            parts.append(f"{st.brand} —")
        if st.name:
            parts.append(st.name)
        if st.address:
            parts.append(f"| {st.address}")
        if st.city or st.postcode:
            parts.append(f"| {st.city or st.postcode}")
        if st.distance_km:
            parts.append(f"| {st.distance_km:.1f}km")
        fuels = ", ".join(p.fuel.value for p in st.prices)
        if fuels:
            parts.append(f"| {fuels}")
        maps_url = make_maps_url(st.latitude, st.longitude, config)
        if maps_url:
            parts.append(f"| 📍 {maps_url}")

        choice_label = " ".join(parts)
        if st.id in existing_ids:
            choices.append(questionary.Choice(choice_label, disabled="✓ already added"))
        else:
            choices.append(questionary.Choice(choice_label, value=i))

    selected = questionary.checkbox(
        "Select stations to add (Space to toggle, Enter to confirm):",
        choices=choices,
    ).ask()

    if not selected:
        console.print("  Nothing to add.")
        return

    added = []
    for idx in selected:
        st = results[idx - 1]
        label = st.name or st.address or st.id
        if st.address and st.name:
            label = f"{st.name} ({st.address})"
        config["stations"].append(
            {
                "id": st.id if country == Country.CH else int(st.id),
                "label": label,
                "country": country.value,
            }
        )
        existing_ids.add(st.id)
        added.append(label)

    if added:
        with open(CONFIG_PATH, "w") as f:
            json.dump(config, f, indent=2, ensure_ascii=False)
            f.write("\n")
        console.print(f"  Added {len(added)} station(s):")
        for a in added:
            console.print(f"    - {a}")
    else:
        console.print("  Nothing to add.")


def cmd_add(args, config: dict, config_stations: list[ConfigStation]):
    """Search and add stations to config."""
    country = Country(args.country.upper())
    provider = PROVIDERS[country]
    results = provider.search(cp=args.postcode, ville=args.city)

    if not results:
        print("No stations found.")
        sys.exit(1)

    display_add_results(results, config, config_stations, country)


def cmd_tglink(config: dict):
    """Poll Telegram getUpdates to discover chat IDs."""
    tg_config = config.get("telegram")
    if not tg_config or not tg_config.get("bot_token"):
        print("Error: 'telegram.bot_token' missing from config.json")
        sys.exit(1)

    token = tg_config["bot_token"]
    base_url = f"https://api.telegram.org/bot{token}"
    offset = 0
    chats: dict[int, str] = {}  # chat_id -> title/name

    print("Listening for chats... Add bot to a group or send it a message. Ctrl-C to stop.\n")

    try:
        while True:
            resp = httpx.get(
                f"{base_url}/getUpdates",
                params={"offset": offset, "timeout": 30},
                timeout=35,
            )
            data = resp.json()
            for update in data.get("result", []):
                offset = update["update_id"] + 1
                # Extract chat from message or my_chat_member
                msg = update.get("message") or update.get("my_chat_member")
                if not msg:
                    continue
                chat = msg.get("chat", {})
                chat_id = chat.get("id")
                if chat_id and chat_id not in chats:
                    title = chat.get("title") or chat.get("first_name") or str(chat_id)
                    chats[chat_id] = title
                    print(f"  Chat found: {title} ({chat_id})")
    except KeyboardInterrupt:
        print()

    if not chats:
        print("No chats discovered.")
        return

    choices = ["Don't save"] + [f"{title} ({cid})" for cid, title in chats.items()]
    selected = questionary.select("Select chat_id to save:", choices=choices).ask()

    if not selected or selected == "Don't save":
        print("No changes made.")
        return

    # Extract chat_id from selection
    selected_id = int(selected.rsplit("(", 1)[1].rstrip(")"))

    # Update config.json
    with open(CONFIG_PATH) as f:
        raw = json.load(f)
    raw.setdefault("telegram", {})["chat_id"] = str(selected_id)
    with open(CONFIG_PATH, "w") as f:
        json.dump(raw, f, indent=2)
        f.write("\n")

    print(f"Saved chat_id: {selected_id}")


def main():
    parser = argparse.ArgumentParser(
        prog="fuuuuel",
        description="Fuel prices (FR + CH) with EUR/CHF conversion",
    )
    subparsers = parser.add_subparsers(dest="command")

    me_parser = subparsers.add_parser("me", help="Show fuel prices for configured stations")
    me_parser.add_argument(
        "type",
        nargs="?",
        help="Fuel type (diesel, sp95, sp98, e10, e85, gplc, gazole). Omit for all configured.",
    )
    me_parser.add_argument("--tg", action="store_true", help="Also send to Telegram")
    me_parser.add_argument("--top", type=int, help="Show only top N cheapest stations")

    add_parser = subparsers.add_parser("add", help="Search and add stations")
    add_parser.add_argument("--country", required=True, help="Country: fr or ch")
    add_parser.add_argument("--postcode", help="Postcode")
    add_parser.add_argument("--city", help="City name or prefix")

    subparsers.add_parser("tglink", help="Listen for Telegram chats and save chat_id to config")

    args = parser.parse_args()

    if args.command == "add" and not args.postcode and not args.city:
        print("Provide at least --cp or --city")
        sys.exit(1)

    config, config_stations = load_config()

    if args.command == "me":
        cmd_me(args, config, config_stations)
    elif args.command == "add":
        cmd_add(args, config, config_stations)
    elif args.command == "tglink":
        cmd_tglink(config)
    else:
        parser.print_help()
        sys.exit(1)
