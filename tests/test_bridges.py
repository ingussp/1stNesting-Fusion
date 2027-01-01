import copy
import importlib
import math
import unittest
from test_core import model
from test_matching import matched, report

geometry=importlib.import_module('1stNesting.domain.bridges')
Layout=geometry.Layout


def rect(x,y,w,h):
    return [[x,y],[x+w,y],[x+w,y+h],[x,y+h]]


def part(x,y,w,h):
    return dict(name='panel', points=rect(x,y,w,h), holes=[])


def fixture():
    first=part(5,10,20,30)
    first['holes']=[rect(10,20,5,5)]
    return dict(version=1,units='mm',sheets=[dict(points=rect(0,0,90,60),parts=[first,part(35,10,20,30)],holes=[])],bridges=[])


def ref(a=0,p=(25,15),b=1,q=(35,15),w=2,i=1):
    return dict(id=i,first=dict(part=a,point=list(p)),second=dict(part=b,point=list(q)),width_mm=w)


class Bridges(unittest.TestCase):
    def test_strip_and_edit(self):
        original=fixture()
        layout=Layout(original)
        b=layout.add(ref(w=3.25))
        self.assertAlmostEqual(b['length_mm'],10)
        self.assertAlmostEqual(model.area(b['outer']),3.25*(10+2*3.25/4))
        self.assertEqual(len(list(layout.groups())),1)
        self.assertEqual(original,fixture())
        data=layout.snapshot()
        data['bridges'][0].update(outer=[],sheet=123,length_mm=0)
        restored=Layout(data)
        self.assertEqual(restored.bridges,[b])
        data['bridges']=[]
        self.assertEqual(len(list(Layout(data).groups())),2)

    def test_full_strip(self):
        data=fixture()
        data['sheets'][0]['parts'].append(part(29,22,2,2))
        layout=Layout(data)
        for width in [6,4]:
            with self.assertRaisesRegex(ValueError,'bridge.collision'):
                layout.add(ref(p=(25,20),q=(35,20),w=width))
        self.assertFalse(layout.bridges)
        layout.add(ref(w=2))
        self.assertEqual(len(list(layout.groups())),2)

    def test_holes_and_concave_stock(self):
        data=fixture()
        sheet=data['sheets'][0]
        sheet['parts'][0]['holes']=[rect(22,20,2,5)]
        with self.assertRaisesRegex(ValueError,'hole_collision'):
            Layout(data).add(ref(p=(25,22),q=(35,22),w=12))
        sheet['holes']=[rect(28,16,2,4)]
        with self.assertRaisesRegex(ValueError,'outside_sheet'):
            Layout(data).add(ref(w=3))
        sheet['holes']=[]
        sheet['points']=[[0,0],[28,0],[28,22],[30,22],[30,0],[90,0],[90,60],[0,60]]
        with self.assertRaisesRegex(ValueError,'outside_sheet'):
            Layout(data).add(ref())

    def test_endpoint_rules(self):
        for bridge,msg in [(ref(p=(5,15)),'attachment'),(ref(p=(24,15)),'edge_required'),
                (ref(b=0,q=(5,15)),'different_parts'),(ref(w=40),'outside_sheet'),
                (ref(a=-1),'geometry'),(ref(w=float('nan')),'width_invalid'),
                (ref(w=0),'width_invalid'),(ref(w=-1),'width_invalid')]:
            with self.subTest(msg=msg),self.assertRaisesRegex(ValueError,msg):
                Layout(fixture()).add(bridge)
        layout=Layout(fixture())
        layout.add(ref())
        with self.assertRaisesRegex(ValueError,'duplicate'):
            layout.add(ref(1,(35,15),0,(25,15),i=2))
        self.assertEqual(len(layout.bridges),1)
        layout.add(ref(q=(35,35),i=2))
        self.assertAlmostEqual(layout.bridges[-1]['length_mm'],math.sqrt(500))

    def test_multiple_sheets(self):
        data=fixture()
        data['sheets'].append(copy.deepcopy(data['sheets'][0]))
        layout=Layout(data)
        with self.assertRaisesRegex(ValueError,'same_sheet'):
            layout.add(ref(b=3))
        layout.add(ref())
        layout.add(ref(a=2,b=3,i=2))
        self.assertEqual([g['sheet'] for g in layout.groups()],[0,1])

    def test_crossed_bridges(self):
        data=fixture()
        data['sheets'][0]['parts']=[part(0,20,10,10),part(40,20,10,10),part(20,0,10,10),part(20,40,10,10)]
        layout=Layout(data)
        layout.add(ref(0,(10,25),1,(40,25)))
        layout.add(ref(2,(25,10),3,(25,40),i=2))
        groups=list(layout.groups())
        self.assertEqual(len(groups),1)
        self.assertEqual(len(groups[0]['items']),6)

    def test_expanded_match(self):
        data=matched()
        data['parts'][0]['displayEdges']=[[[10,2],[11,4]]]
        job,session=model.make_job(data,'bridges')
        group=job['parts'][0]
        result=dict(sheets=[dict(points=rect(0,0,100,100),holes=[],parts=[
            dict(id='pair_0',source='pair',rotation=0,points=group['points'])])])
        frozen=geometry.freeze(report.presentation(result,session),session)
        layout=Layout(frozen)
        self.assertEqual(len(layout.parts),2)
        self.assertEqual(len(layout.parts[0]['displayEdges']),1)
        self.assertEqual(len(layout.parts[0]['holes']),1)
        self.assertNotEqual(layout.parts[0]['box'],layout.parts[1]['box'])
