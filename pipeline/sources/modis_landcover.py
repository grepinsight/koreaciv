"""MODIS IGBP land cover (MCD12Q1, 500 m) for the map window, as a flat-colour PNG from NASA GIBS.

The WMS returns one colour per IGBP class with no anti-aliasing, so every pixel decodes to a class.
The interim keeps the shape of usaciv's NLCD interim (one string per raster row, a legend of NLCD
class codes) because build/world.py reasons in NLCD codes; the IGBP → NLCD crosswalk is CROSSWALK.
The raster is geographic (EPSG:4326): pixel centres at (x0 + col * dx, y0 + row * dy) degrees.
"""

from __future__ import annotations

from ..core.geo import DATA_WINDOW
from ..core.png import decode_png
from ..core.source import Source, SourceInfo
from ..core.text import bi

YEAR = 2024
PIXELS_PER_DEGREE = 240  # 15 arc-seconds, about 460 m north-south: MCD12Q1's own 500 m grid
WEST, SOUTH, EAST, NORTH = DATA_WINDOW
WIDTH = round((EAST - WEST) * PIXELS_PER_DEGREE)
HEIGHT = round((NORTH - SOUTH) * PIXELS_PER_DEGREE)
URL = (
    "https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi?SERVICE=WMS&VERSION=1.1.1&REQUEST=GetMap"
    "&LAYERS=MODIS_Combined_L3_IGBP_Land_Cover_Type_Annual&STYLES=&SRS=EPSG:4326"
    f"&BBOX={WEST},{SOUTH},{EAST},{NORTH}&WIDTH={WIDTH}&HEIGHT={HEIGHT}&FORMAT=image/png&TIME={YEAR}-01-01"
)
FILE = f"igbp_{YEAR}_{WIDTH}x{HEIGHT}.png"

# IGBP class number → (name, colour in the GIBS colour map MODIS_IGBP_Land_Cover_Type.xml).
IGBP = {
    1: ("Evergreen needleleaf forests", "218a21"), 2: ("Evergreen broadleaf forests", "31cc31"),
    3: ("Deciduous needleleaf forests", "98cc31"), 4: ("Deciduous broadleaf forests", "96fa96"),
    5: ("Mixed forests", "8dba8d"), 6: ("Closed shrublands", "ba8d8d"), 7: ("Open shrublands", "f5deb3"),
    8: ("Woody savannas", "daeb9d"), 9: ("Savannas", "ffd500"), 10: ("Grasslands", "f0b967"),
    11: ("Permanent wetlands", "4783b5"), 12: ("Croplands", "faef73"), 13: ("Urban and built-up lands", "ff0000"),
    14: ("Cropland/natural vegetation mosaics", "999356"), 15: ("Permanent snow and ice", "ffffff"),
    16: ("Barren", "bfbfbd"), 17: ("Water bodies", "86cae3"), 255: ("Unclassified", "646464"),
}
# IGBP class → the NLCD code build/world.py groups by. Woody savannas (30 to 60% tree cover) are, in Korea,
# hill forest broken up by fields and villages, so they count as mixed forest; savannas (10 to 30%) as grassland.
# IGBP has one urban class and no pasture class, so NLCD 21, 22, 24, 81 and 90 never occur.
CROSSWALK = {
    1: 42, 2: 42, 3: 41, 4: 41, 5: 43, 6: 52, 7: 52, 8: 43, 9: 71, 10: 71, 11: 95, 12: 82, 13: 23, 14: 82,
    15: 12, 16: 31, 17: 11, 255: 0,
}
# NLCD class code → one character, so the interim stores each raster row as a short string.
LEGEND = {0: ".", 11: "w", 12: "i", 23: "m", 31: "b", 41: "d", 42: "e", 43: "x", 52: "s", 71: "g", 82: "c", 95: "v"}
NLCD_NAMES = {
    11: "Open water", 12: "Perennial ice/snow", 23: "Developed", 31: "Barren land", 41: "Deciduous forest",
    42: "Evergreen forest", 43: "Mixed forest", 52: "Shrub/scrub", 71: "Grassland/herbaceous",
    82: "Cultivated crops", 95: "Emergent herbaceous wetlands",
}


