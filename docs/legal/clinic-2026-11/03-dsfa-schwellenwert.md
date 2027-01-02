# Schwellenwertprüfung nach Art. 35 DSGVO

**Stand 15.12.2026, Zahlen vom 02.01.2027 · Erster Hauptdatenstand auf GitHub.** Die Prüfung betrifft den Aufbau, die Verknüpfung und die Veröffentlichung nach T1 bis T3 des [Verzeichnisses](02-verzeichnis-verarbeitungstaetigkeiten.md). Sie löst den Entwurf vom 22.11.2026 ab. Die Cyber Law Clinic wurde nicht befasst. Maßgeblich für den Umfang des ersten Schritts ist [ADR 0003 vom 14.12.2026](../../adr/0003-licences-and-impressum.md#amendment-2026-12-14-the-first-release-goes-out-without-an-outside-answer). Es gibt zunächst weder eine eigene öffentliche Website noch ein DOI-Archiv.

**Ergebnis der Prüfung.** Für diesen Umfang lässt sich keine eindeutige Pflicht aus der Muss-Liste oder Art. 35 Abs. 3 ableiten. Die politischen Angaben und der personenbezogene Vergleich des Abstimmungsverhaltens erfüllen jedoch zwei Risikokriterien. Die Veröffentlichung als dauerhaft kopierbarer Datensatz verschärft das Risiko für erwähnte Privatpersonen. Deshalb folgt unten vorsorglich eine Bewertung nach Art. 35 Abs. 7. Die Entscheidung über das verbleibende Risiko und die Benennung eines Datenschutzbeauftragten liegt beim Betreiber. Die Zustimmung zur Veröffentlichung ohne externe Antwort ersetzt diese Prüfung nicht.

## Prüfmaßstab

Nach [Art. 35 Abs. 1, 3 und 4 DSGVO und Erwägungsgrund 91](https://eur-lex.europa.eu/legal-content/DE/TXT/?uri=CELEX:32016R0679) entscheidet das voraussichtliche Risiko für die Betroffenen. Allein die Zahl der Beschäftigten oder die öffentliche Herkunft der Daten entscheidet darüber nicht. Die [Leitlinien WP 248 rev.01, Abschnitt III.B.a](https://www.datenschutz-berlin.de/fileadmin/user_upload/pdf/publikationen/art29-gruppe/WP248_rev.01_de.pdf) sprechen bei zwei Kriterien regelmäßig für eine DSFA. Auch ein einzelnes kann genügen. Die Kriterien werden im Zusammenhang bewertet.

### Art. 35 Abs. 3 und Muss-Liste

- **Lit. a.** Das Projekt trifft keine automatisierten Entscheidungen über Rechte, Beschäftigung oder Zugang zu Leistungen. Dritte können Rangfolgen politisch verwenden. Eine Entscheidung mit Rechtswirkung oder vergleichbar erheblicher Wirkung ist im Verfahren nicht vorgesehen.
- **Lit. b.** Politische Angaben sind Kerndaten. Für großen Umfang sprechen 511.517 Einzelstimmen, rund 109.100 Reden und Beiträge, die bundesweite Erfassung seit 2013 und die dauerhafte Bereitstellung. Bezogen auf die Mitglieder des Bundestages erfasst das Projekt einen großen Teil der Gruppe. Dagegen spricht die begrenzte absolute Zahl von 1.596 unterschiedlichen Personenkennungen in `mps`. Erwähnte Dritte werden weder verknüpft noch gezählt. Wie viele von ihnen von Angaben nach Art. 9 oder 10 betroffen sind, lässt sich daraus nicht ableiten. Die Schwelle ist ein Grenzfall. Für die Risikoprüfung wird großer Umfang vorsorglich mitberücksichtigt.
- **Lit. c.** Die Auswertung veröffentlichter Dokumente beobachtet keine öffentlich zugänglichen Räume.

Geprüft wurde die [von Bund und Ländern abgestimmte DSK-Muss-Liste für den nichtöffentlichen Bereich, Version 1.1 vom 17.10.2018](https://www.datenschutzkonferenz-online.de/media/ah/20181017_ah_DSK_DSFA_Muss-Liste_Version_1.1_Deutsch.pdf). Die öffentliche Herkunft der Quellen macht den privaten Betreiber nicht zur öffentlichen Stelle.

| Eintrag | Anwendung auf open-parlament |
|---|---|
| Nr. 5 und 10, Verknüpfung | Die Regeln für Zuordnung und Vergleich sind veröffentlicht und die Zwecke vorab festgelegt. Weder ein verborgenes Entscheidungsmodell noch die zweckoffene Suche nach Zusammenhängen gehört zum Verfahren. Die Voraussetzungen liegen nicht zusammen vor. |
| Nr. 7, Veröffentlichung zur Verhaltensbewertung | Nächster Vergleichsfall. Das Rezept `r3-abweichler` ordnet Personen nach abweichenden Stimmen. Eine Verwendung etwa bei der Kandidatenauswahl ist denkbar. Der Datensatz dokumentiert einzelne öffentliche Mandatshandlungen und enthält kein Eignungsurteil. Eine ähnlich erhebliche Auswirkung durch Dritte lässt sich dennoch nicht allein deshalb ausschließen, weil der Betreiber selbst nichts entscheidet. Eine konkrete solche Verwendung löst eine neue Prüfung aus. |
| Übrige Einträge | Keine biometrische oder genetische Identifizierung, Berufsgeheimnisverwaltung, Standort- oder Beschäftigtenüberwachung, KI-Bewertung, Sensorik oder Anonymisierung sensibler Bestände zur Weitergabe. Die übrigen beschriebenen Verfahren treffen auf den Export nicht zu. |

### Neun Kriterien nach WP 248 rev.01

| Kriterium | Befund |
|---|---|
| 1. Bewertung oder Einstufung | Ja, vorsorglich. `vote_members.abweichung` vergleicht eine Stimme mit der Gruppenmehrheit. Das Rezept bildet daraus eine Rangfolge. |
| 2. Automatisierte Entscheidung mit erheblicher Wirkung | Nein, siehe lit. a. |
| 3. Systematische Überwachung | Regelmäßige, personenbezogene Auswertung amtlicher Vorgänge. Gegen eine gezielte Überwachung spricht die Beschränkung auf parlamentarische Vorgänge. Keine Beobachtung von Privatleben oder Nutzerverhalten. |
| 4. Sensible oder höchstpersönliche Daten | Ja, politische Meinungen. Außerdem können Aussagen über Dritte unter Art. 9 oder 10 fallen. |
| 5. Großer Umfang | Grenzfall, siehe lit. b. |
| 6. Zusammenführung über vernünftige Erwartungen hinaus | Teilweise. DIP, Bundestag und abgeordnetenwatch.de betreffen dasselbe öffentliche Mandat. Eine über Jahre abrufbare Zuordnung mit Rangfolge geht über das Lesen einer einzelnen Quelle hinaus. Dritte in Reden erhalten kein Personenprofil. |
| 7. Schutzbedürftige Personen | Bei namentlich erwähnten Minderjährigen, Patienten oder Opfern möglich. Fehlende Erfassung ist kein Nachweis ihrer Abwesenheit. |
| 8. Neue technische oder organisatorische Verfahren | Nein. Regelbasierte Extraktion und Zuordnung. Kein KI-Modell im Datenexport. |
| 9. Ausschluss von Rechten, Diensten oder Verträgen | Nein. Der Datensatz regelt keinen Zugang. Die Schwierigkeit, verteilte Kopien zu entfernen, bleibt ein eigenes Risiko. |

## Vorsorgliche Folgenabschätzung für den Hauptdatenstand

**Ablauf und Interessen.** Das Verzeichnis beschreibt Quellen, Verarbeitung, Empfänger, Speicherfristen und Schutzmaßnahmen. Der Betreiber will überprüfbar machen, wer im Bundestag was gesagt und wie abgestimmt hat. Nutzer können aus SQLite und CSV eigene Auswertungen erstellen. Öffentliche Issues und vertrauliche Anfragen dienen der Korrektur. Eine Befragung der im Text erwähnten Personen würde deren Identifizierung und die Erhebung zusätzlicher Kontaktdaten erfordern. Für die Prüfung wurden keine Betroffenen befragt und kein Rat eines Datenschutzbeauftragten eingeholt.

**Erforderlichkeit und Verhältnismäßigkeit.** Aggregierte Zahlen allein erlauben keine Prüfung einzelner Zuordnungen. Namen, Zeitbezug, Fundstellen und Wortlaut ermöglichen die Kontrolle von Zitaten und Berechnungen. Bloße Links erschweren die Reproduktion eines bestimmten Datenstands. Die Original-ZIP, private Kontaktfelder und ein Personenindex der im Text erwähnten Dritten sind dafür entbehrlich. Für eine private Erwähnung kann das Schutzinteresse die Vollständigkeit des Wortlauts überwiegen. Eine vollständige Namensentfernung per Texterkennung würde Personen übersehen und Zitate verändern. Im begründeten Einzelfall kann stattdessen der Text einer ganzen Einheit entfallen.

| Möglicher Schaden | Eintritt und Schwere | Abhilfe und verbleibendes Risiko |
|---|---|---|
| Falsche Zuordnung oder irreführende Deutung einer Stimme als persönliche Überzeugung | Bei Zusammenführungen plausibel, bei öffentlicher Fehlzuschreibung erheblich | Originalgruppe bei Korrekturen, Quellen, Rechenregeln und Korrekturhistorie erhalten. Einzelne Fehler und missverständliche Rangfolgen bleiben möglich. |
| Auffindbare sensible Aussage über eine Privatperson, Stigmatisierung oder Benachteiligung | Häufigkeit unbekannt, Folgen im Einzelfall schwer. Volltext lässt sich lokal durchsuchen. | Kein eigenes Register erwähnter Personen. Vertraulich prüfen, weitere Fundstellen suchen, bei berechtigtem Verlangen Text entfernen. Höchstes Restrisiko durch frühere Versionen und fremde Kopien. |
| Erneute Verbreitung nach Löschung oder Offenlegung einer Anfrage | Bei unveränderten Quellen oder öffentlicher Fallbegründung plausibel, je nach Inhalt schwer | Dauerhafter Prüfvermerk mit neutralem Aktenzeichen, getrennte Korrespondenz, Exportkontrolle. Eine Fundstelle kann trotz neutraler Begründung Rückschlüsse ermöglichen. |

**Umgang mit Verlangen.** Der Betreiber prüft Berichtigung, Löschung und Widerspruch über einen vertraulichen Kontaktweg. Bei Erfolg entfernt der Betreiber gemäß [ADR 0007](../../adr/0007-erase-a-units-text-on-request.md) den Text der Rede oder des Beitrags ab der nächsten Hauptfassung. Sprecher, Seite und Zählwerte bleiben erhalten. Bei einem verschachtelten Beitrag in einer bereits zurückgehaltenen Rede kann die ganze Rede betroffen sein. Der Betreiber prüft zusätzlich Wiederholungen, Quellcache, Testdateien, Git-Verlauf und frühere Downloads. Der technische Schutz gegen Überschreiben entscheidet nicht über eine etwa erforderliche Zugriffsbeschränkung.

**Restentscheidung.** Das Projekt bewertet in ADR 0003 das Risiko für Abgeordnete als gering und für erwähnte Dritte als mittel. Diese Einschätzung setzt einen erreichbaren vertraulichen Kontaktweg und wirksame Abhilfe voraus. Ist ein Verlangen so nicht erfüllbar, geht eine Behördenanfrage ein oder widerspricht der Bundestag, ruhen neue Veröffentlichungen gemäß ADR 0003. Bleibt trotz Maßnahmen voraussichtlich ein hohes Risiko, ist vor der Verarbeitung die Aufsicht nach Art. 36 DSGVO zu konsultieren. Das ist von der freiwilligen Anfrage zu Frage 4 zu unterscheiden.

**Erneute Prüfung** vor der DOI-Archivierung und dem Websitebetrieb sowie bei neuen Quellen, gezielter Namenssuche, Zwischenrufen, KI-Auswertungen, neuen Verfahren zur Personenbewertung, nachgewiesenen erheblichen Folgen oder gescheiterter Abhilfe. Bei einer Pflicht nach Art. 35 ist auch [§ 38 BDSG](https://www.gesetze-im-internet.de/bdsg_2018/__38.html) anzuwenden. Die weiteren Benennungsgründe stehen im Verzeichnis.
