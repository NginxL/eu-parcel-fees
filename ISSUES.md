# Good first issues

Opened at launch with the label `good first issue`. Every amount needs an official source: the carrier's own fee page or tariff PDF, national customs, the tax authority or the official gazette. Add the URL, the date you checked it and, if you can, an `expect` string copied from the page. CI rejects anything else. Figures from blogs or shipping software go under `unconfirmed`.

## 1. Poste Italiane: the "Diritti Postali" for imports

Poste Italiane's customs FAQ (https://www.poste.it/assistenza/faq-dogana) says the postal clearance fee depends on the value of the goods and the payment method, but gives no table. If Poste publishes the amounts (a "Condizioni generali" PDF, a tariff sheet or a help page), add them to `data/carriers.yaml` as tiers by value and move Poste Italiane out of `gaps`. Say whether the fee is in the VAT base.

## 2. Correos: "Gestión de la importación de envíos de escaso valor"

Correos names the fee on its low-value import page (https://www.correos.es/es/es/atencion-al-cliente/informacion-aduanera/arancel-para-envios-de-bajo-valor-en-la-ue) and points to the general tariffs for the amount. If you find the amount in Correos' current tariff document, add it to `data/carriers.yaml` with the page number.

## 3. PostNL: clearance fee ("inklaringskosten")

PostNL has a calculator page (https://www.postnl.nl/klantenservice/inklaringskosten/berekenen/) that times out for scripts. If you can open it in a browser, or find the amounts in a PostNL PDF, add them to `data/carriers.yaml`. Keep `linkcheck: browser_only` if the page still blocks scripts.

## 4. La Poste / Colissimo: import handling fee

We found no published amount on laposte.fr for the fee La Poste charges when it collects import VAT and duty. If there is an official page or tariff PDF, add it to `data/carriers.yaml`.

## 5. Fill one skeleton country

21 countries only have the VAT rate (`coverage: skeleton`). Pick one you know and check whether it has, or has announced, a national fee on low-value parcels. Add it with its `status` (`in_force`, `scheduled`, `postponed`, `withdrawn`, `ended`) and an official source, or keep `national_fees: []` and add a `national_fees_note` plus a `customs_source` (official) that shows there is none. Change `coverage` to `partial`. One country per PR is fine.
