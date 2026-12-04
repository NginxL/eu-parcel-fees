# eu-parcel-fees

What a small parcel sent from outside the EU (UK, US, Switzerland, Norway…) to an EU consumer pays on import in 2026, country by country, with an official source and a check date for every figure:

- the temporary **€3 customs duty** per distinct item on parcels up to €150 (1 Jul 2026 – 1 Jul 2028);
- the **€2 Union Handling Fee** per distinct item, any value (from 1 Nov 2026);
- **national fees** on low-value parcels (Romania, Italy… — in progress);
- import **VAT**, which also applies to the duty and the handling fee;
- the **carrier's own clearance fee** (in progress).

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
```

The tests reproduce the four worked examples published by Irish Revenue ([How the fee applies](https://www.revenue.ie/en/customs/individuals/union-handling-fee/how-the-fee-applies.aspx)) to the cent.

## Rules for the data

- `data/eu.yaml` holds the EU-wide rules; `data/countries/<iso>.yaml` one file per country.
- Any amount, rate or date shown as data needs an **official** source (EU institution, national customs, tax authority, official gazette, or the carrier's own rate page).
- Figures from blogs, consultancies or software vendors go under `unconfirmed` and are never used in the calculator.
- A national fee has a `status`: `in_force`, `scheduled`, `postponed`, `withdrawn` or `ended`. Only `in_force` fees are counted.
- `python -m epf.data` rejects files that break these rules (CI runs it).

## Development

```
pip install -r requirements.txt
python -m pytest -q
python -m epf.data
```

## License

Code: MIT. Data: CC BY 4.0.
