# Geburtsjahr, Geschlecht, Beruf, Wahlkreis und Land sind leer

**Was fehlt.** `mps.birth_year`, `gender`, `profession`, `wahlkreis` und `bundesland` sind in allen Zeilen leer. Auf den Personenseiten steht „nicht abgerufen“.

**Betroffen.** Jede Auswertung nach diesen Merkmalen. Ein leeres Feld sagt nichts über die Person.

**Bis dahin.** Die „Stammdaten aller Abgeordneten“ auf der Open-Data-Seite des Bundestages enthalten diese Angaben. Sie lassen sich über `mps.xml_redner_id` verknüpfen. Diese Kennung steht nicht in jeder Zeile von `mps`, und in keiner, auf die eine namentliche Stimme verweist. Von einer Stimme aus führt der Weg deshalb über `mps.person_id` zu einer Zeile derselben Person mit `xml_redner_id`. 38 von 1.596 Personen haben keine.

**Ursache.** Das Projekt liest die Stammdaten bisher nur für die Mandate.

Stand der Zahlen: 2. Januar 2027, 816 Sitzungen (18/1 bis 21/119). Wer eine weitere Stelle kennt, kann sie hier nennen.
