// Value: protects=the start page at 1280, 768, 375 and 320 px: nothing is wider than the page, both doors stand side by side from 761 px and the heading of the second one stands on the first screen of a 375 x 667 phone; fails_when=a longer first door pushes the second below the fold, or the small lines widen the page; why_new=Python tests see markup, not layout; seam=none; no_claim=a vote title of two lines, browser engines other than Chrome/Chromium
(async function ({ state, width, height }) {
  const assert = (condition, message) => { if (!condition) throw new Error(`${state}, ${width}px: ${message}`); };
  await document.fonts.ready;
  const doc = document.documentElement;
  const box = (node) => node.getBoundingClientRect();
  assert(doc.scrollWidth <= doc.clientWidth, `the page is ${doc.scrollWidth}px wide`);
  const [first, second] = [...document.querySelectorAll('.door h2')].map(box);
  assert((first.top === second.top) === (width > 760), `the doors start at ${first.top}px and ${second.top}px`);
  const links = [...document.querySelectorAll('.door h2 a, .door h3 a, .vote-lead-title a')];
  assert(links.every((link) => box(link).height >= 44), 'a link under 44px');
  if (state === 'full' && width === 375) assert(second.top <= 631 && second.top + 36 <= height, `the second door's heading starts at ${second.top}px of ${height}px`);
  const lines = document.querySelectorAll('.spark line').length;
  assert((lines > 0) === (state === 'full'), `${lines} drawn lines`);
  return { second: Math.round(second.top), lines };
})
