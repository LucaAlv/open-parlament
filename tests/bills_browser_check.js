// Value: protects=same-URL speech clicks honor inherited base targets; fails_when=the click handler ignores <base target>; why_new=anchor target tests do not exercise the inherited target branch; seam=none; no_claim=browser behavior outside Chrome/Chromium
(async function ({ initial = null, print = false } = {}) {
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const tick = () => new Promise(resolve => requestAnimationFrame(() => setTimeout(resolve, 0)));
  if (document.querySelector('details#speech-4-ID0')) {
    const first = document.getElementById('speech-4-ID0');
    const second = document.getElementById('speech-4-ID1');
    const keyboardLink = document.querySelector('[data-speech-keyboard-check]');
    if (keyboardLink) {
      assert(first.open && location.href === keyboardLink.href,
        'real keyboard Enter must reopen speech without changing the fragment');
      return { keyboardEnter: 'passed' };
    }
    assert(location.hash === '#speech-4-ID0' && first.open && !second.open,
      'initial speech fragment must open only its card');
    const link = document.createElement('a');
    link.href = location.href;
    link.innerHTML = '<span>Repeat speech link</span>';
    first.before(link);
    first.querySelector('summary').click(); await tick();
    assert(!first.open, 'speech must close before repeated activation');
    const originalUrl = location.href;
    let prevented;
    const observe = event => { prevented = event.defaultPrevented; };
    window.addEventListener('click', observe);
    link.firstElementChild.click(); await tick();
    window.removeEventListener('click', observe);
    assert(first.open && location.href === originalUrl && prevented === false,
      'nested same-URL click must reopen speech while preserving native navigation');
    assert(Math.abs(first.getBoundingClientRect().top) < innerHeight,
      'reopened speech must scroll into view');

    for (const hash of ['#speech-4-ID1', '#%E0%A4%A', '#speech-missing', '#top-4']) {
      first.open = false; second.open = false;
      link.href = hash; link.click(); await tick();
      assert(!first.open && second.open === (hash === '#speech-4-ID1'),
        'changed, malformed, missing or non-speech fragment revealed the wrong card: ' + hash);
      const before = [...document.querySelectorAll('details[open]')];
      link.click(); await tick();
      assert([...document.querySelectorAll('details[open]')].every(el => before.includes(el)),
        'repeated invalid fragment opened an unrelated disclosure');
    }
    link.href = '#speech-4-ID0'; link.click(); await tick();
    first.open = false;
    // Observe default handling after the runtime, then suppress navigation in this test only.
    const suppress = event => { prevented = event.defaultPrevented; event.preventDefault(); };
    window.addEventListener('click', suppress);
    const unchanged = location.href;
    for (const options of [{ ctrlKey: true }, { metaKey: true }, { shiftKey: true }, { altKey: true }, { button: 1 }]) {
      prevented = undefined;
      link.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, ...options }));
      assert(!first.open && prevented === false, 'modified/non-primary click must keep native handling');
    }
    for (const [attribute, value] of [['download', 'speech.html'], ['target', '_blank'], ['target', 'other-frame']]) {
      link.setAttribute(attribute, value); link.click();
      assert(!first.open && prevented === false, attribute + ' link must keep native handling');
      link.removeAttribute(attribute);
    }
    const base = document.createElement('base'); base.target = '_blank'; document.head.append(base);
    link.click();
    assert(!first.open && prevented === false, 'inherited base target must keep native handling');
    base.remove();
    const cancel = event => event.preventDefault();
    document.addEventListener('click', cancel);
    link.click();
    document.removeEventListener('click', cancel);
    assert(!first.open && prevented === true, 'canceled click must not reopen speech');
    for (const href of [unchanged.replace(location.origin, 'https://example.org'),
      unchanged.replace(location.pathname, '/another.html'), unchanged.replace('#', '?different=1#'), '#top-4']) {
      link.href = href; link.click();
      assert(!first.open && prevented === false, 'unrelated resolved URL must keep native handling: ' + href);
    }
    window.removeEventListener('click', suppress);
    assert(location.href === unchanged, 'test navigation suppression failed');
    link.href = unchanged;
    link.dataset.speechKeyboardCheck = '';
    link.focus();
    assert(document.activeElement === link && !first.open, 'ready for real keyboard Enter activation');
    // Use the browser driver's Enter key, then run this check again to verify the result.
    return { speechChecks: 'passed', keyboardEnter: 'pending on focused Repeat speech link' };
  }
  const shows = element => element.checkVisibility() && element.getBoundingClientRect().height > 0;
  const tall = (element, what) => assert(element.getBoundingClientRect().height >= 43.5, `${what} is ${element.getBoundingClientRect().height}px high, below 44px`);
  assert(document.documentElement.scrollWidth <= innerWidth, 'the page overflows the viewport');
  const root = document.querySelector('[data-bills]');
  if (!root) {
    assert(document.querySelectorAll('main').length === 1, 'the page must have one reading landmark');
    assert([...document.querySelectorAll('main section[id]')].map(s => s.id).join(',') === 'verlauf,plenarstellen,redner,abstimmungen,dokumente,quellen', 'the order of the sections changed');
    if (print) {
      const hidden = [...document.querySelectorAll('#verlauf .steps li, #redner li, #redner tr, #dokumente li, #dokumente tbody tr')].filter(row => !shows(row));
      assert(!hidden.length, `${hidden.length} rows are not printed: ${hidden[0]?.textContent.slice(0, 60)}`);
      return { printed: document.querySelectorAll('#verlauf .steps li').length };
    }
    for (const link of document.querySelectorAll('.figures a')) assert(document.querySelector(link.hash), `the count links ${link.hash}, which is not on the page`);
    const [parts] = document.querySelectorAll('#verlauf details');
    assert(!parts.open && !shows(parts.querySelector('li')), 'five parts of a step start folded');
    tall(parts.querySelector('summary'), 'the summary of the parts');
    parts.querySelector('summary').click();
    assert([...parts.querySelectorAll('li')].filter(shows).length === 5, 'the disclosure must show all five parts');
    const speakers = [...document.querySelectorAll('#redner tbody tr')];
    assert(speakers.length === 15 && speakers.filter(shows).length === 12, 'all 15 speakers stand on the page and 12 show');
    document.querySelector('#redner details.fold > summary').click();
    assert(speakers.every(shows), 'the disclosure must show every speaker');
    assert(!speakers[0].querySelector('details') && shows(speakers[0].querySelector('a[href*="#speech-"]')), 'a single speech is one direct link');
    const speeches = speakers[1].querySelector('details');
    assert(!speeches.open && !shows(speeches.querySelector('a')), 'several speeches start folded');
    tall(speeches.querySelector('summary'), 'the summary of the speeches');
    speeches.querySelector('summary').click();
    assert([...speeches.querySelectorAll('a')].filter(link => shows(link) && link.hash.startsWith('#speech-')).length === 2, 'the disclosure must show both speech links');
    assert([...document.querySelectorAll('#abstimmungen .rows')].length === 2
      && [...document.querySelectorAll('#abstimmungen .rows a')].every(link => link.hash.startsWith('#vote-')), 'both vote lists link the vote in the Dossier');
    for (const caption of document.querySelectorAll('.named-above caption')) assert(caption.textContent && caption.getBoundingClientRect().height <= 1, 'a caption the heading repeats is for screen readers only');
    document.querySelectorAll('details').forEach(details => { details.open = true; });
    assert(document.documentElement.scrollWidth <= innerWidth, 'the page overflows with everything open');
    // Links that stand alone are 44px high, and none reaches over its neighbour: a tap would open the wrong one.
    const alone = [...document.querySelectorAll('main a, main summary')].filter(link => shows(link) && !link.closest('.prose, p.note'));
    const boxes = alone.map(link => { tall(link, link.textContent.slice(0, 40)); return link.getBoundingClientRect(); });
    boxes.forEach((box, index) => boxes.slice(index + 1).forEach((other, step) => {
      const across = Math.min(box.right, other.right) - Math.max(box.left, other.left), down = Math.min(box.bottom, other.bottom) - Math.max(box.top, other.top);
      assert(across < 1 || down < 1, `"${alone[index].textContent.slice(0, 40)}" and "${alone[index + 1 + step].textContent.slice(0, 40)}" overlap by ${Math.round(down)}px`);
    }));
    return { speakers: speakers.length, sections: 6, viewport: innerWidth };
  }
  const query = document.querySelector('[data-bill-search]');
  const year = document.querySelector('.filters select[name="year"]');
  const count = document.querySelector('[data-bill-count]');
  const chosen = document.querySelector('.chosen');
  const none = root.querySelector('[data-no-results]');
  const years = [...root.querySelectorAll('details[data-year]')];
  const rows = [...root.querySelectorAll('[data-bill]')];
  const names = () => rows.filter(shows).map(row => row.querySelector('a').getAttribute('href').replace('.html', '')).sort().join(' ');
  const open = () => years.filter(group => group.open).map(group => group.dataset.year).join(' ');
  const params = () => new URL(location.href).searchParams;
  const change = async (field, value) => { field.focus(); field.value = value; field.dispatchEvent(new Event(field === query ? 'input' : 'change', { bubbles: true })); await tick(); };
  if (initial) {
    // Opened with ?q=FÜR&year=2022: both stand in their fields, and the one law shows.
    assert(query.value === initial.q && year.value === initial.year, 'the query and the year of the URL must stand in the fields');
    assert(names() === 'browser-03' && open() === '2022' && count.textContent === '1 von 41 Gesetzesvorhaben', `opened by link: ${names()}, open ${open()}, ${count.textContent}`);
    assert(chosen.textContent === `Jahr der letzten erfassten Aktivität: 2022 · Suche: „${initial.q}“` && !shows(chosen), `the printed choice: ${chosen.textContent}`);
    return { opened: location.search };
  }
  assert(rows.length === 41 && open() === '2026' && rows.filter(shows).length === 13 && none.hidden, 'all laws stand on the page and the newest year is open');
  for (const field of [query, year]) tall(field, 'a field');
  for (const group of years) tall(group.querySelector('summary'), 'the summary of a year');

  years[1].open = true; await tick();
  await change(query, '  21/9876  ');
  assert(names() === 'browser-00' && open() === '2022' && params().get('q') === '21/9876', `a second number of a law: ${names()}, open ${open()}, ${location.search}`);
  assert(document.activeElement === query, 'typing into the search moved the focus');
  const cohort = Array.from({ length: 21 }, (_, i) => `browser-${String(i).padStart(2, '0')}`).join(' ');
  for (const [term, expected] of [
    ['gesetzesvorhaben 04', 'browser-04'], ['04 gesetzesvorhaben', 'browser-04'], ['COHORT', cohort],
    ['anderung', 'browser-01 browser-02'], ['ÄNDERUNG', 'browser-01 browser-02'], ['A\u0308nderung', 'browser-01 browser-02'],
    ['fur', 'browser-03'], ['für', 'browser-03'], ['FU\u0308R', 'browser-03'], ['strasse', 'browser-03'], ['straße', 'browser-03'], ['STRAẞE', 'browser-03'],
    ['cafe', 'browser-03'], ['café', 'browser-03'], ['cafe\u0301', 'browser-03'], ['Gésetz 04', 'browser-04'], ['fur strasse', 'browser-03'], ['22/777', 'browser-40'],
  ]) {
    await change(query, term);
    assert(names() === expected, `${term} found ${names()}, expected ${expected}`);
    const empty = [...root.querySelectorAll('[data-month], details[data-year]')].filter(element => shows(element)
      && !(element.matches('details') ? [...element.querySelectorAll('[data-bill]')] : [...element.nextElementSibling.children]).some(shows));
    assert(!empty.length, `${term} leaves a heading without a row: ${empty.map(element => element.textContent.slice(0, 30))}`);
  }
  await change(query, 'kein solches Gesetz');
  assert(names() === '' && shows(none) && count.textContent === '0 von 41 Gesetzesvorhaben', 'no result must be said');
  await change(query, '');
  assert(none.hidden && open() === '2026 2024' && count.textContent === '41 Gesetzesvorhaben' && !location.search && !chosen.textContent, `after the search: open ${open()}, ${count.textContent}, ${location.search}`);
  await change(year, '2022');
  assert(rows.filter(shows).length === 14 && open() === '2022' && params().get('year') === '2022', 'the year shows its laws alone');
  await change(query, '21/503');
  assert(names() === 'browser-03' && params().get('q') === '21/503', 'the search and the year narrow together');
  await change(query, '21/501');
  assert(names() === '' && shows(none), 'a law of another year is no result while the year is chosen');
  // Each year chosen is a step Back returns from; typing is none.
  await change(query, '');
  const back = async (move) => { const moved = new Promise(resolve => addEventListener('popstate', resolve, { once: true })); history[move](); await moved; await tick(); };
  await change(year, '2024');
  await back('back');
  assert(year.value === '2022' && rows.filter(shows).length === 14 && open() === '2022', `Back restores the year: ${year.value}, open ${open()}`);
  await back('forward');
  assert(year.value === '2024' && open() === '2024', `Forward restores the year: ${year.value}, open ${open()}`);
  const length = history.length;
  await change(query, '21/503'); await change(query, '');
  assert(history.length === length, 'typing adds no step to the history');
  await change(year, '');
  assert(open() === '2026 2024' && !location.search, 'without a choice the years stand as the reader left them');
  return { rows: rows.length, years: years.length, viewport: innerWidth };
})
