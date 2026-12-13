// Value: protects=current-only comparison rows retain their values and use three columns at 1440px and 700px, two columns with a full-row bar at 375px, without viewport overflow; ordinary comparisons keep their delta chips; with the Wochenpuls card's „Verlauf als Tabelle“ opened the page does not overflow at 320px and 375px (cut.html, holding „mindestens 12“ and „Anzahl offen“ cells) nor at 375px (comparison.html), the table scrolls inside its own focusable region and its summary stays at least 44px tall; a closed table prints its rows (run_bills_browser_check.mjs, print step); fails_when=the responsive grid reserves an empty delta track, the mobile bar no longer spans its row, current values disappear, or comparison deltas are suppressed; a week card grows to the table's min-content, the table spills past its card, the scroll wrapper loses tabindex="0" or its scrolling, or Chromium ignores the print rule's ::details-content override; why_new=Python render tests assert markup but cannot evaluate computed responsive layout; seam=none; no_claim=browser engines other than Chrome/Chromium, and print in browsers without ::details-content (they print the table closed)
(async function ({ width = innerWidth } = {}) {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  // The page fits the width the runner set: under mobile emulation an overflowing page widens the layout viewport, so
  // clientWidth may not exceed that width (a classic scrollbar, as Linux Chrome draws, makes it narrower), and nothing
  // scrolls past clientWidth; and no week card spills past its border into the page padding.
  const pageFit = () => {
    const doc = document.documentElement;
    const cards = [...document.querySelectorAll('.week-card')].map(card => [card.scrollWidth, card.clientWidth]);
    return { viewport: width, innerWidth, clientWidth: doc.clientWidth, docScrollWidth: doc.scrollWidth, cards,
      noOverflow: doc.clientWidth <= width && doc.scrollWidth <= doc.clientWidth && cards.every(([scroll, client]) => scroll <= client + 1) };
  };
  const section = document.querySelector('.week-compare');
  assert(section, 'week comparison section is missing');
  const currentOnly = location.pathname.endsWith('current-only.html');
  const list = section.querySelector('.week-list');
  assert(list, 'fraction list is missing');

  if (location.pathname.endsWith('cut.html')) {
    const details = document.querySelector('details.spark-table');
    assert(details, `${location.pathname}: details.spark-table is missing`);
    const closedDocScrollWidth = document.documentElement.scrollWidth;
    details.open = true;
    const table = details.querySelector('table');
    const wrapper = details.querySelector('.spark-table-scroll');
    const card = details.closest('.week-card');
    const summary = details.querySelector('summary');
    const fit = pageFit();
    const result = { ...fit, closedDocScrollWidth, cardWidth: card.clientWidth,
      wrapperClientWidth: wrapper?.clientWidth, wrapperScrollWidth: wrapper?.scrollWidth,
      tableWidth: table.getBoundingClientRect().width, summaryHeight: summary.getBoundingClientRect().height };
    const say = message => `${width}px: ${message}: ${JSON.stringify(result)}`;
    assert(fit.clientWidth <= width && fit.docScrollWidth <= fit.clientWidth,
      say(`the opened table widens the page (innerWidth ${innerWidth}, scrollWidth ${fit.docScrollWidth})`));
    assert(fit.noOverflow, say('a week card spills past its border'));
    assert(result.summaryHeight >= 44, say(`the summary is ${result.summaryHeight}px tall, under 44px`));
    assert(wrapper && wrapper.matches('.spark-table-scroll[tabindex="0"]') && wrapper.contains(table),
      say('the table is not inside .spark-table-scroll[tabindex="0"]'));
    assert(wrapper.clientWidth <= card.clientWidth, say('the scroll wrapper is wider than its card'));
    assert(wrapper.scrollWidth >= result.tableWidth - 1, say('the table is clipped inside its wrapper'));
    const overflowX = getComputedStyle(wrapper).overflowX;
    assert(overflowX === 'auto', say(`the wrapper computes overflow-x: ${overflowX}`));
    wrapper.scrollLeft = wrapper.scrollWidth;
    const lastHead = table.querySelector('thead th:last-child').getBoundingClientRect();
    const wrapperRect = wrapper.getBoundingClientRect();
    result.lastHeaderRight = lastHead.right; result.wrapperRight = wrapperRect.right;
    wrapper.scrollLeft = 0;
    assert(lastHead.right <= wrapperRect.right + 1, say('scrolling the wrapper does not reach the last column'));
    result.wrapperScrolls = wrapper.scrollWidth > wrapper.clientWidth;
    if (width <= 320) assert(result.wrapperScrolls, say('at 320px the fixture table should be wider than its card'));
    const header = table.querySelector('thead th:last-child').textContent.trim();
    assert(header === 'Vorzeitig endende Protokolldateien', say(`the last header reads ${JSON.stringify(header)}`));
    const missing = [...table.querySelectorAll('tbody td:nth-child(3)')].map(cell => cell.textContent.trim());
    assert(missing.includes('Anzahl offen') && missing.includes('mindestens 12'),
      say(`the fixture lacks an „Anzahl offen“ or „mindestens 12“ cell: ${JSON.stringify(missing)}`));
    return result;
  }

  if (currentOnly) {
    assert(list.classList.contains('week-list-current-only'), 'missing current-only layout class');
    assert(!section.querySelector('.week-delta'), 'current-only panel contains a delta chip');
    assert(!section.querySelector('.week-metric-foot'), 'current-only panel contains a metric footer');
    const metrics = [...section.querySelectorAll('.week-metric')].map(el => [
      el.querySelector('span').textContent.trim(), el.querySelector('strong').textContent.trim(),
    ]);
    assert(JSON.stringify(metrics) === JSON.stringify([
      ['Reden', '2'], ['Tagesordnungspunkte', '1'], ['Redetext (Zeichen)', '200'],
    ]), `current metric values changed: ${JSON.stringify(metrics)}`);
    const shares = [...list.querySelectorAll('.week-row')].map(row => [
      row.querySelector('.week-label').textContent.trim(), row.querySelector('strong').textContent.trim(),
    ]).sort((a, b) => a[0].localeCompare(b[0]));
    assert(JSON.stringify(shares) === JSON.stringify([['AfD', '50,0%'], ['SPD', '50,0%']]),
      `current faction shares changed: ${JSON.stringify(shares)}`);

    const row = list.querySelector('.week-row');
    const label = row.querySelector('.week-label').getBoundingClientRect();
    const bar = row.querySelector('.week-bar');
    const barRect = bar.getBoundingClientRect();
    const columns = getComputedStyle(row).gridTemplateColumns.trim().split(/\s+/).length;
    const expectedColumns = innerWidth <= 460 ? 2 : 3;
    assert(columns === expectedColumns, `${innerWidth}px expected ${expectedColumns} columns, got ${columns}`);
    if (innerWidth <= 460) {
      assert(getComputedStyle(bar).gridColumnEnd === '-1', 'mobile bar must span the full row');
      assert(barRect.top > label.top, 'mobile bar must render below the label and percentage');
      assert(Math.abs(barRect.width - row.getBoundingClientRect().width) < 1, 'mobile bar must span the row width');
    }
    assert(document.documentElement.scrollWidth <= innerWidth, 'page overflows the viewport horizontally');
    return { viewport: innerWidth, columns, barSpansRow: innerWidth <= 460, noOverflow: true };
  }

  assert(!list.classList.contains('week-list-current-only'), 'ordinary comparison got current-only layout');
  assert(section.querySelector('.week-delta'), 'ordinary comparison lost its delta chips');
  const table = document.querySelector('details.spark-table');
  if (table) table.open = true;
  return { comparisonDeltas: section.querySelectorAll('.week-delta').length, sparkTableOpened: Boolean(table), ...pageFit() };
})
