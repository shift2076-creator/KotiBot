const test = require("node:test");
const assert = require("node:assert");
const { split } = require("../../../static/js/dashboard-home-balance.js");

const totals = (left, right, heights, gap) => split(left, right, heights, gap).reduce((sum, side, index) => {
  if (heights[index]) sum[side] += heights[index] + gap;
  return sum;
}, [left, right]);

test("the third column's cards leave the two columns as level as possible", () => {
  assert.deepStrictEqual(split(850, 802, [256, 294, 484, 292], 0), [1, 0, 1, 0]);
  assert.deepStrictEqual(totals(850, 802, [256, 294, 484, 292], 0), [1436, 1542]);
});

test("a short column is filled first and hidden cards add nothing", () => {
  assert.deepStrictEqual(totals(900, 300, [200, 0, 200, 200], 10), [900, 930]);
});
