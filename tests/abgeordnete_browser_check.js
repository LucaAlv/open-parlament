// Value: protects=the Abgeordnete list's search (site.js) finds a name through accents and ß on both sides ("Dagdelen" finds "Dağdelen", "Drossmann" and "DROẞMANN" find "Droßmann", "Kiessling" opens the former-MdB table), ignores a pasted combining mark (a mark and a space before a name still finds it, a mark alone clears the filter), hides every row for a query nobody matches, makes the count of a hidden list plain text and restores the first view when the query and the Fraktion chip are cleared; the three tables fit a phone: at 320px, 375px, 760px, 761px and 1440px the page does not scroll sideways, each current and former MdB row shows name, Fraktion (once: under the name up to 760px, in its column from 761px) and the Reden number inside the width, and no name or header breaks inside a word; fails_when=the fold keeps ß or trims before folding, the script throws so the search does nothing, a count of 0 links to a hidden list, a table is wider than the page again, the Reden column sits past the edge, the Fraktion is lost or shown twice, or a name wraps in the middle of a word; why_new=a string test only looked for three strings in the script and a filter that hid every row would pass it, and the phone overflow (TODOS.md, found at 375px in the /ship browser check of 0.41.0.0) was never measured; seam=none; no_claim=browser engines other than Chrome/Chromium, the dark theme, and fonts other than the runner's
// Rows (tests/abgeordnete_browser_fixture.py): 5 current MdBs, 2 former MdBs (their table is opened by the layout check), 1 Redner outside both lists.
// Called by tests/run_bills_browser_check.mjs on a freshly loaded page: { list: true } returns the search case names, { case: name } runs one
// search case, { width } runs the layout check at the width the runner emulates (innerWidth is not used: under mobile emulation an overflowing
// page widens it). Failures are collected and thrown once, each naming the width or case, the table, the row and the measured value.
(async function (opts) {
  const options = opts || {};
  const failures = [];
  const assert = (condition, message) => { if (!condition) failures.push(message); };
  const settle = () => new Promise(resolve => setTimeout(resolve, 50));
  const tableSelectors = [['current table', '[data-mp-row]'], ['former table', '[data-former-mp-row]'], ['Redner table', '[data-redner-row]']];
  const rowsOf = selector => [...document.querySelectorAll(selector)];
  const nameOf = row => row.querySelector('th a').textContent.trim();
  const isDisplayed = row => getComputedStyle(row).display !== 'none';
  const shownNames = selector => rowsOf(selector).filter(isDisplayed).map(nameOf).sort();

  const NAMES = {
    dagdelen: 'Sevim Dağdelen', drossmann: 'Falko Droßmann', babendererde: 'Dr. Cornell-Anette Babendererde',
    schneidewind: 'Charlotte Schneidewind-Hartnagel', ohne: 'Lena Ohnefraktion',
    kiessling: 'Michael Kießling', michelbach: 'Dr. h. c. (Univ Kyiv) Hans Michelbach', schwarzeluehr: 'Anke Schwarzelühr-Sutter',
  };
  const ALL = {
    current: [NAMES.dagdelen, NAMES.drossmann, NAMES.babendererde, NAMES.schneidewind, NAMES.ohne].sort(),
    former: [NAMES.kiessling, NAMES.michelbach].sort(),
    redner: [NAMES.schwarzeluehr],
  };
  const NONE = { current: [], former: [], redner: [] };
  // The count line names every list, also one the filter emptied or the reader has not opened.
  const countLine = (current, former, redner) => `Abgeordnete: ${current} · Frühere Abgeordnete: ${former} · Weitere Rednerinnen und Redner: ${redner}`;
  // What the page shows for each search case: the displayed rows per table, and whether the former-MdB table is open.
  const only = (key, name, formerOpen = false) => ({ ...NONE, [key]: [name], formerOpen });
  const everything = { ...ALL, formerOpen: false };
  const cases = {
    'Dagdelen finds Dağdelen': { query: 'Dagdelen', expect: only('current', NAMES.dagdelen) },
    'dağdelen finds Dağdelen': { query: 'dağdelen', expect: only('current', NAMES.dagdelen) },
    'Drossmann finds Droßmann': { query: 'Drossmann', expect: only('current', NAMES.drossmann) },
    'Droßmann finds Droßmann': { query: 'Droßmann', expect: only('current', NAMES.drossmann) },
    'DROẞMANN (capital ẞ) finds Droßmann': { query: 'DROẞMANN', expect: only('current', NAMES.drossmann) },
    'Kiessling finds the former MdB and opens the table': { query: 'Kiessling', expect: only('former', NAMES.kiessling, true) },
    'a pasted combining mark and a space before Sevim': { query: '́ Sevim', expect: only('current', NAMES.dagdelen) },
    'a query nobody matches hides every row': { query: 'zzzz', expect: { ...NONE, formerOpen: false } },
    'a combining mark alone is an empty query': { query: '́', expect: everything },
    'Schwarzelühr finds the Redner row': { query: 'Schwarzelühr', expect: only('redner', NAMES.schwarzeluehr) },
    'chip SPD with the query Dagdelen shows no MdB': { query: 'Dagdelen', chip: 'SPD', expect: { ...NONE, formerOpen: false } },
    'chip CDU/CSU shows its current and its former MdBs': { query: '', chip: 'CDU/CSU', expect: {
      current: [NAMES.babendererde], former: [NAMES.kiessling], redner: ALL.redner, formerOpen: true } },
    'clearing the query and the chip restores the first view': { steps: [
      { query: 'Kiessling' }, { query: '' }, { query: 'Dagdelen', chip: 'SPD' }, { query: '', chip: 'SPD' },
    ], expect: everything },
  };

  const search = document.querySelector('[data-mp-search]');
  const former = document.querySelector('[data-former-mps]');
  const counter = document.querySelector('[data-mp-count]');
  if (options.list) return Object.keys(cases);
  assert(search && former && counter, 'the search field, the former-MdB section or the count is missing');
  if (!(search && former && counter)) throw new Error(failures.join('\n'));
  // Assert the rows before any loop over them, so an empty selection cannot pass.
  for (const [label, selector] of tableSelectors) {
    const expected = ALL[label.startsWith('current') ? 'current' : label.startsWith('former') ? 'former' : 'redner'];
    const names = rowsOf(selector).map(nameOf).sort();
    assert(JSON.stringify(names) === JSON.stringify(expected), `${label}: expected the rows ${JSON.stringify(expected)}, found ${JSON.stringify(names)}`);
  }
  if (failures.length) throw new Error(failures.join('\n'));

  if (options.case) {
    const found = cases[options.case];
    if (!found) throw new Error(`unknown search case ${JSON.stringify(options.case)}`);
    const type = async query => { search.value = query; search.dispatchEvent(new Event('input', { bubbles: true })); await settle(); };
    const chip = name => document.querySelector(`[data-party-filter="${name}"]`);
    const initial = { count: counter.textContent.trim(), formerOpen: former.open };
    assert(!initial.formerOpen && initial.count === countLine(5, 2, 1), `the page starts with the count ${initial.count} and the former table ${initial.formerOpen ? 'open' : 'closed'}, not ${countLine(5, 2, 1)} and closed`);
    for (const step of found.steps || [found]) {
      // A step sets the query first, then clicks its chip (a second click on the same chip removes it).
      await type(step.query);
      if (step.chip) { const button = chip(step.chip); assert(button, `no chip ${step.chip}`); button.click(); await settle(); }
    }
    const state = { current: shownNames('[data-mp-row]'), former: shownNames('[data-former-mp-row]'), redner: shownNames('[data-redner-row]'), formerOpen: former.open };
    for (const key of ['current', 'former', 'redner']) {
      const expected = [...found.expect[key]].sort();
      assert(JSON.stringify(state[key]) === JSON.stringify(expected), `${options.case}: the ${key} rows shown are ${JSON.stringify(state[key])}, expected ${JSON.stringify(expected)}`);
    }
    assert(state.formerOpen === found.expect.formerOpen, `${options.case}: the former table is ${state.formerOpen ? 'open' : 'closed'}, expected ${found.expect.formerOpen ? 'open' : 'closed'}`);
    // An empty list hides with its header, and only a filter nobody matches shows the gap.
    for (const [key, [label, selector]] of [['current', tableSelectors[0]], ['former', tableSelectors[1]], ['redner', tableSelectors[2]]]) {
      const table = rowsOf(selector)[0].closest('table'), shown = table.checkVisibility({ contentVisibilityAuto: true });
      if (key === 'former') assert(former.checkVisibility() === (state.former.length > 0), `${options.case}: the former section is ${former.checkVisibility() ? 'shown' : 'hidden'} with ${state.former.length} rows`);
      else assert(shown === (state[key].length > 0), `${options.case}: the ${label} is ${shown ? 'shown' : 'hidden'} with ${state[key].length} rows`);
    }
    const nobody = !state.current.length && !state.former.length && !state.redner.length;
    const gap = document.querySelector('[data-no-results]');
    assert(gap.checkVisibility() === nobody, `${options.case}: the gap "Keine Treffer" is ${nobody ? 'missing' : 'shown'}`);
    const pressed = [...document.querySelectorAll('[data-party-filter][aria-pressed="true"]')].map(button => button.dataset.partyFilter);
    const last = (found.steps || [found]).at(-1), chosen = last.chip && !found.steps ? [last.chip] : [];
    assert(JSON.stringify(pressed) === JSON.stringify(chosen), `${options.case}: pressed are ${JSON.stringify(pressed)}, expected ${JSON.stringify(chosen)}`);
    const expectedCount = countLine(found.expect.current.length, found.expect.former.length, found.expect.redner.length);
    assert(counter.textContent.trim() === expectedCount, `${options.case}: the count reads ${counter.textContent.trim()}, expected ${expectedCount}`);
    // A number leads to its list. While a filter hides that list, the number is text: no link, no line under it, and a click opens nothing.
    for (const [key, target] of [['former', '#fruehere-abgeordnete'], ['redner', '#weitere-redner']]) {
      const link = [...counter.querySelectorAll('a')][key === 'former' ? 0 : 1], shown = state[key].length > 0;
      assert(link.getAttribute('href') === (shown ? target : null), `${options.case}: the count of the ${key} list with ${state[key].length} rows leads to ${link.getAttribute('href')}`);
      assert(getComputedStyle(link).textDecorationLine === (shown ? 'underline' : 'none'), `${options.case}: the count of the ${key} list with ${state[key].length} rows is ${shown ? 'not ' : ''}underlined`);
      if (!shown) { link.click(); await settle(); assert(former.open === state.formerOpen && !location.hash, `${options.case}: a click on the count 0 of the ${key} list opened something`); }
    }
    if (failures.length) throw new Error(failures.join('\n'));
    return { case: options.case, ...state, count: counter.textContent.trim() };
  }

  // ---- Layout at the width the runner emulated ----
  const width = options.width;
  assert(Number.isFinite(width), 'the layout check needs { width }');
  // A section the reader opened by hand stays open when a filter that found someone in it goes.
  const query = async text => { search.value = text; search.dispatchEvent(new Event('input', { bubbles: true })); await settle(); };
  former.open = true; await settle();
  await query(document.querySelector('[data-former-mp-row]').dataset.search.split(' ')[0]);
  await query('');
  assert(former.open, 'the former-MdB section did not stay open');
  if (!options.print) {
    // A link to the closed section opens it, by a click and by a changed address, and brings it into view.
    const inView = () => { const top = former.getBoundingClientRect().top; return top > -2 && top < innerHeight; };
    former.open = false; await settle();
    counter.querySelector('a[href="#fruehere-abgeordnete"]').click(); await settle();
    assert(former.open && inView(), `the link to the former MdBs left their section ${former.open ? 'open but out of view' : 'closed'}`);
    former.open = false; location.hash = ''; scrollTo(0, 0); await settle();
    location.hash = '#fruehere-abgeordnete'; await settle();
    assert(former.open && inView(), `the address of the former MdBs left their section ${former.open ? 'open but out of view' : 'closed'}`);
    history.replaceState(null, '', location.pathname + location.search); scrollTo(0, 0); await settle();
  }
  // Count the displayed rows in all three tables, so rows hidden by a filter cannot measure 0 and pass.
  const displayed = {};
  for (const [label, selector] of tableSelectors) {
    const rows = rowsOf(selector);
    displayed[label] = rows.filter(isDisplayed).length;
    assert(displayed[label] === rows.length && rows.length > 0, `${width}px, ${label}: ${displayed[label]} of ${rows.length} rows displayed, expected all`);
  }
  if (failures.length) throw new Error(failures.join('\n'));
  if (options.print) {
    // Every list is printed, the closed one too, and the count line says how many each has.
    former.open = false; await settle();
    assert(rowsOf('[data-former-mp-row]')[0].getClientRects().length > 0, 'print: the closed section prints no rows');
    assert(counter.checkVisibility() && counter.textContent.trim() === countLine(5, 2, 1), `print: the count reads "${counter.textContent.trim()}"`);
    // The controls stay off the paper, so a line says what the lists were narrowed by.
    const chosen = document.querySelector('.chosen');
    assert(!search.checkVisibility(), 'print: the search is printed');
    assert(!chosen.checkVisibility(), 'print: a choice is printed where nothing is chosen');
    const party = document.querySelector('[data-party-filter]');
    party.click(); await query('a');
    const expected = `Nach Fraktion: ${party.dataset.partyFilter} · Suche: „a“`;
    assert(chosen.checkVisibility() && chosen.textContent === expected, `print: the choice reads "${chosen.textContent}", expected "${expected}"`);
    if (failures.length) throw new Error(failures.join('\n'));
    return { print: true };
  }
  const doc = document.documentElement;
  assert(doc.clientWidth <= width, `${width}px: the layout viewport is ${doc.clientWidth}px wide, past ${width}px`);
  assert(doc.scrollWidth <= doc.clientWidth, `${width}px: the page scrolls sideways (scrollWidth ${doc.scrollWidth} > clientWidth ${doc.clientWidth})`);
  const visible = el => el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden';
  const phone = width <= 760;
  const PARTY_UNKNOWN = 'Fraktion unbekannt';
  for (const [label, selector] of tableSelectors) {
    const table = rowsOf(selector)[0].closest('table');
    const where = `${width}px, ${label}`;
    // A header must not break inside a word, and must end inside the width.
    for (const th of table.querySelectorAll('thead th')) {
      if (!visible(th)) continue;
      const right = th.getBoundingClientRect().right;
      assert(right <= width, `${where}, header "${th.textContent.trim()}": right edge ${Math.round(right)} > ${width}`);
    }
    for (const row of rowsOf(selector)) {
      const name = nameOf(row);
      const here = `${where}, "${name}"`;
      const link = row.querySelector('th a');
      assert(visible(link), `${here}: the name is not displayed`);
      assert(link.getBoundingClientRect().right <= width, `${here}: name right edge ${Math.round(link.getBoundingClientRect().right)} > ${width}`);
      if (label === 'Redner table') {
        const cells = [...row.children];
        const reden = cells[cells.length - 1];
        assert(reden.getBoundingClientRect().right <= width, `${here}: Reden cell right edge ${Math.round(reden.getBoundingClientRect().right)} > ${width}`);
        continue;
      }
      const reden = row.lastElementChild;
      assert(visible(reden) && /^\d{1,3}(\.\d{3})*$/.test(reden.textContent.trim()), `${here}: the Reden cell is not displayed or not a number ("${reden.textContent.trim()}")`);
      assert(reden.getBoundingClientRect().right <= width, `${here}: Reden cell right edge ${Math.round(reden.getBoundingClientRect().right)} > ${width}`);
      // The Fraktion is on screen exactly once: under the name up to 760px, in its column from 761px.
      const party = row.dataset.party;
      // The element whose own text it is: the name stands beside its colour bar.
      const own = el => [...el.childNodes].filter(node => node.nodeType === 3).map(node => node.data).join('').trim();
      const shownParty = [...row.querySelectorAll('*')].filter(el => visible(el) && own(el) === (party || PARTY_UNKNOWN));
      assert(shownParty.length === 1, `${here}: the Fraktion "${party || PARTY_UNKNOWN}" is displayed ${shownParty.length} times, expected once`);
      assert(!shownParty.length || Boolean(shownParty[0].closest('th')) === phone, `${here}: the Fraktion does not stand ${phone ? 'under the name' : 'in its column'}`);
      assert(link.getBoundingClientRect().height >= 43.95, `${here}: the name is a target of ${link.getBoundingClientRect().height}px`);
      for (const el of shownParty) {
        const right = el.getBoundingClientRect().right;
        assert(right <= width, `${here}: Fraktion right edge ${Math.round(right)} > ${width}`);
      }
    }
    // No name and no header breaks inside a word. A word ends at a space, after a hyphen and at a soft hyphen.
    const texts = [...table.querySelectorAll('thead th'), ...rowsOf(selector).map(row => row.querySelector('th a'))].filter(visible);
    for (const el of texts) {
      const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
      for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        const text = node.data;
        const pieces = [...text.matchAll(/[^\s\-­]+[\-­]?/g)];
        for (const piece of pieces) {
          let start = piece.index, end = piece.index + piece[0].length;
          // Chrome puts the hyphen glyph of a break at a soft hyphen on the line above, and a Range starting right after
          // the soft hyphen returns it: measure from the second character, and without the trailing soft hyphen itself.
          if (start > 0 && text[start - 1] === '­') start += 1;
          if (text[end - 1] === '­') end -= 1;
          if (end - start < 2) continue;
          const range = document.createRange();
          range.setStart(node, start); range.setEnd(node, end);
          const rects = [...range.getClientRects()].filter(rect => rect.width > 0);
          if (!rects.length) continue;
          const tops = rects.map(rect => rect.top), heights = rects.map(rect => rect.height);
          if (Math.max(...tops) - Math.min(...tops) > Math.min(...heights) / 2) {
            const row = el.closest('tr');
            const owner = row && row.querySelector('th a') ? nameOf(row) : 'header';
            assert(false, `${where}, ${el.tagName === 'TH' ? 'header' : 'name'} "${owner === 'header' ? el.textContent.trim() : owner}": the word "${text.slice(piece.index, piece.index + piece[0].length).replace('­', '')}" breaks across lines inside the word`);
          }
        }
      }
    }
  }
  if (failures.length) throw new Error(failures.join('\n'));
  return { width, clientWidth: doc.clientWidth, scrollWidth: doc.scrollWidth, displayed };
})
