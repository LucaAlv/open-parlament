// Value: protects=the long text pages (bundestag.html, impressum.html, datenschutz.html) read on a phone and on paper: no sideways scroll with long addresses, the text column, 44px targets that do not overlap where the Rechtsgrundlage line wraps, bullets where a list is a list, no hyphen a browser adds to an address or a domain, and a contents list that leads to its section; fails_when=a rule of the text pages in site.css is lost or a page stops linking it; why_new=no browser check covered these pages; seam=none; no_claim=browser engines other than Chrome/Chromium, or the wording
// Pages: tests/text_pages_browser_fixture.py. tests/run_bills_browser_check.mjs sets the viewport, the colour scheme and the emulated media.
(async function ({ ground, print = false }) {
  const assert = (condition, message) => { if (!condition) throw new Error(`${location.pathname} at ${innerWidth}px: ${message}`); };
  const all = (selector, root = document) => [...root.querySelectorAll(selector)];
  const style = (element) => getComputedStyle(element);
  await document.fonts.ready;
  assert(document.styleSheets.length === 1 && !document.querySelector('style, [style]'), 'the page does not rest on the shared stylesheet alone');
  assert(document.documentElement.scrollWidth <= innerWidth, `it scrolls sideways (${document.documentElement.scrollWidth})`);
  assert(style(document.body).backgroundColor === ground, `the ground is ${style(document.body).backgroundColor}, not ${ground}`);

  const sections = all('main > section');
  assert(sections.length >= 4, `only ${sections.length} sections`);
  for (const section of sections) {
    const [heading, text] = section.children;
    assert(text.getBoundingClientRect().top - heading.getBoundingClientRect().bottom < section.getBoundingClientRect().top - section.previousElementSibling.getBoundingClientRect().bottom,
      `"${heading.textContent}" does not stand closer to its text than to the section before`);
    assert(style(text).hyphens === 'manual', `the browser hyphenates "${heading.textContent}"`);
    if (print) assert(style(heading).breakAfter === 'avoid', `"${heading.textContent}" may end a printed page without its text`);
  }

  // The column. "ch" is the zero of the paragraph's own font.
  for (const item of all('.lead, .prose, .basis')) {
    const probe = document.createElement('span');
    probe.style.cssText = 'position:absolute;width:68ch';
    document.body.append(probe);
    const limit = probe.getBoundingClientRect().width;
    probe.remove();
    assert(item.getBoundingClientRect().width <= limit + 0.6, `text is wider than 68ch: ${item.textContent.slice(0, 60)}`);
  }

  // Every link alone in its place is a 44px target. Links inside a sentence are none.
  const targets = all('.brand, .theme, nav a, .contents a, .basis a, .prose a[href^="mailto:"]');
  // An address that wraps has one box per line; each is as high as a target.
  const boxes = targets.flatMap((item) => [...item.getClientRects()].map((box) => ({ item, box })));
  for (const { item, box } of boxes) assert(box.height >= 43.95, `a target is ${box.height}px high: ${item.textContent}`);
  for (const line of all('.basis, .contents')) {
    const own = boxes.filter(({ item }) => line.contains(item)).map(({ box }) => box);
    own.forEach((a, index) => own.slice(index + 1).forEach((b) => assert(
      a.right <= b.left + 0.5 || b.right <= a.left + 0.5 || a.bottom <= b.top + 0.5 || b.bottom <= a.top + 0.5, `two targets overlap in "${line.textContent.slice(0, 60)}"`)));
  }

  for (const list of all('main ul')) {
    const bullets = list.matches('.contents') ? 'none' : 'disc';
    assert(style(list).listStyleType === bullets, `a list shows ${style(list).listStyleType}, not ${bullets}: ${list.textContent.slice(0, 60)}`);
  }
  for (const name of all('.product')) assert(name.getClientRects().length === 1, 'the product name breaks at its hyphen');

  const listed = all('.contents a');
  for (const link of listed) {
    link.click();
    await new Promise(requestAnimationFrame);
    const target = document.querySelector(link.hash);
    assert(location.hash === link.hash && target === sections[listed.indexOf(link)], `"${link.textContent}" does not lead to its section`);
    const top = target.getBoundingClientRect().top, atEnd = Math.ceil(scrollY + innerHeight) >= document.documentElement.scrollHeight - 1;
    assert(Math.abs(top) < 2 || (atEnd && top > 0 && top < innerHeight), `"${link.textContent}" leaves its section ${Math.round(top)}px from the top`);
  }
  return { sections: sections.length, targets: targets.length, contents: listed.length };
})
