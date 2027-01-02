import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
const require = createRequire(import.meta.url);
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const http = require('node:http');
const { spawn, spawnSync } = require('node:child_process');
const { setTimeout: delay } = require('node:timers/promises');
const { once } = require('node:events');
const __dirname = path.dirname(fileURLToPath(import.meta.url));

const root = path.resolve(__dirname, '..');
const check = fs.readFileSync(path.join(__dirname, 'bills_browser_check.js'), 'utf8');
const recipeCheck = fs.readFileSync(path.join(__dirname, 'recipe_copy_browser_check.js'), 'utf8');
const weekCheck = fs.readFileSync(path.join(__dirname, 'week_comparison_browser_check.js'), 'utf8');
const radarCheck = fs.readFileSync(path.join(__dirname, 'radar_browser_check.js'), 'utf8');
const votesArchiveCheck = fs.readFileSync(path.join(__dirname, 'votes_archive_browser_check.js'), 'utf8');
const textPagesCheck = fs.readFileSync(path.join(__dirname, 'text_pages_browser_check.js'), 'utf8');
const sittingsCheck = fs.readFileSync(path.join(__dirname, 'sittings_browser_check.js'), 'utf8');
const nextSittingCheck = fs.readFileSync(path.join(__dirname, 'next_sitting_browser_check.js'), 'utf8');
const analysenCheck = fs.readFileSync(path.join(__dirname, 'analysen_browser_check.js'), 'utf8');
const componentCheck = fs.readFileSync(path.join(__dirname, 'komponenten_browser_check.js'), 'utf8');
// Browsers refuse a stylesheet or script sent as text/html.
const MIME_TYPES = { '.css': 'text/css; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.woff2': 'font/woff2' };
const chrome = process.env.CHROME_BIN || ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Chromium.app/Contents/MacOS/Chromium', '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser'].find(fs.existsSync);
if (!chrome || !fs.existsSync(chrome)) throw new Error('Chrome/Chromium not found; install Chromium or set CHROME_BIN to its executable path');
if (typeof WebSocket !== 'function') throw new Error('Node 21+ with native WebSocket is required');

