// Value: protects=a Dossier on a phone, a desktop and on paper, light and dark: no sideways scroll, targets of 44px, a closed Rede that opens, four Drucksachen in a row of a phone, paper that shows what was open; fails_when=a long name, number or heading widens the page, a row loses its height, a closed Rede prints or cannot be opened; why_new=only string tests read this page; seam=the built page
// Page: tests/dossier_browser_fixture.py. tests/run_bills_browser_check.mjs sets the viewport, the colour scheme, the media and the address.
// width: the one the runner emulates. innerWidth is no use for it, since Chrome widens it to the content of an overflowing page.
(async function ({ width, ground, print = false, arrived = '' }) {
  const assert = (condition, message) => { if (!condition) throw new Error(`${location.pathname}${location.hash} at ${width}px: ${message}`); };
  const all = (selector, root = document) => [...root.querySelectorAll(selector)];
  const style = (element) => getComputedStyle(element);
  const seen = (element) => element.checkVisibility({ contentVisibilityAuto: true });
  // An opened <details> counts as visible only after the browser has laid the page out again.
  const settled = () => new Promise((resolve) => setTimeout(resolve, 100));
  const fits = (state) => {
    assert(document.documentElement.scrollWidth <= width, `it scrolls sideways ${state} (${document.documentElement.scrollWidth})`);
    const wide = all('main *').filter((item) => seen(item) && item.getBoundingClientRect().right > width + 0.5);
    assert(!wide.length, `${state} ${wide.length} elements stand out to the right, first ${wide[0]?.outerHTML.slice(0, 120)}`);
  };
  await document.fonts.ready;
  if (arrived) {
    // A link to a closed Rede or Beitrag, or to a Beitrag inside a closed Rede.
    await settled();
    const target = document.getElementById(arrived), line = target.querySelector('summary') ?? target, { top } = line.getBoundingClientRect();
    for (let group = target.closest('details'); group; group = group.parentElement.closest('details')) assert(group.open, `${group.id} around #${arrived} is closed`);
    assert(top >= 0 && top < innerHeight - 40, `#${arrived} stands at ${top}px`);
    assert([...target.querySelectorAll('p')].some(seen), `#${arrived} shows no text`);
    return { arrived, top: Math.round(top) };
  }
  assert(document.styleSheets.length === 1 && !document.querySelector('style, [style]:not([style^="--"])'), 'the page does not rest on the shared stylesheet alone');
  assert(style(document.body).backgroundColor === ground, `the ground is ${style(document.body).backgroundColor}, not ${ground}`);
  fits('as loaded');

  const reden = all('details.speech');
  assert(reden.length >= 7 && reden.every((rede) => !rede.open), `${reden.filter((rede) => rede.open).length} of ${reden.length} Reden start open`);
  if (print) {
    assert(reden.every((rede) => !seen(rede.querySelector('p'))), 'a closed Rede prints its text');
    assert(all('.member-group li').length && all('.member-group li').every(seen), 'the Einzelstimmen do not print');
    reden[0].open = true;
    await settled();
    assert(seen(reden[0].querySelector('p')), 'an open Rede does not print');
    fits('on paper');
    return { reden: reden.length };
  }
  const targets = all('main summary, .speaker, .ranking a, .figures a, .to-ranking a, .papers a, .back a, .vote-title a, .alone a').filter(seen);
  assert(targets.length > 40, `only ${targets.length} targets`);
  for (const item of targets) assert(item.getBoundingClientRect().height >= 43.95, `a target is ${item.getBoundingClientRect().height}px high: ${item.textContent.slice(0, 60)}`);

  const papers = all('.papers')[0].children, row = [...papers].filter((item) => item.offsetTop === papers[0].offsetTop).length;
  assert(papers.length === 21 && row >= (width > 1000 ? 8 : width > 360 ? 4 : 3), `${row} of ${papers.length} Drucksachen share a row`);
  for (const title of all('.official.clamp')) assert(title.getBoundingClientRect().height / parseFloat(style(title).lineHeight) < 4.2, 'a subject in the ranking takes more than four lines');

  const first = reden[0];
  first.scrollIntoView();
  first.querySelector('summary').click();
  await settled();
  assert(first.open && seen(first.querySelector('p')), 'a click on the line does not open the Rede');
  first.querySelector('summary').click();
  assert(!first.open, 'a second click does not close it');
  const speaker = document.querySelector('.speaker');
  speaker.click();
  await settled();
  assert(document.getElementById(speaker.hash.slice(1)).open, 'the link of a speaker leaves the Rede closed');
  all('details').forEach((group) => { group.open = true; });
  await settled();
  fits('with everything open');
  return { reden: reden.length, targets: targets.length, papers: row };
})
