"""The map itself: hex grid, land/water, relief, land cover, 시도, 시군구, rivers.

Also saves interim "_world" (grid + projection + per-cell state/county/water/cover)
so the other builders can drop their data onto the same hexes.

Distances: the grid and every coordinate written out are in map units (25 per hex radius, see
core/geo.py). Real-world steps and thresholds are stated in km here and converted with units().
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, replace

from ..core.admin import AdminIndex
from ..core.geo import DATA_WINDOW, HEX_RADIUS_KM, HEX_RADIUS_UNITS, Albers, MapProjection, Shape, ShapeIndex, units
from ..core.hexgrid import SQRT3, HexGrid
from ..core.store import load_interim, save_interim, write_web
from ..core.romanize import unit_name_en
from ..core.text import bi, join
from .cities import geometric_median, nearest_of, outline_centre
from .city_model import cities_of

REQUIRES = ["kr_boundaries", "natural_earth", "etopo", "modis_landcover", "osm_rivers", "mois_population"]
PRODUCES = ["_world", "world.json"]

# Sea (or foreign land) kept around South Korea's outermost points: 백령도 in the west, 독도 in the east,
# 마라도 in the south, the DMZ in the north. 50 km is about ten hexes: enough to frame 독도 and to show
# the North beyond the DMZ, without a grid that is mostly open sea.
MARGIN_KM = 50.0

# Cell owner codes (besides state index >= 0)
WATER, FOREIGN = -1, -2
SEA = "sea"  # a sample point in no 행정동 outline and on no foreign land

# --- tables (written to world.json so the frontend and Almanac read one definition) ---------

LAND, OCEAN, COAST, LAKE = range(4)
SLIVER_SEA_SHARE = 0.5  # share of ETOPO samples below 0 m from which a sea hex is never turned into land
COAST_DEPTH_M = -200
OUTLINE_SHARE = 0.5  # share of a hex's land-cover points inside 행정동 outlines that makes it land, whatever its 7 samples say
OPEN_WATER_SHARE = 0.5  # share of the points inside the outlines that are open water for the hex to be water
GROUND_MIN_SHARE = 0.25  # ground (inside an outline, not open water) a land hex needs, as a share of all its points
# MODIS takes open water from a mask drawn around 2000: ground reclaimed since (송도) is still sea in it. Where a 읍면동
# has this many registered residents per km² of its outline, its "open water" is read as built-up ground.
CITY_DENSITY_KM2 = 1000
WATER_TABLE = [
    {"id": LAND, "name": bi("Land", "육지"), "rule": bi(
        "At least 4 of the hex's 7 sample points (centre + 6) fall inside a 행정동 outline or a Natural Earth country "
        "outline, or at least half of its 92 land-cover points fall inside 행정동 outlines. The 행정동 outlines follow "
        "the shore, so they decide the coast; elevation is not asked. A hex that passes is still water when the land "
        "cover finds open water on at least half of its points inside the outlines, or ground on under a quarter of "
        f"the hex. Open water inside a 읍면동 with {CITY_DENSITY_KM2:,} or more registered residents per km² counts as "
        "ground: the land cover's water mask is older than reclaimed districts such as Songdo.",
        "육각형의 표본점 7개(중심과 둘레 6개) 가운데 4개 이상이 행정동 경계나 Natural Earth 국가 경계 안에 들거나, "
        "토지피복 점 92개 가운데 절반 이상이 행정동 경계 안에 들면 육지입니다. 행정동 경계는 해안선을 따르므로 해안은 "
        "이 경계로 정하고 고도는 보지 않습니다. 다만 경계 안에 든 점의 절반 이상이 토지피복에서 수면이거나, 수면이 아닌 "
        "땅이 육각형 전체 점의 4분의 1에 못 미치면 물로 둡니다. 주민등록인구가 km²당 "
        f"{CITY_DENSITY_KM2:,}명 이상인 읍면동 안의 수면은 땅으로 셉니다. 토지피복의 수면 자료가 송도 같은 매립지보다 "
        "오래되었기 때문입니다.")},
    {"id": OCEAN, "name": bi("Ocean", "대양"), "color": "#1b4266", "rule": bi(
        "Sea deeper than 200 m and not next to land.", "수심이 200 m보다 깊고 육지와 맞닿지 않은 바다입니다.")},
    {"id": COAST, "name": bi("Coast", "해안"), "color": "#2d6d97", "rule": bi(
        "Sea next to a land hex, or shallower than 200 m (ETOPO 2022 mean). The Yellow Sea and the Korea Strait are "
        "coast throughout; the East Sea drops to ocean within a few hexes.",
        "육지 육각형과 맞닿았거나 수심이 200 m보다 얕은 바다입니다(ETOPO 2022 평균). 황해와 대한해협은 전부 해안이고 "
        "동해는 육각형 몇 칸만 나가면 대양이 됩니다.")},
    {"id": LAKE, "name": bi("Lake", "호수"), "color": "#3a80b0", "rule": bi(
        "South Korean hex with no sea hex beside it where at least half of the land-cover points inside the 행정동 "
        "outlines are open water, or under a quarter of the hex is ground: reservoirs and sea-dike lakes wide enough "
        "to fill a hex. Beside a sea hex the same hex is sea.",
        "옆에 바다 육각형이 없는 국내 육각형 가운데, 행정동 경계 안에 든 토지피복 점의 절반 이상이 수면이거나 땅이 "
        "육각형의 4분의 1에 못 미치는 곳입니다. 육각형 하나를 채울 만큼 넓은 저수지와 방조제 호수가 여기에 듭니다. "
        "옆에 바다 육각형이 있으면 같은 육각형이 바다가 됩니다.")},
]

# Islands that the sampling rule leaves as sea and that the map shows anyway, each as ONE land hex. A short
# named list on purpose: applied to every islet, the rule would speckle the sea with thousands of rocks.
# The point must lie inside the island's 행정동 outline; the hex takes that point's 시군구 and 시도.
NAMED_ISLANDS = [
    {"name": "독도", "name_en": "Dokdo", "lon": 131.8697, "lat": 37.2404, "area_km2": 0.19},  # 동도, the eastern of its two islets
]
NAMED_ISLAND_RULE = bi(
    "Exception, by name: " + ", ".join(f"{i['name_en']} ({i['area_km2']} km²)" for i in NAMED_ISLANDS) + " is given the one "
    "hex it stands in, as land of its own 시군구 and 시도, although it fills under 1% of that hex. The hex is drawn as "
    "barren rock and its elevation is the mean of its ETOPO samples above sea level.",
    "이름을 정해 둔 예외가 있습니다. " + ", ".join(f"{i['name']}({i['area_km2']} km²)" for i in NAMED_ISLANDS) + "는 "
    "육각형의 1%도 채우지 못하지만 섬이 놓인 육각형 한 칸을 소속 시군구와 시도의 육지로 둡니다. 이 육각형은 나지 "
    "암석으로 그리고 고도는 해수면보다 높은 ETOPO 표본의 평균으로 정합니다.",
)
NAMED_ISLAND_COVER = 10  # barren

# Four hexes where the rule's answer is doubtful, looked at one by one (2026-11-27) and left as they are: no
# single change of the thresholds fixes the fourth without undoing a case the tests pin (elevation cannot break
# the tie, because it also calls 영암호 and the 새만금 water low ground).
KNOWN_APPROXIMATIONS = bi(
    "Known approximations at the shore. Three hexes are land with under half of their area as ground, because the "
    "ground they have is farmed and lived on: the mouth of the Dongjin River inside the Saemangeum dike (Gimje, 34% ground), Gomso Bay "
    "(Buan, 43%) and the Han River estuary at Haseong-myeon in Gimpo (41%). One hex in Songsan-myeon in Dangjin is drawn as water although all 7 of "
    "its sample points are inside the 면: the land cover's water mask covers exactly half of it. Ground reclaimed "
    "for industry after the mask was drawn, where few people are registered, is the likely reason.",
    "해안의 알려진 근사입니다. 육각형 세 칸은 땅이 면적의 절반에 못 미치지만 그 땅에 논밭과 마을이 있어 육지로 둡니다. "
    "새만금 방조제 안쪽 동진강 하구(김제, 땅 34%), 곰소만(부안, 43%), 김포 하성면의 한강 하구(41%)입니다. 당진 송산면의 "
    "한 칸은 표본점 7개가 모두 면 안에 있는데도 물로 그립니다. 토지피복의 수면 자료가 정확히 절반을 덮기 때문입니다. "
    "수면 자료가 만들어진 뒤 산업용으로 매립되었고 주민등록인구가 적은 땅이기 때문으로 보입니다.",
)

# The map's administrative vintage. Every table the lenses read for 2023 to 2025 is published on this map, so a
# later reorganisation waits until the statistics follow it.
BOUNDARY_NOTE = bi(
    "The map uses the administrative boundaries of 2025-12-31: 17 시도 and 229 시군구. The statistics for 2023 to 2025 "
    "are published on those units. Since July 2026 Gwangju and Jeollanam-do are one 통합특별시 (integrated special city) "
    "and Incheon has new 구; the map does not show either change yet.",
    "지도는 2025-12-31 행정구역(시도 17곳, 시군구 229곳)을 씁니다. 2023년부터 2025년까지의 통계가 이 단위로 공표되기 "
    "때문입니다. 2026년 7월부터 광주와 전남은 하나의 통합특별시가 되었고 인천에는 새 구가 생겼지만, 지도에는 아직 "
    "반영하지 않았습니다.",
)

WATER_NOTE = join([
    bi("South Korea's coast is the outline of its 행정동 (2025-12-31); the North and Japan come from Natural Earth 1:10m. "
       "The 행정동 outlines stop at the shore: tidal flats, bays and the water behind the Saemangeum and Sihwa dikes lie "
       "outside them, while rivers and reservoirs lie inside (2% of the points inside the outlines are open water). "
       "Seven sample points can miss a coast that runs between them, so a hex with at least half of its 92 land-cover "
       "points inside the outlines is land as well. Islands smaller than about half a hex (12 km²) have no land hex "
       "of their own.",
       "한국의 해안선은 행정동 경계(2025-12-31)이고 북한과 일본은 Natural Earth 1:10m에서 가져왔습니다. 행정동 경계는 "
       "물가에서 끝납니다. 갯벌과 만, 새만금과 시화 방조제 안쪽 물은 경계 밖이고 강과 저수지는 경계 안입니다(경계 안 "
       "점의 2%가 수면). 표본점 7개는 그 사이를 지나는 해안을 놓칠 수 있으므로, 토지피복 점 92개 가운데 절반 이상이 "
       "경계 안에 든 육각형도 육지로 봅니다. 육각형 절반(12 km²)보다 작은 섬은 자기 육지 육각형이 없습니다."),
    bi(f"Reclaimed ground: MODIS draws open water from a mask of about 2000, so Songdo and other districts built on the "
       f"sea since then are water in it. Where the 읍면동 at a point has {CITY_DENSITY_KM2:,} or more registered "
       "residents per km² of its outline (행정안전부), that open water is counted as ground, and in a hex that is land "
       "only for this reason as built-up land. Reclaimed ground where few people are registered (industrial estates, "
       "port yards) stays water when the mask covers at least half of it.",
       f"매립지: MODIS의 수면은 2000년 무렵의 자료라서 그 뒤에 바다를 메운 송도 같은 곳이 수면으로 남아 있습니다. 그 "
       f"점이 속한 읍면동의 주민등록인구(행정안전부)가 경계 면적 km²당 {CITY_DENSITY_KM2:,}명 이상이면 그 수면을 땅으로 "
       "세고, 이 이유만으로 육지가 된 육각형에서는 시가지로 셉니다. 주민등록인구가 적은 매립지(산업단지, 항만 부지)는 "
       "수면 자료가 절반 이상을 덮으면 물로 남습니다."),
    bi("The 행정동 outlines and Natural Earth don't meet exactly along the DMZ: a sea hex whose ETOPO 2022 mean is above "
       "sea level (and under half of its samples below it) becomes land when at least 4 of its 6 neighbours are land, "
       "or when it touches both South Korean and foreign land; it takes the neighbours' majority owner.",
       "행정동 경계와 Natural Earth는 비무장지대에서 정확히 맞물리지 않습니다. 그래서 ETOPO 2022 평균이 해수면보다 높고 "
       "해수면 아래 표본이 절반에 못 미치는 바다 육각형은, 이웃 6칸 가운데 4칸 이상이 육지이거나 한국 육지와 외국 육지에 "
       "모두 닿아 있으면 육지로 바꾸고 이웃 가운데 다수인 쪽에 속하게 합니다."),
    KNOWN_APPROXIMATIONS,
    NAMED_ISLAND_RULE,
    bi("A sea hex's elevation is the mean of its ETOPO samples below sea level (its water depth).",
       "바다 육각형의 고도는 해수면 아래 ETOPO 표본의 평균, 곧 수심입니다."),
])

FLAT, HILLS, MOUNTAINS, PEAKS = range(4)
LAND_MIN_ALT_M = -100  # ETOPO samples below this inside a land hex are treated as sea floor
HILLS_STD_M, MOUNTAINS_STD_M = 35, 110
MOUNTAINS_MEAN_M, PEAKS_MAX_M = 800, 1400
RELIEF_TABLE = [
    {"id": FLAT, "name": bi("Flat", "평지"), "rule": bi(
        f"Elevation standard deviation inside the hex under {HILLS_STD_M} m.",
        f"육각형 안 고도의 표준편차가 {HILLS_STD_M} m 미만입니다.")},
    {"id": HILLS, "name": bi("Hills", "언덕"), "rule": bi(
        f"Elevation standard deviation ≥ {HILLS_STD_M} m.", f"고도 표준편차가 {HILLS_STD_M} m 이상입니다.")},
    {"id": MOUNTAINS, "name": bi("Mountains", "산"), "rule": bi(
        f"Elevation standard deviation ≥ {MOUNTAINS_STD_M} m, or mean elevation ≥ {MOUNTAINS_MEAN_M} m.",
        f"고도 표준편차가 {MOUNTAINS_STD_M} m 이상이거나 평균 고도가 {MOUNTAINS_MEAN_M} m 이상입니다.")},
    {"id": PEAKS, "name": bi("Peaks", "고봉"), "rule": bi(
        f"Highest elevation sample ≥ {PEAKS_MAX_M:,} m: the summits of about 1,500 m and more (Hallasan, Jirisan, Seoraksan, "
        "Deogyusan, Taebaeksan, Odaesan, Gariwangsan).",
        f"가장 높은 고도 표본이 {PEAKS_MAX_M:,} m 이상입니다. 해발 1,500 m 안팎을 넘는 봉우리(한라산, 지리산, 설악산, "
        "덕유산, 태백산, 오대산, 가리왕산)가 해당합니다.")},
]
RELIEF_NOTE = bi(
    "From ETOPO 2022 samples (30 arc-seconds apart, about 34 per hex) with altitude ≥ -100 m, so bays and sea floor "
    "don't count; all samples are used if none qualify. Thresholds are set for 3 km hexes: across South Korea's land "
    "hexes the median spread is 75 m. A hex whose lower 60% of samples is flat lowland (within 60 m, under 400 m) is "
    "eased one class, so basins such as Seoul, Daegu and Chuncheon read flat inside their rims. A sample every 30 arc-seconds "
    "misses the summit itself: sampled maxima run 70 to 140 m under surveyed heights. Water hexes are always flat.",
    "ETOPO 2022 표본(30초 간격, 육각형당 약 34개) 가운데 고도가 -100 m 이상인 것만 써서 만과 해저는 빼고 계산합니다. "
    "조건에 맞는 표본이 없으면 전부 씁니다. 기준값은 3 km 육각형에 맞춘 것이고 국내 육지 육각형의 표준편차 중앙값은 "
    "75 m입니다. 낮은 쪽 표본 60%가 평탄한 저지대(고도 차 60 m 이내, 400 m 미만)인 육각형은 한 단계 낮춥니다. 그래서 "
    "서울, 대구, 춘천 같은 분지는 둘레 산 안쪽이 평지로 나옵니다. 30초 간격 표본은 정상 자체를 놓치므로 표본 최고값은 "
    "실측 높이보다 70~140 m 낮습니다. 물 육각형은 언제나 평지입니다.",
)

URBAN_MIN_PCT = 30
# id, key, name, colour, NLCD codes, rule. Ids are fixed by docs/DATA_CONTRACTS.md. The land-cover source maps
# IGBP classes onto NLCD codes (sources/modis_landcover.py CROSSWALK); numbers in the rules are IGBP classes.
COVER = [
    (1, "forest_deciduous", bi("Deciduous forest", "낙엽수림"), "#4f7a35", [41], bi(
        "Forest is the largest group and deciduous forest (IGBP 4 broadleaf, 3 needleleaf) its largest type.",
        "산림이 가장 큰 집단이고 그 안에서 낙엽수림(IGBP 4 활엽수, 3 침엽수)이 가장 넓습니다.")),
    (2, "forest_evergreen", bi("Evergreen forest", "상록수림"), "#2f5a3a", [42], bi(
        "Forest is the largest group and evergreen forest (IGBP 1 needleleaf, 2 broadleaf) its largest type.",
        "산림이 가장 큰 집단이고 그 안에서 상록수림(IGBP 1 침엽수, 2 활엽수)이 가장 넓습니다.")),
    (3, "forest_mixed", bi("Mixed forest", "혼효림"), "#43703f", [43], bi(
        "Forest is the largest group and its largest type is mixed forest (IGBP 5) together with woody savanna "
        "(IGBP 8: 30 to 60% tree cover, in Korea hill forest broken up by fields and villages).",
        "산림이 가장 큰 집단이고 그 안에서 혼효림(IGBP 5)과 수목 사바나(IGBP 8)를 합친 것이 가장 넓습니다. 수목 "
        "사바나는 수관 피복 30~60%인 곳으로, 한국에서는 밭과 마을이 섞인 야산 숲입니다.")),
    (4, "scrub", bi("Scrub", "관목지"), "#c9b07a", [52], bi(
        "Closed and open shrublands (IGBP 6, 7) are the largest group.", "관목지(IGBP 6, 7)가 가장 큰 집단입니다.")),
    (5, "grassland", bi("Grassland", "초지"), "#a9b35a", [71, 21], bi(
        "Grasslands (IGBP 10) plus savannas (IGBP 9: 10 to 30% tree cover) are the largest group.",
        "초지(IGBP 10)와 사바나(IGBP 9, 수관 피복 10~30%)를 합친 것이 가장 큰 집단입니다.")),
    (6, "pasture", bi("Pasture", "목초지"), "#8fb04e", [81], bi(
        "Never assigned: IGBP has no pasture class. The id is kept so cover ids stay fixed.",
        "배정되지 않습니다. IGBP에 목초지 분류가 없기 때문입니다. 피복 번호를 고정하려고 번호만 남겨 두었습니다.")),
    (7, "cropland", bi("Cropland", "농경지"), "#c2b84e", [82], bi(
        "Croplands (IGBP 12) plus cropland/natural vegetation mosaics (IGBP 14) are the largest group. Rice paddy is "
        "not separated from dry fields.",
        "농경지(IGBP 12)와 농경지, 자연식생 혼합지(IGBP 14)를 합친 것이 가장 큰 집단입니다. 논과 밭은 구분하지 않습니다.")),
    (8, "wetland", bi("Wetland", "습지"), "#4f8a6e", [90, 95], bi(
        "Permanent wetlands (IGBP 11) are the largest group.", "영구 습지(IGBP 11)가 가장 큰 집단입니다.")),
    (9, "urban", bi("Urban", "시가지"), "#8a8378", [22, 23, 24], bi(
        f"Urban and built-up land (IGBP 13) is ≥ {URBAN_MIN_PCT}% of the hex's land, whatever else is there.",
        f"다른 피복과 상관없이 시가화 건조지역(IGBP 13)이 육각형 육지의 {URBAN_MIN_PCT}% 이상입니다.")),
    (10, "barren", bi("Barren", "나지"), "#bfae95", [31], bi(
        "Barren land (IGBP 16) is the largest group.", "나지(IGBP 16)가 가장 큰 집단입니다.")),
    (11, "ice", bi("Ice & snow", "빙설"), "#e8eef2", [12], bi(
        "Permanent snow and ice (IGBP 15) is the largest group.", "만년설과 얼음(IGBP 15)이 가장 큰 집단입니다.")),
]
COVER_NONE = (bi("None", "없음"), bi("Water, or land with no classified land-cover points.",
                                   "물이거나, 분류된 토지피복 점이 없는 육지입니다."))
COVER_NOTE = bi(
    "From MODIS MCD12Q1 2024 (IGBP classes, 15 arc-second pixels, about 460 m), sampled on a 0.5 km lattice inside each "
    "land hex (about 92 points). Water (IGBP 17) and unclassified pixels are ignored; shares are of the remaining land "
    "points, rounded to whole percent, and the urban threshold is applied to the rounded built-up share. Foreign hexes "
    "(North Korea, Japan) get a cover class so they read as terrain, but no shares. Each class lists its IGBP classes "
    "(igbp) and the NLCD codes the pipeline groups them under (nlcd).",
    "MODIS MCD12Q1 2024(IGBP 분류, 15초 화소, 약 460 m)를 육지 육각형마다 0.5 km 격자로 표본 추출했습니다(약 92개 "
    "점). 수면(IGBP 17)과 미분류 화소는 빼고, 남은 육지 점에 대한 비율을 koreaciv가 정수 퍼센트로 반올림해 계산합니다. "
    "시가지 기준은 반올림한 시가화 비율에 적용합니다. 외국 육각형(북한, 일본)은 지형으로 보이도록 피복 분류만 주고 "
    "비율은 주지 않습니다. 분류마다 해당 IGBP 분류(igbp)와 파이프라인이 묶는 NLCD 코드(nlcd)를 적어 두었습니다.",
)
# Groups competing for the dominant cover (urban is decided by its threshold first).
GROUPS = {
    "forest": (41, 42, 43), "scrub": (52,), "grassland": (71, 21), "pasture": (81,), "cropland": (82,),
    "wetland": (90, 95), "barren": (31,), "ice": (12,),
}
FOREST_ID = {41: 1, 42: 2, 43: 3}
GROUP_ID = {"scrub": 4, "grassland": 5, "pasture": 6, "cropland": 7, "wetland": 8, "barren": 10, "ice": 11}
URBAN_ID = 9
PCT = {
    "forest": (41, 42, 43), "crop": (82,), "pasture": (81,), "grass": (71, 21), "shrub": (52,),
    "wetland": (90, 95), "developed": (22, 23, 24),
}
COVER_STEP_KM = 0.5
RIVER_VERTEX_KM = 0.5  # river vertices closer together than this are dropped
RIVER_MIN_PIECE_KM = 0.5


def classify_relief(mean: float, std: float, highest: float) -> int:
    if highest >= PEAKS_MAX_M:
        return PEAKS
    if std >= MOUNTAINS_STD_M or mean >= MOUNTAINS_MEAN_M:
        return MOUNTAINS
    if std >= HILLS_STD_M:
        return HILLS
    return FLAT


def is_valley_floor(samples: list) -> bool:
    """True when the lower 60% of a hex's land samples is flat lowland (within 60 m, under 400 m): the hex is mostly
    valley floor even if a range at its edge makes the whole hex's spread look hilly or mountainous."""
    if len(samples) < 6:
        return False
    v = sorted(samples)
    lo = v[: max(3, int(len(v) * 0.6))]
    return lo[-1] < 400 and lo[-1] - lo[0] < 60


