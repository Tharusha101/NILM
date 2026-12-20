# Unit economics and manufacturing gates

18 December 2026 · All amounts LKR, engineering scenarios only. No quotes, commitments, paid purchases or sales. [BOM](../hardware/BOM.csv) is an allowance by function pending schematic and RFQs. Only the converter interpolates a [USD distributor listing](https://www.digikey.com/en/products/detail/texas-instruments/ADS131M02IPWR/15857267) using a **planning** exchange rate of 320, using the 25 tier at 50 units. Refresh from [CBSL](https://www.cbsl.gov.lk/en/rates-and-indicators/exchange-rates/daily-indicative-usd-spot-exchange-rates) at quote. Do not substitute an unqualified low-cost sensor if the precision CT or isolated transducer exceeds the allowance.

Run `python -m experiments.costs` from root to print [component and burden model](UNIT_COSTS.csv). Model assumes 95% yield, scrap on BOM and assembly, LKR 2.5m combined placeholder for safety, EMC, RF and regulatory work divided by each hypothetical lot, one-time support and software reserves per sale, 20% channel discount if resold. Gross scenario margin = 1 − loaded cost / net hardware revenue. Assembly and test assumptions are allowances, not published factory prices.

|Units|BOM|Recurring total|With compliance allocation|Direct margin at 29,900|Channel margin to manufacturer|
|---:|---:|---:|---:|---:|---:|
|10|18,633|30,220|280,220|−837.19%|−1071.49%|
|50|15,345|24,277|74,277|−148.42%|−210.52%|
|100|13,319|20,663|45,663|−52.72%|−90.90%|
|500|10,709|16,273|21,273|28.85%|11.07%|
|1,000|9,776|14,694|17,194|42.49%|28.12%|

At 500 units target 30% direct needs 30,390 before taxes and installation. At 1,000 units, +20% BOM and 90% yield give 19,976 loaded and 33.19% direct. Every additional LKR 1m compliance adds 1,000 at 1,000 units. Excludes engineering salaries, tooling, overhead, channel returns beyond warranty, payment fees, site visits, financing, import duties and indirect taxes pending classification. Unit estimates do not establish profit or affordability. Reconcile channel margins and engineer support-years before launch. No scale purchase to chase hypothetical savings.

## Supply choices

|Route|Evidence and fit|RFQ decision|
|---|---|---|
|Local PCBA / final assembly|[GPV Lanka](https://gpv-group.com/locations/gpv-sri-lanka/) establishes a local electronics manufacturing candidate, no low-volume offer verified. Inspect local university or contract lab capability for fixtures.|Request comparable scope, DFM, rework, component provenance, minimum lot, lead time, test reports and traceability.|
|International prototype|[JLCPCB cost guide](https://jlcpcb.com/help/article/pcb-assembly-price) shows example economic setup USD 8.18, SMT USD .0016/joint in first range, extra feeders or minimum fees possible.|Bare board, stencil, parts, assembly, yield, shipping, tax and calibration are extra. Prototype comparison only.|
|Turnkey comparator|[PCBWay assembly](https://www.pcbway.com/pcb-assembly.html) offers assembly quoting. Price and delivery unknown without design files.|Compare same approved BOM at 10/50/100/500/1000 including inspection and rework. No confidential files submitted.|

**Proposed path.** Fabricate only the low-voltage design after review. EVT 3–10 units to verify rails, noise, timing and thermal behavior. DVT 10–30 reviewed samples, wrong-accessory prevention, pre-compliance and enclosure tests. PVT 100 only with tested demand and approvals, require ≥95% first pass and no critical defect. Subsequent lots need quality sign-off.

- DFM review panel rails, fiducials, package orientation, reflow, component height, antenna keep-out, accessible assembly and trace codes. Maintain approved vendors and no unreviewed substitution of CT, PSU, ADC, isolation, clock or enclosure.
- DFT fixture with protected low-voltage pads, keyed safe stimulus, independent reference, golden-unit check per shift. Record traceability for PCB revision, component lots, enclosure, firmware/model and test operator. AOI then controlled electrical test, calibration and drift verification. Serialize approved sensor bundles together.
- Provision unique identity under restricted key custody after hardware tests, verify signed image and recovery, calibration digest, privacy reset, final serial label and localized instructions. No shared release keys on the fixture. Retain signed pass/fail record for each shipped serial.
- Isolate rejects, root cause and corrective action by lot. Trace returns, wipe data under policy, verify repair and recalibrate, issue field notice or stop shipment for recurring hazards. Count support minutes and warranty claims to replace allowances.
