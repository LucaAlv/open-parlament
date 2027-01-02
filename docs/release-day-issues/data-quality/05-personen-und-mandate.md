# Mandate: späte Änderungen und zwölf Seiten ohne Zuordnung

**Was nicht stimmt.**

- Die Stammdaten des Bundestages, aus denen die Mandate stammen, enden am 29. April 2026. Spätere Wechsel fehlen, auch in den Sitzzahlen.
- Zwölf Personenseiten sagen „Mandate nicht zugeordnet“. Acht dieser Personen kennt der Datensatz nur aus Abstimmungslisten.
- `persons` hat mehr Zeilen als Personen, weil jeder Quelldatensatz eine eigene Kennung bekommt.

**Betroffen.** `mdb_zugehoerigkeiten`, `party_seats`, die Anteile an den Sitzen und die Personenseiten.

**Bis dahin.** Personen mit `COUNT(DISTINCT mps.person_id)` zählen. Das Datum der Stammdaten steht in `mdb_stammdaten_stand`.

**Ursache.** Das Datum der Quelle und, bei den acht Personen, eine fehlende Zuordnung im Projekt. Bei einer weiteren Person endete das Mandat vor der 18. Wahlperiode, mit der `mdb_zugehoerigkeiten` beginnt.

Stand der Zahlen: 2. Januar 2027, 816 Sitzungen (18/1 bis 21/119). Wer eine weitere Stelle kennt, kann sie hier nennen.
