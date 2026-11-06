"""Reject false same-road matches and avoid resolving two-way traffic direction."""
import unittest
from shapely.geometry import LineString,MultiLineString,Point
from src.data.spatial_fusion import alignment,patch,oneway_resolved,parts


class SpatialFusionTests(unittest.TestCase):
    def test_parallel_overlap_is_not_crossing_intersection(self):
        reference=LineString([(0,0),(60,0)])
        self.assertTrue(alignment(reference,LineString([(0,3),(60,3)]))['accepted'])
        self.assertFalse(alignment(reference,LineString([(30,-30),(30,30)]))['accepted'])

    def test_far_or_short_overlap_is_rejected(self):
        reference=LineString([(0,0),(60,0)])
        self.assertFalse(alignment(reference,LineString([(0,40),(60,40)]))['accepted'])
        self.assertFalse(alignment(reference,LineString([(25,0),(35,0)]))['accepted'])

    def test_reversed_shape_is_only_axis_match_not_direction_proof(self):
        line=LineString([(0,0),(60,0)])
        self.assertTrue(alignment(line,LineString([(60,2),(0,2)]))['accepted'])
        self.assertFalse(oneway_resolved({'tags':{'oneway':False},'directed_edges':[[1,2,0],[2,1,0]]}))
        self.assertFalse(oneway_resolved({'tags':{'oneway':True},'directed_edges':[[1,2,0],[2,1,0]]}))
        self.assertTrue(oneway_resolved({'tags':{'oneway':True},'directed_edges':[[1,2,0]]}))

    def test_patch_uses_nearby_geometry_on_long_fragment(self):
        line=LineString([(0,0),(2000,0)])
        local=patch(line,Point(1000,2))
        self.assertAlmostEqual(local.length,60)
        self.assertTrue(alignment(local,LineString([(950,2),(1050,2)]))['accepted'])

    def test_connected_provider_links_merge_without_bridging_gaps(self):
        self.assertEqual(len(parts(MultiLineString([[(0,0),(20,0)],[(20,0),(60,0)]]))),1)
        self.assertEqual(len(parts(MultiLineString([[(0,0),(20,0)],[(40,0),(60,0)]]))),2)


if __name__=='__main__':unittest.main()