def dominant_cover(counts: Counter, land: int) -> int:
    """Cover id for a hex from its class counts, keyed by NLCD code (land = points that are not water or no-data)."""
    if not land:
        return 0
    if round(100 * sum(counts[c] for c in (22, 23, 24)) / land) >= URBAN_MIN_PCT:  # same rounding as pct.developed
        return URBAN_ID
    best, best_n = None, 0
    for g, codes in GROUPS.items():  # dict order breaks ties
        n = sum(counts[c] for c in codes)
        if n > best_n:
            best, best_n = g, n
    if best is None:
        return 0  # only developed land below the urban threshold
    if best == "forest":
        return FOREST_ID[max((41, 42, 43), key=lambda c: counts[c])]
    return GROUP_ID[best]


def simplify(points: list[tuple[float, float]], min_dist: float) -> list[tuple[float, float]]:
    out = [points[0]]
    for p in points[1:-1]:
        if math.dist(p, out[-1]) >= min_dist:
            out.append(p)
    out.append(points[-1])
    return out


def clip_segment(p, q, w, h):
    """Liang–Barsky: the part of segment p→q inside [0,w]×[0,h], or None."""
    (x0, y0), (x1, y1) = p, q
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for pk, qk in ((-dx, x0), (dx, w - x0), (-dy, y0), (dy, h - y0)):
        if pk == 0:
            if qk < 0:
                return None
            continue
        t = qk / pk
        if pk < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return None
    return (x0 + t0 * dx, y0 + t0 * dy), (x0 + t1 * dx, y0 + t1 * dy)


