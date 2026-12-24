// Honeycomb layout template. Each section zigzags between two rows, half a step at a time. Section 0 starts
// top left; every later section starts one section space after the last, in the row the last one did not end
// in. It only places cells: which cards use it, and when, is theirs to decide.
(function () {
  // counts: cells per section. width/height: one cell. gap: between cells of a row. lineGap: between rows.
  // space: between sections. rowGap: between combs when max (the width available) wraps them. start: the
  // first section's row. Returns each cell's [x, y] per section, the block's size and the row it ended in.
  function honeycomb(counts, { width, height, gap, lineGap = gap, space = gap, rowGap = lineGap, max = 0, start = 0 }) {
    const step = (width + gap) / 2;
    const combs = [[]];
    let right = null;
    let end = null;

    const wrap = () => combs.push([]);

    const sections = counts.map(count => {
      const points = [];

      if (!count) return points;

      const first = end === null ? start : 1 - end;
      let x = right === null ? 0 : right + space;

      if (max && x > 0 && x + width + (count - 1) * step > max) {
        wrap();
        x = 0;
      }

      for (let i = 0; i < count; i += 1) {
        if (max && x > 0 && x + width > max) {
          wrap();
          x = 0;
        }

        const point = [x, (first + i) % 2];

        points.push(point);
        combs[combs.length - 1].push(point);
        end = point[1];
        right = x + width;
        x += step;
      }

      return points;
    });

    const widths = combs.map(comb => comb.reduce((most, [x]) => Math.max(most, x + width), 0));
    const wide = Math.max(...widths);
    let top = 0;

    // Rows become offsets, and a narrower comb is centred under the widest.
    combs.forEach((comb, i) => {
      if (!comb.length) return;

      const rows = 1 + Math.max(...comb.map(point => point[1]));

      comb.forEach(point => {
        point[0] += (wide - widths[i]) / 2;
        point[1] = top + point[1] * (height + lineGap);
      });
      top += rows * height + (rows - 1) * lineGap + rowGap;
    });

    return { sections, width: wide, height: top ? top - rowGap : 0, end: end ?? start };
  }

  window.dashboardHoneycomb = honeycomb;
})();
