#!/usr/bin/env python3
"""
SONOFF S60TPF (Original-eWeLink-Firmware) lokal per LAN steuern.

Voraussetzungen:
    pip install requests pycryptodome zeroconf

Benötigt (in sonoff_config.json neben diesem Skript):
    {
      "device_id":  "1000abcdef",                            # 10-stellige eWeLink-Geräte-ID
      "device_key": "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx",  # devicekey (UUID) aus der eWeLink-Cloud
      "ip":         "192.168.178.x"                          # IP der Steckdose (per discover ermitteln)
    }
    Der PC muss im selben Netz (gleiches Subnetz, Multicast erlaubt) wie die Steckdose sein.

Aufrufe:
    python sonoff_s60.py discover          # Geräte im LAN finden (mDNS), IP + Status anzeigen
    python sonoff_s60.py on   [IP]         # ohne IP wird "ip" aus sonoff_config.json genommen
    python sonoff_s60.py off  [IP]
"""

import base64
import json
import sys
import time
from datetime import datetime
from hashlib import md5
from pathlib import Path

import requests

try:  # pycryptodome
    from Crypto.Cipher import AES
    from Crypto.Random import get_random_bytes
    from Crypto.Util.Padding import pad, unpad
except ImportError:  # pycryptodomex (eigener Namensraum "Cryptodome")
    try:
        from Cryptodome.Cipher import AES
        from Cryptodome.Random import get_random_bytes
        from Cryptodome.Util.Padding import pad, unpad
    except ImportError:
        sys.exit(
            "Krypto-Bibliothek fehlt. Bitte installieren mit:\n"
            f"  {sys.executable} -m pip install pycryptodome"
        )

CONFIG_FILE = Path(__file__).with_name("sonoff_config.json")


def _load_config() -> tuple[str, str, str | None]:
    try:
        cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        return cfg["device_id"], cfg["device_key"], cfg.get("ip")
    except FileNotFoundError:
        sys.exit(f"Konfigurationsdatei fehlt: {CONFIG_FILE}\n"
                 f"Vorlage {CONFIG_FILE.with_name('sonoff_config.example.json').name} "
                 "dorthin kopieren und die echten Werte eintragen.")
    except (json.JSONDecodeError, KeyError) as e:
        sys.exit(f"Konfigurationsdatei {CONFIG_FILE} ist ungültig: {e!r}")


DEVICE_ID, DEVICE_KEY, DEVICE_IP = _load_config()
PORT = 8081
ATTEMPTS = 3        # Versuche pro Befehl bei Verbindungsproblemen/Timeouts
RETRY_DELAY = 15    # Sekunden zwischen den Versuchen (überbrückt kurze Aussetzer der Steckdose)


def log(msg: str, file=sys.stdout) -> None:
    """Ausgabe mit Zeitstempel, damit Cron-Logs nachvollziehbar sind."""
    print(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}", file=file, flush=True)


# ---------- Verschlüsselung (AES-128-CBC, Schlüssel = MD5(devicekey)) ----------

def _key() -> bytes:
    return md5(DEVICE_KEY.encode("utf-8")).digest()


def encrypt(data: dict) -> tuple[str, str]:
    iv = get_random_bytes(16)
    cipher = AES.new(_key(), AES.MODE_CBC, iv=iv)
    plaintext = json.dumps(data, separators=(",", ":")).encode("utf-8")  # kompakt wie SonoffLAN
    ct = cipher.encrypt(pad(plaintext, AES.block_size))
    return base64.b64encode(ct).decode(), base64.b64encode(iv).decode()


def decrypt(data_b64: str, iv_b64: str) -> dict:
    cipher = AES.new(_key(), AES.MODE_CBC, iv=base64.b64decode(iv_b64))
    pt = unpad(cipher.decrypt(base64.b64decode(data_b64)), AES.block_size)
    return json.loads(pt)


# ---------- Befehle senden ----------

def _post(ip: str, command: str, params: dict) -> requests.Response:
    data, iv = encrypt(params)  # bei jedem Versuch frische IV und Sequenz
    payload = {
        "sequence": str(int(time.time() * 1000)),
        "deviceid": DEVICE_ID,
        "selfApikey": "123",
        "iv": iv,
        "encrypt": True,
        "data": data,
    }
    return requests.post(
        f"http://{ip}:{PORT}/zeroconf/{command}",
        json=payload,
        headers={"Connection": "close"},  # manche Sonoff-Firmwares hängen bei Keep-Alive
        timeout=10,
    )


