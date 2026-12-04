# eu-parcel-fees

What a small parcel sent from outside the EU (UK, US, Switzerland, Norway…) to an EU consumer pays on import in 2026, country by country, with an official source and a check date for every figure:

- the temporary **€3 customs duty** per distinct item on parcels up to €150 (1 Jul 2026 – 1 Jul 2028);
- the **€2 Union Handling Fee** per distinct item, any value (from 1 Nov 2026);
- **national fees** on low-value parcels. As of 4 Dec 2026:
  - **Italy**: €2 per parcel up to €150, collected since **1 Dec 2026** after three postponements ([ADM notice](https://www.adm.gov.it/portale/en/avvisi-relazionioperatori-dogane));
  - **Romania**: 25 lei per parcel from 1 Jan 2026, **repealed from 1 Nov 2026** (OUG 43/2026);
  - **France**: €2 per parcel from March 2026, **repealed on 1 Jul 2026** ([douane.gouv.fr](https://www.douane.gouv.fr/petits-colis-ce-qui-change-pour-vos-achats-en-ligne));
  - **Netherlands** and **Belgium**: national fees were proposed and are not in force (press sources only, kept under `unconfirmed`);
  - the other 21 countries are not researched yet (`coverage: skeleton`);
- import **VAT** at the standard rate of each of the 27 (from the Commission's [Your Europe table](https://europa.eu/youreurope/business/taxation/vat/vat-rules-rates/index_en.htm)), which also applies to the duty and the handling fee;
- the **carrier's own clearance fee**, only where the carrier publishes it (`data/carriers.yaml`). As of 4 Dec 2026:
  - **Deutsche Post** (DE): €7.50 per parcel when it has to collect import charges, VAT included ([source](https://www.deutschepost.de/de/hilfe-kundenservice/post-international/zollinformation/fragen-zu-kosten.html));
  - **bpost** (BE): €21.50 up to €150 and €40 above, from 1 Jan 2026. bpost adds the fee to the import VAT base, so you also pay 21 % VAT on it ([source](https://www.bpost.be/en/faq/how-are-import-costs-calculated));
  - **An Post** (IE): €6.95 since 3 Feb 2026 ([source](https://www.anpost.com/customs));
  - **Correos** (ES): €2.99 online/in the app, or €6.05–16.76 at an office or to the carrier depending on value, including IVA ([2026 tariffs, PDF p. 36](https://www.correos.es/content/dam/correos/documentos/atc/tarifas/2026/Tarifas_Correos_2026_Peninsula_y_Baleares.pdf));
  - not published or not readable by a script: Poste Italiane, PostNL, La Poste, PostNord, Royal Mail PDDP (listed under `gaps` and `unconfirmed`).

"Distinct item" means distinct tariff classification: five T-shirts pay one €3 and one €2.

**This is data with sources, not customs advice.** National fees have been postponed several times. Check the linked source before you act.

## Calculator

```python
import datetime as dt
from epf.calc import Line, calculate
from epf.data import load_eu, load_countries

r = calculate([Line("jumper", 15), Line("jumper", 15), Line("backpack", 10)],
              transport=5, country=load_countries()["IE"], eu=load_eu(),
              day=dt.date(2026, 11, 15), carrier_fee=10)
print(r.import_charges, r.at_the_door)   # 22.65 32.65

from epf.carriers import load_carriers
r = calculate([Line("mug", 20)], transport=0, country=load_countries()["BE"], eu=load_eu(),
              day=dt.date(2026, 12, 4), carrier=load_carriers()["bpost"])
print(r.import_charges, r.carrier_fee, r.at_the_door)   # 14.77 21.50 36.27
```

A €20 mug from the UK costs a Belgian customer €36.27 at the door with bpost: €3 duty, €2 handling fee, €21.50 bpost fee and €9.77 VAT (on goods, duty, fee and the bpost fee).

The tests reproduce the four worked examples published by Irish Revenue ([How the fee applies](https://www.revenue.ie/en/customs/individuals/union-handling-fee/how-the-fee-applies.aspx)) to the cent.

## Web page

`python -m epf.site _site` builds a static page into `_site/`: a calculator (same rules as `epf/calc.py`, ported to `site/calc.js`), the EU rules, a table of the 27 countries with what applies today and what was repealed or postponed, the carrier fees, and downloads (`countries.csv`, `countries.json`, `site.json`). Each build compares amounts, dates and statuses with `data/snapshot.json`, appends changes to `data/events.json` and writes them to `feed.xml` (RSS).

`calc.js` and `calc.py` must agree to the cent: `tests/fixtures/calc_cases.json` holds 63 cases (60 random ones plus the published examples) computed by Python, and the Node tests check the browser calculator against them. After changing the data or `calc.py`, run `python -m epf.site --cases`.

## Keeping the data fresh

Three GitHub workflows:

- `ci.yml` (every push and PR): validates the data, runs the Python and Node tests and builds the site.
- `pages.yml` (every push to `main`): builds the site, appends changes to `data/events.json` (the RSS feed) and publishes it on GitHub Pages.
- `links.yml` (Wednesdays): `python -m epf.links` fetches every source once, one second apart, and keeps the result in `data/links.json`. It opens one issue labelled `source-check` when:
  - a figure listed under `expect` in an official source (for example `expect: ["21.5 euros", "40 euros"]` for bpost) is no longer in the page or PDF text, which usually means the amount or the date changed;
  - a PDF changed;
  - a source failed two weeks in a row (one failure is ignored).

  401/403/429 answers are bot walls and are not reported. Sources marked `linkcheck: browser_only` time out for scripts (Deutsche Post, PostNL) and are not fetched; check them by hand. HTML pages are not hashed because they change every week for unrelated reasons.

Nobody is on call: the issue is a prompt to check the source and send a PR.

## Rules for the data

- `data/eu.yaml` holds the EU-wide rules; `data/countries/<iso>.yaml` one file per country.
- Any amount, rate or date shown as data needs an **official** source (EU institution, national customs, tax authority, official gazette, or the carrier's own rate page).
- Figures from blogs, consultancies or software vendors go under `unconfirmed` and are never used in the calculator.
- A national fee has a `status`: `in_force`, `scheduled`, `postponed`, `withdrawn` or `ended`. `in_force`, `scheduled` and `ended` fees are counted only between their `from` and `to` dates, so a calculation for a past date gives what applied that day; `postponed` and `withdrawn` are never counted. An `ended` fee needs a `to` date.
- Amounts in another currency keep `amount_local`, `currency` and `fx` (the ECB reference rate and its date) next to `amount_eur`.
- National fees are kept out of the VAT base until an official source says otherwise.
- VAT rates: `python -m epf.vat <saved page> --write` updates every country from the Your Europe table (the page shows its own "Last checked" date, stored as `page_last_checked`).
- An official source may list `expect`: short strings copied from the page that carry the figure (`"€3"`, `"1° dicembre 2026"`). The weekly check warns when one disappears.
- `python -m epf.data` rejects files that break these rules (CI runs it).

## Development

```
pip install -r requirements.txt
python -m pytest -q
python -m epf.data
node --test tests/js       # browser calculator vs calc.py
python -m epf.links         # source check (writes data/links.json)
python -m epf.site _site   # then open _site/index.html through any static server
```

## License

Code: MIT. Data: CC BY 4.0.
