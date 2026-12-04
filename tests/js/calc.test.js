// node --test tests/js
// Needs _site/site.json (python -m epf.site _site) or builds the data from the fixture.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const { execFileSync } = require("node:child_process");
const C = require("../../site/calc.js");

const root = path.join(__dirname, "..", "..");
const cases = JSON.parse(fs.readFileSync(path.join(root, "tests", "fixtures", "calc_cases.json"), "utf8"));
const py = process.env.PYTHON || (fs.existsSync(path.join(root, ".venv/bin/python")) ? path.join(root, ".venv/bin/python") : "python3");
const site = JSON.parse(execFileSync(py, ["-c",
  "import json; from epf import site; print(json.dumps(site.build_data('2026-12-04')))"], { cwd: root }).toString());

const country = (c) => site.countries.find((x) => x.country === c);
const carrier = (id) => site.carriers.find((x) => x.id === id);
const fix = (n) => n.toFixed(2);

function run(inp) {
  const opts = { transport: inp.transport, country: country(inp.country), eu: site.eu, day: inp.day };
  if (inp.carrier) opts.carrier = carrier(inp.carrier);
  if (inp.carrier_fee) opts.carrier_fee = inp.carrier_fee;
  return C.calculate(inp.lines, opts);
}

test("revenue.ie example 1 (above €150) to the cent", () => {
  const r = run({ country: "IE", day: "2026-11-15", transport: 15, carrier_fee: 10,
    lines: [{ category: "jeans", value: 150, duty_rate: 12 }, { category: "runners", value: 100, duty_rate: 16.9 }] });
  assert.strictEqual(fix(r.duty), "37.07");
  assert.strictEqual(fix(r.vat), "70.40");
  assert.strictEqual(fix(r.import_charges), "111.47");
  assert.strictEqual(fix(r.at_the_door), "121.47");
});

test("revenue.ie example 4 (zero-rated)", () => {
  const r = run({ country: "IE", day: "2026-11-15", transport: 10, lines: [{ category: "x", value: 30, vat_rate: 0 }] });
  assert.strictEqual(fix(r.import_charges), "5.00");
});

test("bpost fee is in the VAT base", () => {
  const r = run({ country: "BE", day: "2026-12-04", transport: 0, carrier: "bpost", lines: [{ category: "mug", value: 20 }] });
  assert.strictEqual(fix(r.at_the_door), "36.27");
});

test("Romanian fee counted only before 1 Nov 2026", () => {
  const l = [{ category: "a", value: 10 }];
  assert.strictEqual(run({ country: "RO", day: "2026-10-01", transport: 0, lines: l }).national, 4.68);
  assert.strictEqual(run({ country: "RO", day: "2026-12-04", transport: 0, lines: l }).national, 0);
});

test(`same numbers as calc.py on ${cases.length} shared cases`, () => {
  for (const c of cases) {
    const r = run(c.input);
    for (const k of ["intrinsic_value", "duty", "uhf", "national", "vat", "import_charges", "carrier_fee", "at_the_door"]) {
      assert.strictEqual(fix(r[k]), Number(c.expected[k]).toFixed(2), `${k} in ${JSON.stringify(c.input)}`);
    }
    assert.strictEqual(r.low_value, c.expected.low_value);
  }
});
