"""Full-segment chains must preserve topology and leave travel direction unverified."""
import unittest
from shapely.geometry import LineString,Point
from src.data.tomtom_osm import match_segment


def edge(key,u,v,coords,oneway=False):
    return {'edge_key':key,'line':LineString(coords),'tags':{'oneway':oneway},
            'directed_edges':[[u,v,0]] if oneway else [[u,v,0],[v,u,0]]}


class TomTomOSMTests(unittest.TestCase):
    def test_one_source_maps_to_three_connected_edges(self):
        edges=[edge('a',1,2,[(0,0),(40,0)]),edge('b',2,3,[(40,0),(80,0)]),edge('c',3,4,[(80,0),(120,0)])]
        nodes={i:Point((i-1)*40,0) for i in range(1,5)}
        result=match_segment(LineString([(0,0),(120,0)]),edges,nodes)
        self.assertEqual(result['geometry_status'],'geometry_pass')
        self.assertEqual(result['status'],'review_direction')
        self.assertEqual([r['osm_edge_key'] for r in result['edges']],['a','b','c'])
        self.assertAlmostEqual(result['metrics']['coverage'],1)
        self.assertAlmostEqual(sum(e['reference_weight'] for e in result['edges']),1)
        self.assertEqual(result['direction_status'],'unverified')

    def test_parallel_roads_and_overpass_layers_stay_ambiguous(self):
        for offset in (3,0):
            edges=[edge('a',1,2,[(0,offset),(100,offset)]),edge('b',3,4,[(0,-offset),(100,-offset)])]
            edges[1]['tags']['layer']=1
            nodes={1:Point(0,offset),2:Point(100,offset),3:Point(0,-offset),4:Point(100,-offset)}
            result=match_segment(LineString([(0,0),(100,0)]),edges,nodes)
            self.assertEqual(result['status'],'ambiguous')
            self.assertTrue(result['alternatives'])

    def test_crossing_is_not_same_road(self):
        result=match_segment(LineString([(0,0),(100,0)]),[edge('x',1,2,[(50,-60),(50,60)])],{1:Point(50,-60),2:Point(50,60)})
        self.assertEqual(result['status'],'osm_unmatched')

    def test_disconnected_pieces_are_not_joined_across_a_gap(self):
        result=match_segment(LineString([(0,0),(100,0)]),[
            edge('a',1,2,[(0,0),(45,0)]),edge('b',3,4,[(55,0),(100,0)])],
            {1:Point(0,0),2:Point(45,0),3:Point(55,0),4:Point(100,0)})
        self.assertNotEqual(result['geometry_status'],'geometry_pass')
        self.assertLess(result['metrics']['coverage'],.9)

    def test_branch_requires_topology_review(self):
        edges=[edge('a',1,2,[(0,0),(50,0)]),edge('b',2,3,[(50,0),(100,0)]),edge('c',2,4,[(50,0),(85,5)])]
        result=match_segment(LineString([(0,0),(100,0)]),edges,{1:Point(0,0),2:Point(50,0),3:Point(100,0),4:Point(85,5)})
        self.assertEqual(result['status'],'review_topology')

    def test_shape_order_does_not_verify_flow_direction(self):
        result=match_segment(LineString([(100,0),(0,0)]),[edge('a',1,2,[(0,0),(100,0)],True)],{1:Point(0,0),2:Point(100,0)})
        self.assertEqual(result['status'],'review_direction')
        self.assertFalse(result['osm_forward_allowed'])
        self.assertTrue(result['osm_reverse_allowed'])
        self.assertEqual(result['direction_status'],'unverified')

    def test_long_osm_edge_can_cover_a_shorter_source(self):
        result=match_segment(LineString([(30,0),(70,0)]),[edge('a',1,2,[(0,0),(100,0)])],{1:Point(0,0),2:Point(100,0)})
        self.assertEqual(result['geometry_status'],'geometry_pass')

    def test_missing_endpoint_provenance_needs_review(self):
        result=match_segment(LineString([(0,0),(100,0)]),[edge('a',1,2,[(0,0),(100,0)])],{})
        self.assertEqual(result['status'],'review_topology')


if __name__=='__main__':unittest.main()
