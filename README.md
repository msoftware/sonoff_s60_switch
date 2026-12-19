# Sonoff S60TPF lokal schalten

Python-Skript zum lokalen Schalten einer **SONOFF S60TPF**-WLAN-Steckdose mit Original-eWeLink-Firmware, ohne Cloud und ohne Umflashen.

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
| `frost_check.py`     | Frostwächter für den Cronjob: schaltet bei Frostgefahr ein  |
| `sonoff_config.json` | Geräte-ID, Geräteschlüssel und IP der Steckdose (vertraulich, nicht in Git) |
| `sonoff_config.example.json` | Vorlage für `sonoff_config.json` mit Platzhaltern |
| `Sonoff S60TPF deviceid und devicekey ermitteln.md` | Anleitung: Geräte-ID und Geräteschlüssel auslesen |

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
  "ip": "192.168.178.x",
  "frost": {
    "ort": "Herne",
    "land": "DE",
    "schwelle_c": 0,
    "nacht_von": 20,
    "nacht_bis": 8
  }
}
```

| Feld         | Bedeutung                                         | Woher?                                            |
|--------------|---------------------------------------------------|---------------------------------------------------|
| `device_id`  | 10-stellige eWeLink-Geräte-ID                     | eWeLink-App oder `discover`                       |
| `device_key` | Geräteschlüssel (UUID) für die Verschlüsselung    | eWeLink-Weboberfläche, siehe unten                |
| `ip`         | IP-Adresse der Steckdose                          | `discover`; bei `on`/`off` optional               |
| `frost`      | Einstellungen für `frost_check.py`                | siehe [Frostwächter](#frostwächter-per-cronjob)    |

### Den `device_key` beschaffen

Der Schlüssel steht **nicht** auf dem Gerät: Der Barcode auf der Steckdose ist nur die Seriennummer. Die eWeLink-App zeigt ihn auch nicht an.

Wie du Geräte-ID und Geräteschlüssel über die eWeLink-Weboberfläche ausliest, steht Schritt für Schritt in **[Sonoff S60TPF deviceid und devicekey ermitteln](Sonoff%20S60TPF%20deviceid%20und%20devicekey%20ermitteln.md)**.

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
- zum Schluss, wie viele Geräte gefunden wurden, oder einen Hinweis, wenn keines gefunden wurde

Jede Zeile beginnt mit einem Zeitstempel.

Bei Erfolg antwortet `on`/`off` mit `'error': 0`. Jede Ausgabe beginnt mit einem Zeitstempel, damit sie im Cron-Log nachvollziehbar ist:

```
2026-12-19 15:51:03 Steckdose 192.168.178.x ausgeschaltet: {'sequence': '...', 'seq': 38, 'error': 0, 'encrypt': True}
```

Ist die Steckdose kurz nicht erreichbar, etwa bei einem Neustart oder einem WLAN-Aussetzer, versucht das Skript den Befehl **bis zu 3-mal im Abstand von 15 Sekunden**. Einstellbar ist das über `ATTEMPTS` und `RETRY_DELAY` in `sonoff_s60.py`. Meldet die Steckdose selbst einen Fehler wie `error: 400`, wird nicht wiederholt.

Schlagen alle Versuche fehl oder meldet die Steckdose einen Fehler, erscheint eine Zeile `FEHLER: ...` ebenfalls mit Zeitstempel, und das Skript endet mit Exit-Code 1:

```
2026-12-19 15:53:21 Versuch 1/3 fehlgeschlagen (ConnectTimeout), neuer Versuch in 15 s ...
2026-12-19 15:53:46 Versuch 2/3 fehlgeschlagen (ConnectTimeout), neuer Versuch in 15 s ...
2026-12-19 15:54:11 FEHLER: Steckdose 192.168.178.x nach 3 Versuchen nicht erreichbar: ConnectTimeout
```

**Tipp:** Lege in der FRITZ!Box fest, dass die Steckdose immer dieselbe IP bekommt ("Diesem Netzwerkgerät immer die gleiche IPv4-Adresse zuweisen"). Dann muss `ip` in der Config nie angepasst werden.

## Frostwächter per Cronjob

`frost_check.py` holt die stündliche Temperaturvorhersage für den eingestellten Ort von [Open-Meteo](https://open-meteo.com). Das ist kostenlos und braucht keinen API-Schlüssel. Fällt die Vorhersage in der kommenden Nacht **unter** die Schwelle, schaltet das Skript die Steckdose **ein**. Sonst tut es nichts. `frost_check.py` schaltet selbst nie aus. Das übernimmt ein zweiter Cronjob jeden Morgen, siehe unten.

Einstellungen im Abschnitt `frost` der Config. Fehlt der Abschnitt, gelten die gezeigten Standardwerte.

| Feld         | Bedeutung                                                          | Standard |
|--------------|--------------------------------------------------------------------|----------|
| `ort`        | Ortsname für die Suche                                             | `Herne`  |
| `land`       | Ländercode, damit bei gleichnamigen Orten der richtige gewählt wird | `DE`     |
| `schwelle_c` | Einschalten, wenn der Tiefstwert darunter liegt (°C)               | `0`      |
| `nacht_von`  | Beginn der Nacht (volle Stunde, Ortszeit)                          | `20`     |
| `nacht_bis`  | Ende der Nacht am Folgetag (volle Stunde, Ortszeit)                | `8`      |

Geprüft wird immer die **nächste oder gerade laufende Nacht**:

- Läuft das Skript tagsüber, gilt die kommende Nacht von `nacht_von` bis `nacht_bis` am Folgetag.
- Läuft es in der Nacht, gilt die Zeit von jetzt bis `nacht_bis`.

```
python frost_check.py              # prüfen und bei Frost einschalten
python frost_check.py --dry-run    # nur prüfen und ausgeben, nicht schalten
```

Beispielausgabe:

```
2026-12-19 15:44:02 Herne, Deutschland: Tiefstwert 7.5 °C um 08:00 Uhr (Nacht 19.12. 20:00 - 20.12. 08:00), Schwelle 0.0 °C -> kein Frost, nichts zu tun.
```

### Cronjob einrichten (Linux, Raspberry Pi)

Mit `crontab -e` zwei Einträge anlegen:

```
# Frostprüfung täglich um 19:30 Uhr und als Nachkontrolle um 23:30 Uhr: bei Frost einschalten
30 19,23 * * *  /usr/bin/python3 /pfad/zum/projekt/frost_check.py >> /pfad/zum/projekt/frost_check.log 2>&1

