# Drucksachen am falschen Tagesordnungspunkt oder mit falschem Link

**Was nicht stimmt.**

- Drei Links öffnen eine andere Drucksache: 21/1061 bei Einzelplan 23 in 21/24, 21/1060 bei Tagesordnungspunkt II in 21/25 und 20/11710 bei Zusatzpunkt 14 in 20/176.
- Ein Link führt nirgendwohin: 20/13328 bei den Zusatzpunkten 10–13 in 20/195. Die Adresse im Protokoll enthält ein überzähliges Zeichen.
- In der 18. bis 20. Wahlperiode stehen rund 230 gedruckte Nummern an einem Punkt, obwohl sie zu einem später aufgerufenen gehören. Beispiel: 18/876 und 18/877 in 18/23.
- 19.301 von 25.067 im Protokoll gedruckten Nummern haben in der Verknüpfung keine Adresse.

**Betroffen.** `agenda_item_documents` mit `source = 'xml'`.

**Bis dahin.** Die Adresse aus `documents.url` nehmen.

**Ursache.** Die Struktur der Protokolldateien; die vier Links kann das Projekt berichtigen.

Stand der Zahlen: 2. Januar 2027, 816 Sitzungen (18/1 bis 21/119). Wer eine weitere Stelle kennt, kann sie hier nennen.
