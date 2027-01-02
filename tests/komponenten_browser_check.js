// Runs in the page dev/komponenten.html. tests/run_bills_browser_check.mjs sets the viewport, the colour scheme and
// the emulated media, and passes what it expects. Parts are selected by data-component, not by class, where one exists.
async (expected = {}) => {
  const fail = (message) => { throw new Error(`${innerWidth}px: ${message}`); };
  const near = (a, b, tolerance = 0.6) => Math.abs(a - b) <= tolerance;
  const parts = (name, root = document) => [...root.querySelectorAll(`[data-component="${name}"]`)];
  const style = (element) => getComputedStyle(element);
  const example = (heading) => [...document.querySelectorAll('.example')].find(item => item.querySelector('h3').textContent === heading) || fail(`no example "${heading}"`);
  await document.fonts.ready;
  // A link to a closed Rede, Beleg or a Kurzintervention inside a Rede opens all around it and lands in view.
  for (const anchor of ['beispielrede', 'beispielbeitrag', 'beispielintervention']) {
    document.querySelectorAll('details').forEach(item => { item.open = false; });
    scrollTo({ top: 0, behavior: 'instant' });
    location.hash = anchor;
    await new Promise(done => setTimeout(done, 250));
    const target = document.getElementById(anchor), top = target.getBoundingClientRect().top;
    if (!target.closest('details').open || target.getBoundingClientRect().height < 44) fail(`#${anchor} stays closed`);
    if (top < -1 || top > innerHeight - 44) fail(`#${anchor} lands at ${top}px`);
  }
  history.replaceState(null, '', location.pathname);
  document.querySelectorAll('details').forEach(item => { item.open = true; });
  // The unfolding slip is clipped, for hits too, until its 150ms are over.
  await Promise.all(document.getAnimations().map(item => item.finished));
  const result = {};

  if (document.documentElement.scrollWidth > innerWidth) {
    const wide = [...document.querySelectorAll('body *')].filter(item => item.getBoundingClientRect().right > innerWidth + 0.5 && !item.closest('[data-component="table-region"]'));
    fail(`the page scrolls sideways (${document.documentElement.scrollWidth}): ${wide.slice(0, 3).map(item => item.outerHTML.slice(0, 90)).join(' | ')}`);
  }
  if ((window.__errors || []).length) fail(`script errors: ${window.__errors.join('; ')}`);

  const loaded = [...document.fonts].filter(face => face.status === 'loaded').map(face => face.family.replaceAll('"', ''));
  for (const family of ['D-DIN Condensed', 'Atkinson Hyperlegible Next', 'Atkinson Hyperlegible Mono']) if (!loaded.includes(family)) fail(`${family} did not load; loaded: ${loaded}`);

  // Every control and every link alone on its line is a 44px target that its own centre hits. Nobody taps paper: there the height is free.
  const targets = [...document.querySelectorAll('a, button, select, input, summary')].filter(item => !item.matches('.skip, [disabled]'));
  for (const item of targets) {
    item.scrollIntoView({ block: 'center', inline: 'center', behavior: 'instant' });
    const box = item.getBoundingClientRect();
    const name = item.outerHTML.slice(0, 100);
    if (expected.media !== 'print' && box.height < 43.95) fail(`a target is ${box.height}px high: ${name}`);
    const hit = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2);
    if (!hit || !(item === hit || item.contains(hit))) fail(`the centre of a target hits ${hit?.outerHTML.slice(0, 80)}: ${name}`);
  }
  result.targets = targets.length;
  scrollTo({ top: 0, behavior: 'instant' });

  const rows = (links) => new Set(links.map(link => Math.round(link.getBoundingClientRect().top))).size;
  const nav = [...document.querySelectorAll('.site-nav a')];
  result.navRows = rows(nav);
  if (expected.navRows && result.navRows !== expected.navRows) fail(`seven links take ${result.navRows} rows, not ${expected.navRows}`);
  // Windows takes 17px of the page for a scrollbar and Linux 15px, where macOS lays it over the content. A row that
  // must be one row also fits with what this browser's scrollbar leaves of those 17px taken away.
  if (expected.navRows === 1) {
    const allowance = 17 - (innerWidth - document.documentElement.clientWidth);
    const row = nav.at(-1).getBoundingClientRect().right - nav[0].getBoundingClientRect().left;
    result.navSpare = Math.floor(document.querySelector('.site-nav').getBoundingClientRect().width - row - allowance);
    if (result.navSpare < 0) fail(`seven links need ${-result.navSpare}px more than one row has beside a 17px scrollbar`);
  }
  const analysen = nav.find(link => link.textContent === 'Analysen');
  analysen.style.display = 'none';
  result.navRowsWithSix = rows(nav.filter(link => link !== analysen));
  analysen.style.display = '';

  // Widths. tests/text_pages_browser_check.js counts how many characters the measure holds.
  for (const item of parts('prose')) {
    const probe = document.createElement('span');
    probe.style.cssText = 'position:absolute;width:var(--measure)';
    item.append(probe);
    const limit = probe.getBoundingClientRect().width;
    probe.remove();
    if (item.getBoundingClientRect().width > limit + 0.6) fail('running text is wider than the measure');
  }
  const main = document.querySelector('main'), box = style(main);
  result.contentWidth = main.clientWidth - parseFloat(box.paddingLeft) - parseFloat(box.paddingRight);
  if (result.contentWidth > 1120) fail(`the content is ${result.contentWidth}px wide`);

  // Strip: in proportion, but one vote of 736 is still 3px.
  const strip = (heading) => [...example(heading).querySelectorAll('.strip > i')].map(item => item.getBoundingClientRect());
  const thin = strip('Streifen, eine Enthaltung unter 736');
  if (!near(thin[2].width, 3) || !(thin[2].height > 10)) fail(`one Enthaltung is ${thin[2].width} by ${thin[2].height}px`);
  if (!near(thin[0].width / thin[1].width, 400 / 335, 0.02)) fail('Ja and Nein are not in proportion');
  const even = strip('Streifen');
  if (!near(even[0].width / even[3].width, 382 / 35, 0.4)) fail('Ja and nicht abgegeben are not in proportion');
  if (!(even[3].height < even[0].height / 2)) fail('"nicht abgegeben" is not a low stub');

  // Marks: a Fraktion's share line has the colour of the bar beside its name, and every mark is filled.
  const share = [...parts('share')].find(item => item.textContent.includes('SPD'));
  const colour = (selector, root) => style(root.querySelector(selector)).backgroundColor;
  if (colour('.share-line i', share) !== colour('.fbar', share)) fail('a Fraktion\'s share line does not take its colour');
  if (colour('.ticks i', parts('tally')[2]) !== colour('.fbar', parts('tally')[2])) fail('ticks do not take the Fraktion\'s colour');
  if (!near(share.querySelector('.share-line i').getBoundingClientRect().width / share.getBoundingClientRect().width, 12 / 62, 0.01)) fail('a share line is not as long as its value');
  const swatches = [...parts('key')[0].querySelectorAll('.swatch')].map(item => style(item).backgroundColor);
  if (new Set(swatches).size !== 4 || swatches.some(value => value === 'rgba(0, 0, 0, 0)')) fail(`the key shows ${swatches}`);

  // Long titles clamp to four lines in a list, and stay whole elsewhere.
  for (const title of document.querySelectorAll('.official')) {
    const lines = Math.round(title.clientHeight / parseFloat(style(title).lineHeight));
    if (title.matches('.clamp') ? lines > 4 : title.scrollHeight > title.clientHeight + 1) fail(`a title takes ${lines} lines or is cut: ${title.className}`);
  }

  // Drucksachen: a linked one is a full target, one without an address is not stretched to one, and four share a row on a phone.
  const papers = parts('papers')[0], first = papers.children[0].getBoundingClientRect().top;
  result.papers = [...papers.children].filter(item => near(item.getBoundingClientRect().top, first)).length;
  if (innerWidth === 375 && result.papers !== 4) fail(`${result.papers} Drucksachen share a row`);

  const wall = parts('wall').reduce((a, b) => (a.querySelectorAll('.cards i').length >= b.querySelectorAll('.cards i').length ? a : b));
  result.wall = { cards: wall.querySelectorAll('.cards i').length, height: Math.round(wall.getBoundingClientRect().height) };

  const time = document.querySelector('time[data-age]');
  if (expected.age !== undefined && time.textContent !== '13.11.2026' + expected.age) fail(`the age reads "${time.textContent}"`);

  if (expected.media === 'forced' || expected.media === 'print') {
    const slip = parts('slip')[0];
    result.slipEdge = expected.media === 'forced' ? style(slip).outlineStyle : style(slip).boxShadow;
    if (result.slipEdge === 'none') fail('a slip has lost its edge');
    const root = style(document.documentElement);
    const token = (name) => { const probe = document.createElement('i'); probe.style.cssText = `forced-color-adjust:none;background:${root.getPropertyValue(name)}`; document.body.append(probe); const value = style(probe).backgroundColor; probe.remove(); return value; };
    for (const [mark, name] of [['.cards .v-ja', '--v-ja'], ['.strip .v-nein', '--v-nein'], ['.swatch.v-abs', '--v-abs'], ['.f-spd .fbar, .fbar', null]]) {
      const item = document.querySelector(mark);
      if (name && style(item).backgroundColor !== token(name)) fail(`${mark} has lost its fill: ${style(item).backgroundColor}`);
      if (style(item).printColorAdjust !== 'exact') fail(`${mark} may be dropped in print`);
    }
    if (expected.media === 'print' && style(document.body).backgroundColor !== 'rgb(255, 255, 255)') fail('print is not light');
  }
  result.motion = style(document.querySelector('.beleg[open] > *:not(summary)')).animationName;
  if ((result.motion === 'none') !== Boolean(expected.reducedMotion)) fail(`the slip's animation is ${result.motion}`);
  return result;
}
