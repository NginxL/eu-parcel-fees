// Same rules as epf/calc.py. Works in the browser (window.EpfCalc) and in Node (tests).
// Amounts in EUR; rounding half up to the cent, as revenue.ie does.
(function (root) {
  "use strict";

  var COUNTED = { in_force: true, scheduled: true, ended: true };

  function r2(x) {
    var s = x < 0 ? -1 : 1;
    return s * Math.round(Math.abs(x) * 100 + 1e-7) / 100;
  }

  function inDates(rule, day) {
    return (!rule.from || day >= rule.from) && (!rule.to || day < rule.to);
  }

  function ruleActive(rule, day) {
    if (rule.status === "postponed" || rule.status === "withdrawn") return false;
    return inDates(rule, day);
  }

  function carrierFee(carrier, intrinsic, day, due) {
    if (!inDates(carrier, day)) return 0;
    if (carrier.applies_if === "import_charges_due" && !due) return 0;
    for (var i = 0; i < carrier.tiers.length; i++) {
      var t = carrier.tiers[i];
      if (t.value_max_eur === null || t.value_max_eur === undefined || intrinsic <= t.value_max_eur + 1e-9) {
        return t.amount_eur;
      }
    }
    throw new Error("last tier must be open-ended");
  }

  // lines: [{category, value, vat_rate?, duty_rate?}]
  // opts: {transport, country (site.json entry), eu (site.json eu), day "YYYY-MM-DD",
  //        carrier_fee?, carrier? (site.json carrier)}
  function calculate(lines, opts) {
    if (!lines || !lines.length) throw new Error("at least one line");
    if (opts.carrier && opts.carrier_fee) throw new Error("pass carrier_fee or carrier, not both");
    var eu = opts.eu, country = opts.country, day = opts.day;
    var merged = {}, order = [];
    lines.forEach(function (ln) {
      if (merged[ln.category]) {
        merged[ln.category].value = merged[ln.category].value + Number(ln.value);
      } else {
        merged[ln.category] = {
          category: ln.category, value: Number(ln.value),
          vat_rate: ln.vat_rate === undefined || ln.vat_rate === "" ? null : ln.vat_rate,
          duty_rate: Number(ln.duty_rate || 0),
        };
        order.push(ln.category);
      }
    });
    var cats = order.map(function (k) { return merged[k]; });
    var n = cats.length;
    var intrinsic = cats.reduce(function (a, c) { return a + c.value; }, 0);
    var low = intrinsic <= eu.low_value_threshold_eur + 1e-9;
    var stdVat = country.vat ? country.vat.standard : null;
    var rules = {};
    eu.rules.forEach(function (r) { rules[r.id] = r; });
    function applies(rule) {
      return rule && ruleActive(rule, day) && (rule.applies_if === "always" || low);
    }
    var flatOn = applies(rules.flat_duty);
    var uhfOn = applies(rules.union_handling_fee);
    var share = Number(opts.transport || 0) / n;
    var dutyTotal = 0, uhfTotal = 0, vatTotal = 0;
    var vatByRate = {};
    var breakdown = [];
    cats.forEach(function (c) {
      var duty;
      if (flatOn) duty = rules.flat_duty.amount_eur;
      else if (low) duty = 0;
      else duty = r2((c.value + share) * c.duty_rate / 100);
      var uhf = uhfOn ? rules.union_handling_fee.amount_eur : 0;
      var rate = c.vat_rate !== null ? Number(c.vat_rate) : stdVat;
      if (rate === null || rate === undefined) throw new Error("no VAT rate for " + country.country);
      var base = c.value + share + duty + uhf;
      vatByRate[rate] = (vatByRate[rate] || 0) + base;
      dutyTotal += duty;
      uhfTotal += uhf;
      breakdown.push({ category: c.category, value: r2(c.value), duty: duty, uhf: uhf,
                       vat_base: r2(base), vat_rate: rate });
    });
    var national = 0, nationalFees = [];
    (country.national_fees || []).forEach(function (f) {
      if (!COUNTED[f.status] || !inDates(f, day)) return;
      if (f.applies_if === "intrinsic_value_le_threshold" && !low) return;
      var amt = f.amount_eur * (f.per === "category" ? n : 1);
      national += amt;
      nationalFees.push({ name: f.name, amount: amt, source: f.source && f.source.url });
    });
    var cf = r2(Number(opts.carrier_fee || 0));
    if (opts.carrier) {
      var anyVat = Object.keys(vatByRate).some(function (r) { return Number(r) && vatByRate[r]; });
      var due = !!(dutyTotal || uhfTotal || national || anyVat);
      cf = r2(carrierFee(opts.carrier, intrinsic, day, due));
      if (cf && opts.carrier.vat === "exempt_in_vat_base") {
        if (stdVat === null || stdVat === undefined) throw new Error("no standard VAT rate");
        vatByRate[stdVat] = (vatByRate[stdVat] || 0) + cf;
      }
    }
    Object.keys(vatByRate).forEach(function (r) { vatTotal += r2(vatByRate[r] * Number(r) / 100); });
    var charges = dutyTotal + uhfTotal + national + vatTotal;
    return {
      intrinsic_value: r2(intrinsic), low_value: low, duty: r2(dutyTotal), uhf: r2(uhfTotal),
      national: r2(national), vat: r2(vatTotal), import_charges: r2(charges), carrier_fee: cf,
      at_the_door: r2(charges + cf), breakdown: breakdown, national_fees: nationalFees,
    };
  }

  var api = { calculate: calculate, carrierFee: carrierFee, r2: r2, ruleActive: ruleActive, inDates: inDates };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.EpfCalc = api;
})(this);