def clip_polyline(pts, w, h) -> list[list[tuple[float, float]]]:
    """Split a polyline into the pieces that lie inside the map rectangle."""
    pieces, cur = [], []
    for p, q in zip(pts, pts[1:]):
        seg = clip_segment(p, q, w, h)
        if seg is None:
            if len(cur) >= 2:
                pieces.append(cur)
            cur = []
            continue
        a, b = seg
        if cur and math.dist(cur[-1], a) < 1e-9:
            cur.append(b)
        else:
            if len(cur) >= 2:
                pieces.append(cur)
            cur = [a, b]
        if b != q:  # left the map inside this segment
            pieces.append(cur)
            cur = []
    if len(cur) >= 2:
        pieces.append(cur)
    return pieces


def inland_runs(pts: list[tuple[float, float]], inland) -> list[list[tuple[float, float]]]:
    """The stretches of a polyline whose vertices satisfy inland(point), each with one vertex beyond
    either end so that a river still reaches the water it flows into."""
    runs, start = [], None
    for k, pt in enumerate(pts + [None]):
        if pt is not None and inland(pt):
            start = k if start is None else start
        elif start is not None:
            runs.append(pts[max(0, start - 1) : min(len(pts), k + 1)])
            start = None
    return [r for r in runs if len(r) >= 2]


