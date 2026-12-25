// Value: protects=the votes archive's filter in site.js (Fraktion and Politikfeld chips, OR within a group, AND across groups, the "x von y" count, the empty note, the month headings and the ?politikfeld= preload) works in a real browser, including the inverted "für den Antrag" path, and the styled page fits the width with 44px targets; fails_when=the script throws at load, a chip stops filtering, a month heading stays up with no row under it, or the preload keeps an unknown name; why_new=only a hand-run probe (2026-10-09) covered the script, Python tests assert markup but cannot run it; seam=none; no_claim=browser engines other than Chrome/Chromium
// Rows (tests/votes_archive_browser_fixture.py), in page order: 1 SPD yes, Verkehr (Mai); 2 CDU/CSU yes, Gesundheit (Mai);
// 3 inverted, SPD "für den Antrag", Verkehr + Gesundheit (April); 4 SPD tie, CDU/CSU yes, untagged (April).
(async function (opts) {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const options = opts || {};
  const container = document.querySelector('[data-archive]');
  assert(container, 'archive list is missing');
  const rows = [...container.querySelectorAll('[data-row]')];
  assert(rows.length === 4, `expected 4 archive rows, got ${rows.length}`);
  const headings = [...container.querySelectorAll('h2[data-month]')];
  assert(headings.length === 2, `expected 2 month headings, got ${headings.length}`);
  const [mai, april] = headings;
  const chip = (kind, name) => document.querySelector(`[data-${kind}-chip="${name}"]`);
  const spd = chip('fraktion', 'SPD'), cdu = chip('fraktion', 'CDU/CSU');
  const verkehr = chip('politikfeld', 'Verkehr'), gesundheit = chip('politikfeld', 'Gesundheit'), untagged = chip('politikfeld', 'untagged');
  assert(spd && cdu && verkehr && gesundheit && untagged, 'filter chips are missing');
  const empty = document.querySelector('[data-no-results]');
  const count = document.querySelector('[data-archive-count]');
  assert(empty && count, 'the empty note or the count is missing');
  // What the reader sees, not the hidden attribute: a stylesheet rule could undo [hidden].
  const shown = (element) => getComputedStyle(element).display !== 'none';
  const visibleRows = () => rows.map(shown);
  const countText = () => count.textContent.replace(/\s+/g, ' ').trim();
  const pressed = (element) => element.getAttribute('aria-pressed') === 'true';
  const unpressed = (element) => element.getAttribute('aria-pressed') === 'false';
  const expectRows = (expected, step) => {
    const now = visibleRows();
    assert(JSON.stringify(now) === JSON.stringify(expected), `${step}: rows shown ${JSON.stringify(now)}, expected ${JSON.stringify(expected)}`);
  };
  const expectCount = (text, step) => assert(countText() === text, `${step}: count reads "${countText()}", expected "${text}"`);
  assert(document.documentElement.scrollWidth <= window.innerWidth, `horizontal overflow: ${document.documentElement.scrollWidth} > ${window.innerWidth}`);

  await document.fonts.ready;
  assert(document.styleSheets.length === 1 && getComputedStyle(rows[0]).display === 'grid', 'the shared stylesheet is not applied');
  const ground = getComputedStyle(document.body).backgroundColor;
  if (options.ground) assert(ground === options.ground, `the ground is ${ground}, not ${options.ground}`);
  // A control, a row's title and a link alone on its line are 44px targets; the Drucksachen stand in a sentence.
  const small = [...document.querySelectorAll('button, .vrow-title a, nav a')].filter((item) => item.getClientRects().length && item.getBoundingClientRect().height < 43.95);
  assert(!small.length, `targets under 44px: ${small.map((item) => item.textContent).join(', ')}`);

  // The fact after a wrapped list of Drucksachen goes on in the list's last line, not on a line of its own.
  const documents = [...rows[0].querySelectorAll('.doc-link')], next = rows[0].querySelector('b');
  assert(documents.length === 10 && next, 'the first row lacks its ten Drucksachen or the fact after them');
  const last = documents.at(-1).getBoundingClientRect(), start = next.getClientRects()[0];
  if (last.right + 40 < next.parentElement.getBoundingClientRect().right) {
    assert(start.top < last.bottom, `the fact after the Drucksachen starts ${Math.round(start.top - last.bottom)}px below them`);
  }

  const controls = spd.closest('.filters'), source = [...document.querySelectorAll('main p')].find((item) => item.textContent.includes('DIP-Sachgebiet'));
  if (options.noscript) {
    expectRows([true, true, true, true], 'without JavaScript');
    assert(!controls.checkVisibility(), 'the filters show without JavaScript');
    assert(source?.checkVisibility(), 'the note on where a Politikfeld comes from is gone without JavaScript');
    assert([...document.querySelectorAll('noscript p')].some((item) => item.checkVisibility()), 'nothing says that the filters need JavaScript');
    return { rows: rows.length, noscript: true };
  }
  if (options.print) {
    const chosen = document.querySelector('.chosen');
    assert(!controls.checkVisibility(), 'the filters are printed');
    assert(source?.checkVisibility(), 'the note on where a Politikfeld comes from is not printed');
    assert(!chosen.checkVisibility(), 'a choice is printed where nothing is chosen');
    spd.click(); verkehr.click();
    expectRows([true, false, true, false], 'print');
    const line = chosen.textContent;
    assert(chosen.checkVisibility() && line.startsWith('Nach Politikfeld: Verkehr · Nach Fraktion (Ja-Mehrheit): SPD. ') && line.includes('Nein-Mehrheit'), `print: the choice reads "${line}"`);
    return { rows: 2, printed: line.length };
  }

  if (options.preload) {
    // Each known name in the address is pressed on load, an unknown one ignored: Verkehr alone, or Verkehr and Gesundheit.
    const both = options.preload.includes('Gesundheit');
    assert(pressed(verkehr) && pressed(gesundheit) === both && unpressed(untagged), `preload: not exactly ${options.preload.join(' and ')} pressed`);
    expectRows([true, both, true, false], 'preload');
    expectCount(`${both ? 3 : 2} von 4 Abstimmungen`, 'preload');
    assert(!shown(empty), 'preload: the empty note shows although rows match');
    return { rows: rows.length, preloaded: options.preload.join(', ') };
  }

  // 1. Initial state.
  assert([spd, cdu, verkehr, gesundheit, untagged].every(unpressed), 'a chip is pressed before any click');
  expectRows([true, true, true, true], 'initial');
  assert(shown(mai) && shown(april), 'initial: a month heading is hidden');
  expectCount('4 Abstimmungen', 'initial');
  assert(!shown(empty), 'initial: the empty note shows');

  // 2. One Fraktion: rows 1 and 3 (row 3 through the inverted "für den Antrag" path).
  spd.click();
  expectRows([true, false, true, false], 'SPD');
  expectCount('2 von 4 Abstimmungen', 'SPD');
  assert(pressed(spd) && unpressed(cdu), 'SPD: chip state wrong');

  // 3. OR within a group: SPD or CDU/CSU shows all four (row 4 only through CDU/CSU, SPD is tied there).
  cdu.click();
  expectRows([true, true, true, true], 'SPD + CDU/CSU');
  expectCount('4 von 4 Abstimmungen', 'SPD + CDU/CSU');
  assert(pressed(cdu), 'SPD + CDU/CSU: chip state wrong');
  spd.click();
  expectRows([false, true, false, true], 'CDU/CSU');
  expectCount('2 von 4 Abstimmungen', 'CDU/CSU');

  // 4. AND across groups: CDU/CSU (rows 2, 4) and Verkehr (rows 1, 3) share no row.
  verkehr.click();
  expectRows([false, false, false, false], 'CDU/CSU + Verkehr');
  assert(shown(empty), 'CDU/CSU + Verkehr: the empty note is hidden although no row matches');
  expectCount('0 von 4 Abstimmungen', 'CDU/CSU + Verkehr');
  assert(!shown(mai) && !shown(april), 'CDU/CSU + Verkehr: a month heading stays up with no row');

  // The way back is a link to the unfiltered page, so it needs no script.
  const back = empty.querySelector('a');
  assert(back && new URL(back.href).pathname === location.pathname && !new URL(back.href).search, 'the empty note has no link to the unfiltered list');
  assert(back.getBoundingClientRect().height >= 43.95, 'the way back is under 44px high');

  // 6. Clear: every pressed chip again restores the list.
  cdu.click();
  verkehr.click();
  expectRows([true, true, true, true], 'cleared');
  assert(!shown(empty) && shown(mai) && shown(april), 'cleared: note or headings wrong');
  expectCount('4 Abstimmungen', 'cleared');
  assert([spd, cdu, verkehr, gesundheit, untagged].every(unpressed), 'cleared: a chip is still pressed');

  // 5. Month headings follow their rows.
  gesundheit.click();
  expectRows([false, true, true, false], 'Gesundheit');
  assert(shown(mai) && shown(april), 'Gesundheit: both months have a row, both headings show');
  gesundheit.click();
  untagged.click();
  expectRows([false, false, false, true], 'untagged');
  assert(!shown(mai) && shown(april), 'untagged: the Mai heading stays up with no row under it');
  expectCount('1 von 4 Abstimmungen', 'untagged');
  untagged.click();
  expectRows([true, true, true, true], 'cleared again');
  expectCount('4 Abstimmungen', 'cleared again');
  return { rows: rows.length, months: headings.length };
})
