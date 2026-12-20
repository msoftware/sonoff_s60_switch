# Sonoff S60TPF: deviceid und devicekey ermitteln

19\. Dez. 2026 · @Michael Jentsch

## Worum es geht

Deviceid und devicekey einer Sonoff S60TPF lassen sich ohne Zusatzsoftware aus der eWeLink-Weboberfläche auslesen: Man meldet sich unter web.ewelink.cc an und liest die Geräteliste mit den Entwicklertools des Browsers mit.

| Wert | Aussehen | Wofür |
| --- | --- | --- |
| deviceid | 10 Zeichen, meist beginnend mit `100…` (z. B. `1001e2233e`) | Identifiziert das Gerät |
| devicekey | UUID-Format `xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx` | Schlüssel für die verschlüsselte Steuerung im lokalen Netz (LAN-Modus) |

Der devicekey ist der ab Werk vergebene apikey des Geräts. Er ist nicht dasselbe wie der apikey deines eWeLink-Kontos.

## Voraussetzungen

- Die S60TPF ist ganz normal in der **eWeLink-App** eingerichtet und online.
- Du kennst die Zugangsdaten deines eWeLink-Kontos (E-Mail oder Telefonnummer und Passwort). Alternativ meldest du dich per QR-Code mit der eWeLink-App an (ab Version 4.35.0).
- Ein **PC oder Mac** mit einem Desktop-Browser, zum Beispiel Chrome, Edge oder Firefox. Auf dem Smartphone gibt es die nötigen Entwicklertools nicht.
- Kein Home Assistant, kein Skript und kein Bastelaufwand an der Steckdose nötig.

## Schritt für Schritt

1. Im Browser [web.ewelink.cc](https://web.ewelink.cc) öffnen, aber noch nicht anmelden.
2. Die Entwicklertools öffnen: **F12** drücken (alternativ Strg+Umschalt+I, am Mac Cmd+Option+I).
3. In den Entwicklertools den Tab **Netzwerk** (englisch: Network) wählen. Er zeichnet ab jetzt alle Anfragen der Seite auf.
4. Mit dem eWeLink-Konto anmelden. Ist man schon angemeldet, die Seite mit **F5** neu laden, damit die Geräteliste erneut abgerufen wird.
   - **Anmeldung per QR-Code:** Ist die eWeLink-App ab Version 4.35.0 installiert, kannst du dich auch ohne Passwort anmelden. Öffne dazu die eWeLink-App, tippe auf dem Startbildschirm auf **„+“**, wähle **„Scan to log in“** und scanne den QR-Code auf der Webseite. Die Entwicklertools bleiben dabei offen und zeichnen die Anfragen trotzdem auf.
5. Ins Filterfeld oben im Netzwerk-Tab `thing` eingeben.
6. Die Anfrage anklicken, deren Adresse `/v2/device/thing` enthält.
7. Rechts den Tab **Antwort** (Response) oder **Vorschau** (Preview) öffnen. Dort steht die Geräteliste als JSON.
8. Mit **Strg+F** (Mac: Cmd+F) nach `devicekey` suchen. Pro Gerät gibt es einen Eintrag.
9. Im selben Geräteblock nach `deviceid` und `name` suchen. Am Namen erkennst du, welcher Key zur S60TPF gehört.

Der Ausschnitt sieht ungefähr so aus (Werte gekürzt):

```json
"itemData": {
  "name": "Waschmaschine",
  "deviceid": "1001xxxxxx",
  "devicekey": "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx",
  ...
}
```

## Ergebnis notieren

Notiere deviceid und devicekey immer als Paar, denn die meisten Programme verlangen beides zusammen.

| Gerät | deviceid | devicekey |
| --- | --- | --- |
| S60TPF (Name aus der App) |  |  |

- Den Key genau kopieren, inklusive Bindestrichen und ohne Anführungszeichen.
- Der Key ist fest an das Gerät gebunden und ändert sich auch beim erneuten Koppeln nicht. Du musst ihn nur einmal ermitteln.
- Behandle ihn wie ein Passwort: Wer ihn kennt und in deinem Netz ist, kann die Steckdose schalten.

## Hinweise und Fehlerbehebung

| Problem | Lösung |
| --- | --- |
| Netzwerk-Tab ist leer | Die Entwicklertools waren beim Laden noch zu. Tab offen lassen und die Seite mit F5 neu laden. |
| Keine Anfrage mit `thing` zu sehen | Filter leeren und über die Suche aller Anfragen (Chrome/Edge: Strg+Umschalt+F im Netzwerk-Tab) nach `devicekey` suchen. |
| Die S60TPF fehlt in der Antwort | Prüfen, ob sie in der eWeLink-App im selben Konto eingerichtet ist und nicht nur für dich freigegeben wurde. |
| Weboberfläche verweigert den Zugang | Manche Funktionen von web.ewelink.cc sind an das kostenpflichtige Abo „Advanced Plan“ gebunden. Alternative: kostenloses Entwicklerkonto auf [dev.ewelink.cc](https://dev.ewelink.cc) und die Geräteliste per Skript abrufen. |
| Steuerung meldet „wrong API key“ | Vermutlich wurde der Konto-apikey statt des devicekey kopiert. Nur den Wert hinter `devicekey` verwenden. |

**Warum nicht über das ITEAD-WLAN?** Ältere Sonoff-Geräte boten einen Hotspot (`ITEAD-…`, Passwort `12345678`), über den sich der Key unter `http://10.10.7.1/device` lesen ließ. Die S60TPF hat laut Handbuch nur den normalen Kopplungsmodus (5 Sekunden drücken, LED blinkt zweimal kurz und einmal lang) und zeigt keinen solchen Hotspot. Bei diesem Modell funktioniert deshalb der Weg über die Weboberfläche.