def hex_lattice(radius: float, step: float) -> list[tuple[float, float]]:
    """Offsets of a square lattice (spacing `step`) that fall inside a pointy-top hex."""
    half_w = SQRT3 / 2 * radius
    n = int(radius // step) + 1
    out = []
    for iy in range(-n, n + 1):
        for ix in range(-n, n + 1):
            x, y = (ix + 0.5) * step, (iy + 0.5) * step
            if abs(x) <= half_w and abs(y) <= radius - abs(x) / SQRT3:
                out.append((x, y))
    return out


def majority(values: list, centre) -> object:
    """Most common value; ties go to `centre` if it is among the tied, else to the first seen."""
    counts = Counter(values)
    top = max(counts.values())
    tied = [v for v in counts if counts[v] == top]
    return centre if centre in tied else tied[0]


@dataclass(frozen=True)
class OutlinePoints:
    """A hex's land-cover points counted against the 행정동 outlines."""

    total: int  # land-cover points in the hex
    inside: int  # of them, inside a 행정동 outline
    water: int  # of those inside, open water in the land cover
    city_water: int  # of that water, in a 읍면동 with at least CITY_DENSITY_KM2 residents per km²


def is_open_water(points: OutlinePoints) -> bool:
    """True when the ground inside the outlines is too little for a land hex: open water (outside the city-dense
    읍면동) on at least half of the points inside, or ground on under a quarter of the hex."""
    wet = points.water - points.city_water
    return wet >= OPEN_WATER_SHARE * points.inside or points.inside - wet < GROUND_MIN_SHARE * points.total


def is_reclaimed(points: OutlinePoints) -> bool:
    """True for a hex that is land only because people are registered on what the land cover calls open water."""
    return is_open_water(replace(points, city_water=0)) and not is_open_water(points)


def hex_owner(kinds: list, points: OutlinePoints | None) -> int:
    """Who holds a hex: a 시도 index, FOREIGN or WATER.

    `kinds` are its 7 sample points (centre first), each a 시도 index, FOREIGN or SEA; `points` its land-cover
    points against the 행정동 outlines, None for a hex none of whose samples is in an outline."""
    land = [k for k in kinds if k != SEA]
    home = [k for k in land if k != FOREIGN]
    n_foreign = len(land) - len(home)
    by_outline = bool(home) and points is not None and points.inside >= OUTLINE_SHARE * points.total
    if len(land) * 2 <= len(kinds) and not by_outline:
        return WATER
    if not by_outline and (n_foreign > len(home) or (n_foreign == len(home) and kinds[0] == FOREIGN)):
        return FOREIGN
    if points is not None and is_open_water(points):
        return WATER
    return majority(home, kinds[0])


def lake_or_sea(drowned: set[int], water: list[int], neighbours) -> dict[int, int]:
    """LAKE or OCEAN for each hex that only its open water keeps from being land: sea when a sea hex that is not such
    a hex itself lies beside it, a lake otherwise."""
    return {i: OCEAN if any(water[j] == OCEAN and j not in drowned for j in neighbours(i)) else LAKE for i in drowned}


def dong_density(dongs: list[dict], residents: dict[str, int], albers: Albers) -> list[float]:
    """Registered residents per km² of each 읍면동's outline (holes are wound the other way, so signed areas sum)."""
    out = []
    for d in dongs:
        area = 0.0
        for ring in d["rings"]:
            pts = [albers(lon, lat) for lon, lat in ring]
            area += 0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))
        out.append(residents.get(d["code"], 0) / abs(area) if area else 0.0)
    return out


