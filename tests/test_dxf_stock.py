import importlib
import json
import math
from pathlib import Path
import sys
import tempfile
import time
import unittest

BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE))
dxf=importlib.import_module('1stNesting.services.dxf_stock')
model=importlib.import_module('1stNesting.domain.model')
Engine=importlib.import_module('1stNesting.services.engine').Engine


def drawing(entities,units=4):
    pairs=[(0,'SECTION'),(2,'HEADER'),(9,'$INSUNITS'),(70,units),(0,'ENDSEC'),(0,'SECTION'),(2,'ENTITIES')]
    pairs+=entities+[(0,'ENDSEC'),(0,'EOF')]
    return '\n'.join(str(value) for pair in pairs for value in pair)+'\n'


def poly(points):
    return [(0,'LWPOLYLINE'),(90,len(points)),(70,1)]+[pair for x,y in points for pair in ((10,x),(20,y))]


OUTER=[[0,0],[100,0],[100,80],[0,80]]
HOLE=[[30,20],[70,20],[70,60],[30,60]]


class DXFStockTests(unittest.TestCase):
    def setUp(self):
        scratch=BASE/'tests/scratch';scratch.mkdir(exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=scratch);self.root=Path(self.temp.name)
    def tearDown(self): self.temp.cleanup()
    def read(self,entities,units=4):
        path=self.root/'offcut.dxf';path.write_text(drawing(entities,units),encoding='ascii')
        return dxf.read_stock(path)

    def test_reversed_unordered_lines_and_two_circular_holes(self):
        # Synthetic L-shaped material: includes reversed and unordered endpoints.
        edges=[((100,40),(80,40)),((0,80),(0,0)),((80,40),(80,0)),((100,80),(0,80)),((0,0),(80,0)),((100,40),(100,80))]
        entities=[]
        for a,b in edges: entities += [(0,'LINE'),(10,a[0]),(20,a[1]),(11,b[0]),(21,b[1])]
        entities += [(0,'CIRCLE'),(10,20),(20,30),(40,8),(0,'CIRCLE'),(10,55),(20,50),(40,10)]
        s=self.read(entities)
        self.assertEqual((s['width'],s['height']),(100,80));self.assertEqual(len(s['points']),6)
        self.assertEqual(len(s['holes']),2);self.assertEqual(s['selectedHoles'],[])
        self.assertAlmostEqual(model.area(s['points']),7200)
        self.assertAlmostEqual(sum(model.area(h) for h in s['holes']),math.pi*164,delta=1)

        curves=s['dxfContours']
        self.assertEqual([len(c) for c in curves],[6,1,1])
        self.assertEqual([c[0]['radius'] for c in curves[1:]],[10,8])
        s.update(grain='Y',selectedHoles=[1])
        job,session=model.make_job(self.state(s),'test')
        self.assertNotIn('dxfContours',json.dumps(job))
        restored=json.loads(json.dumps(session))['state']['stock']
        stock=model.sheet_source(restored,dict(source='sheet_1'))
        self.assertEqual(stock['dxfContours'],curves)
        self.assertEqual(model.stock_transform(stock)(*curves[2][0]['points'][0]),(30,80))
        self.assertEqual(len(job['sheets'][0]['holes']),1)

    def test_true_inch_circle_and_ellipse(self):
        s=self.read(poly([[3,4],[8,4],[8,8],[3,8]])+
                    [(0,'ELLIPSE'),(10,4.5),(20,6),(11,1),(21,0),(40,.5),
                     (0,'CIRCLE'),(10,7),(20,6),(40,.5)],units=1)
        ellipse,circle=[loop[0] for loop in s['dxfContours'][1:]]
        self.assertEqual((ellipse['type'],circle['type']),('ellipse','circle'))
        self.assertAlmostEqual(circle['radius'],12.7)
        self.assertAlmostEqual(circle['points'][0][0],101.6)
        self.assertAlmostEqual(ellipse['points'][2][1],63.5)

    def test_inch_units_are_normalized_to_mm(self):
        s=self.read(poly([[3,4],[5,4],[5,5],[3,5]]),units=1)
        self.assertAlmostEqual(s['width'],50.8);self.assertAlmostEqual(s['height'],25.4)
        self.assertEqual(s['points'][0],[0,0])

    def test_bulge_and_arc_tessellation(self):
        s=self.read([(0,'LWPOLYLINE'),(90,2),(70,1),(10,0),(20,0),(42,1),(10,20),(20,0),(42,1)])
        self.assertAlmostEqual(model.area(s['points']),math.pi*100,delta=1)
        self.assertEqual([c['sweep'] for c in s['dxfContours'][0]],[math.pi,math.pi])
        s=self.read([(0,'ARC'),(10,0),(20,0),(40,10),(50,0),(51,180),(0,'LINE'),(10,-10),(20,0),(11,10),(21,0)])
        self.assertAlmostEqual(model.area(s['points']),math.pi*50,delta=1)
        self.assertEqual([c['type'] for c in s['dxfContours'][0]],['arc','line'])

    def test_ellipse_and_legacy_polyline(self):
        s=self.read([(0,'ELLIPSE'),(10,20),(20,30),(11,10),(21,0),(40,.5),(41,0),(42,2*math.pi)])
        self.assertAlmostEqual(model.area(s['points']),math.pi*50,delta=1)
        self.assertEqual([c['type'] for c in s['dxfContours'][0]],['ellipse'])
        entities=[(0,'POLYLINE'),(70,1)]+[pair for x,y in OUTER for pair in ((0,'VERTEX'),(10,x),(20,y),(30,0))]+[(0,'SEQEND')]
        self.assertEqual(self.read(entities)['points'],OUTER)

    def test_ambiguous_or_unsupported_geometry_is_rejected(self):
        cases=[poly(OUTER)+poly([[150,0],[160,0],[160,10],[150,10]]),
               poly(OUTER)+poly(HOLE)+poly([[40,30],[50,30],[50,40],[40,40]]),
               poly(OUTER)+poly([[50,10],[90,10],[90,40],[50,40]])+poly(HOLE),
               [(0,'LINE'),(10,0),(20,0),(11,10),(21,0)],
               poly(OUTER)+[(0,'SPLINE')],poly(OUTER)+[(0,'INSERT')]]
        for entities in cases:
            with self.subTest(entities=entities),self.assertRaises(ValueError):self.read(entities)

    def test_grain_normalizes_rectangular_sheet_to_lower_left(self):
        original=[[0,0],[2000,0],[2000,2800],[0,2800]]
        stock=dict(id='sheet',points=original,holes=[],quantity=1,grain='Y')
        state=self.state(stock)
        job,_=model.make_job(state,'turn')
        self.assertEqual(job['sheets'][0]['points'],[[0,0],[2800,0],[2800,2000],[0,2000]])
        self.assertEqual(stock['points'],original)
        stock['grain']='X'
        self.assertEqual(model.make_job(state,'unturn')[0]['sheets'][0]['points'],original)

    def test_grain_preserves_hole_positions_and_clearance_for_irregular_stock(self):
        points=[[10,20],[110,20],[110,70],[80,70],[80,100],[10,100]]
        stock=dict(id='offcut',points=points,holes=[[[30,30],[70,30],[70,60],[30,60]],[[16,24],[20,24],[20,33],[16,33]]],
                   selectedHoles=[1],grain='Y',quantity=2)
        state=self.state(stock)
        state['settings'].update(clearanceMode='custom',holeClearance=7.5)
        job,_=model.make_job(state,'turn')
        self.assertEqual(job['sheets'][0]['points'],[[0,100],[0,0],[50,0],[50,30],[80,30],[80,100]])
        self.assertEqual(job['sheets'][0]['holes'],[[[4,94],[4,90],[13,90],[13,94]]])
        self.assertEqual(job['config']['partToHole'],7.5)
        self.assertEqual(job['config']['spacing'],2)
        state['settings']['clearanceMode']='same'
        self.assertEqual(model.make_job(state,'same')[0]['config']['partToHole'],2)

    def test_selected_stock_holes_and_grain_feed_engine_job(self):
        stock=self.read(poly(OUTER)+poly(HOLE));stock.update(grain='Y',selectedHoles=[0,0],quantity=2)
        state=self.state(stock);job,_=model.make_job(state,'test')
        self.assertEqual(len(job['sheets'][0]['holes']),1);self.assertEqual(job['sheets'][0]['quantity'],2)
        self.assertEqual(max(x for x,y in job['sheets'][0]['points']),80)
        self.assertEqual(max(y for x,y in job['sheets'][0]['points']),100)
        stock['selectedHoles']=[];self.assertEqual(model.make_job(state,'test')[0]['sheets'][0]['holes'],[])
        stock['selectedHoles']=[1]
        with self.assertRaises(ValueError):model.validate(state)

    @staticmethod
    def state(stock):
        return dict(schema=1,settings=dict(model.DEFAULTS,threads=1,margin=2,spacing=2),stock=[stock],parts=[dict(id='part',name='Plate',quantity=35,rotations='4',grain='None',points=[[0,0],[12,0],[12,8],[0,8]],holes=[],selectedHoles=[])])

    @unittest.skipUnless((BASE/'1stNesting/clinesting/windows-x86_64/clinesting.exe').is_file(), 'Install the Windows CLI-nesting test engine (see README)')
    def test_real_nesting_avoids_the_selected_stock_hole(self):
        stock=self.read(poly(OUTER)+poly(HOLE));stock['selectedHoles']=[0]
        engine=Engine(BASE/'1stNesting/clinesting/windows-x86_64/clinesting.exe',self.root)
        try:
            state=self.state(stock)
            state['settings'].update(clearanceMode='custom',holeClearance=4.5)
            engine.start(state);deadline=time.monotonic()+20
            while engine.busy and time.monotonic()<deadline:engine.poll();time.sleep(.03)
            engine.poll();self.assertEqual(engine.status,'completed',engine.error)
            self.assertGreater(engine.result['placed'],20)
            for sheet in engine.result['sheets']:
                self.assertEqual(len(sheet['holes']),1)
                for part in sheet['parts']:
                    points=part['points']
                    # Both polygons in this fixture are axis-aligned rectangles.
                    xs,ys=zip(*points)
                    dx=max(30-max(xs),min(xs)-70,0)
                    dy=max(20-max(ys),min(ys)-60,0)
                    self.assertGreaterEqual(math.hypot(dx,dy),4.5-1e-5)
                    self.assertFalse(any(model.inside(p,HOLE) for p in points))
                    self.assertFalse(any(model.inside(p,points) for p in HOLE))
                    self.assertFalse(any(model.intersects(a,b,c,d) for a,b in zip(points,points[1:]+points[:1]) for c,d in zip(HOLE,HOLE[1:]+HOLE[:1])))
        finally:engine.close()


if __name__=='__main__':unittest.main(verbosity=2)