def classify_rows(rows: list[bytes]) -> list[str]:
    """RGBA rows → one legend character per pixel. Transparent pixels are no-data; an unknown colour is an error."""
    char_of = {bytes.fromhex(colour): LEGEND[CROSSWALK[igbp]] for igbp, (_, colour) in IGBP.items()}
    out, unknown = [], set()
    for row in rows:
        chars = []
        for x in range(0, len(row), 4):
            ch = "." if row[x + 3] == 0 else char_of.get(row[x : x + 3])
            if ch is None:
                unknown.add(row[x : x + 3].hex())
                ch = "."
            chars.append(ch)
        out.append("".join(chars))
    if unknown:
        raise ValueError(f"land-cover PNG has colours outside the IGBP colour map (anti-aliased or restyled?): {sorted(unknown)[:8]}")
    return out


class ModisLandCover(Source):
    info = SourceInfo(
        id="modis_landcover",
        title=bi(f"MODIS Land Cover Type (MCD12Q1) IGBP classes, {YEAR}", f"MODIS 토지피복 유형 (MCD12Q1) IGBP 분류, {YEAR}년"),
        publisher="NASA LP DAAC, served by NASA GIBS (Global Imagery Browse Services)",
        homepage="https://lpdaac.usgs.gov/products/mcd12q1v061/",
        license=bi("NASA open data, no restriction. Friedl, M., Sulla-Menashe, D., MCD12Q1 v061, doi:10.5067/MODIS/MCD12Q1.061",
                   "NASA 공개 자료, 이용 제한 없음. Friedl, M., Sulla-Menashe, D., MCD12Q1 v061, doi:10.5067/MODIS/MCD12Q1.061"),
        description=bi(
            f"500 m land cover in the 17 IGBP classes ({YEAR}), fetched as a {WIDTH} x {HEIGHT} map image "
            "(15 arc-second pixels) and decoded colour by colour. Each hex's biome (forest, farmland, urban, wetland...) "
            "and its land-cover shares come from about 90 points sampled inside it. IGBP does not separate rice paddy "
            "from other cropland and has no pasture class.",
            f"IGBP 17개 분류로 된 500 m 토지피복({YEAR}년)입니다. {WIDTH} x {HEIGHT} 지도 이미지(15초 화소)로 받아 색상별로 "
            "해독했습니다. 육각형의 토지피복(산림, 농경지, 시가지, 습지 등)과 피복별 비율은 그 안에서 뽑은 약 90개 점으로 "
            "koreaciv가 계산합니다. IGBP는 논과 밭을 구분하지 않고 초지 가운데 목초지 분류도 없습니다."),
        used_for=[bi("Hex land cover (biomes)", "육각형 토지피복"),
                  bi("Forest / cropland / developed shares", "산림, 농경지, 시가지 비율")],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self):
        width, height, rgba = decode_png((self.raw_dir / FILE).read_bytes())
        if (width, height) != (WIDTH, HEIGHT):
            raise ValueError(f"land-cover PNG is {width}x{height}, requested {WIDTH}x{HEIGHT}")
        rows = classify_rows(rgba)
        dx, dy = (EAST - WEST) / width, -(NORTH - SOUTH) / height
        return {
            "vintage": bi(f"MCD12Q1 {YEAR}, IGBP classes, 15 arc-second pixels", f"MCD12Q1 {YEAR}년, IGBP 분류, 15초 화소"),
            "_files": [FILE],
            "crs": "EPSG:4326",
            # Pixel CENTRE of column 0 / row 0 and pixel size, in degrees (y size is negative: rows go south).
            "x0": WEST + dx / 2, "dx": dx,
            "y0": NORTH + dy / 2, "dy": dy,
            "cols": width, "rows_n": height,
            "legend": {ch: code for code, ch in LEGEND.items()},
            "classes": NLCD_NAMES,
            "igbp": {str(k): {"name": name, "nlcd": CROSSWALK[k]} for k, (name, _) in IGBP.items()},
            "rows": rows,
        }
