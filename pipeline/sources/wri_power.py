"""Power plants of South Korea from the WRI Global Power Plant Database (version 1.3.0, 2021).

The database stopped being updated in 2021 and its Korean rows describe the fleet of about 2019: no
신한울, no plant opened or closed since. One row is one plant with one main fuel, a capacity and a point.
"""

from __future__ import annotations

import csv

from ..core.source import Source, SourceInfo
from ..core.text import bi, same

FILE = "global_power_plant_database_kor.csv"
URL = "https://raw.githubusercontent.com/wri/global-power-plant-database/master/output_database/global_power_plant_database.csv"
COUNTRY = "KOR"
DATA_YEAR = 2019


class WriPower(Source):
    info = SourceInfo(
        id="wri_power",
        title=bi("Global Power Plant Database v1.3.0: South Korea", "Global Power Plant Database v1.3.0: 한국"),
        publisher="World Resources Institute (WRI)",
        homepage="https://datasets.wri.org/dataset/globalpowerplantdatabase",
        license=same("CC BY 4.0"),
        description=bi(
            "Name, main fuel, capacity (MW) and position of 132 South Korean power plants. The database "
            f"was last released in 2021 and describes the fleet of about {DATA_YEAR}: plants opened or closed since "
            "are not reflected, and small solar and wind farms are mostly missing.",
            "국내 발전소 132곳의 이름, 주 연료, 용량(MW), 위치입니다. 이 데이터베이스는 2021년에 마지막으로 배포되었고 "
            f"{DATA_YEAR}년 무렵의 발전소 현황을 담고 있습니다. 그 뒤에 새로 짓거나 폐지한 발전소는 반영되지 않았고 소규모 "
            "태양광과 풍력은 대부분 빠져 있습니다."),
        used_for=[bi("Resources: power plants", "자원: 발전소")],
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
        return {"vintage": bi(f"WRI GPPD v1.3.0 (released 2021; fleet of about {DATA_YEAR})", f"WRI GPPD v1.3.0 (2021년 배포, {DATA_YEAR}년 무렵 현황)"), "_files": [FILE],
                "data_year": DATA_YEAR, "plants": plants}
