# Gesetze, Anträge und Beschlüsse: Lücken und Nachträge aus DIP

**Was fehlt oder zurückliegt.**

- 1.155 von 7.401 Schritten der Gesetzgebungsvorgänge sind keinem Tagesordnungspunkt zugeordnet. Mehr als die Hälfte davon sind zweite und dritte Beratungen (620), weitere 461 sind Überweisungen.
- DIP trägt Beschlüsse oft erst Wochen nach der Sitzung ein. Eine Sitzung wird in der Regel einmal abgerufen, spätere Nachträge können also fehlen.
- 92 Drucksachen haben weder Typ noch Datum noch Titel, meist die neuesten. Sechs Gesetze haben noch keine Drucksache.

**Betroffen.** `agenda_item_positions`, `position_decisions`, `documents`, `proceeding_documents` und die Seiten der Gesetze.

**Bis dahin.** Dass ein Gesetz keine Rede hat, heißt nicht, dass niemand dazu sprach. Für den Stand eines Vorhabens zählt `proceedings.status` mit `status_as_of`.

**Ursache.** DIP nennt zu einem Schritt die Seite, aber nicht den Tagesordnungspunkt, und das Projekt ordnet nur zu, was es belegen kann. Bei den Beschlüssen und Drucksachen sind es späte Einträge in DIP und der einmalige Abruf.

Stand der Zahlen: 2. Januar 2027, 816 Sitzungen (18/1 bis 21/119). Wer eine weitere Stelle kennt, kann sie hier nennen.