def send(ip: str, command: str, params: dict) -> dict:
    # Die Steckdose ist gelegentlich kurz nicht erreichbar (z. B. Neustart, WLAN-Aussetzer).
    # Bei Verbindungsproblemen und Timeouts daher bis zu ATTEMPTS-mal versuchen.
    # Geräte-Fehler wie error 400 werden NICHT wiederholt - die ändern sich dadurch nicht.
    for attempt in range(1, ATTEMPTS + 1):
        try:
            r = _post(ip, command, params)
            break
        except (requests.ConnectionError, requests.Timeout) as e:
            if attempt < ATTEMPTS:
                log(f"Versuch {attempt}/{ATTEMPTS} fehlgeschlagen ({type(e).__name__}), "
                    f"neuer Versuch in {RETRY_DELAY} s ...", file=sys.stderr)
                time.sleep(RETRY_DELAY)
            elif isinstance(e, requests.exceptions.ReadTimeout):
                raise RuntimeError(
                    f"Keine Antwort von der Steckdose (Timeout, {ATTEMPTS} Versuche). Häufigste "
                    "Ursache: device_id oder device_key in sonoff_config.json stimmt nicht - die "
                    "Firmware verwirft falsch verschlüsselte Befehle kommentarlos. Prüfe mit "
                    "'discover', ob der Status entschlüsselt werden kann."
                ) from None
            else:
                raise RuntimeError(f"Steckdose {ip} nach {ATTEMPTS} Versuchen nicht "
                                   f"erreichbar: {type(e).__name__}") from e
    r.raise_for_status()
    resp = r.json()
    if resp.get("error", 0) != 0:
        raise RuntimeError(f"Gerät meldet Fehler: {resp}")
    return resp


def switch(ip: str, on: bool) -> dict:
    # Die S60TPF (UIID 190) will das POWR3-Format inkl. "operSide": 1 (wie SonoffLAN);
    # {"switch": ...} oder "switches" ohne operSide beantwortet sie mit error 400.
    state = "on" if on else "off"
    return send(ip, "switches", {"switches": [{"outlet": 0, "switch": state}], "operSide": 1})


# ---------- Discovery + Status über mDNS (_ewelink._tcp) ----------

def discover(timeout: float = 5.0) -> None:
    from zeroconf import ServiceBrowser, ServiceListener, Zeroconf

    gefunden = set()

    class Listener(ServiceListener):
        def _handle(self, zc, type_, name):
            info = zc.get_service_info(type_, name)
            if not info:
                return
            gefunden.add(name)
            txt = {k.decode(): (v.decode() if v else "") for k, v in info.properties.items()}
            ip = info.parsed_addresses()[0] if info.parsed_addresses() else "?"
            print()
            log(name)
            log(f"  IP: {ip}  ID: {txt.get('id')}  Typ: {txt.get('type')}")
            meta = {k: v for k, v in txt.items() if not k.startswith("data")}
            log(f"  TXT: {meta}")
            blob = "".join(txt.get(f"data{i}", "") for i in range(1, 5))
            if txt.get("id") != DEVICE_ID:
                log(f"  Hinweis: device_id in sonoff_config.json ist '{DEVICE_ID}', "
                    f"das Gerät meldet '{txt.get('id')}' -> bitte anpassen.")
                return
            if ip != DEVICE_IP:
                log(f"  Hinweis: ip in sonoff_config.json ist '{DEVICE_IP}', "
                    f"die Steckdose hat jetzt '{ip}' -> bitte anpassen.")
            if txt.get("encrypt") == "true" or "iv" in txt:
                try:
                    log(f"  Status: {decrypt(blob, txt['iv'])}")
                    log("  -> devicekey ist korrekt.")
                except Exception as e:  # falscher devicekey o. Ä.
                    log(f"  Status NICHT entschlüsselbar -> devicekey falsch? {e!r}")
            else:
                log(f"  Status (unverschlüsselt): {blob}")

        add_service = _handle
        update_service = _handle

        def remove_service(self, zc, type_, name):
            pass

    zc = Zeroconf()
    ServiceBrowser(zc, "_ewelink._tcp.local.", Listener())
    time.sleep(timeout)
    zc.close()
    print()
    if gefunden:
        log(f"Suche beendet: {len(gefunden)} Gerät(e) gefunden.")
    else:
        log("Suche beendet: kein Gerät gefunden (richtiges WLAN? Multicast erlaubt?).")


def main() -> None:
    if len(sys.argv) >= 2 and sys.argv[1] == "discover":
        log("Suche Sonoff-Geräte im LAN (mDNS) ...")
        discover()
    elif len(sys.argv) in (2, 3) and sys.argv[1] in ("on", "off"):
        ip = sys.argv[2] if len(sys.argv) == 3 else DEVICE_IP
        if not ip:
            raise RuntimeError(f'Keine IP angegeben und kein "ip" in {CONFIG_FILE}.')
        on = sys.argv[1] == "on"
        resp = switch(ip, on)
        log(f"Steckdose {ip} {'eingeschaltet' if on else 'ausgeschaltet'}: {resp}")
    else:
        print(__doc__)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, requests.RequestException) as e:
        log(f"FEHLER: {e}", file=sys.stderr)
        sys.exit(1)
