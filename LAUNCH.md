# Launch checklist

Target: public repo `eu-parcel-fees` on the project's GitHub account, site on GitHub Pages
(`https://<account>.github.io/eu-parcel-fees/`).

## Before the first push

- [x] `python -m epf.data` valid, `python -m pytest -q` and `node --test tests/js/` green.
- [x] `data/links.json`, `snapshot.json`, `events.json` committed (baseline 2026-12-04).
- [x] `_site/` is built in CI, not committed.

## Publish

1. Create the public repo with the API (`POST /user/repos`), push `main`.
2. Pages: source **GitHub Actions** (`POST /repos/{owner}/{repo}/pages` with `build_type: workflow`).
3. A push to `main` runs `pages.yml`. `links.yml` runs on Wednesdays.
4. `curl -sI https://<account>.github.io/eu-parcel-fees/` returns 200 and `feed.xml` opens.
5. Open the issues in `ISSUES.md` with the label `good first issue`.

## Repo settings

- Description: "What a small parcel from outside the EU pays on import in 2026: the €3 duty, the €2 handling fee, national fees, VAT and carrier fees, with official sources and a calculator."
- Topics: `customs`, `eu`, `ecommerce`, `vat`, `ioss`, `shipping`, `open-data`.
- Website: the Pages URL.

## Facts for posts (data of 2026-12-04)

- From 1 Jul 2026: €3 customs duty per distinct item (tariff line) on parcels up to €150, until 1 Jul 2028.
- From 1 Nov 2026: €2 Union Handling Fee per distinct item, any value.
- Both go into the import VAT base.
- Italy: €2 per parcel up to €150 since 1 Dec 2026, after three postponements.
- Romania's 25 lei fee was repealed from 1 Nov 2026; France's €2 fee ended on 1 Jul 2026.
- Carrier fees (own pages): Deutsche Post €7.50, bpost €21.50 (also in the VAT base), An Post €6.95.
- Example: a €20 mug from the UK to Belgium with bpost costs the buyer €36.27 at the door.
- The calculator matches the four worked examples of Irish Revenue to the cent.
