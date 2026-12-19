#!/usr/bin/env python3
"""
Frostwächter für den Cronjob: Schaltet die Sonoff-Steckdose EIN, wenn die
Vorhersage für die kommende Nacht unter eine Schwelltemperatur fällt.
Sonst tut das Skript nichts (es schaltet auch nie aus).

Wetterdaten: Open-Meteo (https://open-meteo.com), kostenlos, ohne API-Schlüssel.

Einstellungen im Abschnitt "frost" von sonoff_config.json:
    "frost": {
      "ort": "Herne",        # Ortsname für die Suche
      "land": "DE",          # Ländercode (ISO 3166-1 alpha-2) zur Eindeutigkeit
      "schwelle_c": 0,       # einschalten, wenn die Tiefsttemperatur darunter liegt
      "nacht_von": 20,       # Beginn der Nacht (volle Stunde, Ortszeit)
      "nacht_bis": 8         # Ende der Nacht (volle Stunde, Ortszeit, Folgetag)
    }

Aufrufe:
    python frost_check.py              # prüfen und bei Frost einschalten
    python frost_check.py --dry-run    # nur prüfen und ausgeben, nicht schalten
"""

import json
import sys
from datetime import datetime, timedelta, timezone

import requests

import sonoff_s60  # lädt sonoff_config.json (device_id, device_key, ip)

DEFAULTS = {"ort": "Herne", "land": "DE", "schwelle_c": 0, "nacht_von": 20, "nacht_bis": 8}
GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"


log = sonoff_s60.log  # Ausgabe mit Zeitstempel


def load_settings() -> dict:
    cfg = json.loads(sonoff_s60.CONFIG_FILE.read_text(encoding="utf-8"))
    return {**DEFAULTS, **cfg.get("frost", {})}


def geocode(ort: str, land: str) -> tuple[float, float, str]:
    r = requests.get(GEO_URL, params={"name": ort, "count": 10, "language": "de",
                                      "format": "json"}, timeout=15)
    r.raise_for_status()
    treffer = [t for t in r.json().get("results", [])
               if not land or t.get("country_code", "").upper() == land.upper()]
    if not treffer:
        raise RuntimeError(f"Ort '{ort}' ({land}) bei Open-Meteo nicht gefunden.")
    t = treffer[0]
    return t["latitude"], t["longitude"], f"{t['name']}, {t.get('country', land)}"


def night_window(now: datetime, von: int, bis: int) -> tuple[datetime, datetime]:
    """Die nächste (oder gerade laufende) Nacht, ab jetzt gerechnet."""
    heute = now.replace(minute=0, second=0, microsecond=0)
    if now.hour < bis:                                    # mitten in der Nacht (nach 0 Uhr)
        return now, heute.replace(hour=bis)
    start = max(now, heute.replace(hour=von))             # heute Abend bzw. ab jetzt
    return start, heute.replace(hour=bis) + timedelta(days=1)


def night_minimum(lat: float, lon: float, von: int, bis: int) -> tuple[float, str, datetime, datetime]:
    r = requests.get(FORECAST_URL, params={
        "latitude": lat, "longitude": lon, "hourly": "temperature_2m",
        "timezone": "auto", "forecast_days": 3,
    }, timeout=15)
    r.raise_for_status()
    data = r.json()
    # "Jetzt" in der Ortszeit des Wetterortes (unabhängig von der Zeitzone des Rechners)
    now = (datetime.now(timezone.utc) + timedelta(seconds=data["utc_offset_seconds"])).replace(tzinfo=None)
    start, ende = night_window(now, von, bis)
    ab = start.replace(minute=0, second=0, microsecond=0)  # laufende Stunde mitnehmen
    werte = [
        (temp, zeit)
        for zeit, temp in zip(data["hourly"]["time"], data["hourly"]["temperature_2m"])
        if temp is not None and ab <= datetime.fromisoformat(zeit) <= ende
    ]
    if not werte:
        raise RuntimeError(f"Keine Vorhersagewerte für {start:%d.%m. %H:%M} - {ende:%d.%m. %H:%M}.")
    temp, zeit = min(werte)
    return temp, zeit, start, ende


def main() -> None:
    dry_run = "--dry-run" in sys.argv[1:]
    s = load_settings()
    lat, lon, name = geocode(s["ort"], s["land"])
    tmin, zeit, start, ende = night_minimum(lat, lon, int(s["nacht_von"]), int(s["nacht_bis"]))
    schwelle = float(s["schwelle_c"])
    info = (f"{name}: Tiefstwert {tmin:.1f} °C um {zeit[11:16]} Uhr "
            f"(Nacht {start:%d.%m. %H:%M} - {ende:%d.%m. %H:%M}), Schwelle {schwelle:.1f} °C")

    if tmin >= schwelle:
        log(f"{info} -> kein Frost, nichts zu tun.")
        return
    if dry_run:
        log(f"{info} -> Frost! (--dry-run: Steckdose wird NICHT geschaltet)")
        return
    if not sonoff_s60.DEVICE_IP:
        raise RuntimeError('Kein "ip" in sonoff_config.json - Steckdose kann nicht geschaltet werden.')
    resp = sonoff_s60.switch(sonoff_s60.DEVICE_IP, on=True)
    log(f"{info} -> Frost! Steckdose {sonoff_s60.DEVICE_IP} EINGESCHALTET ({resp}).")


if __name__ == "__main__":
    try:
        main()
    except requests.RequestException as e:
        log(f"FEHLER beim Abruf: {e!r}", file=sys.stderr)
        sys.exit(1)
    except RuntimeError as e:  # z. B. Ort nicht gefunden, Steckdose antwortet nicht
        log(f"FEHLER: {e}", file=sys.stderr)
        sys.exit(1)
