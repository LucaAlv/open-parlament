// Value: protects=a Personenseite on a phone, a desktop and on paper, light and dark: the shared stylesheet alone, no sideways scroll, titles cut after four lines, one group open per list on screen and every row on paper, the figures lead to their sections, the line of an open group stays in view, covers no focused link and keeps the place when it is closed there, each Stimme in its own colour with its word, and 44px targets; fails_when=a rule of the person pages in site.css is lost, a long name or title widens the page, or a printed page loses the closed groups; why_new=no browser check covered these pages; seam=none; no_claim=browser engines other than Chrome/Chromium, or the wording
// Page: DETAIL in tests/abgeordnete_browser_fixture.py. tests/run_bills_browser_check.mjs sets the viewport, the colour scheme and the emulated media.
(async function ({ ground, print = false }) {
  const assert = (condition, message) => { if (!condition) throw new Error(`${location.pathname} at ${innerWidth}px: ${message}`); };
  const all = (selector, root = document) => [...root.querySelectorAll(selector)];
  const style = (element) => getComputedStyle(element);
  const seen = (element) => element.checkVisibility({ contentVisibilityAuto: true });
  await document.fonts.ready;
  assert(document.styleSheets.length === 1 && !document.querySelector('style, [style]'), 'the page does not rest on the shared stylesheet alone');
  assert(document.documentElement.scrollWidth <= innerWidth, `it scrolls sideways (${document.documentElement.scrollWidth})`);
  assert(style(document.body).backgroundColor === ground, `the ground is ${style(document.body).backgroundColor}, not ${ground}`);

  for (const id of ['reden', 'abstimmungen']) {
    const groups = all(`#${id} > details`);
    assert(groups.length === 2 && groups[0].open && !groups[1].open, `#${id} does not start with its first of two groups open`);
    const rows = groups.map((group) => all('.vrow', group).filter(seen).length);
    assert(rows[0] > 0 && (print ? rows[1] > 0 : rows[1] === 0), `#${id} shows ${rows} rows ${print ? 'on paper' : 'on screen'}`);
  }
  for (const item of all('.official.clamp').filter(seen)) {
    const lines = item.getBoundingClientRect().height / parseFloat(style(item).lineHeight);
    assert(lines < 4.2, `a title takes ${lines.toFixed(1)} lines`);
  }
  assert(all('.official.clamp').some((item) => item.scrollHeight > item.clientHeight + 1), 'the fixture holds no title of more than four lines');

  const links = all('.figures a');
  assert(links.length === 3, `${links.length} figures lead to a section, not 3`);
  for (const link of links) assert(document.querySelector(link.hash), `"${link.textContent}" leads nowhere`);
  all('details').forEach((group) => { group.open = true; });
  const casts = new Map(all('.cast').map((cast) => [cast.textContent, style(cast.querySelector('i')).backgroundColor]));
  assert(['Ja', 'Nein (hier: für den Antrag)', 'Enthaltung', 'nicht abgegeben'].every((word) => casts.has(word)), `the Stimmen read ${[...casts.keys()]}`);
  assert(new Set(casts.values()).size === 4, `the four Stimmen share a colour: ${[...casts.values()]}`);

  const targets = all('.back a, .figures a, .vrow-title a, .onward a, summary');
  assert(targets.length > 8, `only ${targets.length} targets`);
  for (const item of targets) assert(item.getBoundingClientRect().height >= 43.95, `a target is ${item.getBoundingClientRect().height}px high: ${item.textContent.slice(0, 50)}`);
  if (!print) {
    // The line of an open group stays in view over its rows. Closing it there leaves the reader at that group.
    const group = all('details.fold').find((item) => item.querySelector(':scope > .rows')), line = group.querySelector('summary');
    document.body.style.paddingBottom = '3000px';
    scrollTo(0, scrollY + group.getBoundingClientRect().top + 60);
    assert(Math.abs(line.getBoundingClientRect().top) < 1, `the line of an open group stands at ${line.getBoundingClientRect().top}px, not at the top`);
    // A link focused under that line comes out from behind it: Shift+Tab up a long list ends there.
    const covered = [...group.querySelectorAll('.vrow-title a')].at(-1);
    scrollTo(0, scrollY + covered.getBoundingClientRect().top - 2);
    covered.focus();
    assert(covered.getBoundingClientRect().top >= line.getBoundingClientRect().bottom, `a focused link stands at ${covered.getBoundingClientRect().top}px, behind the line that ends at ${line.getBoundingClientRect().bottom}px`);
    scrollTo(0, scrollY + group.getBoundingClientRect().top + 60);
    line.click();
    await new Promise((resolve) => setTimeout(resolve, 100));
    assert(!group.open && Math.abs(group.getBoundingClientRect().top) < 2, `the closed group stands at ${group.getBoundingClientRect().top}px`);
    group.open = true; document.body.style.paddingBottom = ''; scrollTo(0, 0);
  }
  const right = Math.max(...all('main *').map((item) => item.getBoundingClientRect().right));
  assert(right <= innerWidth + 0.5, `something ends at ${right}px`);
  return { targets: targets.length, stimmen: casts.size };
})
