"""Power plants of South Korea from the WRI Global Power Plant Database (version 1.3.0, 2021).

The database stopped being updated in 2021 and its Korean rows describe the fleet of about 2019: no
신한울, no plant opened or closed since. One row is one plant with one main fuel, a capacity and a point.
"""

from __future__ import annotations

import csv

from ..core.source import Source, SourceInfo

FILE = "global_power_plant_database_kor.csv"
URL = "https://raw.githubusercontent.com/wri/global-power-plant-database/master/output_database/global_power_plant_database.csv"
COUNTRY = "KOR"
DATA_YEAR = 2019


class WriPower(Source):
    info = SourceInfo(
        id="wri_power",
        title="Global Power Plant Database v1.3.0: South Korea",
        publisher="World Resources Institute (WRI)",
        homepage="https://datasets.wri.org/dataset/globalpowerplantdatabase",
        license="CC BY 4.0",
        description="Name, main fuel, capacity (MW) and position of 132 South Korean power plants. The database "
        f"was last released in 2021 and describes the fleet of about {DATA_YEAR}: plants opened or closed since "
        "are not reflected, and small solar and wind farms are mostly missing.",
        used_for=["Resources: power plants"],
    )

    def fetch(self, force=False):
        self.download_prefix(URL, FILE, COUNTRY + ",", header_start="country,", force=force)

    def process(self):
        plants = []
        with open(self.raw_dir / FILE, encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                if row["country"] != COUNTRY:
                    continue
                year = row["commissioning_year"]
                plants.append({
                    "id": row["gppd_idnr"], "name": " ".join(row["name"].split()), "fuel": row["primary_fuel"],
                    "mw": float(row["capacity_mw"]), "lon": float(row["longitude"]), "lat": float(row["latitude"]),
                    "owner": row["owner"].strip() or None, "commissioned": int(float(year)) if year else None,
                })
        total = sum(p["mw"] for p in plants)
        print(f"    {len(plants)} plants, {total:,.0f} MW")
        return {"vintage": f"WRI GPPD v1.3.0 (released 2021; fleet of about {DATA_YEAR})", "_files": [FILE],
                "data_year": DATA_YEAR, "plants": plants}
