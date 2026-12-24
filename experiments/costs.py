"""LKR scenario estimates, no orders, supplier quotes or market-price assertions."""
import csv
import sys
from pathlib import Path

BOM = Path(__file__).resolve().parents[1] / "docs/hardware/BOM.csv"
LOTS = (10, 50, 100, 500, 1000)
# Per shipped unit at each lot size. Warranty is a scenario allowance, not a measured rate.
ALLOWANCES = {
    "assembly": (2400, 1600, 1200, 770, 640),
    "test": (1200, 920, 650, 420, 350),
    "calibration": (1650, 1280, 980, 650, 510),
    "packaging": (620, 540, 450, 390, 330),
    "logistics": (2200, 1550, 1280, 900, 790),
    "warranty": (950, 950, 950, 950, 950),
    "support": (1100, 900, 800, 660, 620),
    "software": (360, 300, 270, 220, 180),
}


def model(price=29900, yield_fraction=.95, certification=2500000, component_factor=1.0):
    if not 0 < yield_fraction <= 1 or price <= 0 or certification < 0 or component_factor <= 0:
        raise ValueError("invalid scenario")
    with BOM.open(encoding="utf-8", newline="") as f:
        parts = list(csv.DictReader(f))
    for col, lot in enumerate(LOTS):
        bom = round(sum(int(p["qty"])*float(p[f"LKR_{lot}"]) for p in parts)*component_factor)
        additions = {key: values[col] for key,values in ALLOWANCES.items()}
        scrap = round((bom+additions["assembly"])*(1/yield_fraction-1))
        recurring = bom+sum(additions.values())+scrap
        loaded = recurring+round(certification/lot)
        yield dict(lot=lot, bom=bom, **additions, scrap=scrap, recurring=recurring,
                   certification_per_unit=loaded-recurring, loaded=loaded, direct_price=price,
                   direct_margin_pct=round(100*(1-loaded/price),2),
                   reseller_margin_pct=round(100*(1-loaded/(price*.8)),2),
                   price_for_30pct_direct=round(loaded/.7))


if __name__ == "__main__":
    rows = list(model())
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
