import copy
import importlib
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
model = importlib.import_module('1stNesting.domain.model')
DEFAULTS, area, make_job, number, ring, rotations, validate, validate_result = (
    getattr(model, name) for name in ('DEFAULTS', 'area', 'make_job', 'number', 'ring', 'rotations', 'validate', 'validate_result')
)
Engine = importlib.import_module('1stNesting.services.engine').Engine

ROOT=Path(__file__).resolve().parents[1]/'1stNesting'
SCRATCH=Path.cwd()/'work'/'tests'
SCRATCH.mkdir(parents=True,exist_ok=True)


def fixture():
    return dict(schema=1,settings=dict(DEFAULTS,threads=1,spacing=2,margin=3),parts=[dict(id='plate',name='Plate <A>',quantity=3,rotations='4',grain='None',points=[[0,0],[30,0],[30,20],[0,20]],holes=[],selectedHoles=[],thickness=18)],stock=[dict(id='sheet',name='Sheet',quantity=1,grain='None',width=100,height=80,points=[[0,0],[100,0],[100,80],[0,80]],holes=[])])


class ModelTests(unittest.TestCase):
    def test_rotation_formats(self):
        self.assertEqual(rotations('4'),[0,90,180,270]);self.assertEqual(len(rotations('(45)')),8)
        self.assertEqual(rotations('[180,180,-90]'),[0,180,270])
    def test_bad_rotations(self):
        for value in ('0','(0)','[]','[true]','hello','[NaN]'):
            with self.subTest(value=value), self.assertRaises((ValueError,TypeError)): rotations(value)
    def test_nonfinite(self):
        for value in ('nan','inf','',True,-1):
            with self.subTest(value=value), self.assertRaises(ValueError): number(value)
        self.assertEqual(number('1,25'),1.25)
    def test_self_intersection(self):
        with self.assertRaises(ValueError): ring([[0,0],[20,20],[0,20],[20,0]])
    def test_quantity_validation(self):
        s=fixture();s['parts'][0]['quantity']=1.1
        with self.assertRaises(ValueError): validate(s)
    def test_hole_outside(self):
        s=fixture();s['parts'][0]['holes']=[[[100,100],[110,100],[100,110]]]
        with self.assertRaises(ValueError): validate(s)
    def test_duplicate_identity(self):
        s=fixture();s['parts'].append(copy.deepcopy(s['parts'][0]))
        with self.assertRaises(ValueError): validate(s)
    def test_fast_discards_deadline(self):
        s=fixture();s['settings']['timeLimit']=25
        self.assertEqual(make_job(s,'job')[0]['config']['timeLimitSeconds'],0)
    def test_grain_and_holes(self):
        s=fixture();p=s['parts'][0];p.update(grain='Y',holes=[[[2,2],[5,2],[5,5],[2,5]]],selectedHoles=[0])
        job,session=make_job(s,'j');self.assertEqual(job['parts'][0]['allowedAngles'],[0,180]);self.assertEqual(len(job['parts'][0]['holes']),1)
        self.assertAlmostEqual(area(job['parts'][0]['points']),600);self.assertEqual(session['poses']['plate']['angle'],-90)
    def test_result_job_identity(self):
        job,_=make_job(fixture(),'a')
        with self.assertRaises(ValueError): validate_result(dict(job_id='b',sheets=[]),job)


