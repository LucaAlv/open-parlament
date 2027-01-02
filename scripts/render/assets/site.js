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

  /* A link to a group opens it, or the reader lands on a closed line. Closing one
     whose line stuck to the top puts that line back in view: its rows are gone,
     and the page would stand somewhere in the next group. */
  const unfold = (hash) => {
    const target = document.getElementById(hash.slice(1));
    if (!target?.matches("details.fold") || target.open) return null;
    target.open = true;
    return target;
  };
  document.addEventListener("click", (event) => {
    const link = event.target.closest('a[href^="#"]');
    if (link) unfold(link.hash);
  });
  const arrive = () => unfold(window.location.hash)?.scrollIntoView();
  window.addEventListener("hashchange", arrive);
  arrive();
  document.addEventListener("click", (event) => {
    const line = event.target.closest("details.fold[open] > summary");
    if (!line) return;
    const group = line.parentElement;
    if (group.getBoundingClientRect().top < 0) group.addEventListener("toggle", () => group.scrollIntoView(), { once: true });
  });

  /* Charts. A pointer over one panel shows the value of the same period in every
     panel beside it. The tables hold all of them, so nothing here is only here. */
  document.querySelectorAll("[data-periods]").forEach((group) => {
    const periods = JSON.parse(group.dataset.periods);
    const start = Number(group.dataset.start);
    const step = (Number(group.dataset.end) - start) / periods.length;
    const panels = [...group.querySelectorAll("[data-readings]")].map((panel) => {
      const cross = document.createElement("div");
      const tip = document.createElement("div");
      cross.className = "cross";
      tip.className = "tip";
      cross.hidden = tip.hidden = true;
      const plot = panel.querySelector(".plot");
      plot.append(cross, tip);
      return { plot, cross, tip, readings: JSON.parse(panel.dataset.readings) };
    });
    let shown = -1;
    const show = (index) => {
      if (index === shown) return;
      shown = index;
      panels.forEach(({ plot, cross, tip, readings }) => {
        cross.hidden = tip.hidden = index < 0;
        if (index < 0) return;
        const x = start + (index + 0.5) * step;
        cross.style.left = `${x * 100}%`;
        tip.textContent = `${periods[index]}: ${readings[index]}`;
        // Not offsetWidth and clientWidth: rounded to whole pixels, they let the value stick out of its chart.
        const room = plot.getBoundingClientRect().width, width = tip.getBoundingClientRect().width;
        tip.style.left = `${Math.max(0, Math.min(x * room - width / 2, room - width))}px`;
      });
    };
    panels.forEach(({ plot }) => {
      const at = (event) => {
        const box = plot.getBoundingClientRect();
        const index = Math.floor(((event.clientX - box.left) / box.width - start) / step);
        show(Math.max(0, Math.min(index, periods.length - 1)));
      };
      plot.addEventListener("pointermove", at);
      plot.addEventListener("pointerdown", at);
      plot.addEventListener("pointerleave", (event) => { if (event.pointerType === "mouse") show(-1); });
    });
    document.addEventListener("pointerdown", (event) => { if (!event.target.closest(".plot")) show(-1); });
  });

  /* The controls stay off the paper, so a line that only print shows says what
     a list is narrowed by. */
  const chosenLine = (count) => {
    const line = document.createElement("p");
    line.className = "note chosen";
    line.hidden = true;
    count.before(line);
    return (choices) => {
      line.textContent = choices.join(" · ");
      line.hidden = !choices.length;
    };
  };
  const choice = (button, value) => `${button.closest("fieldset").querySelector("legend").textContent}: ${value}`;
  const searched = (field) => (field.value.trim() ? [`Suche: „${field.value.trim()}“`] : []);
  // Accents and ß are not needed to find a name: "Dagdelen" finds "Dağdelen", "Drossmann" "Droßmann".
  const fold = (text) => text.toLowerCase().replace(/ß/g, "ss").normalize("NFD").replace(/\p{M}/gu, "");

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
    const printChoice = count && chosenLine(count);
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
      printChoice(["politikfeldChip", "fraktionChip"].filter((key) => chosen[key].length).map((key) => {
        const own = chips.filter((chip) => key in chip.dataset && pressed(chip));
        // What a Ja-Mehrheit means on an inverted vote stands beside the buttons.
        const note = own[0].closest(".filter").querySelector(".note");
        return choice(own[0], own.map((chip) => chip.textContent).join(", ")) + (note ? `. ${note.textContent}` : "");
      }));
    };
    chips.forEach((chip) => chip.addEventListener("click", () => { press(chip, !pressed(chip)); apply(); }));
    const asked = new URLSearchParams(window.location.search).getAll("politikfeld");
    chips.filter((chip) => asked.includes(chip.dataset.politikfeldChip)).forEach((chip) => press(chip, true));
    if (count) apply();
  }

  /* Search and Fraktion filter over the lists of abgeordnete/index.html. */
  const people = document.querySelector("[data-person-lists]");
  if (people) {
    const search = document.querySelector("[data-mp-search]");
    const parties = [...document.querySelectorAll("[data-party-filter]")];
    const former = people.querySelector("[data-former-mps]");
    const none = people.querySelector("[data-no-results]");
    const count = document.querySelector("[data-mp-count]");
    const printChoice = chosenLine(count);
    // Who spoke without being an MdB has no Fraktion here, so only the search narrows that list.
    const lists = [["[data-mp-row]", true], ["[data-former-mp-row]", true], ["[data-redner-row]", false]].map(([selector, byParty]) => {
      const rows = [...people.querySelectorAll(selector)].map((row) => ({ row, text: fold(row.dataset.search), party: row.dataset.party }));
      const count = document.querySelector(`[data-count-of="${selector.slice("[data-".length, -"-row]".length)}"]`);
      const link = count?.closest("a");
      return { rows, byParty, count, link, target: link?.getAttribute("href"), box: rows[0]?.row.closest("[data-person-lists] > *"), shown: rows.length };
    });
    const [, formerList] = lists;
    let party = "";
    // Set while the former members' list is open only because a filter found someone in it.
    let openedHere = false;
    const apply = () => {
      // Trimmed after folding: a pasted combining mark before a space is gone only then.
      const query = fold(search.value).trim();
      const filtering = Boolean(query || party);
      lists.forEach((list) => {
        list.shown = 0;
        list.rows.forEach(({ row, text, party: own }) => {
          row.hidden = !(text.includes(query) && (!list.byParty || !party || own === party));
          if (!row.hidden) list.shown += 1;
        });
        if (list.box) list.box.hidden = !list.shown;
        if (list.count) list.count.textContent = list.shown.toLocaleString("de-DE");
        // A hidden list cannot be gone to, so its number is no link until it is back.
        if (list.box?.hidden) list.link?.removeAttribute("href");
        else list.link?.setAttribute("href", list.target);
      });
      if (former && filtering && formerList.shown && !former.open) {
        former.open = openedHere = true;
      } else if (former && openedHere && !(filtering && formerList.shown)) {
        former.open = openedHere = false;
      }
      none.hidden = !filtering || lists.some((list) => list.shown);
      const pressed = parties.find((button) => party && button.dataset.partyFilter === party);
      printChoice([...(pressed ? [choice(pressed, party)] : []), ...searched(search)]);
    };
    former?.addEventListener("toggle", () => {
      if (!former.open) openedHere = false;
    });
    search.addEventListener("input", apply);
    parties.forEach((button) => button.addEventListener("click", () => {
      party = party === button.dataset.partyFilter ? "" : button.dataset.partyFilter;
      parties.forEach((other) => other.setAttribute("aria-pressed", String(other.dataset.partyFilter === party)));
      apply();
    }));
    apply();
  }

  /* Wahlperiode buttons and search over overview.html. ?wahlperiode=20 presses a
     button on load, and a press writes it, so a narrowed list can be linked. */
  const sittings = document.querySelector("[data-sittings]");
  const sittingSearch = document.querySelector("[data-sitting-search]");
  if (sittings && sittingSearch) {
    const groups = [...sittings.querySelectorAll("[data-wahlperiode]")].map((group) => ({
      group, period: group.dataset.wahlperiode, rows: [...group.querySelectorAll("[data-sitting]")],
    }));
    const buttons = [...document.querySelectorAll("[data-wahlperiode-button]")];
    const none = sittings.querySelector("[data-no-results]");
    const count = document.querySelector("[data-sitting-count]");
    const all = count.textContent;
    const printChoice = chosenLine(count);
    // A row says "Sitzung 21/84 02.06.2026". A number is found from its first digit on, so "2.6.2026" is no hit
    // in "12.06.2026", and with or without leading zeros; one typed with a zero is complete ("02" is not "20").
    const finder = (query) => {
      const parts = query.split(/(\d+)/).map((part, index) => {
        if (index % 2 === 0) return part.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/\s+/g, "\\s+");
        const bare = part.replace(/^0+(?=\d)/, "");
        return `0*${bare}${bare === part ? "" : "(?!\\d)"}`;
      });
      return new RegExp((/^\d/.test(query) ? "(?:^|\\D)" : "") + parts.join(""), "i");
    };
    let period = "";
    const apply = () => {
      const query = sittingSearch.value.trim();
      // No row's text is this long, and a pasted page would be too large a pattern.
      const found = finder(query.slice(0, 100));
      let shown = 0;
      groups.forEach(({ group, period: own, rows }) => {
        let left = 0;
        rows.forEach((row) => {
          row.hidden = !((!period || own === period) && found.test(row.dataset.sitting));
          if (!row.hidden) left += 1;
        });
        group.hidden = !left;
        shown += left;
      });
      none.hidden = shown > 0;
      buttons.forEach((button) => button.setAttribute("aria-pressed", String(button.dataset.wahlperiodeButton === period)));
      const active = buttons.find((button) => period && button.dataset.wahlperiodeButton === period);
      const name = active?.textContent.replace(/ \(.*\)$/, "").replace(/\.$/, ". Wahlperiode");
      printChoice([...(active ? [choice(active, name)] : []), ...searched(sittingSearch)]);
      count.textContent = query || period ? `${shown.toLocaleString("de-DE")} von ${all}` : all;
    };
    const choose = (value) => {
      period = value;
      apply();
      try {
        const url = new URL(window.location.href);
        if (value) url.searchParams.set("wahlperiode", value);
        else url.searchParams.delete("wahlperiode");
        window.history.replaceState(window.history.state, "", url);
      } catch (_) { /* a page opened from disk may refuse the new URL */ }
    };
    buttons.forEach((button) => button.addEventListener("click", () => {
      const value = button.dataset.wahlperiodeButton;
      choose(value === period ? "" : value);
    }));
    sittingSearch.addEventListener("input", apply);
    // Only the first value counts. One that no button carries leaves the list whole and the URL without it.
    const asked = new URLSearchParams(window.location.search).get("wahlperiode");
    if (asked !== null) choose(buttons.some((button) => button.dataset.wahlperiodeButton === asked) ? asked : "");
    else if (sittingSearch.value) apply();
  }

  /* Search and year over bills/index.html. ?q= and ?year= narrow the list on load,
     and a change writes them, so a narrowed list can be linked. Each year chosen is
     a step Back returns from. A year with a hit is open while the list is narrowed; afterwards each is as the reader left it. */
  const bills = document.querySelector("[data-bills]");
  const billSearch = document.querySelector("[data-bill-search]");
  if (bills && billSearch) {
    const yearField = document.querySelector('.filters select[name="year"]');
    const years = [...bills.querySelectorAll("[data-year]")].map((group) => ({
      group,
      year: group.dataset.year,
      months: [...group.querySelectorAll("[data-month]")].map((heading) => ({
        heading,
        rows: [...heading.nextElementSibling.children].map((row) => ({ row, text: fold(`${row.querySelector(".official").textContent} ${row.dataset.bill}`) })),
      })),
    }));
    const none = bills.querySelector("[data-no-results]");
    const count = document.querySelector("[data-bill-count]");
    const all = count.textContent;
    const printChoice = chosenLine(count);
    // Which years the reader had open before the list was narrowed; null while it is whole.
    let before = null;
    const apply = () => {
      const words = fold(billSearch.value).split(/\s+/).filter(Boolean);
      const chosen = yearField?.value || "";
      const narrowed = Boolean(words.length || chosen);
      if (narrowed && !before) before = years.map(({ group }) => group.open);
      let shown = 0;
      years.forEach(({ group, year, months }, index) => {
        let left = 0;
        months.forEach(({ heading, rows }) => {
          let hits = 0;
          rows.forEach(({ row, text }) => {
            row.hidden = !((!chosen || year === chosen) && words.every((word) => text.includes(word)));
            if (!row.hidden) hits += 1;
          });
          heading.hidden = !hits;
          left += hits;
        });
        group.hidden = !left;
        if (narrowed) group.open = left > 0;
        else if (before) group.open = before[index];
        shown += left;
      });
      if (!narrowed) before = null;
      none.hidden = shown > 0;
      printChoice([...(chosen ? [`${yearField.closest("label").querySelector("span").textContent}: ${chosen}`] : []), ...searched(billSearch)]);
      count.textContent = narrowed ? `${shown.toLocaleString("de-DE")} von ${all}` : all;
    };
    const change = (step) => {
      apply();
      try {
        const url = new URL(window.location.href);
        [["q", billSearch.value.trim()], ["year", yearField?.value]].forEach(([key, value]) => {
          if (value) url.searchParams.set(key, value);
          else url.searchParams.delete(key);
        });
        if (step) window.history.pushState(null, "", url);
        else window.history.replaceState(window.history.state, "", url);
      } catch (_) { /* a page opened from disk may refuse the new URL */ }
    };
    billSearch.addEventListener("input", () => change(false));
    yearField?.addEventListener("change", () => change(true));
    // A year that no option carries leaves the list whole.
    const read = () => {
      const asked = new URLSearchParams(window.location.search);
      billSearch.value = asked.get("q") || "";
      const wanted = asked.get("year") || "";
      if (yearField) yearField.value = [...yearField.options].some((option) => option.value === wanted) ? wanted : "";
      return asked.has("q") || asked.has("year");
    };
    window.addEventListener("popstate", () => { read(); apply(); });
    // What the browser kept in the fields of a reloaded page counts like a choice.
    const kept = [billSearch.value, yearField?.value || ""];
    if (read()) change(false);
    else if (kept.some(Boolean)) {
      billSearch.value = kept[0];
      if (yearField) yearField.value = kept[1];
      change(false);
    }
  }
})();
