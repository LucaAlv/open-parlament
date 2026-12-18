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
})();
