// Value: protects=Aktuell at 1440, 768, 375 and 320 px, for a full week, one without a week to compare with, a week of cut files and an empty store: no part is wider than the page, the newest vote and the title of the largest Tagesordnungspunkt stand on the first screen of a 375 x 812 phone, the comparison has two columns from 1000 px and one below, a title is a target of at least 44 px, and every line of a share is as long as its figure; fails_when=a long title, table or share line widens the page, a new block pushes the largest topic below the fold, or the lines stop following the figures; why_new=Python tests see markup, not layout; seam=none; no_claim=browser engines other than Chrome/Chromium
(async function ({ state, width, height }) {
  const assert = (condition, message) => { if (!condition) throw new Error(`${state}, ${width}px: ${message}`); };
  await document.fonts.ready;
  const doc = document.documentElement;
  const box = (node) => node.getBoundingClientRect();
  assert(doc.clientWidth <= width && doc.scrollWidth <= doc.clientWidth, `the page is ${doc.scrollWidth}px wide`);
  const wide = [...document.querySelectorAll('main *')].filter((node) => box(node).right > doc.clientWidth + 1 && !node.closest('[tabindex="0"]'));
  assert(wide.length === 0, `wider than the page: ${wide.slice(0, 3).map((node) => node.outerHTML.slice(0, 80))}`);
  if (state === 'empty') {
    assert(document.querySelector('[data-component="gap"]') && !document.querySelector('#themen'), 'the empty store shows no gap');
    return { overflow: false };
  }
  const topics = [...document.querySelectorAll('#themen .vrow')];
  assert(topics.length > 0, 'no Tagesordnungspunkt');
  const first = topics[0].querySelector('h3 a');
  if (state === 'full' && width === 375) {
    assert(box(document.querySelector('.vote-lead')).bottom <= height, 'the newest vote is not on the first screen');
    assert(box(first).bottom <= height, `the largest topic's title ends at ${box(first).bottom}px`);
  }
  const low = [...document.querySelectorAll('#themen h3 a, .vote-lead-title a')].filter((link) => box(link).height < 44);
  assert(low.length === 0, `a title under 44px: ${low.map((link) => `${link.textContent} ${box(link).height}`)}`);
  const pair = document.querySelector('.pair');
  const columns = getComputedStyle(pair).gridTemplateColumns.trim().split(/\s+/).length;
  assert(columns === (width >= 1000 ? 2 : 1), `${columns} columns`);
  const lines = [...document.querySelectorAll('.share-line i')];
  assert(lines.length > 0, 'no share line');
  for (const line of lines) {
    const style = getComputedStyle(line), share = style.getPropertyValue('--n') / style.getPropertyValue('--of');
    const drawn = box(line).width / box(line.parentElement).width;
    assert(Math.abs(drawn - share) < 0.02, `a line of ${share} is drawn as ${drawn}`);
  }
  return { topicTitleEnds: Math.round(box(first).bottom), columns, lines: lines.length };
})
