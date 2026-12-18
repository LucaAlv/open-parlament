# Sicherheitsrichtlinie

<!-- Übersetzt aus SECURITY.md, SHA-256: 44d57144cfbefa4886dceba1b2b1373385437e7b96cd7d35433ba4769c59b7f2 -->

Dies ist die deutsche Übersetzung von [SECURITY.md](SECURITY.md). Maßgeblich ist die englische Fassung.

## Melden

- Bitte die private Meldefunktion von GitHub verwenden („Report a vulnerability“ im Reiter Security des Repositorys). Ohne GitHub-Konto bitte an [info-open-parlament@proton.me](mailto:info-open-parlament@proton.me) schreiben.
- Für eine Sicherheitslücke bitte kein öffentliches Issue anlegen.

## Vertrauliche Anliegen, die keine Sicherheitslücken sind

Anfragen, die nicht in ein öffentliches Issue gehören, bitte an [info-open-parlament@proton.me](mailto:info-open-parlament@proton.me) schreiben oder über dasselbe [private Formular](https://github.com/LucaAlv/open-parlament/security/advisories/new) schicken, für das ein GitHub-Konto nötig ist. Wer in den Daten vorkommt oder in einer Rede genannt wird, kann Auskunft, Berichtigung oder Löschung verlangen oder der Verarbeitung widersprechen (Art. 15, 16, 17 und 21 DSGVO). Auch Presseanfragen sind auf diesen Wegen möglich.

- Die Anfrage wird nicht veröffentlicht. Der Betreiber liest sie; das Formular verarbeitet GitHub, die E-Mail der Mailanbieter Proton.
- Bitte nur schreiben, was für die Anfrage nötig ist, und keine Ausweiskopie mitschicken. Fehlt etwas, fragt der Betreiber nach.
- Wird der Text einer Rede oder eines Beitrags auf Verlangen entfernt, fehlt er ab dem nächsten Release. Redner, Seite und Zahlen bleiben stehen, und das Verlangen erscheint nur mit einem neutralen Aktenzeichen. Bereits veröffentlichte Releases bleiben unverändert.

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

Das Projekt wird von einer Person betrieben. Ob und wie Meldungen beantwortet werden, liegt in deren Ermessen. Es gibt keine Prämie und keine feste Antwortzeit. Für Datenschutzanfragen gilt das nicht: Sie werden innerhalb der Frist der DSGVO beantwortet, in der Regel innerhalb eines Monats (Art. 12 Abs. 3).
