// Value: protects=the Daten page in each of its states reads on a phone and a desktop: no sideways scroll with checksums, file names and an open recipe, 44px targets, one filled control where there is a stable release, the releases side by side from 761px and below each other under it, a citation that wraps, SQL that scrolls in itself; fails_when=a rule of the releases, the code or the changes in site.css is lost; why_new=the page moved to the shared layer; seam=none; no_claim=browser engines other than Chrome/Chromium, or the wording
// Pages: tests/test_daten_page.py --browser-fixture. tests/run_bills_browser_check.mjs sets the viewport and the colour scheme.
(async function ({ width, ground, primary, releases }) {
  const assert = (condition, message) => { if (!condition) throw new Error(`${location.pathname} at ${width}px: ${message}`); };
  const all = (selector, root = document) => [...root.querySelectorAll(selector)];
  const box = (element) => element.getBoundingClientRect();
  await document.fonts.ready;
  assert(document.styleSheets.length === 1 && !document.querySelector('style, [style]'), 'the page does not rest on the shared stylesheet alone');
  assert(getComputedStyle(document.body).backgroundColor === ground, `the ground is ${getComputedStyle(document.body).backgroundColor}, not ${ground}`);
  const closed = all('details.fold');
  assert(closed.every((fold) => !fold.open), 'a recipe stands open');
  all('details').forEach((details) => { details.open = true; });
  await new Promise(requestAnimationFrame);
  const { clientWidth, scrollWidth } = document.documentElement;
  assert(clientWidth <= width && scrollWidth <= clientWidth, `it scrolls sideways (${scrollWidth}, shown in ${clientWidth})`);

  assert(all('.ctl.primary').length === primary, `${all('.ctl.primary').length} filled controls, not ${primary}`);
  const shown = all('.release');
  assert(shown.length === releases, `${shown.length} releases, not ${releases}`);
  if (releases) {
    assert(!primary || shown[0].querySelector('.ctl.primary'), 'the filled control is not on the first release');
    const [first, second] = [...document.querySelector('.releases').children].map(box);
    assert(width <= 760 ? second.top >= first.bottom : Math.abs(second.top - first.top) < 1 && second.left >= first.right, 'the two releases do not stand as the width asks');
  }
  const targets = all('.ctl, .fold > summary, .files a, .relog > li > div > p:last-child > a, #schema li > a').filter((item) => item.checkVisibility() && (!item.matches('#schema li > a') || item.parentElement.textContent === item.textContent));
  for (const target of targets) assert(box(target).height >= 43.95, `a target is ${box(target).height}px high: ${target.textContent.slice(0, 50)}`);
  for (const text of all('.cite-text')) assert(text.scrollWidth <= text.clientWidth && text.scrollHeight <= text.clientHeight + 1, 'the citation scrolls');
  const sql = all('pre.code');
  for (const block of sql) {
    assert(block.tabIndex === 0 && block.getAttribute('aria-label'), 'a code block cannot be reached or has no name');
    assert(getComputedStyle(block).borderLeftWidth === '0px', 'a code block stands in a box, not between hairlines');
    assert(box(block).height <= 24 * 16 + 1, `a code block is ${box(block).height}px high`);
  }
  assert(all('.relog .bullets').every((list) => getComputedStyle(list).listStyleType === 'disc'), 'the corrections of a release run together');
  assert(all('[data-copy-button]').every((button) => !button.hidden), 'a copy button stays hidden');
  // Nothing touches what stands before it: the blocks of the page and of a recipe keep a gap.
  for (const parent of [document.querySelector('main'), ...closed]) {
    const parts = [...parent.children].filter((item) => !item.matches('summary') && item.checkVisibility() && box(item).height > 0);
    parts.slice(1).forEach((item, index) => assert(box(item).top - box(parts[index]).bottom >= 3.5, `no gap before ${item.tagName} ${item.className} in ${parent.id || 'main'}: ${item.textContent.slice(0, 40)}`));
  }
  return { releases: shown.length, targets: targets.length, recipes: closed.length, code: sql.length, scrollingCode: sql.filter((block) => block.scrollHeight > block.clientHeight).length };
})
