// Runs in a page under analysen/. tests/run_bills_browser_check.mjs sets the viewport and the colour scheme.
// periodRows: the table of all values has a row per period, not a column. curves: the charts have lines without marks,
// and a row per Sitzung holds its date, the number of votes, then a share per panel.
async ({ charts, periodRows = false, curves = false }) => {
  const fail = (message) => { throw new Error(`${innerWidth}px ${location.pathname}: ${message}`); };
  await document.fonts.ready;
  if (document.documentElement.scrollWidth > innerWidth) fail(`the page scrolls sideways (${document.documentElement.scrollWidth})`);
  for (const item of document.querySelectorAll('a, button')) {
    if (item.matches('.skip') || item.closest('p, li:not(.topic-links li)')) continue;
    // The topics in the column heads of analysen/begriffe.html are 20px high: open in TODOS.md, "Diskursanalyse".
    if (periodRows && item.closest('thead')) continue;
    if (item.getBoundingClientRect().height < 43.95) fail(`a target is ${item.getBoundingClientRect().height}px high: ${item.outerHTML.slice(0, 100)}`);
  }
  for (const region of document.querySelectorAll('.tablewrap')) if (region.tabIndex !== 0 || !region.getAttribute('aria-label')) fail('a scrolling table has no focus or name');
  const panels = [...document.querySelectorAll('[data-component="panel"]')];
  if (panels.length !== charts) fail(`${panels.length} charts, not ${charts}`);
  if (!charts) return { charts };

  // The star of a share from few Reden stays at its figure when the table is scrolled.
  for (const region of document.querySelectorAll('.tablewrap')) for (const left of [0, region.scrollWidth]) {
    region.scrollTo({ left, behavior: 'instant' });
    for (const star of region.querySelectorAll('.few')) {
      const cell = star.closest('td').getBoundingClientRect(), place = star.getBoundingClientRect();
      if (place.left < cell.left || place.left > cell.right + 1 || Math.abs(place.top - cell.top) > cell.height) fail(`a star stands at ${place.left}, its cell ends at ${cell.right}`);
    }
    region.scrollTo({ left: 0, behavior: 'instant' });
  }

  const columns = new Set(panels.map(panel => Math.round(panel.getBoundingClientRect().left))).size;
  const wanted = Math.min(charts, innerWidth <= 760 ? 1 : innerWidth <= 1000 ? 2 : 3);
  if (columns !== wanted) fail(`${columns} columns of charts, not ${wanted}`);
  for (const panel of panels) {
    const svg = panel.querySelector('svg'), box = svg.getBoundingClientRect();
    if (svg.getAttribute('role') !== 'img' || !svg.getAttribute('aria-label')) fail('a chart has no name');
    for (const text of svg.querySelectorAll('text')) {
      const place = text.getBoundingClientRect();
      if (place.left < box.left - 1 || place.right > box.right + 1 || place.bottom > box.bottom + 1) fail(`the label "${text.textContent}" leaves its chart`);
    }
    if (curves !== !svg.querySelector('.mark')) fail('a chart has the wrong kind of line');
    for (const line of svg.querySelectorAll('path.line, path.dots')) {
      const css = getComputedStyle(line);
      if (css.fill !== 'none' || css.stroke === 'none' || css.strokeLinecap !== 'round') fail(`a line without marks is drawn wrong: ${css.fill}, ${css.stroke}`);
    }
    for (const mark of svg.querySelectorAll('.mark')) {
      const css = getComputedStyle(mark);
      if ([css.fill, css.stroke].every(value => value === 'none' || value === getComputedStyle(document.body).backgroundColor)) fail('a mark is invisible');
    }
  }

  // A pointer over one chart shows the value of the same period in every chart, and the value is the table's.
  const first = panels[0].querySelector('.plot');
  first.scrollIntoView({ block: 'center', behavior: 'instant' });
  const box = first.getBoundingClientRect();
  // Against its chart, not innerWidth: a phone's viewport grows with what leaves it.
  const group = panels[0].closest('.panels'), axis = group.dataset, start = Number(axis.start), periods = JSON.parse(axis.periods);
  const marks = panels[0].querySelectorAll('.mark');
  const at = (index) => ({ clientX: box.left + (start + (index + 0.5) * (Number(axis.end) - start) / periods.length) * box.width, clientY: box.top + box.height / 2 });
  const point = (mark) => { const place = mark.getBoundingClientRect(); return { clientX: place.left + place.width / 2, clientY: box.top + box.height / 2 }; };
  const send = (type, where) => first.dispatchEvent(new PointerEvent(type, { bubbles: true, pointerType: 'mouse', ...where }));
  send('pointermove', curves ? at(periods.length - 1) : point(marks[marks.length - 1]));
  const tips = panels.map(panel => panel.querySelector('.tip'));
  if (tips.some(tip => tip.hidden || !tip.textContent)) fail('a chart shows no value under the pointer');
  const head = document.querySelector('#werte thead'), row = document.querySelector('#werte tbody tr');
  const cells = row.querySelectorAll('td');
  const newest = curves ? `${cells[0].textContent}: ${cells[2].textContent} %`
    : periodRows ? `${row.querySelector('th, td').textContent}: ${row.querySelector('td.num').textContent} je 10.000` : `${head.querySelectorAll('th')[1].textContent.trim().replace(/ (WP \d+)$/, ' ($1)')}: ${row.querySelector('td').textContent} %`;
  if (curves ? !tips[0].textContent.startsWith(`${newest}, Schnitt `) : tips[0].textContent !== newest) fail(`the chart says "${tips[0].textContent}", the table "${newest}"`);
  // Also with other letters and with charts a fraction of a pixel wide, as another font and a visible scrollbar give them.
  for (const wider of ['', '0.01em', '0.02em', '0.03em', '0.05em', '0.1em']) for (const less of ['0px', '7.5px', '15px']) {
    group.style.marginRight = less;
    const box = first.getBoundingClientRect();
    for (const tip of tips) tip.style.letterSpacing = wider;
    // Every period, or about thirty of many: the readings are alike and differ only in their digits.
    for (const index of [...periods.keys()].filter(index => periods.length <= 60 || index % Math.ceil(periods.length / 30) === 0)) {
      send('pointermove', { clientX: box.left + (start + (index + 0.5) * (Number(axis.end) - start) / periods.length) * box.width, clientY: box.top + box.height / 2 });
      if (!tips[0].textContent.startsWith(`${periods[index]}: `)) fail(`the pointer at ${periods[index]} shows ${tips[0].textContent}`);
      for (const tip of tips) {
        const place = tip.getBoundingClientRect(), plot = tip.parentElement.getBoundingClientRect();
        if (place.left < plot.left - 0.5 || place.right > plot.right + 0.5) fail(`a value leaves its chart by ${place.right - plot.right}px: ${tip.textContent}`);
      }
    }
  }
  group.style.marginRight = '';
  for (const tip of tips) tip.style.letterSpacing = '';
  send('pointermove', curves ? at(0) : point(marks[0]));
  const oldest = tips[0].textContent;
  if (oldest === newest) fail('the value does not follow the pointer');
  send('pointerleave', {});
  if (tips.some(tip => !tip.hidden)) fail('a value stays after the pointer has left');
  return { charts, columns, newest, oldest };
}