def named_island_hexes(islands: list[dict], cell_at, county_at) -> list[tuple[str, int, int]]:
    """(name, cell, county index) for each named island. `cell_at(lon, lat)` gives the hex under a point and
    `county_at(lon, lat)` the 시군구 index there (-1 outside every 행정동).

    An island whose point is off the grid or in no 행정동 is an error: the rule would otherwise hand a patch
    of open sea to nobody, silently."""
    out = []
    for isl in islands:
        cell, county = cell_at(isl["lon"], isl["lat"]), county_at(isl["lon"], isl["lat"])
        if cell < 0 or county < 0:
            raise ValueError(f"named island {isl['name']} at ({isl['lon']}, {isl['lat']}) is off the map or inside no "
                             "행정동 outline: fix its point in NAMED_ISLANDS")
        out.append((isl["name"], cell, county))
    return out


def general_gu(bounds: dict, residents: dict[str, int], proj, grid: HexGrid, county: list[int]) -> list[dict]:
    """The 일반구 of the 시 that the map draws as one unit, for search: [{code, name, name_en, geoid, cbsa, cell}].

    `geoid` is the unit (the 시) and `cbsa` its city. `cell` is a hex of the unit: the one under the centre of
    the 구's residents (the geometric median of its 행정동, as a city banner is placed), or the unit's hex
    nearest to that point when the hex under it is water or another unit's. A 구 whose 시 owns no hex has no
    cell (None)."""
    index = {c["geoid"]: k for k, c in enumerate(bounds["counties"])}
    city_of = {g: c.id for c in cities_of(bounds) for g in c.counties}
    cells: dict[int, list[int]] = {}
    for cell, k in enumerate(county):
        if k >= 0:
            cells.setdefault(k, []).append(cell)
    centres: dict[str, list] = {}
    for d in bounds["dongs"]:
        x, y, area = outline_centre([[proj(lon, lat) for lon, lat in r] for r in d["rings"]])
        centres.setdefault(d["code"][:5], []).append((x, y, area, residents.get(d["code"], 0)))
    out = []
    for c in bounds["counties"]:
        if len(c["sgg"]) < 2:
            continue
        for part in c["sgg"]:
            dongs = centres[part["code"]]
            at = geometric_median([(x, y, pop) for x, y, _, pop in dongs])
            if at is None:
                total = sum(d[2] for d in dongs) or 1.0
                at = sum(d[0] * d[2] for d in dongs) / total, sum(d[1] * d[2] for d in dongs) / total
            under = grid.cell_at(*at)
            cell = under if under >= 0 and county[under] == index[c["geoid"]] else nearest_of(
                grid, cells.get(index[c["geoid"]], ()), *at)
            out.append({"code": part["code"], "name": part["name"], "name_en": unit_name_en(part["name"]),
                        "geoid": c["geoid"], "cbsa": city_of[c["geoid"]], "cell": cell})
    return out


