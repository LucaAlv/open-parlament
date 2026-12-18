// Value: protects=the Sitzungen page's Wahlperiode filter agrees with itself in a real browser (button number, live count, cards the reader sees, URL), its list of excluded sittings stays visible and prints, and its figures are readable in light and dark; fails_when=the inline script throws, a hiding rule misses a group, a hand-typed ?wahlperiode= breaks the page, or a colour drops below 4.5:1; why_new=Python tests assert the markup but cannot run the script or compute a style; seam=none; no_claim=browser engines other than Chrome/Chromium
// Page: tests/sittings_browser_fixture.py. One call checks one state of the loaded page; run_bills_browser_check.mjs
// drives page loads, key presses, scripting and emulated media. Options: width, theme, mode (for the messages),
// step ('state' | 'initial' | 'clicks' | 'focus' | 'print' | 'noscript'), press (a button value to click first),
// active (the value that must be in force, '' for "Alle") and search/hash (the expected URL parts, when given).
(function (opts) {
  const CARDS = { '': 6, 21: 3, 20: 2, unbekannt: 1 };
  const where = `${opts.width}px ${opts.theme} ${opts.mode} ${location.href}`;
  const equal = (actual, expected, what) => {
    const a = JSON.stringify(actual), e = JSON.stringify(expected);
    if (a !== e) throw new Error(`${where}: ${what}: expected ${e}, got ${a}`);
  };
  const atLeast = (actual, minimum, what) => {
    if (!(actual >= minimum)) throw new Error(`${where}: ${what}: expected at least ${minimum}, got ${actual}`);
  };
  const root = document.documentElement;
  const buttons = [...document.querySelectorAll('[data-wahlperiode-button]')];
  const groups = [...document.querySelectorAll('[data-wahlperiode]')];
  const cards = [...document.querySelectorAll('[data-wahlperiode] article')];
  const count = document.querySelector('[data-session-count]');
  const excluded = [...document.querySelectorAll('[data-excluded-sitting]')];
  const details = excluded[0]?.closest('details');
  const button = (value) => buttons.find((candidate) => candidate.dataset.wahlperiodeButton === value);
  const text = (element) => element.textContent.replace(/\s+/g, ' ').trim();
  equal(buttons.map((b) => b.dataset.wahlperiodeButton), ['', '21', '20', 'unbekannt'], 'the filter buttons');
  equal(groups.map((g) => g.dataset.wahlperiode), ['21', '20', 'unbekannt'], 'the groups');
  equal(cards.length, CARDS[''], 'cards on the page');
  equal(excluded.map((row) => row.dataset.excludedSitting), ['19/7', '18/20'], 'the excluded sittings');

  // A card in a hidden group still computes to display:block, so ask for what is rendered.
  const visibleCards = () => cards.filter((card) => card.checkVisibility());
  const state = (active) => {
    const seen = visibleCards();
    const name = active || 'Alle';
    equal(seen.length, CARDS[active], `cards the reader sees under "${name}"`);
    equal([...new Set(seen.map((card) => card.closest('[data-wahlperiode]').dataset.wahlperiode))],
      active ? [active] : ['21', '20', 'unbekannt'], `Wahlperioden of the cards under "${name}"`);
    equal(groups.filter((g) => g.querySelector('h3').checkVisibility()).length, active ? 1 : 3, `headings under "${name}"`);
    equal(/\((\d+)\)$/.exec(text(button(active)))?.[1], String(seen.length), `the number on the button "${name}"`);
    equal(text(count), active ? `${seen.length} von ${CARDS['']} Sitzungen mit Dossier` : `${seen.length} Sitzungen mit Dossier`,
      `the count line under "${name}"`);
    equal(buttons.filter((b) => b.getAttribute('aria-pressed') === 'true').map((b) => b.dataset.wahlperiodeButton), [active], 'the pressed button');
    equal(details.checkVisibility() && details.querySelector('summary').checkVisibility(), true, `excluded list visible under "${name}"`);
  };

  // WCAG contrast of a colour on the first opaque background at or above an element.
  const rgba = (value) => {
    const parts = /^rgba?\(([^)]+)\)$/.exec(value)?.[1].split(/[,/\s]+/).filter(Boolean).map(Number);
    if (!parts) throw new Error(`${where}: cannot read the colour ${value}`);
    return parts.length === 3 ? [...parts, 1] : parts;
  };
  const luminance = ([r, g, b]) => [r, g, b].map((channel) => channel / 255)
    .map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
    .reduce((sum, c, i) => sum + c * [0.2126, 0.7152, 0.0722][i], 0);
  const ground = (element) => {
    for (let at = element; at; at = at.parentElement) {
      const colour = rgba(getComputedStyle(at).backgroundColor);
      if (colour[3] === 1) return colour;
    }
    return [255, 255, 255, 1];
  };
  const contrast = (colour, on) => {
    const front = rgba(colour);
    if (front[3] !== 1) throw new Error(`${where}: ${colour} is not opaque, the helper does not blend`);
    const [light, dark] = [luminance(front), luminance(ground(on))].sort((a, b) => b - a);
    return Math.round(((light + 0.05) / (dark + 0.05)) * 100) / 100;
  };
  const textContrast = (element, what) => {
    const ratio = contrast(getComputedStyle(element).color, element);
    atLeast(ratio, 4.5, `contrast of ${what}`);
    return ratio;
  };

  if (opts.press !== undefined) button(opts.press).click();

  if (opts.step === 'noscript') {
    equal(visibleCards().length, CARDS[''], 'cards without JavaScript');
    equal(getComputedStyle(buttons[0].closest('section')).display, 'none', 'display of the filter section without JavaScript');
    equal(root.hasAttribute('data-wahlperiode-filter'), false, 'a filter is in force without JavaScript');
    return { cards: cards.length };
  }
  if (opts.step === 'print') {
    equal(details.open, false, 'the excluded list is open');
    equal(excluded.map((row) => row.checkVisibility() && row.getBoundingClientRect().height > 0), [true, true], 'excluded rows printed while closed');
    equal(getComputedStyle(buttons[0].closest('section')).display, 'none', 'display of the filter section in print');
    equal(visibleCards().length, CARDS[opts.active], 'cards in print');
    return { excluded: excluded.length };
  }

  state(opts.active);
  if (opts.search !== undefined) equal(location.search, opts.search, 'the query string');
  if (opts.hash !== undefined) equal(location.hash, opts.hash, 'the hash');

  if (opts.step === 'focus') {
    const style = getComputedStyle(document.activeElement);
    equal(document.activeElement.dataset.wahlperiodeButton, opts.focused, 'the focused button');
    equal([style.outlineStyle, style.outlineWidth], ['solid', '2px'], 'the focus ring');
    const ring = contrast(style.outlineColor, document.activeElement.parentElement);
    atLeast(ring, 3, 'contrast of the focus ring');
    return { focused: opts.focused, ring };
  }
  if (opts.step === 'clicks') {
    for (const value of ['21', '20', 'unbekannt']) {
      button(value).click(); state(value);
      equal(new URLSearchParams(location.search).getAll('wahlperiode'), [value], 'the URL names the choice');
      textContrast(button(value), `the pressed button "${value}"`);
      button(value).click(); state('');
      equal(location.search, '', 'the URL after pressing the active button again');
    }
    button('20').click(); button('').click(); state('');
    equal(location.search, '', 'the URL after "Alle"');
    return { clicked: 3 };
  }
  if (opts.step === 'initial') {
    equal(root.dataset.theme, opts.theme, 'the theme');
    // The helper on known pairs: #767676 on white is 4.54:1, through a transparent parent.
    const probe = document.createElement('div');
    probe.innerHTML = '<div style="background:#fff"><div style="background:transparent"><b style="color:#767676">x</b></div></div>';
    document.body.append(probe);
    const known = contrast('rgb(118, 118, 118)', probe.querySelector('b'));
    probe.remove();
    equal(known, 4.54, 'the contrast helper on #767676 over white');

    details.open = true;
    const tile = cards[0].querySelector('.metrics div');
    const result = {
      figure: textContrast(tile.querySelector('strong'), 'a tile figure'),
      label: textContrast(tile.querySelector('span'), 'a tile label'),
      pressed: textContrast(button(''), 'the pressed button'),
      unpressed: textContrast(button('21'), 'an unpressed button'),
      outline: contrast(getComputedStyle(button('21')).borderTopColor, button('21').parentElement),
      filterLabel: textContrast(document.getElementById(button('').parentElement.getAttribute('aria-labelledby')), 'the filter label'),
      count: textContrast(count, 'the count line'),
      headingCount: textContrast(groups[0].querySelector('h3 span'), 'the count in a heading'),
      excluded: Math.min(...[details.querySelector('summary'), details.querySelector('p'), ...excluded.flatMap((row) => [...row.children])]
        .map((part) => textContrast(part, `"${text(part).slice(0, 30)}" in the excluded list`))),
    };
    atLeast(result.outline, 3, 'contrast of the button outline');
    buttons.forEach((b) => atLeast(b.getBoundingClientRect().height, 44, `height of the button "${text(b)}"`));
    atLeast(details.querySelector('summary').getBoundingClientRect().height, 44, 'height of the excluded list\'s summary');
    atLeast(opts.width, root.scrollWidth, 'page width (a smaller value is horizontal overflow)');
    details.open = false;
    return result;
  }
  return { active: opts.active, cards: CARDS[opts.active] };
})
