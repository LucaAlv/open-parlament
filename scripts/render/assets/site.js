/* The one script of open-parlament. Every page reads in full without it. */
(() => {
  "use strict";

  /* Theme. The script in the page's head has already set data-theme, from the
     choice kept for this tab or from the system. */
  const THEME_KEY = "open-parlament-theme";
  const root = document.documentElement;
  const toggles = document.querySelectorAll("[data-theme-toggle]");
  const label = () => {
    const dark = root.dataset.theme === "dark";
    toggles.forEach((toggle) => {
      toggle.textContent = dark ? "Hell" : "Dunkel";
      toggle.setAttribute("aria-label", dark ? "Hell: helles Design einschalten" : "Dunkel: dunkles Design einschalten");
      toggle.dataset.ready = "";
    });
  };
  toggles.forEach((toggle) => {
    toggle.addEventListener("click", () => {
      root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
      label();
      try { window.sessionStorage.setItem(THEME_KEY, root.dataset.theme); } catch (_) { /* storage is off: the choice holds for this page */ }
    });
  });
  label();

  /* Data age, in the reader's calendar days. Worked out here, because an age
     written at build time would freeze exactly when an update fails. */
  const now = new Date();
  const today = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
  document.querySelectorAll("time[data-age]").forEach((time) => {
    const iso = time.getAttribute("datetime") || "";
    const day = /^\d{4}-\d{2}-\d{2}$/.test(iso) ? Date.parse(iso + "T00:00:00Z") : NaN;
    // Some engines roll 31 February over into March instead of refusing it.
    if (Number.isNaN(day) || new Date(day).toISOString().slice(0, 10) !== iso) return;
    const days = (today - day) / 86400000;
    if (days < 1) return;
    time.append(days === 1 ? " (vor 1 Tag)" : ` (vor ${days.toLocaleString("de-DE")} Tagen)`);
  });

  /* Vote filters (votes/index.html). A row shows when one of the pressed
     Politikfelder is its own and one of the pressed Fraktionen backed the
     Vorlage: with a Ja majority, or on an inverted vote "für den Antrag".
     ?politikfeld=Migration, which may repeat, presses a button on load. */
  const archive = document.querySelector("[data-archive]");
  if (archive) {
    const rows = [...archive.querySelectorAll("[data-row]")].map((row) => {
      const positions = JSON.parse(row.dataset.fraktionPositions);
      const backing = Object.keys(positions).filter((name) => positions[name] === "yes" || positions[name] === "für den Antrag");
      return { row, month: row.dataset.month, values: { fraktionChip: backing, politikfeldChip: JSON.parse(row.dataset.politikfelder) } };
    });
    const headings = archive.querySelectorAll("h2[data-month]");
    const chips = [...document.querySelectorAll("[data-fraktion-chip], [data-politikfeld-chip]")];
    const none = archive.querySelector("[data-no-results]");
    const count = document.querySelector("[data-archive-count]");
    const all = count?.textContent;
    const pressed = (chip) => chip.getAttribute("aria-pressed") === "true";
    const press = (chip, on) => chip.setAttribute("aria-pressed", String(on));
    const apply = () => {
      const chosen = { fraktionChip: [], politikfeldChip: [] };
      chips.filter(pressed).forEach((chip) => Object.keys(chosen).forEach((key) => {
        if (key in chip.dataset) chosen[key].push(chip.dataset[key]);
      }));
      const months = new Set();
      let shown = 0;
      rows.forEach(({ row, month, values }) => {
        row.hidden = !Object.keys(chosen).every((key) => !chosen[key].length || chosen[key].some((name) => values[key].includes(name)));
        if (row.hidden) return;
        shown += 1;
        months.add(month);
      });
      headings.forEach((heading) => { heading.hidden = !months.has(heading.dataset.month); });
      none.hidden = shown > 0;
      count.textContent = chips.some(pressed)
        ? `${shown.toLocaleString("de-DE")} von ${Number(count.dataset.total).toLocaleString("de-DE")} Abstimmungen`
        : all;
    };
    chips.forEach((chip) => chip.addEventListener("click", () => { press(chip, !pressed(chip)); apply(); }));
    const asked = new URLSearchParams(window.location.search).getAll("politikfeld");
    chips.filter((chip) => asked.includes(chip.dataset.politikfeldChip)).forEach((chip) => press(chip, true));
    if (count) apply();
  }
})();
