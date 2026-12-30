"use strict";

// A media card's sections, shared by the six of them: the presentation (one category, large, one item to a
// page), then one rows section (one category, in rows or a beehive) in the band at the foot of the card.
// Each has a subheader that drops down the categories to pick from. The choices are dashboard-home-prefs.js; a card only says, per category, what
// its items are and how one is drawn:
//   items      the list
//   present    (page) the large view; `pages(items)` groups the items first, else a page is one item
//   cover      (item) one cover
//   words      (item) [name, second line], shown under the cover when labels are on
//   rowClass   added to a row of covers
//   strip      (items) a row drawn the card's own way instead of covers, while labels are off
//   per        (width) how many covers a row holds, else the shared count
//   labels     [previous, next] names for the chevrons
(function () {
  const PRESENT_LABELS = ["Previous title", "Next title"];
  const LIST_LABELS = ["Previous page", "Next page"];
  const BEEHIVE_ROWS = 2;

  const prefs = () => window.dashboardHomePrefs;
  const itemKey = item => String((item && (item.id || item.appid || item.image)) || "");
  const title = (card, category) => (prefs().categories(card).find(entry => entry[0] === category) || [])[2] || "";

  function node(tag, className, text) {
    const item = document.createElement(tag);

    item.className = className;
    if (text !== undefined) item.textContent = text;

    return item;
  }

  // A section's subheader: its category and a triangle, which drops down the others.
  function heading(card, part, category) {
    const head = node("h3", "modal-section-title");
    const button = node("button", "dashboard-home-section-pick");
    const caret = node("span", "dashboard-home-section-caret");
    const menu = node("div", "dashboard-home-card-menu");

    button.type = "button";
    caret.setAttribute("aria-hidden", "true");
    button.append(node("span", "dashboard-home-section-name", title(card, category)), caret);
    menu.setAttribute("popover", "auto");

    prefs().categories(card).forEach(([id, icon, words]) => {
      const item = node("button", "dashboard-home-card-menu-item");
      const glyph = node("span", `koti-icon koti-fa-${icon}`);

      item.type = "button";
      item.setAttribute("aria-pressed", String(id === category));
      glyph.setAttribute("aria-hidden", "true");
      item.append(glyph, node("span", "", words));
      item.addEventListener("click", () => {
        menu.hidePopover?.();
        prefs().set(card, part, id);
      });
      menu.appendChild(item);
    });

    button.popoverTargetElement = menu;
    prefs().placeMenu(menu, button, "start");
    head.append(button, menu);

    return head;
  }

  // One section: its subheader, then what it holds, if anything. The name also groups it for screen readers.
  function section(card, part, category, content) {
    const block = node("div", "dashboard-home-section");

    block.setAttribute("role", "group");
    block.setAttribute("aria-label", title(card, category));
    block.append(heading(card, part, category), ...(content ? [content] : []));

    return block;
  }

  // One line under a cover, faded out where it runs past it.
  function label(className, text) {
    const line = node("span", className, String(text || ""));

    window.dashboardRowTemplate.fade?.(line);

    return line;
  }

  function labelled(list, item) {
    const box = node("div", "dashboard-home-labelled");
    const [name, second] = list.words(item);

    box.append(list.cover(item), label("dashboard-home-jukebox-name", name));
    if (second) box.appendChild(label("dashboard-home-jukebox-by", second));

    return box;
  }

  // One house in a beehive, on every card: the footer's house tile, pointing down in one row and up in the next,
  // with its names in the tab under or over the point.
  function hiveTile(cover, names = []) {
    const box = node("div", "dashboard-home-hive-tile");

    [cover, ...names].forEach(part => box.appendChild(part));

    return box;
  }

  // One row of a beehive, on every card: its houses, turned down or up by the row's place.
  function hiveRow(houses, line, per, size, rowClass = "dashboard-home-library-covers") {
    const short = houses.length < per;
    const row = node("div", `dashboard-home-row dashboard-home-section-row ${rowClass}${short ? " is-short" : ""}`);

    row.style?.setProperty("--cover-count", String(per));
    // A house is cut to shape, which would cut off its own shadow: the cell around it casts it and is picked up.
    const cell = (house, blank = "") => {
      const box = node("span", `dashboard-home-hive${blank}`);

      box.appendChild(house);
      row.appendChild(box);
    };

    houses.forEach(house => {
      house.className = `dashboard-home-hive-tile ${line % 2 === 0 ? "is-down" : "is-up"}`;
      cell(house);
    });

    // Blanks keep a short later row half a step from the one it nests into.
    for (let n = houses.length; line > 0 && n < size; n += 1) {
      cell(node("span", "dashboard-home-hive-tile"), " is-blank");
    }

    return row;
  }

  // Both name lines are kept so a row's houses are one height.
  function house(list, item, named) {
    const [name, second] = named ? list.words(item) : [];

    return hiveTile(list.cover(item), named
      ? [label("dashboard-home-jukebox-name", name), label("dashboard-home-jukebox-by", second)] : []);
  }

  // The rows of one page, and how many items a page takes. A beehive's rows are in turn full and one short,
  // each centred, so the short ones sit half a step along.
  function lineSizes(view, rows, per) {
    const count = view === "beehive" ? Math.max(BEEHIVE_ROWS, rows) : rows;

    return Array.from({ length: count }, (unused, at) => (view === "beehive" && at % 2 ? Math.max(1, per - 1) : per));
  }

  function listView(card, category, list, ui, width, redraw) {
    const settings = prefs().shelf(card);
    const per = (list.per || window.dashboardShelfParts.coversFit)(width) || 4;
    const sizes = lineSizes(settings.view, settings.rows, per);
    const size = sizes.reduce((sum, count) => sum + count, 0);
    const pages = Math.ceil(list.items.length / size);
    // Kept as the first item showing, so a change of width keeps it in view.
    const at = (ui.at[category] || 0) < list.items.length ? ui.at[category] || 0 : 0;
    const page = Math.floor(at / size);
    const shown = list.items.slice(page * size, (page + 1) * size);
    const stack = node("div", settings.view === "beehive" ? "dashboard-home-rows is-beehive" : "dashboard-home-rows");
    const strip = list.strip && !settings.labels && settings.view === "rows";

    for (let line = 0, from = 0; line < sizes.length && from < shown.length; from += sizes[line], line += 1) {
      const items = shown.slice(from, from + sizes[line]);

      if (strip) {
        stack.appendChild(list.strip(items, per));
        continue;
      }

      if (settings.view === "beehive") {
        stack.appendChild(hiveRow(items.map(item => house(list, item, settings.labels)), line, per, sizes[line], list.rowClass));
        continue;
      }

      const short = items.length < per;
      const row = node("div", `dashboard-home-row dashboard-home-section-row ${list.rowClass || "dashboard-home-library-covers"}${short ? " is-short" : ""}`);

      row.style.setProperty("--cover-count", String(per));
      items.forEach(item => row.appendChild(settings.labels ? labelled(list, item) : list.cover(item)));

      // A short last row of a grid is padded so its covers stay in line with the ones above.
      for (let n = items.length; line > 0 && n < per; n += 1) {
        row.appendChild(node("span", "dashboard-home-library-cover is-blank"));
      }

      stack.appendChild(row);
    }

    return window.dashboardRowTemplate.paged(stack, pages, list.labels || LIST_LABELS, delta => {
      ui.at[category] = ((page + delta + pages) % pages) * size;
      redraw();
    });
  }

  // A picked category with nothing to show keeps its subheader, to pick another. "now" and the rows section's
  // own category are left out instead.
  const empty = (card, part, category) => (category === "now" ? null : section(card, part, category));

  function presentation(card, lists, ui, redraw) {
    const category = prefs().pres(card);
    const list = lists[category];

    if (!prefs().now(card) || !list) return null;

    const pages = !list.items.length ? [] : list.pages ? list.pages(list.items) : list.items;

    if (!pages.length) return empty(card, "pres", category);

    // The same item stays up when the list changes under it.
    const kept = list.pages ? -1 : pages.findIndex(item => itemKey(item) === ui.shown);
    let index = kept >= 0 ? kept : ui.index || 0;

    if (index < 0 || index >= pages.length) index = 0;

    ui.index = index;
    ui.shown = list.pages ? "" : itemKey(pages[index]);

    return section(card, "pres", category, window.dashboardRowTemplate.paged(
      list.present(pages[index]), pages.length, list.labels || PRESENT_LABELS, delta => {
        ui.index = (index + delta + pages.length) % pages.length;
        ui.shown = list.pages ? "" : itemKey(pages[ui.index]);
        redraw();
      }));
  }

  // Draws the card into ui.body under `head()`, unless nothing changed. True when it drew. The title row is
  // kept in place across redraws, so its open menu stays open.
  function draw(card, ui, { head, lists, redraw, extra = "" }) {
    ui.at = ui.at || {};

    const width = Number(ui.body.clientWidth) || 0;
    const settings = prefs().shelf(card);
    const list = lists[settings.category];
    const fits = list ? (list.per || window.dashboardShelfParts.coversFit)(width) : 0;
    const signature = () => JSON.stringify([Object.values(lists).map(entry => entry.items),
      settings, prefs().pres(card), prefs().now(card), ui.index, ui.at, fits, extra]);

    if (ui.signature === signature()) return false;

    const top = presentation(card, lists, ui, redraw);
    const rows = !settings.on || !list ? null : list.items.length
      ? section(card, "shelf", settings.category,
        listView(card, settings.category, list, ui, width, redraw))
      : settings.category === settings.base ? null : empty(card, "shelf", settings.category);
    const content = top ? [top] : [];

    prefs().blank(card, { pres: prefs().now(card) && !top, shelf: settings.on && !rows });

    if (rows) {
      const band = node("div", "dashboard-home-library-added dashboard-home-recent");

      band.append(rows);
      content.push(band);
    }

    if (ui.head && ui.body.children[0] === ui.head) {
      Array.from(ui.body.children).slice(1).forEach(child => child.remove());
      ui.body.append(...content);
    } else {
      ui.head = head();
      ui.body.replaceChildren(ui.head, ...content);
    }

    // Taken after drawing, which settles which item the presentation is on.
    ui.signature = signature();

    return true;
  }

  // A category past a card's first two is read only once this person shows it.
  const BASE = ["now", "added"];
  const extras = card => prefs().categories(card).map(([category]) => category)
    .filter(category => !BASE.includes(category));

  // The end of a card's address: the extra categories to ask for.
  function query(card) {
    const shelf = prefs().shelf(card);
    const wanted = extras(card).filter(category => (shelf.on && shelf.category === category)
      || (prefs().now(card) && prefs().pres(card) === category));

    return wanted.length ? `?lists=${wanted.join(",")}` : "";
  }

  // The card's extra categories as sections, from the reply's `more`, each drawn the way `make` says.
  function more(card, data, make) {
    const found = (data && data.more) || {};

    return Object.fromEntries(extras(card).map(category =>
      [category, make(Array.isArray(found[category]) ? found[category] : [], category)]));
  }

  const hasMore = data => Object.values((data && data.more) || {}).some(list => Array.isArray(list) && list.length);

  window.dashboardCardSections = { draw, query, more, hasMore, lineSizes, hiveTile, hiveRow };
})();
