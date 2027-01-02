// Value: protects=a vote's page holds together in a real browser: no line wider than the screen, 44px targets, one coloured card per member, the sheet starting on a phone's first screen where the vote needs no explanation, every name reachable without script; fails_when=the long verdict word breaks anywhere but at its joint, the cards lose their fill in one theme, or a rule pushes the sheet down; why_new=new page, Python tests read markup but not layout; seam=none; no_claim=browser engines other than Chrome/Chromium
// Pages from tests/test_vote_page.py --browser-fixture: 990 inverted, 991 a Beschlussempfehlung
// whose direction no source states, 992 a Gesetzentwurf.
(async function (opts) {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  await document.fonts.ready;
  const box = (element) => element.getBoundingClientRect();
  const one = (selector) => { const found = document.querySelectorAll(selector); assert(found.length === 1, `${selector}: ${found.length} elements, expected 1`); return found[0]; };
  assert(document.documentElement.scrollWidth <= window.innerWidth, `horizontal overflow: ${document.documentElement.scrollWidth} > ${window.innerWidth}`);
  assert(getComputedStyle(document.body).backgroundColor === opts.ground, `the ground is ${getComputedStyle(document.body).backgroundColor}, not ${opts.ground}`);
  for (const id of ['stimmen', 'anders-gestimmt', 'worum-es-geht', 'unterlagen']) one(`#${id}`);

  const verdict = one('.verdict'), size = parseFloat(getComputedStyle(verdict).lineHeight);
  assert(verdict.textContent.replace('\u00ad', '') === opts.verdict, `verdict reads "${verdict.textContent}"`);
  const lines = Math.round(box(verdict).height / size);
  assert(lines <= (window.innerWidth < 600 ? 3 : 1), `the verdict takes ${lines} lines`);
  // It may break at a space or at the joint of "Beschlussempfehlung", never inside a part.
  const word = verdict.firstChild, lineOf = (at) => {
    const range = document.createRange(); range.setStart(word, at); range.setEnd(word, at + 1);
    return Math.round([...range.getClientRects()].at(-1).top);
  };
  for (const part of word.data.matchAll(/[^ \u00ad]+/g)) assert(lineOf(part.index) === lineOf(part.index + part[0].length - 1), `the verdict breaks inside "${part[0]}"`);
  assert(box(one('.slip-part .totals')).top > box(verdict).bottom, 'the counts stand above the verdict');
  // DESIGN.md, Verdict: the evidence below the verdict starts on the first screen.
  if (window.innerWidth === 375 && opts.evidenceFirst) assert(box(one('.slip')).top <= 667, `the sheet starts at ${box(one('.slip')).top}px, below a 667px screen`);

  const cards = [...document.querySelectorAll('.cards i')];
  assert(cards.length === opts.members, `${cards.length} cards for ${opts.members} members`);
  const fills = {};
  for (const card of cards) { const fill = getComputedStyle(card).backgroundColor; (fills[card.className] ||= new Set()).add(fill); assert(box(card).width >= 4 && box(card).height >= 3, `a ${card.className} card of ${box(card).width} by ${box(card).height}px`); }
  assert(fills['v-ja'].size === 1 && fills['v-nein'].size === 1 && [...fills['v-ja']][0] !== [...fills['v-nein']][0], 'Ja and Nein look alike');

  // What a closed group holds has no box, so each is opened as a reader would.
  const groups = [...document.querySelectorAll('.text-lists details')];
  assert(groups.length && groups.every((group) => !group.open), 'the text lists are missing or open');
  for (const group of groups) { group.querySelector('summary').click(); assert(group.open, 'a text list does not open'); }
  const names = [...document.querySelectorAll('.text-lists dd')].filter((name) => box(name).height > 0);
  assert(names.length === opts.members, `${names.length} names for ${opts.members} members`);
  const said = [...document.querySelectorAll('.text-lists dt')].some((term) => term.textContent.includes('(hier: gegen den Antrag)'));
  assert(said === Boolean(opts.inverted), `the text lists ${said ? 'say' : 'do not say'} what a Ja meant`);
  const targets = [...document.querySelectorAll('main a, main summary')];
  const small = targets.filter((item) => item.getClientRects().length && box(item).height < 43.95);
  assert(!small.length, `targets under 44px: ${small.map((item) => item.textContent).join(', ')}`);
  const linked = [...document.querySelectorAll('.names dd a')].map(box);
  assert(linked.length, 'no name links its person');
  for (let i = 1; i < linked.length; i += 1) assert(linked[i].top >= linked[i - 1].bottom - 0.5 || linked[i].left >= linked[i - 1].right || linked[i].bottom <= linked[i - 1].top, 'two names share a target');
  assert(document.documentElement.scrollWidth <= window.innerWidth, 'an open text list is wider than the screen');
  return { lines, cards: cards.length, names: names.length, totals: Math.round(box(document.querySelector('.totals')).top) };
})
