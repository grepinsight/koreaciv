"""OSM river ways → named rivers with a length and a rank."""

import unittest

from pipeline.sources.osm_rivers import chain, lift_downstream_ranks, rank_for, rivers_from_ways, split_rivers


def way(name, *points, **tags):
    """An Overpass way element; points are (lon, lat) in flow order."""
    return {"type": "way", "tags": {"waterway": "river", "name": name, **tags},
            "geometry": [{"lon": lon, "lat": lat} for lon, lat in points]}


class ChainTest(unittest.TestCase):
    def test_joins_ways_that_share_an_end_whatever_their_direction(self):
        a, b, c = [(0, 0), (1, 0)], [(2, 0), (1, 0)], [(2, 0), (3, 0)]
        self.assertEqual(sorted(map(sorted, chain([a, b, c]))), [[(0, 0), (1, 0), (2, 0), (3, 0)]])

    def test_leaves_separate_lines_apart(self):
        self.assertEqual(len(chain([[(0, 0), (1, 0)], [(5, 5), (6, 5)]])), 2)

    def test_same_name_far_apart_is_two_rivers(self):
        near = [[(127.0, 37.0), (127.1, 37.0)], [(127.11, 37.0), (127.2, 37.0)]]  # a 0.9 km gap: one river
        far = [[(128.5, 35.0), (128.6, 35.0)]]
        groups = split_rivers(near + far)
        self.assertEqual(sorted(len(g) for g in groups), [1, 2])


class RiversFromWaysTest(unittest.TestCase):
    def test_merges_by_name_measures_and_ranks(self):
        ways = [
            way("긴강", (127.0, 36.0), (128.0, 36.0), **{"name:en": "Long River"}),      # about 90 km
            way("긴강", (128.0, 36.0), (129.0, 36.0)),                                    # joined: about 180 km
            way("짧은천", (127.0, 35.0), (127.1, 35.0)),                                  # 9 km: dropped
            way("남대천", (127.0, 37.5), (127.5, 37.5)),                                  # 44 km
            way("남대천", (128.5, 35.2), (129.0, 35.2)),                                  # another 남대천, 45 km
            {"type": "way", "tags": {"waterway": "river"}, "geometry": [{"lon": 126.0, "lat": 34.0}, {"lon": 128.0, "lat": 34.0}]},
        ]
        rivers = rivers_from_ways(ways)
        self.assertEqual([r["name"] for r in rivers], ["긴강", "남대천", "남대천"])
        long_river = rivers[0]
        self.assertAlmostEqual(long_river["length_km"], 180, delta=2)
        self.assertEqual(long_river["rank"], rank_for(180))
        self.assertEqual(long_river["name_en"], "Long River")
        self.assertEqual(len(long_river["lines"]), 1)
        self.assertEqual({r["rank"] for r in rivers[1:]}, {7})

    def test_rank_thresholds(self):
        self.assertEqual([rank_for(km) for km in (500, 299, 150, 100, 70, 50, 40, 30)], [2, 3, 3, 4, 5, 6, 7, 8])

    def test_a_river_is_no_thinner_than_one_that_flows_into_it(self):
        # 남한강 (long) flows east to west into the start of 한강 (short); a stream also ends on 한강.
        ways = [
            way("남한강", (129.5, 37.5), (127.3, 37.5)),   # about 194 km → rank 3
            way("한강", (127.3, 37.5), (126.8, 37.5)),     # about 44 km → rank 7 by length alone
            way("작은천", (127.0, 37.9), (127.0, 37.5)),   # 44 km, ends on 한강: must not change it
            way("상류천", (129.5, 37.5), (129.5, 37.9)),   # starts where 남한강 starts: not downstream of it
        ]
        ranks = {r["name"]: r["rank"] for r in rivers_from_ways(ways)}
        self.assertEqual(ranks, {"남한강": 3, "한강": 3, "작은천": 7, "상류천": 7})

    def test_lift_reaches_through_a_chain_of_names(self):
        rivers = [
            {"rank": 2, "lines": [[(0.0, 0.0), (1.0, 0.0)]]},
            {"rank": 8, "lines": [[(1.0, 0.0), (2.0, 0.0)]]},
            {"rank": 6, "lines": [[(2.0, 0.0), (3.0, 0.0)]]},
        ]
        lift_downstream_ranks(rivers, [[(1.0, 0.0)], [(2.0, 0.0)], [(3.0, 0.0)]])
        self.assertEqual([r["rank"] for r in rivers], [2, 2, 2])


if __name__ == "__main__":
    unittest.main()
