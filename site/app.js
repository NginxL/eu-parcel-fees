(function () {
  "use strict";
  var S = null;
  var $ = function (id) { return document.getElementById(id); };

  function esc(s) {
    return String(s === null || s === undefined ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function eur(n) { return n.toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " €"; }
  function link(url, text) { return url ? '<a href="' + esc(url) + '" rel="noopener">' + esc(text || "source") + "</a>" : ""; }
  function today() { return new Date().toISOString().slice(0, 10); }
  function country(code) { return S.countries.filter(function (c) { return c.country === code; })[0]; }
  function carriersOf(code) { return S.carriers.filter(function (k) { return k.country === code; }); }
  function activeFees(c, day) {
    return c.national_fees.filter(function (f) {
      return (f.status === "in_force" || f.status === "scheduled" || f.status === "ended") && EpfCalc.inDates(f, day);
    });
  }
  function tiersText(k) {
    return k.tiers.map(function (t) {
      return eur(t.amount_eur) + (t.value_max_eur !== null && t.value_max_eur !== undefined ? " up to " + eur(t.value_max_eur) : (k.tiers.length > 1 ? " above" : ""));
    }).join(", ");
  }
  var VAT_LABEL = { included: "VAT included", exempt_in_vat_base: "no VAT on the fee, but added to the import VAT base",
                    plus_vat: "plus VAT", unknown: "VAT treatment not stated" };

  // ---- calculator ----
  function addLine(kind, value) {
    var tr = document.createElement("tr");
    tr.innerHTML = '<td><input type="text" class="k" value="' + esc(kind || "") + '" placeholder="e.g. t-shirt"></td>' +
      '<td><input type="number" class="v" min="0" step="0.01" value="' + (value || "") + '"></td>' +
      '<td><input type="number" class="r" min="0" max="30" step="0.1" placeholder="std"></td>' +
      '<td><input type="number" class="d" min="0" max="100" step="0.1" value="0"></td>' +
      '<td><button type="button" class="rm" aria-label="Remove item">×</button></td>';
    tr.querySelector(".rm").onclick = function () { tr.remove(); run(); };
    $("lines").querySelector("tbody").appendChild(tr);
  }

  function fillCarriers() {
    var code = $("country").value, sel = $("carrier");
    var opts = '<option value="">None / not known</option>';
    carriersOf(code).forEach(function (k) { opts += '<option value="' + esc(k.id) + '">' + esc(k.name) + "</option>"; });
    opts += '<option value="custom">Other (enter the amount)</option>';
    sel.innerHTML = opts;
  }

  function run() {
    var lines = [];
    $("lines").querySelectorAll("tbody tr").forEach(function (tr, i) {
      var v = parseFloat(tr.querySelector(".v").value);
      if (!(v >= 0)) return;
      var r = tr.querySelector(".r").value;
      lines.push({ category: tr.querySelector(".k").value.trim().toLowerCase() || "item " + (i + 1), value: v,
                   vat_rate: r === "" ? null : parseFloat(r), duty_rate: parseFloat(tr.querySelector(".d").value) || 0 });
    });
    var out = $("result");
    if (!lines.length) { out.innerHTML = '<p class="hint">Enter at least one item value.</p>'; return; }
    var c = country($("country").value), day = $("day").value || today();
    var cid = $("carrier").value;
    $("customwrap").hidden = cid !== "custom";
    var opts = { transport: parseFloat($("transport").value) || 0, country: c, eu: S.eu, day: day };
    var carrier = null;
    if (cid === "custom") opts.carrier_fee = parseFloat($("customfee").value) || 0;
    else if (cid) { carrier = S.carriers.filter(function (k) { return k.id === cid; })[0]; opts.carrier = carrier; }
    var r;
    try { r = EpfCalc.calculate(lines, opts); } catch (e) { out.innerHTML = '<p class="warn">' + esc(e.message) + "</p>"; return; }
    var rules = {}; S.eu.rules.forEach(function (x) { rules[x.id] = x; });
    var rows = [];
    rows.push(["Goods value (" + (r.low_value ? "up to" : "over") + " " + eur(S.eu.low_value_threshold_eur) + ")", r.intrinsic_value, ""]);
    rows.push(["Customs duty" + (r.low_value && r.duty ? " (flat €3 per kind)" : ""), r.duty, link(rules.flat_duty.sources[0].url)]);
    rows.push(["Union Handling Fee (€2 per kind)", r.uhf, link(rules.union_handling_fee.sources[0].url)]);
    r.national_fees.forEach(function (f) { rows.push([f.name, f.amount, link(f.source)]); });
    rows.push(["Import VAT (" + (c.vat.standard !== null ? "standard " + c.vat.standard + " %" : "rate per item") + ")", r.vat, link(c.vat.source && c.vat.source.url)]);
    rows.push(["Import charges", r.import_charges, ""]);
    if (r.carrier_fee || cid) rows.push([carrier ? carrier.fee_name + " (" + carrier.name + ")" : "Carrier fee", r.carrier_fee, carrier ? link(carrier.source.url) : ""]);
    var html = "<table><tbody>" + rows.map(function (x) {
      return "<tr><td>" + esc(x[0]) + '</td><td class="num">' + eur(x[1]) + "</td><td>" + x[2] + "</td></tr>";
    }).join("") + '<tr class="total"><td>Paid at the door</td><td class="num">' + eur(r.at_the_door) + "</td><td></td></tr></tbody></table>";
    var notes = [];
    if (carrier && carrier.vat === "exempt_in_vat_base" && r.carrier_fee) notes.push(carrier.name + " adds its fee to the import VAT base, so VAT above includes " + c.vat.standard + " % on it.");
    if (carrier && carrier.vat === "unknown" && r.carrier_fee) notes.push(carrier.name + " does not say whether VAT applies to its fee; it is added as is.");
    if (!cid && !carriersOf(c.country).length) notes.push("No carrier in " + c.name + " publishes its clearance fee yet. Most charge one; ask yours or enter it under Other.");
    if (c.coverage === "skeleton") notes.push(c.name + ": national fees not researched yet (only VAT is checked).");
    if (c.unconfirmed.length) notes.push(c.name + " has unconfirmed claims, not counted: see the country table.");
    if (r.low_value && day >= "2026-11-01") notes.push("Since 1 Nov 2026 the €2 handling fee also applies to returns and is not refunded.");
    out.innerHTML = html + notes.map(function (n) { return '<p class="small">' + esc(n) + "</p>"; }).join("");
  }

  // ---- reference sections ----
  function renderEu() {
    $("eurules").innerHTML = S.eu.rules.map(function (r) {
      return "<p><strong>" + esc(r.name) + "</strong>: " + eur(r.amount_eur) + " per distinct item (tariff classification), " +
        (r.applies_if === "always" ? "any value" : "goods up to " + eur(S.eu.low_value_threshold_eur)) +
        ", from " + esc(r.from) + (r.to ? " to " + esc(r.to) : "") + ". " + esc(r.note || "") + " " +
        r.sources.map(function (s, i) { return link(s.url, "source " + (i + 1)) + ' <span class="small">(checked ' + esc(s.checked) + ")</span>"; }).join(" · ") + "</p>";
    }).join("");
  }

  function renderTable() {
    var day = today(), f = $("filter").value;
    var rows = S.countries.filter(function (c) {
      if (f === "fee") return activeFees(c, day).length > 0;
      if (f === "history") return c.national_fees.length > 0;
      if (f === "carrier") return carriersOf(c.country).length > 0;
      if (f === "partial") return c.coverage !== "skeleton";
      return true;
    });
    $("table").querySelector("tbody").innerHTML = rows.map(function (c) {
      var now = activeFees(c, day);
      var other = c.national_fees.filter(function (x) { return now.indexOf(x) < 0; });
      return '<tr id="' + c.country.toLowerCase() + '"><td><a href="#d-' + c.country.toLowerCase() + '">' + esc(c.name) + "</a></td>" +
        '<td class="num">' + (c.vat.standard !== null && c.vat.standard !== undefined ? esc(c.vat.standard) + " %" : "?") + "</td>" +
        "<td>" + (now.length ? now.map(function (x) { return eur(x.amount_eur) + " per " + esc(x.per) + " " + link(x.source.url); }).join("<br>") : (c.coverage === "skeleton" ? '<span class="small">not researched</span>' : "none")) + "</td>" +
        "<td>" + other.map(function (x) { return '<span class="tag ' + esc(x.status) + '">' + esc(x.status) + "</span> " + eur(x.amount_eur) + " " + esc(x.from || "?") + "→" + esc(x.to || ""); }).join("<br>") + "</td>" +
        "<td>" + carriersOf(c.country).map(function (k) { return esc(k.name) + ": " + tiersText(k); }).join("<br>") + "</td>" +
        "<td>" + esc(c.coverage) + "</td></tr>";
    }).join("");
    $("details").innerHTML = rows.filter(function (c) { return c.coverage !== "skeleton"; }).map(function (c) {
      var parts = [];
      if (c.national_fees_note) parts.push("<p>" + esc(c.national_fees_note) + "</p>");
      c.national_fees.forEach(function (x) { parts.push("<p><strong>" + esc(x.name) + "</strong> (" + esc(x.status) + "): " + esc(x.note || "") + " " + link(x.source.url) + "</p>"); });
      c.unconfirmed.forEach(function (u) { parts.push('<p class="small">Unconfirmed, not counted: ' + esc(u.claim) + " " + link(u.source, "press source") + "</p>"); });
      if (c.gaps.length) parts.push('<p class="small">Gaps: ' + esc(c.gaps.join(" ")) + "</p>");
      if (c.customs_source) parts.push('<p class="small">Customs page: ' + link(c.customs_source, c.customs_source) + "</p>");
      return '<details id="d-' + c.country.toLowerCase() + '"><summary>' + esc(c.name) + " (updated " + esc(c.updated) + ")</summary>" + parts.join("") + "</details>";
    }).join("");
  }

  function renderCarriers() {
    var h = S.carriers.map(function (k) {
      return "<p><strong>" + esc(k.name) + "</strong> (" + esc(k.country) + "), " + esc(k.fee_name) + ": " + tiersText(k) + "; " +
        esc(VAT_LABEL[k.vat]) + "; " + (k.applies_if === "always" ? "every parcel" : "only when import charges are due") +
        (k.from ? ", from " + esc(k.from) : "") + ". " + link(k.source.url) + ' <span class="small">(checked ' + esc(k.source.checked) + ")</span></p>";
    }).join("");
    h += S.carriers_unconfirmed.map(function (u) { return '<p class="small">Unconfirmed: ' + esc(u.claim) + " " + link(u.source.url, "press source") + "</p>"; }).join("");
    h += '<p class="small">Not published or not readable: ' + S.carriers_gaps.map(function (g) { return link(g.url, g.carrier); }).join(", ") + ".</p>";
    $("carrierlist").innerHTML = h;
  }

  function renderEvents(ev) {
    $("events").innerHTML = ev.length ? ev.slice(-15).reverse().map(function (e) {
      return "<li>" + esc(e.date) + ": " + esc(e.key.replace(/\//g, " · ")) + " " + (e.kind === "changed" ? esc(e.old) + " → " + esc(e.new) : esc(e.kind) + " " + esc(e.new === null ? e.old : e.new)) + "</li>";
    }).join("") : "<li>No changes recorded yet. The log starts with the first published version.</li>";
  }

  Promise.all([fetch("site.json").then(function (r) { return r.json(); }),
               fetch("events.json").then(function (r) { return r.ok ? r.json() : []; }).catch(function () { return []; })])
    .then(function (res) {
      S = res[0];
      $("generated").textContent = S.generated;
      $("country").innerHTML = S.countries.map(function (c) { return '<option value="' + esc(c.country) + '">' + esc(c.name) + "</option>"; }).join("");
      $("country").value = "IE";
      $("day").value = today();
      fillCarriers();
      addLine("t-shirt", 25);
      addLine("mug", 12);
      $("country").onchange = function () { fillCarriers(); run(); };
      $("calc").oninput = run;
      $("add").onclick = function () { addLine(); };
      $("filter").onchange = renderTable;
      renderEu(); renderTable(); renderCarriers(); renderEvents(res[1]);
      run();
    });
})();