def build() -> None:
    bounds = load_interim("kr_boundaries")
    ne = load_interim("natural_earth")
    etopo = load_interim("etopo")
    landcover = load_interim("modis_landcover")
    osm = load_interim("osm_rivers")
    residents = load_interim("mois_population")["dongs"]

    states, counties = bounds["states"], bounds["counties"]  # sorted by code in the source

    # Projection: fit South Korea's outline with a margin.
    albers = Albers()
    xs, ys = zip(*(albers(lon, lat) for d in bounds["dongs"] for ring in d["rings"] for lon, lat in ring))
    margin = units(MARGIN_KM)
    proj = MapProjection(min(xs), max(ys), margin)
    width = units(max(xs) - min(xs)) + 2 * margin
    height = units(max(ys) - min(ys)) + 2 * margin
    grid = HexGrid.covering(width, height, HEX_RADIUS_UNITS)
    print(f"    grid {grid.cols}×{grid.rows} = {grid.size} hexes of {HEX_RADIUS_KM:g} km ({HEX_RADIUS_UNITS:g} map units)")

    # The rasters and the neighbours were fetched for DATA_WINDOW; a map that reaches past it would
    # get sea-floor defaults and missing land without any error.
    far_x, far_y = grid.center(grid.cols, 0)[0], grid.center(0, grid.rows)[1]
    west, south, east, north = DATA_WINDOW
    for x, y in ((0, 0), (far_x, 0), (0, far_y), (far_x, far_y), (far_x / 2, 0), (far_x / 2, far_y)):
        lon, lat = proj.inverse(x, y)
        if not (west <= lon <= east and south <= lat <= north):
            raise ValueError(f"map point ({lon:.2f}, {lat:.2f}) lies outside core.geo.DATA_WINDOW {DATA_WINDOW}: "
                             "widen the window and re-fetch etopo, modis_landcover and natural_earth")

    admin = AdminIndex(bounds, proj)
    city_dong = [d >= CITY_DENSITY_KM2 for d in dong_density(bounds["dongs"], residents, albers)]
    foreign_idx = ShapeIndex(
        [Shape([[proj(lon, lat) for lon, lat in r] for r in c["rings"]]) for c in ne["countries"]], cell=units(100)
    )

    # --- elevation statistics per hex (land samples and all samples) -----------------------------
    stats_all = [[0, 0.0, 0.0] for _ in range(grid.size)]
    stats_land = [[0, 0.0, 0.0] for _ in range(grid.size)]
    samples_land = [[] for _ in range(grid.size)]  # land altitudes, for the peak height and the valley-floor test
    below_sea = [0] * grid.size  # ETOPO samples below 0 m ...
    below_sum = [0.0] * grid.size  # ... and their altitude sum
    alts = iter(etopo["alt"])
    for lat in etopo["lat"]:
        for lon in etopo["lon"]:
            alt = next(alts)
            i = grid.cell_at(*proj(lon, lat))
            if i < 0:
                continue
            if alt < 0:
                below_sea[i] += 1
                below_sum[i] += alt
            for st in (stats_all[i], stats_land[i]) if alt >= LAND_MIN_ALT_M else (stats_all[i],):
                st[0] += 1
                st[1] += alt
                st[2] += alt * alt
            if alt >= LAND_MIN_ALT_M:
                samples_land[i].append(alt)

    def sea_share(i):
        return below_sea[i] / stats_all[i][0] if stats_all[i][0] else 0.0

    def mean_std(st):
        n, s1, s2 = st
        if not n:
            return None, None
        m = s1 / n
        return m, math.sqrt(max(0.0, s2 / n - m * m))

    # --- land cover lookup (MODIS IGBP, as NLCD codes) -------------------------------------------
    rows, legend = landcover["rows"], landcover["legend"]
    lc_x0, lc_dx, lc_y0, lc_dy = landcover["x0"], landcover["dx"], landcover["y0"], landcover["dy"]
    ncols, nrows = landcover["cols"], len(rows)
    lattice = hex_lattice(HEX_RADIUS_UNITS, units(COVER_STEP_KM))

    def cover_code(x, y):
        lon, lat = proj.inverse(x, y)
        c, r = round((lon - lc_x0) / lc_dx), round((lat - lc_y0) / lc_dy)
        return legend[rows[r][c]] if 0 <= c < ncols and 0 <= r < nrows else None

    def outline_points(cx, cy) -> OutlinePoints:
        inside = wet = city = 0
        for ox, oy in lattice:
            k = admin.dong_at(cx + ox, cy + oy)
            if k < 0:
                continue
            inside += 1
            if cover_code(cx + ox, cy + oy) == 11:
                wet += 1
                city += city_dong[k]
        return OutlinePoints(len(lattice), inside, wet, city)

    # --- ownership -------------------------------------------------------------------------------
    # Seven sample points: the centre plus six points 60% of the way to each corner. Each is in a 시군구 (and
    # so a 시도), on foreign land, or on sea. hex_owner() decides from them and from the hex's land-cover points
    # inside the 행정동 outlines; the seven also give an area-weighted 시군구 mix for lenses.
    reach = 0.6 * HEX_RADIUS_UNITS
    offsets = [(0.0, 0.0)] + [
        (reach * math.cos(math.radians(60 * k - 30)), reach * math.sin(math.radians(60 * k - 30))) for k in range(6)
    ]
    owner = [WATER] * grid.size
    water = [OCEAN] * grid.size
    county_samples: list[list[int]] = [[] for _ in range(grid.size)]
    drowned: set[int] = set()  # hexes that open water keeps from being land: lakes, or sea beside the sea
    city_water = {}  # hex → land-cover points read as built-up ground, for hexes that are land only through them
    by_outline = 0
    for i in range(grid.size):
        cx, cy = grid.center(*grid.col_row(i))
        kinds, units_hit = [], []
        for dx, dy in offsets:
            x, y = cx + dx, cy + dy
            c = admin.county_at(x, y)
            units_hit.append(c)
            if c >= 0:
                kinds.append(admin.county_state[c])
            elif foreign_idx.locate(x, y) >= 0:
                kinds.append(FOREIGN)
            else:
                kinds.append(SEA)
        points = outline_points(cx, cy) if max(units_hit) >= 0 else None
        who = hex_owner(kinds, points)
        if who == WATER:
            if points is not None and hex_owner(kinds, replace(points, water=0, city_water=0)) != WATER:
                drowned.add(i)
            continue
        owner[i], water[i] = who, LAND
        if who >= 0:
            county_samples[i] = units_hit
            by_outline += sum(k != SEA for k in kinds) * 2 <= len(kinds)
            if is_reclaimed(points):
                city_water[i] = points.city_water
    print(f"    {by_outline} hexes are land by their land-cover points inside the outlines, not by their 7 samples; "
          f"{len(city_water)} are land only because their open water lies in 읍면동 of {CITY_DENSITY_KM2:,}+ residents per "
          f"km²: {sorted(city_water)}")

    # Sliver fix: the 행정동 outlines stop at the Military Demarcation Line and Natural Earth's North
    # Korea starts a little beyond it, leaving water hexes on land. A water hex whose ETOPO mean is above
    # sea level becomes land if at least 4 of its neighbours are land, or if it touches both South Korean
    # and foreign land. It takes its land neighbours' majority owner. Bays and sea-dike lakes that land
    # surrounds pass the same test (ETOPO's 30 arc-seconds blur a narrow bay into low ground), so a hex
    # that would join South Korea stays water when the land cover finds open water on half of it.
    slivers, enclosed = [], []
    for i in range(grid.size):
        if water[i] != OCEAN or i in drowned:
            continue
        m, _ = mean_std(stats_all[i])
        land_nb = [owner[j] for j in grid.neighbours(i) if water[j] == LAND]
        border = FOREIGN in land_nb and any(o >= 0 for o in land_nb)
        if m is not None and m > 0 and sea_share(i) < SLIVER_SEA_SHARE and (len(land_nb) >= 4 or border):
            o = Counter(land_nb).most_common(1)[0][0]
            cx, cy = grid.center(*grid.col_row(i))
            if o >= 0 and sum(cover_code(cx + ox, cy + oy) == 11 for ox, oy in lattice) >= OPEN_WATER_SHARE * len(lattice):
                enclosed.append(i)
            else:
                slivers.append((i, o))
    drowned.update(enclosed)
    for i, o in slivers:
        owner[i], water[i] = o, LAND
        if o >= 0:
            cx, cy = grid.center(*grid.col_row(i))
            county_samples[i] = [admin.county_at(cx + dx, cy + dy) for dx, dy in offsets]
    print(f"    {len(slivers)} sliver water hexes turned into land: {[i for i, _ in slivers]}; "
          f"{len(enclosed)} more are open water that land surrounds: {enclosed}")

    # Named islands (see NAMED_ISLANDS): one land hex each, with a single 시군구 sample, the island's own, so
    # lenses weigh the hex as one seventh land.
    island_cells = {}
    for name, i, c in named_island_hexes(
        NAMED_ISLANDS, lambda lon, lat: grid.cell_at(*proj(lon, lat)), lambda lon, lat: admin.county_at(*proj(lon, lat))
    ):
        if water[i] == LAND:
            continue  # the sampling rule already made it land
        drowned.discard(i)
        owner[i], water[i] = admin.county_state[c], LAND
        county_samples[i] = [c] + [-1] * (len(offsets) - 1)
        island_cells[i] = name
    print(f"    named islands given a land hex: {', '.join(f'{n} (cell {i})' for i, n in island_cells.items()) or 'none needed'}")

    for i, kind in lake_or_sea(drowned, water, grid.neighbours).items():
        water[i] = kind
    lakes = sum(water[i] == LAKE for i in drowned)
    print(f"    {len(drowned)} hexes are kept from being land by open water ({lakes} lakes, {len(drowned) - lakes} sea)")

    # --- land cover from MODIS IGBP --------------------------------------------------------------
    # Sampled for South Korean and foreign land alike (the raster covers the whole window), so the
    # North and Japan read as terrain. Shares (pct) are kept for South Korean hexes only.
    cover = [0] * grid.size
    pct = {k: [0] * grid.size for k in PCT}
    no_cover = 0
    for i in range(grid.size):
        if water[i] != LAND:
            continue
        if i in island_cells:
            cover[i] = NAMED_ISLAND_COVER  # a 500 m pixel of rock and surf classifies as anything; no shares either
            continue
        cx, cy = grid.center(*grid.col_row(i))
        counts = Counter(cover_code(cx + ox, cy + oy) for ox, oy in lattice)
        counts.pop(None, None)
        counts[24] += city_water.get(i, 0)  # reclaimed ground the water mask predates, in a city-dense 읍면동
        counts[11] -= city_water.get(i, 0)
        land = sum(n for code, n in counts.items() if code not in (0, 11))
        cover[i] = dominant_cover(counts, land)
        if not land:
            no_cover += 1
            continue
        if owner[i] >= 0:
            for k, codes in PCT.items():
                pct[k][i] = round(100 * sum(counts[c] for c in codes) / land)
    print(f"    {len(lattice)} land-cover points per hex; {no_cover} land hexes without land-cover samples")

    # --- 시군구 for South Korean cells ------------------------------------------------------------
    county = [-1] * grid.size
    # Hexes whose seven points all miss the 행정동 polygons (reclaimed slivers) borrow the most common
    # 시군구 of their same-시도 neighbours for the centre sample.
    borrowed = 0
    for i in range(grid.size):
        smp = county_samples[i]
        if smp and max(smp) < 0:
            nb = [k for j in grid.neighbours(i) if owner[j] == owner[i] for k in county_samples[j] if k >= 0]
            if nb:
                smp[0] = Counter(nb).most_common(1)[0][0]
                borrowed += 1
    # The hex's 시군구 must lie in its owner 시도 (majority ownership can differ from the centre point):
    # the centre if it does, else the most common in-시도 sample, else any sample. county_samples keep
    # every point, so lenses still area-weight across 시도 lines.
    off_state = 0
    for i, smp in enumerate(county_samples):
        valid = [k for k in smp if k >= 0]
        if not valid:
            continue
        same = [k for k in valid if admin.county_state[k] == owner[i]]
        pool = same or valid
        county[i] = smp[0] if smp[0] in pool else Counter(pool).most_common(1)[0][0]
        off_state += not same
    print(f"    {borrowed} hexes borrowed a neighbour's 시군구; {off_state} have no 시군구 in their own 시도")

    # --- elevation, water depth classes and relief -------------------------------------------------
    elev = [0] * grid.size
    relief = [FLAT] * grid.size
    elev_max = [0] * grid.size  # highest land sample (m)
    valley_floor = 0
    no_elev = 0
    for i in range(grid.size):
        if water[i] == LAND:
            if i in island_cells:  # the hex is nearly all sea floor: only the samples on the island count
                samples_land[i] = [a for a in samples_land[i] if a > 0]
                stats_land[i] = [len(samples_land[i]), sum(samples_land[i]), sum(a * a for a in samples_land[i])]
            m, sd = mean_std(stats_land[i])
            if m is None:
                m, sd = mean_std(stats_all[i])
                m = None if m is None else max(m, 0.0)
            if m is None:
                no_elev += 1
                continue  # elev 0, flat
            elev[i] = round(m)
            if samples_land[i]:
                elev_max[i] = max(0, round(max(samples_land[i])))
            relief[i] = classify_relief(max(m, 0.0), sd, elev_max[i])
            if relief[i] in (HILLS, MOUNTAINS) and is_valley_floor(samples_land[i]):
                relief[i] -= 1  # mostly flat lowland with a range at one edge (a basin's rim)
                valley_floor += 1
        else:
            m, _ = mean_std(stats_all[i])
            if m is None:
                no_elev += 1
                elev[i] = -4000  # outside the elevation window: assume deep ocean
            elif water[i] != LAKE and below_sea[i]:
                elev[i] = round(below_sum[i] / below_sea[i])  # sea: mean depth of the samples under water
            else:
                elev[i] = min(round(m), 0)
            if water[i] == OCEAN:
                near_land = any(water[j] == LAND for j in grid.neighbours(i))
                water[i] = COAST if near_land or elev[i] > COAST_DEPTH_M else OCEAN
    print(f"    {no_elev} hexes without elevation samples; {valley_floor} valley-floor hexes eased one relief class")

    # --- rivers ----------------------------------------------------------------------------------
    # OSM carries river centre lines on through estuaries and sea-dike lakes (만경강 runs out to the 새만금
    # dike). Over sea hexes they would be lines on open water, so a river is cut where the sea begins.
    def inland(pt):
        c = grid.cell_at(*pt)
        return c >= 0 and water[c] in (LAND, LAKE)

    rivers = []
    for r in osm["rivers"]:
        for line in r["lines"]:
            clipped = clip_polyline([proj(lon, lat) for lon, lat in line], width, height)
            for piece in (run for part in clipped for run in inland_runs(part, inland)):
                if sum(math.dist(a, b) for a, b in zip(piece, piece[1:])) < units(RIVER_MIN_PIECE_KM):
                    continue  # a braid or a corner clipped down to nothing
                pts = simplify(piece, units(RIVER_VERTEX_KM))
                rivers.append({"name": r["name"], "rank": r["rank"], "pts": [round(v, 1) for q in pts for v in q]})

    igbp_by_nlcd: dict[int, list[int]] = {}
    for igbp, entry in landcover["igbp"].items():
        igbp_by_nlcd.setdefault(entry["nlcd"], []).append(int(igbp))
    cover_table = [{"id": 0, "key": "none", "name": COVER_NONE[0], "rule": COVER_NONE[1]}] + [
        {"id": cid, "key": key, "name": name, "color": color, "nlcd": codes, "igbp": sorted(k for c in codes for k in igbp_by_nlcd.get(c, [])), "rule": rule}
        for cid, key, name, color, codes, rule in COVER
    ]
    tables = {
        "water": WATER_TABLE,
        "relief": RELIEF_TABLE,
        "cover": cover_table,
        "notes": {"boundaries": BOUNDARY_NOTE, "water": WATER_NOTE, "relief": RELIEF_NOTE, "cover": COVER_NOTE},
    }
    write_web(
        "world.json",
        {
            "version": 2,
            "grid": grid.to_dict(),
            "width": round(width, 1),
            "height": round(height, 1),
            "margin": round(margin, 1),
            "projection": proj.to_dict(),
            "owner": owner,
            "county": county,
            "elev": elev,
            "elev_max": elev_max,
            "water": water,
            "relief": relief,
            "cover": cover,
            "pct": pct,
            "tables": tables,
            "states": [{"fips": s["fips"], "abbr": s["abbr"], "name": s["name"], "name_en": unit_name_en(s["name"])}
                       for s in states],
            "counties": [{"geoid": c["geoid"], "name": c["name"], "name_en": unit_name_en(c["name"]),
                          "state_fips": c["state_fips"]} for c in counties],
            "general_gu": general_gu(bounds, residents, proj, grid, county),
            "rivers": rivers,
        },
    )
    save_interim(
        "_world",
        {
            "grid": grid.to_dict(),
            "projection": proj.to_dict(),
            "owner": owner,
            "county": county,
            "county_samples": county_samples,
            "states": [s["fips"] for s in states],
            "counties": [c["geoid"] for c in counties],
            "water": water,
            "cover": cover,
            "pct": pct,
        },
    )
