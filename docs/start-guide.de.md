# Erste Schritte mit den Daten

*English version: `README.en.md`.*

Dieser Datensatz macht die Plenarprotokolle des Deutschen Bundestages auswertbar: {{sittings}} Sitzungen vom {{from}} bis zum {{to}}, {{speeches}} Reden mit Person, Tagesordnungspunkt und Wortlaut, dazu {{votes}} namentliche Abstimmungen mit den Stimmen der einzelnen Mitglieder.

## Öffnen

- **Mit SQL:** `{{sqlite}}` entpacken (`gunzip -k {{sqlite}}`, unter Windows etwa mit 7-Zip; entpackt {{unpacked}}) und mit einem SQLite-Programm öffnen, zum Beispiel DB Browser for SQLite, Python (`sqlite3`) oder R (`DBI` mit `RSQLite`). Diese Datei enthält alle Tabellen und ist maßgeblich.
- **Ohne SQL:** Jede Tabelle außer der internen `schema_migrations` liegt auch als `<Tabelle>-{{tag}}.csv.gz` bei. Entpacken und in eine Tabellenkalkulation als Text importieren, nicht per Doppelklick öffnen. Dafür eignen sich `speech_overview`, `vote_member_overview` und `person_overview`: Sie enthalten Namen und Fraktion schon. Lange Reden in `speeches` passen nicht in eine Zelle.
- **Mit R:** `con <- DBI::dbConnect(RSQLite::SQLite(), "{{unpacked_name}}")`, dann `DBI::dbGetQuery(con, "SELECT …")`.
- **Mit Python und pandas:** `pd.read_sql("SELECT …", sqlite3.connect("{{unpacked_name}}"))`. Eine CSV-Datei mit `pd.read_csv("<Tabelle>-{{tag}}.csv.gz", keep_default_na=False, dtype=str)` lesen: Ein leeres Feld bleibt so leer, und aus einer Kennung wie `dip_person_id` wird keine Kommazahl.

## Welche Tabelle beantwortet welche Frage?

| Frage | Tabelle |
| --- | --- |
| Wer sprach wann, für wen und zu welchem Tagesordnungspunkt? | `speech_overview`, eine Zeile je Rede |
| Was wurde gesagt? | `speeches.text`; `speeches.id` ist `speech_overview.speech_id` |
| Wie stimmte ein Mitglied, wie eine Fraktion? | `vote_member_overview`, eine Zeile je Person und namentlicher Abstimmung |
| Wie ging eine Abstimmung aus? | `votes`; `application_result` ist der Ausgang des Antrags: `accepted` angenommen, `rejected` abgelehnt |
| Was wurde aus einem Antrag oder Gesetzesvorhaben? | `proceeding_overview`, eine Zeile je Vorgang mit Stand, eigenen Drucksachen, letzten Beschlüssen und namentlichen Abstimmungen |
| Wie viele Reden und Stimmen hat eine Person? | `person_overview`, eine Zeile je Person, über alle Wahlperioden zusammen; für eine einzelne Wahlperiode in `speech_overview` und `vote_member_overview` zählen, dort ohne `vote` = 'absent' (nicht abgegeben) |
| Zu welcher Drucksache wurde debattiert? | `documents`, über `agenda_item_documents` mit dem Tagesordnungspunkt verbunden |
| Um welches Politikfeld ging es? | `agenda_item_politikfelder`, je Tagesordnungspunkt |
| Zwischenfragen, Fragestunde, zu Protokoll gegebene Reden | `contributions`; die `person_id` steht in `mps`, verbunden über `mp_id` = `mps.id` |
| Wie viele Sitze hatte eine Fraktion an einem Tag? | `party_seats`; `party_id` ist `parties.id`. Eine Zeile gilt ab `valid_from` bis vor `valid_until`; ist das Feld leer, gilt sie noch. Die `wahlperiode` mit angeben: Am Tag des Wechsels gelten Zeilen beider Wahlperioden |
| Wie alt ist ein MdB, welches Geschlecht, welcher Beruf, welcher Wahlkreis? | `mdb_angaben`, eine Zeile je MdB, und `mdb_mandate`, eine je MdB und Wahlperiode; `mdb_id` steht auch in `person_overview`, dort mit Geschlecht und Geburtsjahr. Wer über die Landesliste (`mandatsart`) gewählt ist, hat den genannten Wahlkreis nicht gewonnen |
| Welche Fraktionen regierten an einem Tag? | `regierungsfraktionen`; beim Verbinden auch `wahlperiode` gleichsetzen |

Personen immer über `person_id` verbinden. Reden und Stimmen derselben Person tragen verschiedene `mp_id`; ein Join darüber bleibt leer und meldet keinen Fehler. `zusammenschluss` heißt die Fraktion oder Gruppe. Was jede Spalte bedeutet, steht in `DATA.md`.

## Drei Abfragen

**1. In wie vielen Reden der 21. Wahlperiode fällt ein Wort, je Fraktion?** Gezählt wird es auch als Teil eines längeren: `%Wärmepumpe%` findet auch „Wärmepumpenzwang“. `replace` entfernt unsichtbare Trennstriche, die mitten im Wort stehen können. `LIKE` unterscheidet bei Umlauten Groß- und Kleinschreibung: `%öl%` findet „Öl“ nicht.

