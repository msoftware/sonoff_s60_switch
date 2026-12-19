# Sonoff Fensterheizung-Schalter

Python-Skript zum lokalen Schalten einer **SONOFF S60TPF**-WLAN-Steckdose mit Original-eWeLink-Firmware, ohne Cloud und ohne Umflashen. Die Steckdose schaltet die Fensterheizung.

Das Skript spricht die Steckdose direkt im Heimnetz über die verschlüsselte eWeLink-LAN-API an (HTTP auf Port 8081, AES-128-CBC).

## Voraussetzungen

- Python 3.10 oder neuer
- Pakete:
  ```
  pip install requests pycryptodome zeroconf
  ```
- Der PC muss im **selben WLAN/Subnetz** wie die Steckdose sein, und Multicast (mDNS) muss erlaubt sein. Gast-WLANs blockieren das meist.

## Dateien

| Datei                | Inhalt                                                      |
|----------------------|-------------------------------------------------------------|
| `sonoff_s60.py`      | Das Skript (Suche, Ein, Aus)                                |
| `sonoff_config.json` | Geräte-ID, Geräteschlüssel und IP der Steckdose (vertraulich, nicht in Git) |
| `sonoff_config.example.json` | Vorlage für `sonoff_config.json` mit Platzhaltern |

## Konfiguration

`sonoff_config.json` liegt im selben Ordner wie das Skript. Kopiere die Vorlage und trage die echten Werte ein:

```
copy sonoff_config.example.json sonoff_config.json
```

Unter Linux oder macOS heißt der Befehl `cp` statt `copy`. Die Datei sieht so aus:

```json
{
  "device_id": "1000abcdef",
  "device_key": "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx",
  "ip": "192.168.178.x"
}
```

| Feld         | Bedeutung                                         | Woher?                                            |
|--------------|---------------------------------------------------|---------------------------------------------------|
| `device_id`  | 10-stellige eWeLink-Geräte-ID                     | eWeLink-App oder `discover`                       |
| `device_key` | Geräteschlüssel (UUID) für die Verschlüsselung    | eWeLink-Cloud, siehe unten                        |
| `ip`         | IP-Adresse der Steckdose                          | `discover`; bei `on`/`off` optional               |

### Den `device_key` beschaffen

Der Schlüssel wird beim Einrichten der Steckdose in der eWeLink-Cloud erzeugt. Er steht **nicht** auf dem Gerät: Der Barcode auf der Steckdose ist nur die Seriennummer. Die eWeLink-App zeigt ihn auch nicht an. So kommt man an den Schlüssel:

- **Home Assistant mit [SonoffLAN](https://github.com/AlexxIT/SonoffLAN):** Mit dem eWeLink-Konto anmelden. Der Schlüssel steht dann in den Diagnosedaten des Geräts.
- **eWeLink-Entwicklerkonto** ([dev.ewelink.cc](https://dev.ewelink.cc)): Mit APPID und APP SECRET die Geräteliste über die API abrufen. Dort steht das Feld `devicekey`.

Ob der Schlüssel stimmt, zeigt `discover`. Ist er richtig, erscheint `-> devicekey ist korrekt.`

## Benutzung

```
python sonoff_s60.py discover      # Steckdose im Netz suchen, IP und Status anzeigen
python sonoff_s60.py on            # einschalten (IP aus sonoff_config.json)
python sonoff_s60.py off           # ausschalten
python sonoff_s60.py on 192.168.178.x   # mit abweichender IP
```

`discover` zeigt:

- IP-Adresse, Geräte-ID und Gerätetyp
- den entschlüsselten Status: Schaltzustand, Spannung, Leistung, Verbrauch, WLAN-Signal und mehr
- Hinweise, wenn `device_id` oder `ip` in der Config nicht zum Gerät passen

Bei Erfolg antwortet `on`/`off` mit `'error': 0`.

**Tipp:** Lege in der FRITZ!Box fest, dass die Steckdose immer dieselbe IP bekommt ("Diesem Netzwerkgerät immer die gleiche IPv4-Adresse zuweisen"). Dann muss `ip` in der Config nie angepasst werden.

## Technische Hinweise

- Die Befehle gehen als `POST http://<ip>:8081/zeroconf/<befehl>`. Der `data`-Teil ist mit AES-128-CBC verschlüsselt, der Schlüssel ist `MD5(device_key)`.
- Die S60TPF (eWeLink-UIID 190, Firmware 1.2.0) erwartet den Schaltbefehl in diesem Format, wie es auch SonoffLAN verwendet:
  ```json
  {"switches":[{"outlet":0,"switch":"on"}],"operSide":1}
  ```
  Mit dem einfachen Format `{"switch":"on"}` oder ohne `"operSide": 1` antwortet die Steckdose mit `error: 400`.
- Die mDNS-Ankündigung (`_ewelink._tcp`) enthält den aktuellen Status verschlüsselt. Daran prüft `discover` den Schlüssel.

## Fehlersuche

| Symptom                                  | Ursache / Lösung                                                                |
|------------------------------------------|---------------------------------------------------------------------------------|
| `discover` findet nichts                 | Falsches WLAN (z. B. Gastnetz), Multicast blockiert, oder `discover` einfach noch einmal ausführen |
| `Status NICHT entschlüsselbar`           | `device_key` falsch                                                             |
| `Gerät meldet Fehler: ... 'error': 400`  | Befehl falsch verschlüsselt oder in falschem Format, `device_key` prüfen        |
| Timeout bei `on`/`off`                   | IP falsch oder geändert, mit `discover` prüfen                                  |
| `Konfigurationsdatei fehlt`              | `sonoff_config.example.json` nach `sonoff_config.json` kopieren und ausfüllen   |

## Sicherheit

Mit `sonoff_config.json` kann jeder im Netz die Steckdose schalten. **Gib die Datei nicht weiter.** Wenn das Projekt in Git landet, trag sie in die `.gitignore` ein:

```
sonoff_config.json
```
