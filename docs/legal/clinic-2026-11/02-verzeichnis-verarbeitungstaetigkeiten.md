# Verzeichnis von Verarbeitungstätigkeiten nach Art. 30 DSGVO

Erstentwurf vom 22.11.2026, Bearbeitungsstand 15.12.2026. Gegenstand ist der erste Hauptdatenstand von open-parlament auf GitHub. Das Repository ist bereits öffentlich. Website und DOI-Archiv sind getrennte, spätere Schritte nach [ADR 0003](../../adr/0003-licences-and-impressum.md#amendment-2026-12-14-the-first-release-goes-out-without-an-outside-answer). Die regelmäßige Verarbeitung politischer Äußerungen fällt nicht unter die Kleinbetriebsausnahme des [Art. 30 Abs. 5 DSGVO](https://eur-lex.europa.eu/legal-content/DE/TXT/?uri=CELEX:32016R0679).

## Verantwortlicher und Zuständigkeit

Adrian Luca Veh, Privatperson, betreibt das Projekt allein. Es gibt keinen Vertreter und keine gemeinsam Verantwortlichen. Anschrift, E-Mail und die Angaben zum tatsächlichen Zugriff und zur Sicherung gehören ins private Betreiberblatt. Dieses Blatt und die vorliegende Fassung bilden zusammen das Verzeichnis. Die Kontaktdaten bleiben aus der Versionsverwaltung.

Ein Datenschutzbeauftragter ist bisher nicht benannt. Die Schwelle von 20 regelmäßig mit der automatisierten Verarbeitung befassten Personen ist nicht erreicht. [§ 38 Abs. 1 Satz 2 BDSG](https://www.gesetze-im-internet.de/bdsg_2018/__38.html) erfasst unabhängig davon insbesondere eine Pflicht zur Folgenabschätzung und die geschäftsmäßige Verarbeitung zum Zweck der Übermittlung. Die regelmäßige Bereitstellung zum Download macht die zweite Frage auch bei einem kostenlosen Angebot relevant. Zweck des Projekts ist die eigene Dokumentation parlamentarischer Arbeit. Der Download dient zugleich der Weiterverwendung durch Dritte. Marktforschung und Meinungsforschung betreibt das Projekt nicht.

Die [Schwellenwertprüfung](03-dsfa-schwellenwert.md) bewertet Umfang, Beobachtung und Risiken der Kerntätigkeit auch für Art. 37 Abs. 1 lit. b und c DSGVO (siehe [WP 243 rev.01, Abschnitte 2.1.2–2.1.4](https://www.datenschutzkonferenz-online.de/media/wp/20170405_wp243_rev01.pdf)). Eine bloß vorsorgliche Prüfung löst die Benennungspflicht nicht selbst aus. Aus dem Einpersonenbetrieb allein lässt sich keine Befreiung ableiten. Die Einordnung der dauerhaften Weitergabe nach § 38 ist bei der Entscheidung des Betreibers gesondert zu berücksichtigen.

## Zwecke und Rechtsgrundlagen

| Nr. | Tätigkeit und Zweck | Einordnung des Projekts |
|---|---|---|
| T1 | Öffentliche Quellen abrufen, Personen zuordnen und Sitzungen als zitierfähige Datenstände mit SQLite, CSV, Dokumentation und Prüfsummen veröffentlichen | Art. 6 Abs. 1 lit. f DSGVO. Die Öffentlichkeit soll das Handeln im Parlament überprüfen können. Für selbst offenkundig öffentlich gemachte politische Äußerungen zusätzlich Art. 9 Abs. 2 lit. e. |
| T2 | Statische Ansichten der Sitzungen, Personen und Abstimmungen erzeugen | Lokal wie T1. Die Veröffentlichung einer eigenen Website ist noch nicht Gegenstand dieses Betriebs. |
| T3 | Redeumfang, Sitze und Abweichungen von der Fraktionsmehrheit berechnen, damit Vergleiche überprüfbar sind | Art. 6 Abs. 1 lit. f. Bei politischen Angaben gilt die Grenze von T1. Die Abweichung ist ein rechnerischer Vergleich öffentlich abgegebener Stimmen. Er belegt weder ein Motiv noch eine persönliche Überzeugung. |
| T4 | Auskunft, Berichtigung, Löschung und Widerspruch bearbeiten, sonstige Anfragen beantworten | Art. 6 Abs. 1 lit. c i. V. m. Art. 12–22 für gesetzliche Pflichten, lit. f für die Beantwortung anderer Anfragen und den erforderlichen Nachweis der Bearbeitung. |
| T5 | Öffentliche GitHub Issues zur Fehlerkorrektur bearbeiten | Art. 6 Abs. 1 lit. f. Private Anliegen gehören in das [vertrauliche Formular](https://github.com/LucaAlv/open-parlament/security/advisories/new) oder an info-open-parlament@proton.me. GitHub betreibt die Plattform. |
| T6 | Hosting und Zugriffsprotokolle der eigenen Website | Derzeit nicht anwendbar. Kein Website-Hoster, keine eigenen Server-Logs und keine Löschfrist dafür. Abrufe bei GitHub fallen unter den Plattformbetrieb. |

Für Dritte im Wortlaut beruft sich das Projekt auf Art. 85 DSGVO in Verbindung mit [§ 23 MStV](https://www.gesetze-bayern.de/Content/Document/MStV-23). Ob das Medienprivileg diesen Datenexport erfasst, ist rechtlich unsicher. Eine Erwähnung im Plenum ist keine Selbstveröffentlichung des Genannten. Art. 9 Abs. 2 lit. e deckt weder solche Angaben noch beliebige eigene Schlussfolgerungen. Insbesondere bei Angaben zu Straftaten ist Art. 10 gesondert zu beachten. Die Risikoentscheidung in ADR 0003 ersetzt keine Rechtsgrundlage.

## Betroffene, Daten und Herkunft

| Betroffene | Daten und Quelle |
|---|---|
| Aktuelle und ehemalige Abgeordnete | Namen, Kennungen, Funktionen und Fraktionen aus DIP und Protokollen. Mandats- und Zugehörigkeitszeiten aus den MdB-Stammdaten. Einzelstimmen einschließlich nicht abgegebener Stimmen von bundestag.de. Daraus berechnete Gruppenzuordnungen und Kennzahlen. Politische Meinungen können erkennbar sein. |
| Personen mit Profil bei abgeordnetenwatch.de | Profil-ID und URL, Geburtsjahr, Geschlecht, Beruf, Wahlkreis und Bundesland aus der API. |
| Redner mit und ohne Mandat, darunter Regierungsmitglieder und Gäste | Name, Rolle, Volltext, Fundstelle und Umfang aus dem Plenarprotokoll. Neben Reden auch Fragen, Antworten, Kurzinterventionen und weitere Beiträge. |
| Im Wortlaut genannte Dritte | Namen und Aussagen über Personen, möglicherweise auch Kinder, Gesundheitsdaten, Religion oder Straftatbezüge. Keine personenbezogene Erschließung dieser Erwähnungen. Die Zahl der Betroffenen ist unbekannt. |
| Personen, die Anfragen oder Meldungen schicken | Absenderadresse oder GitHub-Kennung, Zeitpunkt, Inhalt, gegebenenfalls Nachweise, Aktenzeichen und Bearbeitungsverlauf. Nachrichten können sensible Angaben enthalten. |

**Umfang im lokalen Referenzbestand am 15.12.2026.** 806 Sitzungen vom 22.10.2013 bis 13.11.2026, 61.103 Reden, 46.510 Beiträge und 502.697 Einzelstimmen in 736 Abstimmungen. 6.429 Einträge in `mps` verweisen auf 1.876 verschiedene `person_id`. Das ist keine Zählung der im Text genannten Dritten. Die Zugehörigkeitstabelle umfasst 1.498 verschiedene MdB-Kennungen.

Das Projekt legt keine Profilfelder für private Anschriften, Fotos oder soziale Netzwerke an. Der Wortlaut kann solche Angaben dennoch enthalten. Separat ausgezeichnete Zwischenrufe und Reaktionen werden ausgelassen, im Absatz gedruckte können erhalten bleiben (Ausnahmen in `LICENSE-DATA.md`). Der lokale Quellenbestand einschließlich der vollständigen Stammdaten-ZIP geht über die veröffentlichten Spalten hinaus.

## Empfänger und Übermittlungen

- **Öffentlichkeit weltweit.** GitHub stellt den Quellcode, Testauszüge, Zuordnungsentscheidungen und Issues bereit. Hinzu kommen mit dem ersten Hauptdatenstand die exportierten Daten. Empfänger können Kopien behalten und durchsuchen. Private Korrespondenz gehört weder in Issues noch in Änderungen oder deren Begründungen.
- **GitHub.** GitHub B.V. und GitHub, Inc. verarbeiten Daten auch in den USA. [GitHub nennt](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement#international-data-transfers) seine Zertifizierung unter dem EU–US Data Privacy Framework und für weitere Übermittlungen regelmäßig Standardvertragsklauseln. Der [Angemessenheitsbeschluss der Kommission](https://commission.europa.eu/law/law-topic/data-protection/international-dimension-data-protection/adequacy-decisions_en) gilt für teilnehmende US-Organisationen im erfassten Umfang (Art. 45). Die Anbieterangabe belegt keinen gesonderten Klauselvertrag des Betreibers für alle veröffentlichten Inhalte.
- **Quellen.** DIP, bundestag.de und abgeordnetenwatch.de erhalten Abrufe des Projekts. Bei der Namenssuche erhält abgeordnetenwatch.de Vor- und Nachnamen als URL-Parameter.
- **Kontakt.** Der für das Postfach eingesetzte Dienst erhält Nachrichten und Zustelldaten. Die Zuordnung zum Postfach gehört ins private Betreiberblatt.
- **Zenodo.** Beim ersten Hauptdatenstand keine Übermittlung. Vor dem ersten stabilen Datenstand die Bedingungen aus ADR 0003 Nr. 1, Beschränkung veröffentlichter Fassungen und die Grundlage der Übermittlung an CERN prüfen. Die Kommission erkennt die Schweiz als angemessen an. [CERN ist eine internationale Organisation mit eigenem Datenschutzregime](https://about.zenodo.org/privacy-policy/). Der Standort allein belegt die Anwendbarkeit dieses Beschlusses auf CERN nicht.
- **Eigene Website.** Vor dem Start Anbieter, Ort, Empfänger, etwaige Drittlandübermittlungen, Vertrag nach Art. 28 bei Auftragsverarbeitung, Zugriffsrechte und Schutzmaßnahmen dokumentieren. Erforderlichkeit, Datenfelder, Rechtsgrundlage und Löschfrist für Protokolle mit dem tatsächlichen Betrieb abgleichen und `hosting.log_retention` sowie die Datenschutzerklärung aktualisieren.

## Fristen und Löschung

- **Datenstände und öffentliche Nachweise.** Dauerhafte Versionierung zur Nachprüfbarkeit von Zitaten. Bei einem Verlangen die weitere Verfügbarkeit im Einzelfall prüfen, auch bei älteren Versionen, Testdateien, Git-Verlauf und Kopien. Die Archiventscheidung allein begründet keine Ausnahme nach Art. 17 Abs. 3 lit. a.
- **Lokale Quelldateien und Arbeitsbestand.** Für Wiederaufbau, Korrekturen und stabile Kennungen während des Betriebs aufbewahren. Beim Neuaufbau wird der Arbeitsbestand ersetzt. Bei Projektende und bei Verlangen prüfen, welche Quelldateien, Zwischenergebnisse und Sicherungen noch erforderlich sind. Entbehrliche Kopien löschen.
- **Korrespondenz (beschlossen am 15.12.2026).** Bei Fallabschluss löscht der Betreiber gewöhnliche Nachrichten und entbehrliche Nachweise. Für Betroffenenanfragen bewahrt er zum Nachweis der Bearbeitung nur eine Fallnotiz mit Aktenzeichen, Anliegen, Entscheidung, Begründung und Fristen auf. Drei Jahre nach Fallabschluss löscht er die Notiz. Dauert ein Streit darüber hinaus an, bewahrt er nur die dafür erforderlichen Unterlagen bis zum Ende des Streits auf und löscht sie dann.
- **Vertrauliche Meldungen auf GitHub.** Es gilt dieselbe Frist wie für Korrespondenz. GitHub beschreibt für nicht veröffentlichte Meldungen keine eigene Löschfunktion (Stand 17.12.2026). Bei Fallabschluss schließt der Betreiber die Meldung, ohne sie zu veröffentlichen, entfernt persönliche Angaben aus Text und Kommentaren, soweit GitHub das zulässt, und beantragt die Löschung beim GitHub-Support. Die Fallnotiz liegt außerhalb von GitHub.
- **Issues.** Fehlerberichte nach Klärung schließen. Der öffentliche Verlauf bleibt als Nachweis der Korrektur zugänglich. Unnötige private Angaben bei Kenntnis entfernen oder die Entfernung bei GitHub veranlassen.

## Technische und organisatorische Maßnahmen

- Lokaler Aufbau mit getrenntem Arbeitsbereich für Quelldateien und temporäre Kopien. Das private Arbeitsverzeichnis des Stores hat Modus `0700`. Veröffentlicht werden die vorgesehenen Exportdateien. Der vollständige Cache bleibt lokal.
- Das private Betreiberblatt hält Geräteschutz, Zugriffsberechtigte, Sicherungen und Kontoschutz fest. Kontaktdaten und Fallregister werden getrennt von Git und Export geführt. Die [Wiederherstellungsanleitung](../../stable-ids.md#backup-and-recovery) beschreibt die zusammengehörigen Dateien.
- Prüfsummen, Versionskennungen und Schutz gegen Überschreiben im Veröffentlichungsskript. Sicherheitslücken und Betroffenenanfragen kommen vertraulich über GitHub Private Vulnerability Reporting oder an info-open-parlament@proton.me. Nicht veröffentlichte Meldungen sehen der Betreiber als einziger Administrator, die meldende Person und GitHub als Plattform.
- Bei begründetem Verlangen gemäß [ADR 0007](../../adr/0007-erase-a-units-text-on-request.md) den Text der betroffenen Einheit für den nächsten Hauptdatenstand entfernen. Die Prüfung von Store und Export weist verbliebenen Text in als gelöscht markierten Datensätzen zurück. Wiederholungen und weitere Fundstellen separat prüfen. Öffentlich erscheint zum Fall nur das neutrale Aktenzeichen mit dem standardisierten Grund. Die Quelle und bereits heruntergeladene Kopien bleiben außerhalb der Kontrolle des Betreibers.

Bei Änderungen an Quellen, Verarbeitungszwecken, Betroffenengruppen, Empfängern, Fristen oder Schutzmaßnahmen aktualisiert der Betreiber das Verzeichnis und prüft die Risiken erneut.
