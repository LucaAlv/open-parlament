# Contributing

## Fehler melden und Regeln

Fehler und Datenfehler werden als Issue gemeldet, über eines der [beiden Formulare](https://github.com/LucaAlv/open-parlament/issues/new/choose); dafür ist ein kostenloses GitHub-Konto nötig. Für Beiträge gelten die [Regeln für Beiträge](CODE_OF_CONDUCT.md). Sicherheitslücken gehören nicht in ein öffentliches Issue: siehe [SECURITY.md](SECURITY.md). Datenschutzanfragen und andere vertrauliche Anliegen nehmen das [vertrauliche Formular](https://github.com/LucaAlv/open-parlament/security/advisories/new) und [info-open-parlament@proton.me](mailto:info-open-parlament@proton.me) an.

## Development

Before your first fetch, check `.env.local`: the empty `DIP_API_KEY=` copied from `.env.example` overrides an exported key and makes the preview stop. Fill it in or remove the empty line. See [First-time setup (§2)](README.md#2-first-time-setup).

Run these from the repository root:

```bash
python3 -m unittest discover -s tests
```

Runs the fixture-based test suite without network access. See [First-time setup (§2)](README.md#2-first-time-setup).

The browser checks require Node 22 or newer and Chrome or Chromium 131 or newer
(the print checks need `::details-content`); CI uses
Node 24. They generate local fixtures and run in a temporary headless browser
profile, checking repeated speech-link keyboard activation, recipe copy,
responsive week-comparison layouts (including the Wochenpuls chart's table,
„Verlauf als Tabelle“, at 320px, 375px and in print), the week radar filter, the votes archive filter (also without JavaScript and in print), the Sitzungen page's Wahlperiode filter, search and list of excluded sittings, printing from the dark theme on the Puls, a dossier with a cut protocol file, a Gesetzesvorhaben page and Daten (the colours match a print from the light theme, and the dossier's closed list „Von DIP genannt, nicht gedruckt“ prints its rows), Daten's scrolling regions and code blocks by keyboard at 375px, Daten in each of its states (two releases, main alone, one release that is both, no release, no export; 320px to 1280px, both themes) and a link that opens one of its recipes, the search and the phone layout of the Abgeordnete list, a Personenseite (light, dark and print, from 320px to 1280px), the "Nächste Sitzungswoche" line of `puls.html` for several reader dates, bill-search matching and URL/history, and the shared render layer's components on `dev/komponenten.html` (widths from 320px to 1280px, both themes and the theme switch, the data age, keyboard focus, forced colours, print and reduced motion):

```bash
node tests/run_bills_browser_check.mjs python3.13
```

Set `CHROME_BIN` if the browser is installed outside the standard locations.
CI runs these checks once, alongside the Python 3.13 lane.

The gstack pre-gate uses `python3.13 tests/run_pregate.py {files}`. It runs the
complete unit suite and browser checks for every selected lane, because automatic
lane discovery misses Python imports from `scripts/`. On this Mac, `python3.13`
resolves to uv's CPython, `~/.local/bin/python3.13`.

While introducing or changing `.gstack/pregate.json`, validate the branch's
configuration explicitly:

```bash
$HOME/.claude/skills/gstack/bin/gstack-pregate validate
$HOME/.claude/skills/gstack/bin/gstack-pregate --policy-from head --allow-repo-commands
```

Adjust the path if gstack is installed elsewhere. The default pre-gate reads
the configuration committed on `origin/main`.

```bash
scripts/preview_site.sh
```

Rebuilds the site from cached data and serves it locally. See [Everyday loop (§3)](README.md#3-everyday-loop) and [Server settings (§6)](README.md#6-server-settings).

```bash
scripts/preview_site.sh update --limit 5 --detail-limit 2
```

Fetches recent Bundestag data and builds dossiers; requires a `DIP_API_KEY`. See [Refreshing (§4)](README.md#4-refreshing) and [First-time setup (§2)](README.md#2-first-time-setup).
