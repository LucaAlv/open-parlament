# Sicherheitsrichtlinie

<!-- Übersetzt aus SECURITY.md, SHA-256: 832f07f686733dc84669f9c217f1e760a14e37d7d86b10aa24ca93888440752d -->

Dies ist die deutsche Übersetzung von [SECURITY.md](SECURITY.md). Maßgeblich ist die englische Fassung.

## Melden

- Bitte die private Meldefunktion von GitHub verwenden („Report a vulnerability“ im Reiter Security des Repositorys).
- Für eine Sicherheitslücke bitte kein öffentliches Issue anlegen.

## Was dazugehört

- **Eingeschleuster Quelltext im HTML.** Text aus DIP, Protokoll-XML, bundestag.de oder abgeordnetenwatch, der ohne Escaping auf eine erzeugte Seite gelangt, oder ein `href` mit einem nicht erlaubten Schema.
- **Offengelegte Schlüssel.** `DIP_API_KEY` oder der Schlüssel eines LLM-Anbieters im Repository, in dessen Historie, in der Build-Ausgabe, in einem Export oder in einer Release-Datei.
- **Ein manipulierter Download.** Eine Release- oder Exportdatei, die nicht zu den veröffentlichten `SHA256SUMS` oder zum `sha256` im Manifest passt. Beides schreibt das Release-Skript (`scripts/publish_release.py`).

## Was nicht dazugehört

- Eine falsche Zahl, eine falsche Zuordnung oder eine falsch ausgelesene Rede. Das sind Datenfehler: Dafür gibt es das Formular „Datenfehler“.
- Sicherheitslücken in DIP, bundestag.de, abgeordnetenwatch oder GitHub selbst. Bitte den jeweiligen Betreibern melden.
- Denial-of-Service-Angriffe auf das statische Hosting.
- Fehlende Security-Header auf einer statischen Website ohne Logins oder Formulare. Das wird neu bewertet, falls die Website Eingaben entgegennimmt.
- Meldungen, die nur aus automatischen Scannern stammen und keine nachgewiesene Auswirkung zeigen.

## Unterstützte Versionen

Nur der neueste Stand von `main` und das neueste Datenrelease (`data-<YYYY.MM.DD>`). Alte Releases werden nicht nachgebessert; eine Korrektur erscheint mit dem nächsten Release.

## Was nach einer Meldung passiert

Das Projekt wird von einer Person betrieben. Ob und wie Meldungen beantwortet werden, liegt in deren Ermessen. Es gibt keine Prämie und keine feste Antwortzeit.