```sql
SELECT COALESCE(o.zusammenschluss, o.sprechrolle) AS gruppe, COUNT(*) AS reden
FROM speeches s
JOIN speech_overview o ON o.speech_id = s.id
WHERE o.wahlperiode = 21 AND replace(s.text, char(173), '') LIKE '%Wärmepumpe%'
GROUP BY gruppe
ORDER BY reden DESC, gruppe;
```

{{result}}

**2. Wer sprach zu einem Gesetzentwurf?** Hier zur Drucksache 20/6875, der Änderung des Gebäudeenergiegesetzes, gezählt je Debatte. Für die Namen die erste Zeile durch `SELECT DISTINCT o.date, o.name, o.zusammenschluss` ersetzen und das `GROUP BY` weglassen.

```sql
SELECT o.date, o.document_number AS sitzung, o.top_id, COUNT(DISTINCT o.speech_id) AS reden
FROM documents d
JOIN agenda_item_documents ad ON ad.document_id = d.id
JOIN speech_overview o ON o.agenda_item_id = ad.agenda_item_id
WHERE d.herausgeber = 'BT' AND d.document_number = '20/6875'
GROUP BY o.agenda_item_id
ORDER BY o.date, o.document_number;
```

{{result}}

**3. Wie stimmten die Fraktionen ab?** Hier über die Widerspruchsregelung bei der Organspende am 9. Dezember 2026, dritte Lesung. Die `id` einer Abstimmung findet man in `votes` über `date` und `title`.

```sql
SELECT zusammenschluss, SUM(vote = 'yes') AS ja, SUM(vote = 'no') AS nein,
       SUM(vote = 'abstain') AS enthaltung, SUM(vote = 'absent') AS nicht_abgegeben
FROM vote_member_overview
WHERE vote_id = '1050'
GROUP BY zusammenschluss
ORDER BY COUNT(*) DESC, zusammenschluss;
```

{{result}}

{{recipes}} weitere Abfragen stehen in `DATA.md` unter „Veröffentlichte SQL-Rezepte“, ihre Ergebnisse in den Dateien `recipe-….csv`.

## Was man daraus nicht schließen darf

- **Namentliche Abstimmungen sind nicht alle Abstimmungen.** Über das meiste stimmt der Bundestag per Handzeichen oder durch Aufstehen ab, und wie die Fraktionen dabei stimmten, steht nicht im Datensatz. Von den {{decisions}} Beschlüssen zu Anträgen, Gesetzen und Entschließungsanträgen, die DIP, das Informationssystem des Bundestages, für die Sitzungen im Bestand vom {{roll_call_day}} nennt, fielen {{roll_calls}} namentlich ({{roll_call_percent}}). Wer hier oft gleich stimmt, tut es nicht zwingend auch sonst.
- **Ein Ja ist nicht immer ein Ja zum Antrag.** Bei `inverted` = 1 wurde über die Empfehlung abgestimmt, den Antrag abzulehnen: Dann ist Ja eine Stimme gegen den Antrag. Bei 0 empfahl der Ausschuss die Annahme. Ein leeres Feld heißt nur, dass keines von beiden festgestellt ist, etwa weil über den Antrag selbst abgestimmt wurde.
- **Eine Abweichung ist nicht immer ein Bruch mit der Fraktion.** `abweichung` = 1 heißt nur: Ja oder Nein gegen die Mehrheit der eigenen Fraktion. Ob eine Fraktion ihren Mitgliedern die Stimme freigestellt hatte, steht nicht im Datensatz. Bei der Organspende (Abfrage 3) stimmte keine Fraktion geschlossen.
- **Manche Protokolle brechen ab.** Bei {{cut_sittings}} Sitzungen endet die Protokolldatei vor dem Ende der Sitzung, {{cut_sittings_21}} davon in der 21. Wahlperiode. {{cut_missing}} Anteil der fehlenden an allen Reden der 21. Wahlperiode: {{cut_share_21}}. Zählungen sind dort zu niedrig. Wo die Zahl feststeht, zeigt `DATA.md` unter „Abgebrochene Protokolldateien“ die Anteile der Fraktionen ohne und mit den fehlenden Reden. Betroffen sind die Sitzungen mit `protocols.xml_cut` = 1.
- **Reden der Regierung zählen für keine Fraktion.** Wer als Ministerin oder Staatssekretär spricht, hat eine `sprechrolle` und kein `zusammenschluss`; die eigene Fraktion steht in `zugehoerigkeit`, wenn die Person ein Mandat hat.
- **Das Politikfeld gehört zum Tagesordnungspunkt.** Es sagt, wozu gesprochen wurde, nicht was.
- **Eine leere Antwort heißt nicht null.** Was der Datensatz nicht enthält, nennt `DATA.md` unter „Gespeicherte Abdeckung je Wahlperiode“ und „Abdeckung und bekannte Grenzen“.

## Zitieren

{{citation}}. Welche Bedingungen für welche Quelle gelten, steht in `LICENSE-DATA.md`.