const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'bills-browser-'));
let browser, server, ws;
const waitFor = async (fn, ms = 15000, what = 'Chrome DevTools') => {
  const end = Date.now() + ms;
  while (Date.now() < end) { const value = await fn(); if (value) return value; await delay(100); }
  throw new Error(`Timed out after ${ms / 1000} s waiting for ${what}`);
};
// A cold Chrome on a loaded CI runner needs well over the 15 s a page interaction gets
// (one run on PR #131 timed out at about 16 s while the push run on the same commit passed).
const CHROME_START_MS = 60000;
function connect(url) {
  return new Promise((resolve, reject) => {
    const socket = new WebSocket(url), pending = new Map(), listeners = new Map();
    const timer = setTimeout(() => { socket.close(); reject(new Error('Chrome DevTools connection timed out')); }, 10000);
    let id = 0;
    socket.onmessage = event => {
      const msg = JSON.parse(event.data);
      if (!msg.id) { for (const listener of listeners.get(msg.method) || []) listener(msg.params); return; }
      const item = pending.get(msg.id);
      if (!item) return;
      pending.delete(msg.id);
      msg.error ? item.reject(new Error(JSON.stringify(msg.error))) : item.resolve(msg.result || {});
    };
    socket.onerror = () => { clearTimeout(timer); reject(new Error('Chrome DevTools WebSocket failed')); };
    socket.onclose = () => {
      clearTimeout(timer);
      const error = new Error('Chrome DevTools connection closed');
      reject(error);
      for (const item of pending.values()) item.reject(error);
      pending.clear();
    };
    socket.onopen = () => { clearTimeout(timer); resolve({
      waitEvent(method) {
        return new Promise((res, rej) => {
          const timer = setTimeout(() => rej(new Error(`Timed out waiting for ${method}`)), 10000);
          const listener = value => { clearTimeout(timer); listeners.set(method, listeners.get(method).filter(fn => fn !== listener)); res(value); };
          listeners.set(method, [...(listeners.get(method) || []), listener]);
        });
      },
      call(method, params = {}) {
        return new Promise((res, rej) => {
          const callId = ++id;
          const timer = setTimeout(() => { pending.delete(callId); rej(new Error(`Timed out waiting for ${method}`)); }, 10000);
          pending.set(callId, { resolve: value => { clearTimeout(timer); res(value); }, reject: error => { clearTimeout(timer); rej(error); } });
          socket.send(JSON.stringify({ id: callId, method, params }));
        });
      },
      async evaluate(expression) {
        const out = await this.call('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
        if (out.exceptionDetails) throw new Error(out.exceptionDetails.exception?.description || out.exceptionDetails.text || 'browser assertion failed');
        const remote = out.result;
        if (remote.subtype === 'error') throw new Error(remote.description || 'browser assertion failed');
        return remote.value;
      }, close() { socket.close(); },
    }); };
  });
}
// The Sitzungen page (overview.html) at both widths and themes: the filter by click, key and URL, then without
// history, without scripting and in print.
async function checkSittings(page) {
  for (const [width, height] of [[375, 844], [1280, 900]]) for (const theme of ['light', 'dark']) {
    const features = [{ name: 'prefers-color-scheme', value: theme }];
    const open = async (suffix = '') => {
      // By way of about:blank: a URL that differs only in its hash would not load the page again.
      for (const url of ['about:blank', page + suffix]) {
        const loaded = ws.waitEvent('Page.loadEventFired'); await ws.call('Page.navigate', { url }); await loaded;
      }
    };
    const reload = async () => { const loaded = ws.waitEvent('Page.loadEventFired'); await ws.call('Page.reload'); await loaded; };
    const check = (mode, options) => ws.evaluate(`(${sittingsCheck})(${JSON.stringify({ width, theme, mode, ...options })})`);
    const press = async (key) => {
      // Chrome fires a click on a button only for an Enter that carries its text.
      const event = { Tab: { key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9 }, Enter: { key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13, text: '\r' },
        Space: { key: ' ', code: 'Space', windowsVirtualKeyCode: 32, text: ' ' } }[key];
      await ws.call('Input.dispatchKeyEvent', { type: 'keyDown', ...event });
      await ws.call('Input.dispatchKeyEvent', { type: 'keyUp', ...event, text: undefined });
    };
    let injected = null;
    try {
      await ws.call('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: width < 600 });
      await ws.call('Emulation.setEmulatedMedia', { media: '', features });
      await open();
      const contrast = await check('on load', { step: 'initial', active: '', search: '' });
      await check('by click', { step: 'clicks', active: '' });
      await check('by search', { step: 'search', active: '' });

      await ws.evaluate(`document.querySelector('[data-wahlperiode-button=""]').focus()`);
      await press('Tab');
      const focus = await check('after Tab', { step: 'focus', focused: '21', active: '' });
      await press('Enter');
      await check('Tab, Enter', { step: 'focus', focused: '21', active: '21', search: '?wahlperiode=21' });
      await press('Tab'); await press('Space');
      await check('Tab, Space', { step: 'focus', focused: '20', active: '20', search: '?wahlperiode=20' });
      await press('Space');
      await check('Space on the active button', { step: 'focus', focused: '20', active: '', search: '' });

      for (const value of ['20', 'unbekannt']) {
        await open(`?wahlperiode=${value}`);
        await check('opened by link', { active: value, search: `?wahlperiode=${value}` });
        await reload();
        await check('reloaded', { active: value, search: `?wahlperiode=${value}` });
      }
      // Hand-typed values: `"]`, a backslash, empty, padded, a Wahlperiode without a Dossier, the name of "Alle" and one repeated.
      for (const [query, active] of [['%22%5D', ''], ['%5C', ''], ['', ''], ['021', ''], ['17', ''], ['Alle', ''], ['20&wahlperiode=21', '20'], ['17&wahlperiode=21', '']]) {
        await open(`?wahlperiode=${query}`);
        await check(`opened with wahlperiode=${query}`, { active, search: active ? `?wahlperiode=${active}` : '' });
        await check(`a click after wahlperiode=${query}`, { press: '21', active: '21', search: '?wahlperiode=21' });
      }
      await open('?foo=1&wahlperiode=20&bar=2#unten');
      await check('with other parameters', { active: '20', search: '?foo=1&wahlperiode=20&bar=2', hash: '#unten' });
      await check('"Alle" with other parameters', { press: '', active: '', search: '?foo=1&bar=2', hash: '#unten' });

      injected = (await ws.call('Page.addScriptToEvaluateOnNewDocument', { source: `History.prototype.replaceState = () => { throw new DOMException('refused', 'SecurityError'); };` })).identifier;
      await open('?wahlperiode=20');
      await check('replaceState throws, opened by link', { active: '20' });
      await check('replaceState throws, by click', { press: '21', active: '21', search: '?wahlperiode=20' });
      await ws.call('Page.removeScriptToEvaluateOnNewDocument', { identifier: injected }); injected = null;

      await ws.call('Emulation.setScriptExecutionDisabled', { value: true });
      await open('?wahlperiode=20');
      await check('scripting disabled', { step: 'noscript' });
      await ws.call('Emulation.setScriptExecutionDisabled', { value: false });

      await open('?wahlperiode=20');
      await ws.call('Emulation.setEmulatedMedia', { media: 'print', features });
      await check('print', { step: 'print', active: '20' });
      console.log(`PASS ${width}px ${theme} Sitzungen filter, search and excluded list: ${JSON.stringify({ ...contrast, ring: focus.ring })}`);
    } finally {
      if (injected) await ws.call('Page.removeScriptToEvaluateOnNewDocument', { identifier: injected });
      await ws.call('Emulation.setScriptExecutionDisabled', { value: false });
      await ws.call('Emulation.setEmulatedMedia', { media: '', features: [] });
    }
  }
}

// In-page helpers for checkDisplay, sent to the page as source.
// Every element's colours (and those of a ::before or ::after that has content), as [name, values] pairs.
function snapshotColours() {
  const props = ['color', 'backgroundColor', 'borderTopColor', 'borderRightColor', 'borderBottomColor', 'borderLeftColor', 'outlineColor', 'boxShadow', 'fill', 'stroke'];
  const grab = (style) => props.map(prop => style[prop]).join(' | ');
  const name = (el) => el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + (typeof el.className === 'string' && el.className.trim() ? '.' + el.className.trim().split(/\s+/).join('.') : '');
  const items = [];
  for (const el of [document.documentElement, ...document.querySelectorAll('*')]) {
    items.push([name(el), grab(getComputedStyle(el))]);
    for (const pseudo of ['::before', '::after']) {
      const style = getComputedStyle(el, pseudo);
      if (style.content !== 'none' && style.content !== 'normal') items.push([name(el) + pseudo, grab(style)]);
    }
  }
  const channel = (value) => { const v = value / 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
  const luminance = (css) => { const [r, g, b] = css.match(/[\d.]+/g).map(Number); return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b); };
  const body = getComputedStyle(document.body);
  return {
    theme: document.documentElement.dataset.theme, print: matchMedia('print').matches, heading: document.querySelector('h1')?.textContent || '',
    items, ground: body.backgroundColor, ink: body.color, inkLuminance: luminance(body.color), groundLuminance: luminance(body.backgroundColor),
    contrastOnWhite: 1.05 / (luminance(body.color) + 0.05),
  };
}
// Daten at a narrow width with every details open: what scrolls sideways, and whether each such element can be reached.
function scrollingElements() {
  document.querySelectorAll('details').forEach(details => { details.open = true; });
  const found = [];
  for (const el of document.querySelectorAll('body *')) {
    const style = getComputedStyle(el);
    if (!['auto', 'scroll'].includes(style.overflowX) || el.scrollWidth <= el.clientWidth) continue;
    found.push({ tag: el.tagName.toLowerCase(), tabindex: el.getAttribute('tabindex'), label: el.getAttribute('aria-label') || '', inLoslegen: !!el.closest('#loslegen'), scrollWidth: el.scrollWidth, clientWidth: el.clientWidth });
  }
  return found;
}

// One Sitzung (dossier_browser_fixture.py): three widths, both themes, paper, no scripts, links into closed Reden, Tab.
async function checkDossier(origin, py, publicDir) {
  const fixture = spawnSync(py, [path.join(__dirname, 'dossier_browser_fixture.py'), path.join(publicDir, 'dossier')], { cwd: root, encoding: 'utf8', timeout: 30000 });
  if (fixture.status !== 0) throw new Error(`Dossier fixture generation failed (${py}): ${fixture.error?.message || fixture.stderr || fixture.stdout}`);
  const check = fs.readFileSync(path.join(__dirname, 'dossier_browser_check.js'), 'utf8');
  const url = origin + '/dossier/protocols/sitting.html';
  const open = async (hash = '') => {
    for (const target of ['about:blank', url + hash]) { const loaded = ws.waitEvent('Page.loadEventFired'); await ws.call('Page.navigate', { url: target }); await loaded; }
  };
  const run = async (label, options) => console.log(`PASS Dossier ${label}: ${JSON.stringify(await ws.evaluate(`(${check})(${JSON.stringify(options)})`))}`);
  const white = 'rgb(255, 255, 255)';
  for (const [width, height] of [[1280, 900], [375, 812], [320, 640]]) {
    await ws.call('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: width < 600 });
    for (const [label, scheme, media, ground] of [['light', 'light', '', white], ['dark', 'dark', '', 'rgb(35, 36, 39)'], ['on paper', 'dark', 'print', white]]) {
      await ws.call('Emulation.setEmulatedMedia', { media, features: [{ name: 'prefers-color-scheme', value: scheme }] });
      await open();
      await run(`${width}px ${label}`, { width, ground, print: media === 'print' });
    }
  }
  // Without scripts a click still opens every line, and the links into closed Reden lead to one.
  await ws.call('Emulation.setEmulatedMedia', { media: '', features: [] });
  await ws.call('Emulation.setScriptExecutionDisabled', { value: true });
  await open();
  const closed = await ws.evaluate(`[...document.querySelectorAll('main details')].filter((group) => { group.querySelector('summary').click(); return !group.open; }).length
    + [...document.querySelectorAll('.speaker')].filter((row) => !document.getElementById(row.hash.slice(1))).length`);
  await ws.call('Emulation.setScriptExecutionDisabled', { value: false });
  if (closed !== 0) throw new Error(`Dossier without scripts: ${closed} lines do not open or lead nowhere`);
  console.log('PASS Dossier without scripts');
  await ws.call('Emulation.setEmulatedMedia', { media: '', features: [] });
  await ws.call('Emulation.setDeviceMetricsOverride', { width: 375, height: 812, deviceScaleFactor: 1, mobile: true });
  await open();
  const ids = await ws.evaluate(`['details.speech', 'details.beleg', 'details.speech .contribution'].map((selector) => document.querySelector(selector).id)`);
  for (const arrived of ids) { await open('#' + arrived); await run('link into the page', { width: 375, arrived }); }
  // Tab from the head of the page to its end: every row and every line that opens gets the focus and shows it.
  await open();
  const reached = new Set();
  const total = await ws.evaluate(`(() => { const rows = [...document.querySelectorAll('main :is(summary, .speaker, .ranking a, .papers a)')].filter((row) => row.checkVisibility({ contentVisibilityAuto: true }));
    rows.forEach((row, index) => { row.dataset.row = index; }); return rows.length; })()`);
  for (let step = 0; step < 400 && reached.size < total; step += 1) {
    await ws.call('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9 });
    await ws.call('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9 });
    const [row, outline] = await ws.evaluate(`[document.activeElement.dataset.row ?? null, getComputedStyle(document.activeElement).outlineStyle + ' ' + getComputedStyle(document.activeElement).outlineWidth]`);
    if (row !== null && outline !== 'solid 2px') throw new Error(`Dossier: row ${row} has the focus and shows ${outline}`);
    if (row !== null) reached.add(row);
  }
  if (!total || reached.size !== total) throw new Error(`Dossier: Tab reaches ${reached.size} of ${total} rows`);
  console.log(`PASS Dossier by keyboard: ${total} rows`);
}

// The shared dark rules are for screens: on Puls, a cut dossier, a bill page and Daten, the dark theme printed
// looks like the light theme printed, a closed cut list prints its rows, and Daten's code blocks scroll by key.
async function checkDisplay(origin) {
  const pages = [
    { name: 'Puls', url: '/weeks/cut.html', heading: /KW 46/ },
    { name: 'cut dossier', url: '/cut/dossier.html', heading: /20\/999/ },
    { name: 'bill page', url: '/site/detail.html', heading: /Gesetzesvorhaben/ },
    { name: 'Daten', url: '/daten.html', heading: /^Daten$/ },
  ];
  const press = async (key, code, windowsVirtualKeyCode) => {
    await ws.call('Input.dispatchKeyEvent', { type: 'keyDown', key, code, windowsVirtualKeyCode });
    await ws.call('Input.dispatchKeyEvent', { type: 'keyUp', key, code, windowsVirtualKeyCode });
  };
  const load = async (url, media, scheme) => {
    // Media first, then navigate, so no colour transition is caught halfway. The theme script reads sessionStorage before the media query.
    await ws.call('Emulation.setEmulatedMedia', { media, features: [{ name: 'prefers-color-scheme', value: scheme }] });
    for (const target of ['about:blank', origin + url]) { const loaded = ws.waitEvent('Page.loadEventFired'); await ws.call('Page.navigate', { url: target }); await loaded; }
    await ws.evaluate('sessionStorage.clear()');
    const loaded = ws.waitEvent('Page.loadEventFired'); await ws.call('Page.reload'); await loaded;
    return ws.evaluate(`(${snapshotColours})()`);
  };
  const failures = [];
  try {
    await ws.call('Emulation.setDeviceMetricsOverride', { width: 1000, height: 900, deviceScaleFactor: 1, mobile: false });
    for (const page of pages) {
      const problems = [];
      try {
        const screen = await load(page.url, '', 'dark');
        const dark = await load(page.url, 'print', 'dark');
        const light = await load(page.url, 'print', 'light');
        if (screen.theme !== 'dark' || !(screen.groundLuminance < 0.1) || !(screen.inkLuminance > 0.5)) problems.push(`on screen: theme ${screen.theme}, ground ${screen.ground}, ink ${screen.ink}`);
        if (dark.theme !== 'dark' || light.theme !== 'light') problems.push(`print themes: ${dark.theme} and ${light.theme}, expected dark and light`);
        if (!dark.print || !light.print) problems.push(`print emulation: ${dark.print} and ${light.print}`);
        for (const loaded of [screen, dark, light]) if (!page.heading.test(loaded.heading.trim())) problems.push(`heading ${JSON.stringify(loaded.heading)}`);
        if (!dark.items.length || dark.items.length !== light.items.length) problems.push(`element counts differ: ${dark.items.length} and ${light.items.length}`);
        else {
          const different = dark.items.map((item, index) => [item, light.items[index]]).filter(([a, b]) => a[0] !== b[0] || a[1] !== b[1]);
          if (different.length) problems.push(`${different.length} of ${dark.items.length} elements print differently in dark and light, first: `
            + different.slice(0, 4).map(([a, b]) => `${a[0]} dark [${a[1]}] light [${b[1]}]`).join('; '));
        }
        if (dark.contrastOnWhite < 7) problems.push(`body text on white in dark print: ${dark.contrastOnWhite.toFixed(2)}:1 (${dark.ink})`);
        if (page.name === 'cut dossier') {
          const closed = await ws.evaluate(`(() => { const list = document.querySelector('.gap details');
            return { open: list.open, rows: [...list.querySelectorAll('li')].map(li => li.checkVisibility()), empty: [...document.querySelectorAll('h2')].filter(h => !h.textContent.trim()).length,
              label: [...document.querySelectorAll('.item > h2, .item > h2 + .note')].map(head => head.textContent).join(' ').split('Zur Geschäftsordnung').length - 1 }; })()`);
          if (closed.open || !closed.rows.length || closed.rows.some(visible => !visible)) problems.push(`cut list in print: ${JSON.stringify(closed)}`);
          if (closed.empty || closed.label !== 1) problems.push(`agenda headings: ${closed.empty} empty h2, the label stands ${closed.label} times in the agenda cards`);
        }
        if (!problems.length) console.log(`PASS print ${page.name}: dark print equals light print over ${dark.items.length} elements, body text ${dark.contrastOnWhite.toFixed(1)}:1 on white`);
      } catch (error) { problems.push(error.message); }
      if (problems.length) failures.push(`${page.name}:\n  ${problems.join('\n  ')}`);
    }
    // Daten at a phone's width, every details open: each sideways-scrolling element is focusable and named, and a code block scrolls by key.
    try {
      await ws.call('Emulation.setEmulatedMedia', { media: '', features: [] });
      await ws.call('Emulation.setDeviceMetricsOverride', { width: 375, height: 844, deviceScaleFactor: 1, mobile: true });
      for (const target of ['about:blank', origin + '/daten.html']) { const loaded = ws.waitEvent('Page.loadEventFired'); await ws.call('Page.navigate', { url: target }); await loaded; }
      const scrolling = await ws.evaluate(`(${scrollingElements})()`);
      const unnamed = scrolling.filter(item => item.tabindex !== '0' || !item.label.trim());
      const blocks = scrolling.filter(item => item.tag === 'pre' && item.inLoslegen);
      if (unnamed.length || blocks.length !== 3) throw new Error(`Daten at 375px: ${unnamed.length} scrolling element(s) without tabindex or label ${JSON.stringify(unnamed)}, ${blocks.length} of 3 code blocks scroll`);
      // Tab from the line above the first code block reaches it.
      await ws.evaluate(`(() => { const block = document.querySelector('#loslegen pre'); window.scrollTo(0, 0); const before = block.previousElementSibling;
        before.setAttribute('tabindex', '-1'); before.focus(); before.scrollIntoView({ block: 'center' }); })()`);
      await press('Tab', 'Tab', 9);
      const focused = await ws.evaluate(`(() => { const el = document.activeElement, style = getComputedStyle(el); return { isBlock: el.matches('#loslegen pre'), label: el.getAttribute('aria-label'),
        outline: style.outlineStyle + ' ' + style.outlineWidth, scrollX: el.scrollLeft, pageY: scrollY }; })()`);
      if (!focused.isBlock || focused.outline !== 'solid 2px') throw new Error(`Daten code block focus: ${JSON.stringify(focused)}`);
      await press('ArrowRight', 'ArrowRight', 39);
      await delay(300);
      const scrolled = await ws.evaluate(`({ scrollX: document.activeElement.scrollLeft, pageY: scrollY })`);
      if (!(scrolled.scrollX > focused.scrollX) || scrolled.pageY !== focused.pageY) throw new Error(`ArrowRight on the code block: ${JSON.stringify({ focused, scrolled })}`);
      console.log(`PASS Daten 375px: ${scrolling.length} scrolling elements focusable and named, code block "${focused.label}" scrolls by key`);
    } catch (error) { failures.push(`Daten scrolling:\n  ${error.message}`); }
  } finally {
    await ws.call('Emulation.setEmulatedMedia', { media: '', features: [] });
    await ws.call('Emulation.clearDeviceMetricsOverride');
    await ws.evaluate('sessionStorage.clear()').catch(() => {});
  }
  if (failures.length) throw new Error(`display check failed on ${failures.length} page(s):\n${failures.join('\n')}`);
}

// The shared render layer on its specimen page (scripts/render/specimen.py): every width, both themes, the
// toggle, the age, keyboard focus, forced colours, print and reduced motion.
async function checkComponents(origin, frozenDate) {
  const url = origin + '/components/dev/komponenten.html';
  const load = async () => { const loaded = ws.waitEvent('Page.loadEventFired'); await ws.call('Page.navigate', { url }); await loaded; };
  const width = (value) => ws.call('Emulation.setDeviceMetricsOverride', { width: value, height: 900, deviceScaleFactor: 1, mobile: value < 600 });
  const media = (features, type = '') => ws.call('Emulation.setEmulatedMedia', { media: type, features: Object.entries(features).map(([name, value]) => ({ name, value })) });
  const run = async (label, expected) => console.log(`PASS components ${label}: ${JSON.stringify(await ws.evaluate(`(${componentCheck})(${JSON.stringify(expected)})`))}`);
  const theme = `({ theme: document.documentElement.dataset.theme, ground: getComputedStyle(document.body).backgroundColor,
    word: document.querySelector('[data-theme-toggle]').textContent, name: document.querySelector('[data-theme-toggle]').getAttribute('aria-label'),
    visible: getComputedStyle(document.querySelector('[data-theme-toggle]')).visibility })`;
  const freeze = async (date) => (await ws.call('Page.addScriptToEvaluateOnNewDocument', { source: frozenDate(date) })).identifier;
  const thaw = (identifier) => ws.call('Page.removeScriptToEvaluateOnNewDocument', { identifier });

  let frozen = await freeze('2026-12-17');
  const age = ' (vor 34 Tagen)';
  for (const [scheme, sizes] of [['light', [320, 360, 375, 760, 761, 1000, 1280]], ['dark', [375, 1280]]]) {
    await media({ 'prefers-color-scheme': scheme });
    for (const size of sizes) {
      await width(size); await load();
      await run(`${size}px ${scheme}`, { age, navRows: { 320: 3, 360: 2, 375: 2, 761: 1, 1000: 1, 1280: 1 }[size] });
    }
  }
  // The choice wins over the system (dark here) and survives a reload.
  const steps = [await ws.evaluate(theme)];
  await ws.evaluate(`document.querySelector('[data-theme-toggle]').click()`); steps.push(await ws.evaluate(theme));
  await load(); steps.push(await ws.evaluate(theme));
  const [before, after, reloaded] = steps;
  if (before.theme !== 'dark' || before.word !== 'Hell' || after.theme !== 'light' || after.word !== 'Dunkel' || before.ground === after.ground
    || JSON.stringify(after) !== JSON.stringify(reloaded) || steps.some(step => step.visible !== 'visible' || !step.name.startsWith(step.word))) throw new Error(`theme toggle: ${JSON.stringify(steps)}`);
  await ws.evaluate('sessionStorage.clear()');
  console.log(`PASS components theme toggle: ${JSON.stringify({ before, after })}`);

  // Keyboard: the first Tab reaches the skip link and shows it, the second the product name, each with a visible ring.
  await load();
  const focused = [];
  for (let press = 0; press < 2; press++) {
    for (const type of ['keyDown', 'keyUp']) await ws.call('Input.dispatchKeyEvent', { type, key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9 });
    focused.push(await ws.evaluate(`(() => { const item = document.activeElement, box = item.getBoundingClientRect(), css = getComputedStyle(item);
      return { name: item.className, height: box.height, outline: css.outlineStyle + ' ' + css.outlineWidth, clip: css.clipPath }; })()`));
  }
  if (focused[0].name !== 'skip' || focused[0].height < 44 || focused[0].clip !== 'none' || focused[1].name !== 'brand' || focused.some(item => item.outline !== 'solid 2px')) throw new Error(`keyboard focus: ${JSON.stringify(focused)}`);
  console.log(`PASS components keyboard focus: ${JSON.stringify(focused)}`);

  await width(1280);
  for (const [label, features, type, expected] of [
    ['forced colours', { 'forced-colors': 'active' }, '', { media: 'forced' }],
    ['print, with the dark theme on screen', { 'prefers-color-scheme': 'dark' }, 'print', { media: 'print' }],
    ['reduced motion', { 'prefers-reduced-motion': 'reduce' }, '', { reducedMotion: true }],
  ]) { await media(features, type); await load(); await run(label, { age, ...expected }); }
  await media({});
  await thaw(frozen);

  // The age counts calendar days, and says nothing where it would be wrong or odd.
  for (const [date, text] of [['2026-11-13', ''], ['2026-11-14', ' (vor 1 Tag)'], ['2026-11-12', ''], ['2029-11-13', ' (vor 1.096 Tagen)']]) {
    frozen = await freeze(date); await load();
    await run(`age on ${date}`, { age: text });
    await thaw(frozen);
  }
  frozen = await ws.call('Page.addScriptToEvaluateOnNewDocument', { source: `document.addEventListener('readystatechange', () => {
    if (document.readyState !== 'interactive') return; // the page is parsed, its deferred script has not run
    const real = document.querySelector('time[data-age]');
    window.__bad = ['2026-02-31', '', '13.11.2026', '2026-11-13T10:00'].map(value => { const item = real.cloneNode(true); item.setAttribute('datetime', value); real.after(item); return item; }); }); ` });
  await load();
  const bad = await ws.evaluate('window.__bad.map(item => item.textContent)');
  if (bad.some(text => text !== '13.11.2026')) throw new Error(`an unreadable date got an age: ${JSON.stringify(bad)}`);
  await thaw(frozen.identifier);
  console.log('PASS components unreadable dates get no age');

  // Without script: no toggle, but its place is kept, and the date stands.
  await ws.call('Emulation.setScriptExecutionDisabled', { value: true }); await load();
  const plain = await ws.evaluate(theme.replace('theme:', 'age: document.querySelector("time[data-age]").textContent, place: document.querySelector("[data-theme-toggle]").getBoundingClientRect().height, theme:'));
  await ws.call('Emulation.setScriptExecutionDisabled', { value: false });
  if (plain.visible !== 'hidden' || plain.place < 44 || plain.age !== '13.11.2026') throw new Error(`without script: ${JSON.stringify(plain)}`);
  console.log(`PASS components without script: ${JSON.stringify(plain)}`);
}
// The long text pages at every width and in both themes, and once as print.
async function checkTextPages(origin) {
  const sizes = [['desktop', 1280, 900], ['phone', 375, 812], ['narrow phone', 320, 640]];
  const themes = [['light', '', 'rgb(255, 255, 255)'], ['dark', '', 'rgb(35, 36, 39)'], ['dark', 'print', 'rgb(255, 255, 255)']];
  for (const name of ['bundestag', 'impressum', 'datenschutz', 'sources']) for (const [label, width, height] of sizes) for (const [scheme, media, ground] of themes) {
    await ws.call('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: width < 600 });
    await ws.call('Emulation.setEmulatedMedia', { media, features: [{ name: 'prefers-color-scheme', value: scheme }] });
    // By way of about:blank: the check leaves a hash behind, and a new hash alone would not load the page again.
    for (const url of ['about:blank', `${origin}/text/${name}.html`]) { const loaded = ws.waitEvent('Page.loadEventFired'); await ws.call('Page.navigate', { url }); await loaded; }
    console.log(`PASS ${label} ${media || scheme} text page ${name}: ${JSON.stringify(await ws.evaluate(`(${textPagesCheck})(${JSON.stringify({ width, ground, print: media === 'print' })})`))}`);
  }
  await ws.call('Emulation.setEmulatedMedia', { media: '', features: [] });
}
// The analyses: the index, the overview and a Politikfeld at every column count and in both themes, a table by
// keyboard, and the charts without script.
async function checkAnalysen(origin) {
  const load = async (name, site = 'analysen-site') => { const loaded = ws.waitEvent('Page.loadEventFired'); await ws.call('Page.navigate', { url: `${origin}/${site}/analysen/${name}.html` }); await loaded; };
  for (const [name, charts] of [['index', 0], ['politikfelder', 2], ['politikfelder-energie-klima', 5]]) for (const width of [320, 375, 768, 1280]) for (const scheme of ['light', 'dark']) {
    await ws.call('Emulation.setDeviceMetricsOverride', { width, height: 900, deviceScaleFactor: 1, mobile: width < 600 });
    await ws.call('Emulation.setEmulatedMedia', { media: '', features: [{ name: 'prefers-color-scheme', value: scheme }] });
    await load(name);
    console.log(`PASS analysen ${name} ${width}px ${scheme}: ${JSON.stringify(await ws.evaluate(`(${analysenCheck})(${JSON.stringify({ charts })})`))}`);
  }
  // The term series: the same page parts, with a row per quarter in the table.
  for (const [name, charts] of [['begriffe', 6], ['begriffe-klima', 3]]) for (const width of [320, 375, 768, 1280]) for (const scheme of ['light', 'dark']) {
    await ws.call('Emulation.setDeviceMetricsOverride', { width, height: 900, deviceScaleFactor: 1, mobile: width < 600 });
    await ws.call('Emulation.setEmulatedMedia', { media: '', features: [{ name: 'prefers-color-scheme', value: scheme }] });
    await load(name, 'begriffe-site');
    console.log(`PASS analysen ${name} ${width}px ${scheme}: ${JSON.stringify(await ws.evaluate(`(${analysenCheck})(${JSON.stringify({ charts, periodRows: true })})`))}`);
  }
  await ws.call('Emulation.setEmulatedMedia', { media: '', features: [] });

  await ws.call('Emulation.setDeviceMetricsOverride', { width: 375, height: 900, deviceScaleFactor: 1, mobile: true });
  await load('politikfelder-energie-klima');
  await ws.evaluate(`(() => { const region = document.querySelector('.tablewrap'), before = document.createElement('a'); before.href = '#'; region.before(before); before.focus(); })()`);
  for (const [key, code] of [['Tab', 9], ['ArrowRight', 39]]) for (const type of ['keyDown', 'keyUp']) await ws.call('Input.dispatchKeyEvent', { type, key, code: key, windowsVirtualKeyCode: code });
  await delay(300);
  const focus = await ws.evaluate(`({ region: document.activeElement.matches('.tablewrap'), outline: getComputedStyle(document.activeElement).outlineStyle, scrolled: document.activeElement.scrollLeft })`);
  if (!focus.region || focus.outline !== 'solid' || !(focus.scrolled > 0)) throw new Error(`analysen table by keyboard: ${JSON.stringify(focus)}`);
  console.log(`PASS analysen table by keyboard: ${JSON.stringify(focus)}`);

  await ws.call('Emulation.setScriptExecutionDisabled', { value: true }); await load('politikfelder-energie-klima');
  const plain = await ws.evaluate(`({ charts: [...document.querySelectorAll('.plot svg')].filter(svg => svg.getBoundingClientRect().height > 100 && svg.querySelector('.mark')).length,
    rows: document.querySelectorAll('#werte tbody tr').length, tips: document.querySelectorAll('.tip').length })`);
  await ws.call('Emulation.setScriptExecutionDisabled', { value: false });
  if (plain.charts !== 5 || !plain.rows || plain.tips) throw new Error(`analysen without script: ${JSON.stringify(plain)}`);
  console.log(`PASS analysen without script: ${JSON.stringify(plain)}`);
}
async function main() {
  const py = process.argv[2] || process.env.PYTHON || process.env.PYTHON3 || 'python3';
  const publicDir = path.join(temp, 'public'); fs.mkdirSync(publicDir);
  const fixture = spawnSync(py, [path.join(__dirname, 'test_bills.py'), '--browser-fixture', path.join(publicDir, 'site')], { cwd: root, encoding: 'utf8', timeout: 30000 });
  if (fixture.status !== 0) throw new Error(`fixture generation failed (${py}): ${fixture.error?.message || fixture.stderr || fixture.stdout}`);
  const recipeFixture = spawnSync(py, [path.join(__dirname, 'test_daten_page.py'), '--browser-fixture', path.join(publicDir, 'recipes.html')], { cwd: root, encoding: 'utf8', timeout: 30000 });
  if (recipeFixture.status !== 0) throw new Error(`recipe fixture generation failed (${py}): ${recipeFixture.error?.message || recipeFixture.stderr || recipeFixture.stdout}`);
  const cutFixture = spawnSync(py, [path.join(__dirname, 'test_cut_protocols.py'), '--browser-fixture', path.join(publicDir, 'cut', 'dossier.html')], { cwd: root, encoding: 'utf8', timeout: 30000 });
  if (cutFixture.status !== 0) throw new Error(`cut dossier fixture generation failed (${py}): ${cutFixture.error?.message || cutFixture.stderr || cutFixture.stdout}`);
  const weekFixture = spawnSync(py, [path.join(__dirname, 'test_build_site.py'), '--browser-fixture', path.join(publicDir, 'weeks')], { cwd: root, encoding: 'utf8', timeout: 30000 });
  if (weekFixture.status !== 0) throw new Error(`week fixture generation failed (${py}): ${weekFixture.error?.message || weekFixture.stderr || weekFixture.stdout}`);
  const radarFixture = spawnSync(py, [path.join(__dirname, 'test_politikfelder.py'), '--browser-fixture', path.join(publicDir, 'radar')], { cwd: root, encoding: 'utf8', timeout: 30000 });
  if (radarFixture.status !== 0) throw new Error(`radar fixture generation failed (${py}): ${radarFixture.error?.message || radarFixture.stderr || radarFixture.stdout}`);
  const votesArchiveFixture = spawnSync(py, [path.join(__dirname, 'votes_archive_browser_fixture.py'), path.join(publicDir, 'archive')], { cwd: root, encoding: 'utf8', timeout: 30000 });
  if (votesArchiveFixture.status !== 0) throw new Error(`votes archive fixture generation failed (${py}): ${votesArchiveFixture.error?.message || votesArchiveFixture.stderr || votesArchiveFixture.stdout}`);
  const textPagesFixture = spawnSync(py, [path.join(__dirname, 'text_pages_browser_fixture.py'), path.join(publicDir, 'text')], { cwd: root, encoding: 'utf8', timeout: 30000 });
  if (textPagesFixture.status !== 0) throw new Error(`text pages fixture generation failed (${py}): ${textPagesFixture.error?.message || textPagesFixture.stderr || textPagesFixture.stdout}`);
  const sittingsFixture = spawnSync(py, [path.join(__dirname, 'sittings_browser_fixture.py'), path.join(publicDir, 'sittings')], { cwd: root, encoding: 'utf8', timeout: 30000 });
  if (sittingsFixture.status !== 0) throw new Error(`sittings fixture generation failed (${py}): ${sittingsFixture.error?.message || sittingsFixture.stderr || sittingsFixture.stdout}`);
  const nextSittingFixture = spawnSync(py, [path.join(__dirname, 'test_sitzungskalender.py'), '--browser-fixture', path.join(publicDir, 'next-sitting')], { cwd: root, encoding: 'utf8', timeout: 30000 });
  if (nextSittingFixture.status !== 0) throw new Error(`next-sitting fixture generation failed (${py}): ${nextSittingFixture.error?.message || nextSittingFixture.stderr || nextSittingFixture.stdout}`);
  const componentFixture = spawnSync(py, [path.join(__dirname, 'test_render_components.py'), '--browser-fixture', path.join(publicDir, 'components')], { cwd: root, encoding: 'utf8', timeout: 30000 });
  if (componentFixture.status !== 0) throw new Error(`component fixture generation failed (${py}): ${componentFixture.error?.message || componentFixture.stderr || componentFixture.stdout}`);
  const analysenFixture = spawnSync(py, [path.join(__dirname, 'test_analysen.py'), '--browser-fixture', path.join(publicDir, 'analysen-site')], { cwd: root, encoding: 'utf8', timeout: 30000 });
  if (analysenFixture.status !== 0) throw new Error(`analysen fixture generation failed (${py}): ${analysenFixture.error?.message || analysenFixture.stderr || analysenFixture.stdout}`);
  const begriffeFixture = spawnSync(py, [path.join(__dirname, 'test_begriffe_pages.py'), '--browser-fixture', path.join(publicDir, 'begriffe-site')], { cwd: root, encoding: 'utf8', timeout: 30000 });
  if (begriffeFixture.status !== 0) throw new Error(`begriffe fixture generation failed (${py}): ${begriffeFixture.error?.message || begriffeFixture.stderr || begriffeFixture.stdout}`);
  server = http.createServer((req, res) => {
    let file = path.resolve(publicDir, '.' + decodeURIComponent(new URL(req.url, 'http://local').pathname));
    if (!file.startsWith(publicDir + path.sep)) { res.writeHead(403).end(); return; }
    fs.readFile(file, (err, body) => { if (err) { res.writeHead(404).end(); return; }
      res.writeHead(200, { 'Content-Type': MIME_TYPES[path.extname(file)] || 'text/html; charset=utf-8' }); res.end(body); });
  });
  server.listen(0, '127.0.0.1'); await once(server, 'listening');
  const profile = path.join(temp, 'profile');
  browser = spawn(chrome, ['--headless=new', '--no-first-run', '--no-default-browser-check', '--disable-gpu', '--remote-debugging-port=0', `--user-data-dir=${profile}`, 'about:blank'], { stdio: 'ignore' });
  await once(browser, 'spawn');
  const portFile = path.join(profile, 'DevToolsActivePort');
  await waitFor(() => {
    if (browser.exitCode !== null || browser.signalCode !== null) throw new Error(`Chrome exited before DevTools was ready (${browser.signalCode ? `signal ${browser.signalCode}` : `exit code ${browser.exitCode}`}): ${chrome}`);
    return fs.existsSync(portFile) && fs.readFileSync(portFile, 'utf8').split('\n')[0];
  }, CHROME_START_MS, 'Chrome to write DevToolsActivePort');
  const port = fs.readFileSync(portFile, 'utf8').split('\n')[0];
  const targets = await (await fetch(`http://127.0.0.1:${port}/json`, { signal: AbortSignal.timeout(10000) })).json();
  ws = await connect(targets.find(x => x.type === 'page').webSocketDebuggerUrl);
  await ws.call('Page.enable'); await ws.call('Runtime.enable'); await ws.call('Page.bringToFront'); await ws.call('Emulation.setFocusEmulationEnabled', { enabled: true });
  const origin = `http://127.0.0.1:${server.address().port}`;
  const recipesLoaded = ws.waitEvent('Page.loadEventFired');
  await ws.call('Page.navigate', { url: origin + '/recipes.html' }); await recipesLoaded;
  console.log(`PASS recipe copy: ${JSON.stringify(await ws.evaluate(`(${recipeCheck})()`))}`);
  for (const [label, width, height] of [['desktop', 1440, 1000], ['tablet', 700, 1000], ['mobile', 375, 844]]) {
    await ws.call('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: width < 600 });
    const loaded = ws.waitEvent('Page.loadEventFired');
    await ws.call('Page.navigate', { url: origin + '/weeks/current-only.html' }); await loaded;
    const result = await ws.evaluate(`(${weekCheck})()`);
    if (result.columns !== (width <= 460 ? 2 : 3) || result.noOverflow !== true) throw new Error(`${label} current-only layout failed: ${JSON.stringify(result)}`);
    console.log(`PASS ${label} current-only week: ${JSON.stringify(result)}`);
  }
  for (const [label, width, height] of [['desktop', 1440, 1000], ['mobile', 375, 844]]) {
    await ws.call('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: width < 600 });
    const weekComparisonLoaded = ws.waitEvent('Page.loadEventFired');
    await ws.call('Page.navigate', { url: origin + '/weeks/comparison.html' }); await weekComparisonLoaded;
    const result = await ws.evaluate(`(${weekCheck})(${JSON.stringify({ width })})`);
    if (result.noOverflow !== true) throw new Error(`${label} ordinary week comparison overflows with its table open: ${JSON.stringify(result)}`);
    console.log(`PASS ${label} ordinary week comparison: ${JSON.stringify(result)}`);
  }
  // The Wochenpuls card's „Verlauf als Tabelle“, opened, on a week holding every kind of cut cell: collect each
  // width's result and fail once, so one run shows every failing width.
  const cutFailures = [];
  for (const [label, width, height] of [['narrow phone', 320, 640], ['phone', 375, 844], ['desktop', 1440, 1000]]) {
    await ws.call('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: width < 600 });
    const cutLoaded = ws.waitEvent('Page.loadEventFired');
    await ws.call('Page.navigate', { url: origin + '/weeks/cut.html' }); await cutLoaded;
    try {
      const result = await ws.evaluate(`(${weekCheck})(${JSON.stringify({ width })})`);
      if (result.noOverflow !== true || !(result.summaryHeight >= 44)) throw new Error(`${width}px: ${JSON.stringify(result)}`);
      if (width === 320) {
        // Keyboard path: Tab from the summary lands on the scroll region, and its focus ring shows.
        await ws.evaluate(`document.querySelector('details.spark-table summary').focus()`);
        await ws.call('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9 });
        await ws.call('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9 });
        const focus = await ws.evaluate(`(() => { const el = document.activeElement;
          return { focused: el.tagName + '.' + el.className, wrapper: el.matches('.spark-table-scroll'), outline: getComputedStyle(el).outlineStyle }; })()`);
        if (!focus.wrapper || focus.outline !== 'solid') throw new Error(`${width}px: Tab from the summary focused ${focus.focused} with outline-style ${focus.outline}, not the table's scroll region with a solid ring`);
        result.tabFocus = focus;
      }
      console.log(`PASS ${label} cut week, table open: ${JSON.stringify(result)}`);
    } catch (error) { cutFailures.push(`${label}: ${error.message}`); }
  }
  if (cutFailures.length) throw new Error(`cut week sparkline table failed at ${cutFailures.length} width(s):\n${cutFailures.join('\n')}`);
  // Printing: the closed „Verlauf als Tabelle“ prints its rows (the Puls print block's ::details-content rule) at about
  // an A4 page's content width, and prints the same opened.
  await ws.call('Emulation.setDeviceMetricsOverride', { width: 680, height: 1000, deviceScaleFactor: 1, mobile: false });
  try {
    await ws.call('Emulation.setEmulatedMedia', { media: 'print' });
    const printLoaded = ws.waitEvent('Page.loadEventFired');
    await ws.call('Page.navigate', { url: origin + '/weeks/cut.html' }); await printLoaded;
    if (!await ws.evaluate(`CSS.supports('selector(::details-content)')`)) {
      const { product } = await ws.call('Browser.getVersion');
      throw new Error(`Chrome at ${chrome} (${product}) lacks ::details-content; need Chrome/Chromium 131+. Set CHROME_BIN to a newer executable.`);
    }
    const printCheck = `(() => {
      const details = document.querySelector('details.spark-table');
      if (!details) throw new Error('print: details.spark-table is missing');
      const rows = [...details.querySelectorAll('tbody tr')];
      if (rows.length !== 4) throw new Error('print: expected the fixture\\'s 4 weeks, found ' + rows.length + ' rows');
      const printed = rows.map(row => ({ week: row.querySelector('th').textContent, visible: row.checkVisibility(),
        height: row.getBoundingClientRect().height, lastRight: row.lastElementChild.getBoundingClientRect().right }));
      const bad = printed.find(row => !row.visible || !(row.height > 0) || row.lastRight > innerWidth);
      if (bad) throw new Error('print (' + (details.open ? 'open' : 'closed') + '): row ' + bad.week + ' checkVisibility() ' + bad.visible
        + ', height ' + bad.height + ', last cell ends at ' + bad.lastRight + ' of ' + innerWidth + 'px');
      const summary = getComputedStyle(details.querySelector('summary'));
      const overflowX = getComputedStyle(details.querySelector('.spark-table-scroll')).overflowX;
      if (overflowX !== 'visible') throw new Error('print: the scroll wrapper computes overflow-x ' + overflowX + ', which can clip the table');
      if (summary.listStyleType !== 'none' || summary.minHeight !== '0px') throw new Error('print: the summary computes list-style-type '
        + summary.listStyleType + ' and min-height ' + summary.minHeight + ', not a plain caption');
      return { open: details.open, innerWidth, rows: printed.length, lastRight: Math.max(...printed.map(row => row.lastRight)), overflowX };
    })()`;
    const closed = await ws.evaluate(printCheck);
    await ws.evaluate(`document.querySelector('details.spark-table').open = true`);
    const opened = await ws.evaluate(printCheck);
    console.log(`PASS print cut week sparkline table: ${JSON.stringify({ closed, opened })}`);
  } finally {
    await ws.call('Emulation.setEmulatedMedia', { media: '' });
    const loaded = ws.waitEvent('Page.loadEventFired'); await ws.call('Page.reload'); await loaded;
  }
  for (const [label, width, height] of [['desktop', 1440, 1000], ['mobile', 390, 844]]) {
    await ws.call('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: width < 600 });
    const radarLoaded = ws.waitEvent('Page.loadEventFired');
    await ws.call('Page.navigate', { url: origin + '/radar/radar.html' }); await radarLoaded;
    console.log(`PASS ${label} radar filter: ${JSON.stringify(await ws.evaluate(`(${radarCheck})()`))}`);
  }
  // The "Nächste Sitzungswoche" line follows the reader's date: freeze `new Date()` per case
  // (registered before the page's own script runs) and reload. The fixture page was built on 2026-09-15
  // for KW 24; the synthetic calendar plans KW 24, 26, 28, 41, 42, 45, ... (tests/test_sitzungskalender.py).
  await ws.call('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
  const frozenDate = (iso) => `(() => { const FIXED = Date.parse(${JSON.stringify(iso + 'T10:00:00Z')}), Real = Date;
    class Frozen extends Real { constructor(...args) { if (args.length === 0) super(FIXED); else super(...args); } static now() { return FIXED; } }
    window.Date = Frozen; window.__errors = []; window.addEventListener('error', (event) => window.__errors.push(String(event.message))); })();`;
  let frozenId = null;
  for (const expected of [
    { label: 'build date (fallback)', date: '2026-09-15', fallback: true },
    { label: 'sitzungsfreie week', date: '2026-09-30', lead: 'Nächste Sitzungswoche:', range: '5.–9. Oktober 2026', kw: '(KW 41)', gap: 'Seit KW 24 lagen laut Sitzungskalender 2 weitere Sitzungswochen; sie sind hier noch nicht ausgewertet.', datetimes: ['2026-10-05', '2026-10-09'] },
    { label: 'inside a later Sitzungswoche', date: '2026-11-04', lead: 'Sitzungswoche läuft:', range: '2.–6. November 2026', kw: '(KW 45)', gap: 'Seit KW 24 lagen laut Sitzungskalender 4 weitere Sitzungswochen', datetimes: ['2026-11-02', '2026-11-06'] },
    { label: 'weekend after a Sitzungswoche', date: '2026-10-17', lead: 'Nächste Sitzungswoche:', range: '2.–6. November 2026', kw: '(KW 45)', gap: 'Seit KW 24 lagen laut Sitzungskalender 4 weitere Sitzungswochen', datetimes: ['2026-11-02', '2026-11-06'] },
    { label: 'the shown running week', date: '2026-06-10', hidden: true },
    { label: 'past the last listed week', date: '2027-06-01', hidden: true },
  ]) {
    if (frozenId) await ws.call('Page.removeScriptToEvaluateOnNewDocument', { identifier: frozenId });
    frozenId = (await ws.call('Page.addScriptToEvaluateOnNewDocument', { source: frozenDate(expected.date) })).identifier;
    const loaded = ws.waitEvent('Page.loadEventFired');
    await ws.call('Page.navigate', { url: origin + '/next-sitting/next-sitting.html' }); await loaded;
    console.log(`PASS next sitting, reader on ${expected.date}: ${JSON.stringify(await ws.evaluate(`(${nextSittingCheck})(${JSON.stringify(expected)})`))}`);
  }
  await ws.call('Page.removeScriptToEvaluateOnNewDocument', { identifier: frozenId });
  await checkComponents(origin, frozenDate);
  for (const [label, width, height] of [['desktop', 1440, 1000], ['phone', 375, 812], ['narrow phone', 320, 640]]) {
    for (const [scheme, ground] of [['light', 'rgb(255, 255, 255)'], ['dark', 'rgb(35, 36, 39)']]) {
      await ws.call('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: width < 600 });
      await ws.call('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: scheme }] });
      for (const [name, query, options] of [
        ['filter', '', { ground }],
        ['?politikfeld preload', '?politikfeld=Verkehr&politikfeld=Nichtda', { ground, preload: ['Verkehr'] }],
        ['?politikfeld preload of two', '?politikfeld=Verkehr&politikfeld=Gesundheit', { ground, preload: ['Verkehr', 'Gesundheit'] }],
      ]) {
        const loaded = ws.waitEvent('Page.loadEventFired');
        await ws.call('Page.navigate', { url: origin + '/archive/votes/index.html' + query }); await loaded;
        console.log(`PASS ${label} ${scheme} votes archive ${name}: ${JSON.stringify(await ws.evaluate(`(${votesArchiveCheck})(${JSON.stringify(options)})`))}`);
      }
      for (const [name, disabled, media] of [['without JavaScript', true, ''], ['print', false, 'print']]) {
        await ws.call('Emulation.setScriptExecutionDisabled', { value: disabled });
        await ws.call('Emulation.setEmulatedMedia', { media, features: [{ name: 'prefers-color-scheme', value: scheme }] });
        const loaded = ws.waitEvent('Page.loadEventFired');
        await ws.call('Page.navigate', { url: origin + '/archive/votes/index.html' }); await loaded;
        const step = JSON.stringify(disabled ? { noscript: true } : { print: true });
        console.log(`PASS ${label} ${scheme} votes archive ${name}: ${JSON.stringify(await ws.evaluate(`(${votesArchiveCheck})(${step})`))}`);
        await ws.call('Emulation.setScriptExecutionDisabled', { value: false });
      }
    }
  }
  await ws.call('Emulation.setEmulatedMedia', { media: '', features: [] });
  await checkTextPages(origin);
  await checkAnalysen(origin);
  await checkSittings(origin + '/sittings/index.html');
  await checkDossier(origin, py, publicDir);
  await checkDisplay(origin);
  // The Abgeordnete list: its search (each case on a freshly loaded page) and its tables at phone, tablet and desktop widths. Collect the
  // failures and throw once, so one run shows every failing case and width.
  {
    const abgeordneteCheck = fs.readFileSync(path.join(__dirname, 'abgeordnete_browser_check.js'), 'utf8');
    const abgeordneteFixture = spawnSync(py, [path.join(__dirname, 'abgeordnete_browser_fixture.py'), path.join(publicDir, 'people')], { cwd: root, encoding: 'utf8', timeout: 30000 });
    if (abgeordneteFixture.status !== 0) throw new Error(`Abgeordnete fixture generation failed (${py}): ${abgeordneteFixture.error?.message || abgeordneteFixture.stderr || abgeordneteFixture.stdout}`);
    const abgeordneteFailures = [];
    const openAbgeordnete = async (width) => {
      await ws.call('Emulation.setDeviceMetricsOverride', { width, height: 844, deviceScaleFactor: 1, mobile: width < 600 });
      const loaded = ws.waitEvent('Page.loadEventFired');
      await ws.call('Page.navigate', { url: origin + '/people/abgeordnete/index.html' }); await loaded;
    };
    await openAbgeordnete(1440);
    const caseNames = await ws.evaluate(`(${abgeordneteCheck})({ list: true })`);
    for (const name of caseNames) {
      await openAbgeordnete(1440);
      try { await ws.evaluate(`(${abgeordneteCheck})(${JSON.stringify({ case: name })})`); }
      catch (error) { abgeordneteFailures.push(error.message); }
    }
    for (const width of [320, 375, 760, 761, 1440]) {
      await openAbgeordnete(width);
      try { await ws.evaluate(`(${abgeordneteCheck})(${JSON.stringify({ width })})`); }
      catch (error) { abgeordneteFailures.push(error.message); }
    }
    await ws.call('Emulation.setEmulatedMedia', { media: 'print', features: [] });
    await openAbgeordnete(1440);
    try { await ws.evaluate(`(${abgeordneteCheck})({ width: 1440, print: true })`); }
    catch (error) { abgeordneteFailures.push(error.message); }
    await ws.call('Emulation.setEmulatedMedia', { media: '', features: [] });
    if (abgeordneteFailures.length) throw new Error(`Abgeordnete list check failed ${abgeordneteFailures.length} time(s):\n${abgeordneteFailures.join('\n')}`);
    console.log(`PASS Abgeordnete list: ${caseNames.length} search cases, 5 widths, print`);
    const personCheck = fs.readFileSync(path.join(__dirname, 'person_page_browser_check.js'), 'utf8');
    for (const [label, width, height] of [['desktop', 1280, 900], ['phone', 375, 812], ['narrow phone', 320, 640]]) {
      for (const [scheme, media, ground] of [['light', '', 'rgb(255, 255, 255)'], ['dark', '', 'rgb(35, 36, 39)'], ['dark', 'print', 'rgb(255, 255, 255)']]) {
        await ws.call('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: width < 600 });
        await ws.call('Emulation.setEmulatedMedia', { media, features: [{ name: 'prefers-color-scheme', value: scheme }] });
        const loaded = ws.waitEvent('Page.loadEventFired');
        await ws.call('Page.navigate', { url: origin + '/people/abgeordnete/person.html' }); await loaded;
        console.log(`PASS ${label} ${media || scheme} person page: ${JSON.stringify(await ws.evaluate(`(${personCheck})(${JSON.stringify({ ground, print: media === 'print' })})`))}`);
      }
    }
    await ws.call('Emulation.setEmulatedMedia', { media: '', features: [] });
  }
  for (const [label, width, height] of [['desktop', 1440, 1000], ['mobile', 390, 844]]) {
    await ws.call('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: width < 600 });
    for (const [name, file] of [['overview', '/site/index.html'], ['detail', '/site/detail.html']]) {
      const loaded = ws.waitEvent('Page.loadEventFired'); await ws.call('Page.navigate', { url: origin + file }); await loaded;
      const expression = `(${check})()`;
      const result = await ws.evaluate(expression);
      if (name === 'overview') {
        const initialQuery = 'FU\u0308R';
        const loadedInitial = ws.waitEvent('Page.loadEventFired');
        await ws.call('Page.navigate', { url: origin + '/site/index.html?q=' + encodeURIComponent(initialQuery) }); await loadedInitial;
        const initialResult = await ws.evaluate(`(${check})({ initial: true })`);
        console.log(`PASS ${label} overview initial folded query/history: ${JSON.stringify(initialResult)}`);
      }
      console.log(`PASS ${label} ${name}: ${JSON.stringify(result)}`);
    }
  }
}
main().catch(error => { console.error(`FAIL bills browser check: ${error.stack || error}`); process.exitCode = 1; }).finally(async () => {
  ws?.close(); server?.close();
  if (browser?.pid && browser.exitCode === null && browser.signalCode === null) {
    browser.kill('SIGTERM');
    await Promise.race([once(browser, 'exit'), delay(2000)]);
    if (browser.exitCode === null && browser.signalCode === null) { browser.kill('SIGKILL'); await once(browser, 'exit'); }
  }
  // Chrome's helper processes can still write into the profile while it is removed (ENOTEMPTY).
  fs.rmSync(temp, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
});
