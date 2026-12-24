// Row layout template: cells side by side, centred. When they do not fit they wrap into rows of even length
// (six make three and three). It only places cells: which cards use it, and when, is theirs to decide.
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
})();
