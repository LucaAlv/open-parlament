# Namen ohne „von der“, „de“ oder „Graf“

**Was nicht stimmt.** Bei 150 Reden der 18. und 19. Wahlperiode fehlt im Namen der Zusatz: „Dr. Ursula Leyen“ (42 Reden), „Dr. Thomas Maizière“ (38), „Dr. Konstantin Notz“ (16). Andere Reden derselben Personen tragen den vollen Namen. Auch Überschriften von Personenseiten sind betroffen.

**Betroffen.** `speeches.speaker_name`, `contributions.speaker_name` und die Übersichtstabellen. Wer nach dem Namen gruppiert, zählt eine Person doppelt.

**Bis dahin.** Nie nach dem Namen gruppieren, sondern über `mp_id` nach `mps.person_id`.

**Ursache.** Das Projekt liest den Namenszusatz der Protokolldatei nicht in jedem Fall; in einigen Dateien fehlt er.

Stand der Zahlen: 2. Januar 2027, 816 Sitzungen (18/1 bis 21/119). Wer eine weitere Stelle kennt, kann sie hier nennen.
