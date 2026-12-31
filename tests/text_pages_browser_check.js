// Value: protects=the long text pages (bundestag.html, impressum.html, datenschutz.html, sources.html) read on a phone and on paper: no sideways scroll with long addresses, the text column, 44px targets that do not overlap where the Rechtsgrundlage line wraps, bullets where a list is a list, no hyphen a browser adds to an address or a domain, subsections that stand apart from each other and close to their text, fact lists that stack on a phone, and a contents list and links to a term that lead there; fails_when=a rule of the text pages in site.css is lost or a page stops linking it; why_new=no browser check covered these pages; seam=none; no_claim=browser engines other than Chrome/Chromium, or the wording
// Pages: tests/text_pages_browser_fixture.py. tests/run_bills_browser_check.mjs sets the viewport, the colour scheme and the emulated media.
// width: the one the runner emulates. innerWidth is no use for it, since Chrome widens it to the content of an overflowing page.
(async function ({ width, ground, print = false }) {
  const assert = (condition, message) => { if (!condition) throw new Error(`${location.pathname} at ${width}px: ${message}`); };
  const all = (selector, root = document) => [...root.querySelectorAll(selector)];
  const style = (element) => getComputedStyle(element);
  await document.fonts.ready;
  assert(document.styleSheets.length === 1 && !document.querySelector('style, [style]'), 'the page does not rest on the shared stylesheet alone');
  const { clientWidth, scrollWidth } = document.documentElement;
  assert(clientWidth <= width && scrollWidth <= clientWidth, `it scrolls sideways (${scrollWidth}, shown in ${clientWidth})`);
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

  // Subsections: 24px apart, 8px between heading and text.
  const parts = all('.subtext');
  for (const part of parts) {
    const [heading, text] = part.children, name = `"${heading.textContent}"`;
    const above = part.getBoundingClientRect().top - part.previousElementSibling.getBoundingClientRect().bottom;
    const below = text.getBoundingClientRect().top - heading.getBoundingClientRect().bottom;
    assert(Math.abs(above - 24) < 0.6, `${name} stands ${above}px below what comes before it, not 24px`);
    assert(Math.abs(below - 8) < 0.6, `${name} stands ${below}px above its text, not 8px`);
    assert(style(text).hyphens === 'manual', `the browser hyphenates ${name}`);
    if (print) assert(style(heading).breakAfter === 'avoid', `${name} may end a printed page without its text`);
  }

  // Fact lists: 12px below the paragraph, and up to 760px each label above its text instead of beside it.
  for (const list of all('.text > .facts')) {
    const above = list.getBoundingClientRect().top - list.previousElementSibling.getBoundingClientRect().bottom;
    assert(Math.abs(above - 12) < 0.6, `a fact list stands ${above}px below its paragraph, not 12px`);
    for (const row of list.children) {
      const [label, text] = [...row.children].map((item) => item.getBoundingClientRect());
      assert(width <= 760 ? text.top >= label.bottom - 0.6 : text.left >= label.right, `"${row.firstElementChild.textContent}" does not stand ${width <= 760 ? 'above' : 'beside'} its text`);
    }
  }

  // The column: no block is wider than the measure, and the measure holds about 68 characters. Counted, because
  // "ch" is the zero of the font, which is wider than an average letter.
  const probe = document.createElement('span');
  probe.style.cssText = 'position:absolute;width:var(--measure)';
  document.body.append(probe);
  const measure = probe.getBoundingClientRect().width;
  probe.remove();
  for (const item of all('.lead, .prose, .basis')) {
    assert(item.getBoundingClientRect().width <= measure + 0.6, `text is wider than the measure: ${item.textContent.slice(0, 60)}`);
  }
  const characters = [];
  for (const paragraph of all('.lead, .prose p')) {
    const lines = new Map(), texts = document.createTreeWalker(paragraph, NodeFilter.SHOW_TEXT), range = document.createRange();
    for (let node = texts.nextNode(); node; node = texts.nextNode()) for (let at = 0; at < node.length; at += 1) {
      range.setStart(node, at); range.setEnd(node, at + 1);
      const box = range.getClientRects()[0];
      // Half a line of 17px text apart is another line; a link or <code> in the line sits a few px off.
      if (box) { const line = Math.round((box.top + box.bottom) / 2 / 13.6); lines.set(line, (lines.get(line) || 0) + 1); }
    }
    characters.push(...[...lines.values()].slice(0, -1));
  }
  const typical = characters.sort((a, b) => a - b)[characters.length >> 1];
  assert(typical <= 72, `a line of running text holds ${typical} characters, not about 68`);

  // Every link alone in its place is a 44px target. Links inside a sentence are none.
  const targets = all('.brand, .theme, nav a, .contents a, .basis a, .onward a, .prose a[href^="mailto:"]');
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
  // A link from another page to one term, for every term: at the top, or in sight where the page ends.
  const terms = all('.subtext[id]');
  for (const term of terms) {
    location.hash = term.id;
    await new Promise(requestAnimationFrame);
    const { top, bottom } = term.firstElementChild.getBoundingClientRect(), atEnd = Math.ceil(scrollY + innerHeight) >= document.documentElement.scrollHeight - 1;
    assert(Math.abs(top) < 2 || (atEnd && top > 0 && bottom <= innerHeight), `#${term.id} leaves its heading ${Math.round(top)}px from the top`);
  }
  return { subsections: parts.length, terms: terms.length, sections: sections.length, targets: targets.length, contents: listed.length, characters: typical };
})
