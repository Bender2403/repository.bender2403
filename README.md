# Kodi-Repository von Bender2403

Dieses öffentliche Repository stellt geprüfte Add-ons für Kodi bereit.

## Repository in Kodi installieren
Repository-ZIP:
`https://raw.githubusercontent.com/Bender2403/repository.bender2403/main/repository.bender2403/repository.bender2403-1.0.3.zip`

Repository-Metadaten:
- `https://raw.githubusercontent.com/Bender2403/repository.bender2403/main/addons.xml`
- `https://raw.githubusercontent.com/Bender2403/repository.bender2403/main/addons.xml.md5`

## Automatische Veröffentlichung und Updates

Die Quellordner liegen unter `addons/<addon-id>/`. Bei jedem Push nach `main` baut GitHub Actions automatisch die zentrale `addons.xml`, die Prüfsumme und die ZIP-Pakete. Generierte Add-on-Verzeichnisse werden direkt im Hauptbranch aktualisiert.

Neue Add-ons können alternativ als ZIP-Datei über den Eingangsordner bereitgestellt werden:

- `arbeitsordner/eingang/`: Hier neue Add-on-ZIPs ablegen.
- `arbeitsordner/quarantaene/`: Fehlerhafte, unsichere oder kollidierende ZIPs werden hierhin verschoben. Für jeden Fehler wird ein Textbericht `<addon-id>.txt` erstellt. Ist keine Add-on-ID lesbar, dient der ZIP-Dateiname ohne Endung als Berichtsname. Mehrere Fehler derselben Add-on-ID werden im selben Bericht gesammelt.

Jede ZIP wird einzeln geprüft. Fehlerhafte Dateien stoppen die Verarbeitung der übrigen ZIPs nicht. Gültige ZIPs werden übernommen und nach erfolgreicher Veröffentlichung von `arbeitsordner/eingang/` nach `arbeitsordner/verarbeitet/` verschoben. Die archivierte Original-ZIP bleibt dort erhalten und ist die dauerhafte Quelle für ZIP-importierte Add-ons: Bei jedem Build werden alle gültigen ZIPs in `verarbeitet/` erneut geprüft und veröffentlicht. Dadurch bleiben diese Add-ons auch bei späteren, unabhängigen Repository-Änderungen verfügbar. Wird eine ZIP aus `verarbeitet/` gelöscht und diese Löschung nach `main` übertragen, entfernt der Publish-Workflow das zugehörige Add-on anhand der geprüften ID, löscht sein veröffentlichtes Paketverzeichnis und erstellt `addons.xml` sowie die Prüfsumme ohne dieses Add-on neu. Das Repository-Add-on `repository.bender2403` ist von dieser Löschfunktion ausgenommen. ZIPs mit doppelter Add-on-ID, einem bereits belegten Archivnamen oder einer ID, die bereits unter `addons/` existiert, werden in Quarantäne verschoben.

## Aufbau

- `addons/`: Quellordner der regulären Kodi-Add-ons
- `arbeitsordner/eingang/`: Eingangsordner für neue Add-on-ZIPs
- `arbeitsordner/verarbeitet/`: Dauerhafte Quelle der per ZIP importierten Add-ons; vorhandene ZIPs werden bei jedem Build veröffentlicht, Löschen einer ZIP entfernt das zugehörige Add-on
- `arbeitsordner/quarantaene/`: Fehlerhafte ZIPs samt Fehlerbericht
- `scripts/build_repo.py`: Baut Repository-Metadaten und archiviert erfolgreich verarbeitete ZIP-Eingänge
- `scripts/remove_processed_addons.py`: Erkennt gelöschte Archiv-ZIPs und entfernt ausschließlich das zugehörige Add-on
- `scripts/zip_safety.py`: Sicherheitsprüfung und sicheres Entpacken
- `.github/workflows/publish.yml`: Automatischer Build und Veröffentlichung

Bei Änderungen am Repository-Add-on muss dessen Versionsnummer in `addons/repository.bender2403/addon.xml` erhöht werden. Bei Änderungen an den Repository-URLs muss die Repository-Add-on-Version ebenfalls erhöht werden.

**RTL+ und Rakuten TV sowie externe Repository-Installer werden nicht mehr automatisch aus anderen Repositories geladen.**
