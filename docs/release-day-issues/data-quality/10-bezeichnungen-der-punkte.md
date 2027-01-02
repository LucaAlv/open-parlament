# Falsche oder fehlende Bezeichnungen von Tagesordnungspunkten

**Was nicht stimmt.**

- Entstellte Namen: „Tagesordnungspunkte 3“ (19/115), „Tagesordnungspunkte 23“ (20/109), „Tagesordnungspunk“ (18/97, dreimal), „Redetext“ (18/223), „Zusatzpunkt Beschlussempfehlungen“ (18/245), „Zusaztzpunkt 6“ (19/55), „Tagesordnungspunkt TOP 11“ (19/233).
- Zwei falsche Nummern: In 19/124 ist der zweite „Tagesordnungspunkt 5“ der Zusatzpunkt 5, in 19/230 der zweite „Tagesordnungspunkt 24“ der Tagesordnungspunkt 34.
- 433 Tagesordnungspunkte haben keine Überschrift, darunter viele Einzelpläne des Haushalts.
- Einzelne Überschriften enthalten getrennte Wörter („Bun desregierung“) oder Zeilen, die nur Drucksachen nennen.

**Betroffen.** `agenda_items.top_id`, `agenda_items.heading` und die Seiten der Sitzungen. Die Zuordnung der Reden stimmt.

**Bis dahin.** Einen Punkt über `agenda_items.id` ansprechen, nicht über seinen Namen.

**Ursache.** Die Quelle druckt es so; berichtigt sind bisher nur andere Fälle.

Stand der Zahlen: 2. Januar 2027, 816 Sitzungen (18/1 bis 21/119). Wer eine weitere Stelle kennt, kann sie hier nennen.
