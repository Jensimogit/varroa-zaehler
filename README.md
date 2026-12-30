# varroa-zaehler

Zählt Varroamilben auf Fotos von Windeln (Bodeneinlagen) und zeichnet um jede erkannte Milbe einen Rahmen. Läuft lokal in einem Container ohne Internet, ohne Grafikkarte.

**Die eigentliche Arbeit steckt in [VarroDetector](https://github.com/jodivaso/varrodetector)** der Universitäten Saragossa und La Rioja. Von dort stammt das Modell. Dieses Projekt nutzt es nur und wird nicht aktiv weiterentwickelt.

> Yániz, J., Casalongue, M., Martinez-de-Pison, F. J., Silvestre, M. A., Consortium, B., Santolaria, P., & Divasón, J. (2025). An AI-Based Open-Source Software for Varroa Mite Fall Analysis in Honeybee Colonies. *Agriculture*, 15(9), 969. https://doi.org/10.3390/agriculture15090969

## Was hier anders ist

- **Vergrößerung:** Das Foto wird so weit vergrößert, bis eine Milbe etwa 45 Punkte breit ist, und in überlappenden Kacheln geprüft (`milben.py`). So werden auch Milben gefunden, die auf Fotos der ganzen Windel klein sind.
- **ONNX statt PyTorch:** Das Modell (`best.pt`, VarroDetector v0.0.3, Commit 31c2ceb) ist unverändert, nur umgewandelt:
  `YOLO("best.pt").export(format="onnx", imgsz=1536, dynamic=True, simplify=True, opset=17)`
- **Saubere Bilder:** Die Ausgabe enthält nur Bildpunkte, keine GPS-Daten oder anderen Metadaten (`bild.py`).

## Zählen

```bash
docker build -t varroa-zaehler .          # hängt der Download: --network host ergänzen
mkdir -p fotos ergebnis          # JPEG, PNG oder HEIC nach fotos/ legen
docker run --rm --network none --user "$(id -u):$(id -g)" -v "$PWD/fotos:/in:ro" -v "$PWD/ergebnis:/out" varroa-zaehler
```

In `ergebnis/` liegen je Foto `…_milben.jpg` (mit Rahmen), `…_foto.jpg` (ohne Metadaten) und für alle zusammen `ergebnis.json`. Ein großes Foto braucht bis zu einer Minute.

**Vier Teilbilder einer Windel:** An den Trennlinien abschneiden, damit am Rand nichts doppelt zählt, Anteile links, oben, rechts, unten:
`-e CROPS='{"feld1": [0, 0, 0.93, 0.95]}'` (Name des Fotos ohne Endung).

## Mit Claude Code

Der Skill [`milben-zaehlen`](skills/milben-zaehlen/SKILL.md) lässt Claude Code zählen, die Rahmen prüfen und Teilbilder abschneiden und addieren. Installieren, danach eine neue Sitzung starten:

```bash
mkdir -p ~/.claude/skills && cp -r skills/milben-zaehlen ~/.claude/skills/
```

Dann zum Beispiel: „Zähl die Milben auf den Fotos in ~/Bilder/windel“. Claude braucht dafür Docker auf demselben Rechner. Das Zählen läuft lokal, die markierten Bilder sieht sich Claude aber an, sie gehen also an Anthropic.
Zum reinen Zählen braucht es Claude nicht.

## Genauigkeit

Ein Test, kein geprüftes Verfahren. Bisher ein Ausschnitt von Hand nachgezählt: 116 Milben, 118 Rahmen, 2 davon falsch, keine übersehen. Unter etwa 50 Milben, bei fleckigem Untergrund und viel Gemüll wird es
schlechter: dann das markierte Bild prüfen. Kein Ersatz für die eigene Entscheidung über eine Behandlung.

## Antwort per Mail (`mail.py`)

Holt Fotos aus einer Mail (IMAP oder Datei), zählt und schickt eine Standard-Antwort mit den markierten Bildern. Wird von Hand angestoßen, ist kein Dienst. Der Text der Mail wird nie ausgegeben, neue Adressen
brauchen eine Freigabe. Einstellungen: `config.example.yaml`. Zum Verschicken ruft es ein eigenes Programm `usermail` auf, das hier nicht enthalten ist; wer `mail.py` nutzen will, ersetzt diesen Aufruf.

## Lizenz

[AGPL-3.0](LICENSE), wie VarroDetector und das zugrunde liegende YOLO11 von [Ultralytics](https://github.com/ultralytics/ultralytics).
