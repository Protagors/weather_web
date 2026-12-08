#!/usr/bin/env python3
"""Ievāc LVĢMC novērojumus un MET Norway prognozi Rīgai un saglabā JSON failos.

Palaiž GitHub Actions ik stundu. Izmanto tikai Python standarta bibliotēku.
Katrs avots tiek apstrādāts atsevišķi: ja viens nedarbojas, otrs tik un tā tiek saglabāts.
"""
import csv
import io
import json
import sys
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

RIGA_TZ = ZoneInfo("Europe/Riga")
LAT, LON = 56.9496, 24.1052
OUT = Path(__file__).resolve().parent.parent / "site" / "data"

USER_AGENT = "weather_web/1.0 https://github.com/Protagors/weather_web"

LVGMC_STATION = "RIGASLU"  # Rīga Universitāte
LVGMC_URL = (
    "https://data.gov.lv/dati/dataset/40d80be5-0c09-47c4-80f3-fad4bec19f33/"
    "resource/17460efb-ae99-4d1d-8144-1068f184b05f/download/meteo_operativie_dati.csv"
)
METNO_URL = (
    "https://api.met.no/weatherapi/locationforecast/2.0/compact"
    f"?lat={LAT:.4f}&lon={LON:.4f}"
)


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def write(name: str, data: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"saglabāts {name}")


# ---------------------------------------------------------------- LVĢMC
def lvgmc() -> dict:
    raw = fetch(LVGMC_URL).decode("utf-8-sig")
    rows = []
    for r in csv.DictReader(io.StringIO(raw)):
        if (r.get("STATION_ID") or "").strip() != LVGMC_STATION:
            continue
        try:
            naive = datetime.strptime(r["DATETIME"].strip(), "%Y.%m.%d %H:%M:%S")
            val = float(r["VALUE"])
        except (KeyError, ValueError):
            continue
        rows.append((r["ABBREVIATION"].strip(), naive, val))
    if not rows:
        raise RuntimeError(f"stacijai {LVGMC_STATION} nav datu")

    # Laika josla failā nav norādīta; pārbaudē (2026-12-08) laiki atbilda UTC ar ~1 h aizkavi.
    # Drošības pēc: ja jaunākais laiks, nolasīts kā UTC, ir nākotnē, tas ir vietējais laiks.
    latest_naive = max(t for _, t, _ in rows)
    as_utc = latest_naive.replace(tzinfo=timezone.utc)
    tz_assumed = "Europe/Riga" if as_utc > now_utc() + timedelta(minutes=20) else "UTC"
    tz = RIGA_TZ if tz_assumed == "Europe/Riga" else timezone.utc

    series = defaultdict(list)
    for abbr, naive, val in rows:
        series[abbr].append((naive.replace(tzinfo=tz), val))
    for abbr in series:
        series[abbr].sort()

    latest = {a: {"time": iso(s[-1][0]), "value": s[-1][1]} for a, s in series.items()}

    # temperatūras vēsture grafikam (stundas vidējā, ja ir, citādi termiņa)
    temp_key = "HTDRY" if "HTDRY" in series else "TDRY"
    history = [{"time": iso(t), "value": v} for t, v in series.get(temp_key, [])]

    # nokrišņi pēdējās 24 h
    cutoff = max(t for s in series.values() for t, _ in s) - timedelta(hours=24)
    precip24 = round(sum(v for t, v in series.get("HPRAB", []) if t > cutoff), 1) if "HPRAB" in series else None

    return {
        "source": "LVĢMC",
        "station": {"id": LVGMC_STATION, "name": "Rīga Universitāte", "lat": 56.9547, "lon": 24.1047},
        "fetched": iso(now_utc()),
        "tz_assumed": tz_assumed,
        "latest": latest,
        "precip_24h": precip24,
        "temp_history": history,
    }


# ---------------------------------------------------------------- MET Norway
def metno() -> dict:
    data = json.loads(fetch(METNO_URL))
    ts = data["properties"]["timeseries"]

    hourly = []
    for e in ts:
        t = datetime.fromisoformat(e["time"].replace("Z", "+00:00"))
        d = e["data"]
        inst = d["instant"]["details"]
        n1 = d.get("next_1_hours")
        n6 = d.get("next_6_hours")
        hourly.append({
            "time": iso(t),
            "temp": inst.get("air_temperature"),
            "wind": inst.get("wind_speed"),
            "wind_dir": inst.get("wind_from_direction"),
            "humidity": inst.get("relative_humidity"),
            "pressure": inst.get("air_pressure_at_sea_level"),
            "clouds": inst.get("cloud_area_fraction"),
            "symbol": ((n1 or n6 or {}).get("summary") or {}).get("symbol_code"),
            "precip_1h": (n1 or {}).get("details", {}).get("precipitation_amount"),
            "precip_6h": (n6 or {}).get("details", {}).get("precipitation_amount") if not n1 else None,
        })

    # dienas kopsavilkumi pēc Rīgas laika
    days = defaultdict(lambda: {"temps": [], "precip": 0.0, "wind": [], "symbols": {}})
    for h in hourly:
        t = datetime.fromisoformat(h["time"].replace("Z", "+00:00")).astimezone(RIGA_TZ)
        day = days[t.date().isoformat()]
        if h["temp"] is not None:
            day["temps"].append(h["temp"])
        if h["wind"] is not None:
            day["wind"].append(h["wind"])
        if h["precip_1h"] is not None:
            day["precip"] += h["precip_1h"]
        elif h["precip_6h"] is not None:
            day["precip"] += h["precip_6h"]
        if h["symbol"]:
            day["symbols"][t.hour] = h["symbol"]

    daily = []
    for date in sorted(days)[:8]:
        d = days[date]
        if not d["temps"]:
            continue
        # simbols tuvāk dienas vidum
        sym = None
        if d["symbols"]:
            hour = min(d["symbols"], key=lambda hr: abs(hr - 13))
            sym = d["symbols"][hour]
        daily.append({
            "date": date,
            "tmin": round(min(d["temps"]), 1),
            "tmax": round(max(d["temps"]), 1),
            "precip": round(d["precip"], 1),
            "wind_max": round(max(d["wind"]), 1) if d["wind"] else None,
            "symbol": sym,
        })

    return {
        "source": "MET Norway",
        "fetched": iso(now_utc()),
        "model_updated": data["properties"]["meta"].get("updated_at"),
        "hourly": hourly[:72],
        "daily": daily,
    }


def main() -> int:
    for name, fn in (("lvgmc.json", lvgmc), ("metno.json", metno)):
        try:
            write(name, fn())
        except Exception as e:  # saglabā kļūdu, lai lapa to var parādīt
            print(f"KĻŪDA {name}: {e}", file=sys.stderr)
            write(name, {"error": str(e), "fetched": iso(now_utc())})
    # Vienmēr 0: izvietošana nedrīkst apstāties, jo Open-Meteo strādā pārlūkā
    return 0


if __name__ == "__main__":
    sys.exit(main())
