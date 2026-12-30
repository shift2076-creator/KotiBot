// Row layout templates: which cards use one, and when, is theirs to decide.
// dashboardRow places cells side by side, centred, wrapping into rows of even length (six make three and three).
// dashboardRowTemplate builds a card's paged rows and columns, chevrons included.
(function () {
  // width/height: one cell. min: how narrow a cell may get to stay on its line (width by default). gap:
  // between cells. lineGap: between rows. max: the width available. Returns each cell's [x, y], the cell width used, the
  // block's size and the row it ended in (0 the first, 1 a later one).
  function row(count, { width, height, gap, lineGap = gap, max = 0, min = width }) {
    if (!count) return { points: [], cell: width, width: 0, height: 0, end: 0 };

    // A cell that may narrow gives up the gaps first, so it fits by its narrowest width alone.
    const fits = min < width ? Math.floor(max / min) : Math.floor((max + gap) / (width + gap));
    const lines = max ? Math.ceil(count / Math.max(1, fits)) : 1;
    const per = Math.ceil(count / lines);
    const cell = max ? Math.max(min, Math.min(width, (max - (per - 1) * gap) / per)) : width;
    const space = max && per > 1 ? Math.max(0, Math.min(gap, (max - per * cell) / (per - 1))) : gap;
    const wide = per * cell + (per - 1) * space;
    const points = Array.from({ length: count }, (_, i) => {
      const line = Math.floor(i / per);
      const length = Math.min(per, count - line * per);
      const left = (wide - (length * cell + (length - 1) * space)) / 2;

      return [left + (i % per) * (cell + space), line * (height + lineGap)];
    });

    return { points, cell, width: wide, height: lines * height + (lines - 1) * lineGap, end: lines > 1 ? 1 : 0 };
  }

  window.dashboardRow = row;

  // A card's contents in rows and aligned columns, a page at a time, with a chevron down each side. The template
  // owns the chevrons and, in style.css ("Row template"), their spacing; a card says what goes in a page.
  function chevron(side, label, press) {
    const button = document.createElement("button");
    const glyph = document.createElement("span");

    button.className = `dashboard-home-pager is-${side}`;
    button.type = "button";
    button.title = label;
    button.setAttribute("aria-label", label);
    glyph.className = `koti-icon koti-fa-chevron-${side === "previous" ? "left" : "right"}`;
    glyph.setAttribute("aria-hidden", "true");
    button.appendChild(glyph);
    button.addEventListener("click", press);

    return button;
  }

  // Contents with their chevrons beside them, looping round at either end. None when there is only one page.
  function paged(content, pages, [previous, next], turn) {
    const box = document.createElement("div");

    box.className = "dashboard-home-paged";
    box.append(content, ...(pages < 2 ? [] : [
      chevron("previous", previous, () => turn(-1)),
      chevron("next", next, () => turn(1))
    ]));

    return box;
  }

  // One page of a list, in as many rows as asked for. A single short row sits in the middle; in a taller block
  // the last row is padded with blanks so its cells stay in line with the ones above.
  function grid({ list, page, per, rows, rowClass, itemClass, tile }) {
    const shown = list.slice(page * per * rows, (page + 1) * per * rows);
    const lines = [];

    for (let at = 0; at < shown.length; at += per) {
      const line = shown.slice(at, at + per);
      const box = document.createElement("div");

      box.className = `dashboard-home-row ${rowClass}${shown.length < per ? " is-short" : ""}`;
      box.style.setProperty("--cover-count", String(per));
      line.forEach(item => box.appendChild(tile(item)));

      for (let n = line.length; shown.length > per && n < per; n += 1) {
        const blank = document.createElement("span");

        blank.className = `${itemClass} is-blank`;
        box.appendChild(blank);
      }

      lines.push(box);
    }

    if (lines.length === 1) return lines[0];

    const stack = document.createElement("div");

    stack.className = "dashboard-home-rows";
    stack.append(...lines);

    return stack;
  }

  // A label too long for its tile fades out instead of ending in "…". A name with two lines to use fades at the
  // end of the first and shows the end of the name on the second.
  const sizes = typeof window.ResizeObserver === "function"
    ? new window.ResizeObserver(entries => entries.forEach(entry => fit(entry.target))) : null;

  function part(className, text) {
    const span = document.createElement("span");

    span.className = className;
    span.textContent = text;

    return span;
  }

  function fit(node) {
    const full = node.dataset.full;

    if (full === undefined) {
      node.classList.toggle("is-clipped", node.scrollWidth > node.clientWidth);
      return;
    }

    node.classList.remove("is-split");
    node.textContent = full;

    if (node.scrollHeight <= node.clientHeight + 1) return;

    const tail = part("dashboard-fade-tail", "");

    // The first line already reads the whole name out.
    tail.setAttribute("aria-hidden", "true");
    tail.appendChild(part("", full));
    node.classList.add("is-split");
    node.replaceChildren(part("dashboard-fade-head", full), tail);
  }

  // Fits the label now that it has a size, and again whenever that changes.
  function fade(node, { lines = 1 } = {}) {
    if (!sizes) return;

    if (lines > 1) node.dataset.full = node.textContent;
    else node.classList.add("dashboard-fade");

    sizes.observe(node);
  }

  window.dashboardRowTemplate = { chevron, paged, grid, fade };
})();