class EngineTests(unittest.TestCase):
    @unittest.skipUnless((ROOT/'clinesting/windows-x86_64/clinesting.exe').is_file(), 'Install the Windows CLI-nesting test engine (see README)')
    def test_selected_aperture_in_real_nesting(self):
        import math
        def circle(x,r,n):
            return [[x+r*math.cos(2*math.pi*i/n),75+r*math.sin(2*math.pi*i/n)] for i in range(n)]
        s=fixture()
        s['settings'].update(spacing=4)
        s['stock'][0].update(width=160,height=160,points=[[0,0],[160,0],[160,160],[0,160]])
        plate=s['parts'][0]
        plate.update(quantity=1,kind='body',points=circle(75,75,192),holes=[circle(6.25,2.5,36),circle(75,62.5,176)])
        s['parts'].append(dict(id='inset',quantity=1,rotations='4',grain='None',
                               points=[[0,0],[60,0],[60,60],[0,60]],holes=[]))
        with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
            engine=Engine(ROOT/'clinesting/windows-x86_64/clinesting.exe',tmp)
            try:
                for indices,expected in [([],1),([0],1),([1],2)]:
                    plate['selectedHoles']=indices
                    engine.start(s)
                    deadline=time.monotonic()+25
                    while engine.busy and time.monotonic()<deadline:
                        engine.poll()
                        time.sleep(.05)
                    engine.poll()
                    self.assertEqual(engine.status,'completed',engine.error)
                    exported=json.loads((engine.folder/'input.json').read_text(encoding='utf-8'))['parts'][0]
                    self.assertEqual(len(exported['points']),192)
                    self.assertEqual([len(h) for h in exported['holes']],[len(plate['holes'][i]) for i in indices])
                    self.assertEqual(engine.result['placed'],expected)
                parts={part['source']:part for part in engine.result['sheets'][0]['parts']}
                opening=parts['plate']['holes'][0]
                self.assertTrue(all(model.inside(p,opening) for p in parts['inset']['points']))
            finally:
                engine.close()

    def test_aperture_transform_and_concave_boundary(self):
        s=fixture()
        plate=s['parts'][0]
        plate.update(grain='Y',customAngle=True,angle=31,holes=[[[2,3],[6,3],[6,7],[2,7]]],selectedHoles=[0])
        job,_=make_job(s,'turned')
        rings,_=model.rotate_rings(plate['points'],plate['holes'],-121)
        self.assertEqual(job['parts'][0]['holes'],rings[1:])
        self.assertEqual(job['parts'][0]['allowedAngles'],[0,180])
        plate['points']=[[0,0],[30,0],[30,20],[20,20],[20,6],[10,6],[10,20],[0,20]]
        for hole in ([[5,3],[25,3],[25,10],[5,10]], [[5,3],[10,6],[5,8]], [[1,1],[1,8],[-1,8]]):
            plate['holes']=[hole]
            with self.assertRaises(ValueError):
                validate(s)

    @unittest.skipUnless((ROOT/'clinesting/windows-x86_64/clinesting.exe').is_file(), 'Install the Windows CLI-nesting test engine (see README)')
    def test_real_engine_and_isolation(self):
        with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
            engine=Engine(ROOT/'clinesting/windows-x86_64/clinesting.exe',tmp)
            try:
                engine.start(fixture());first=engine.folder
                deadline=time.monotonic()+25
                while engine.busy and time.monotonic()<deadline: engine.poll();time.sleep(.05)
                engine.poll()
                self.assertEqual(engine.status,'completed',engine.error)
                self.assertEqual(engine.result['placed'],3)
                self.assertEqual(engine.result['job_id'],engine.job['job_id'])
                (Path(__file__).parent/'last-engine-result.json').write_text(json.dumps(engine.result,indent=2),encoding='utf-8')
                engine.start(fixture());self.assertNotEqual(first,engine.folder);self.assertTrue((first/'result.json').exists())
            finally: engine.close()
    @unittest.skipUnless((ROOT/'clinesting/windows-x86_64/clinesting.exe').is_file(), 'Install the Windows CLI-nesting test engine (see README)')
    def test_continuous_cancel(self):
        with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
            s=fixture();s['settings']['mode']='continuous';s['settings']['roundSeconds']=.1
            engine=Engine(ROOT/'clinesting/windows-x86_64/clinesting.exe',tmp)
            try:
                engine.start(s);engine.cancel()
                deadline=time.monotonic()+15
                while engine.busy and time.monotonic()<deadline: engine.poll();time.sleep(.05)
                engine.poll();self.assertFalse(engine.busy);self.assertEqual(engine.status,'cancelled',engine.error)
            finally: engine.close()


if __name__=='__main__': unittest.main(verbosity=2)