# Jeden Morgen um 8:00 Uhr ausschalten, unabhängig von der Temperatur
0 8 * * *       /usr/bin/python3 /pfad/zum/projekt/sonoff_s60.py off >> /pfad/zum/projekt/frost_check.log 2>&1
```

Das Ausschalten läuft jeden Morgen, auch wenn in der Nacht gar nicht eingeschaltet wurde. Eine bereits ausgeschaltete Steckdose bleibt einfach aus. Wer die Ausschaltzeit ändert, sollte `nacht_bis` in der Config auf dieselbe Stunde setzen.

Absolute Pfade verwenden. Die Config wird automatisch neben dem Skript gesucht. Bei Fehlern, etwa wenn das Wetter nicht abrufbar ist, endet das Skript mit Exit-Code 1.

### Windows (Aufgabenplanung)

Zwei einfache Aufgaben anlegen, jeweils mit Programm `python`:

- **Frostprüfung:** Argument `C:\pfad\zum\projekt\frost_check.py`, täglich zur gewünschten Abendzeit
- **Ausschalten:** Argument `C:\pfad\zum\projekt\sonoff_s60.py off`, täglich um 8:00 Uhr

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
| `nach 3 Versuchen nicht erreichbar`      | IP falsch oder geändert, mit `discover` prüfen; Steckdose stromlos?             |
| `Konfigurationsdatei fehlt`              | `sonoff_config.example.json` nach `sonoff_config.json` kopieren und ausfüllen   |

## Sicherheit

Mit `sonoff_config.json` kann jeder im Netz die Steckdose schalten. **Gib die Datei nicht weiter.** Sie steht bereits in der `.gitignore` und wird daher nicht in Git eingecheckt.
