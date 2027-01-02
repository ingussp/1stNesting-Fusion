import copy
import importlib
import tempfile
import time
import unittest
from test_core import fixture, model, Engine, ROOT, SCRATCH

matching = importlib.import_module('1stNesting.domain.matching')
report = importlib.import_module('1stNesting.services.report')
preview = importlib.import_module('1stNesting.domain.preview')


def matched():
    state = fixture()
    first = state['parts'][0]
    first.update(quantity=2, holes=[[[2,2],[5,2],[5,5],[2,5]]], selectedHoles=[0])
    second = dict(copy.deepcopy(first), id='b', name='Second', selectedHoles=[])
    group = dict(id='pair', kind='match', name='Pair', quantity=2, grain='Y',
                 rotations='4', points=[[0,0],[62,0],[62,20],[0,20]], holes=[],
                 members=[dict(id='plate',x=0,y=0,angle=0),dict(id='b',x=62,y=20,angle=-180)])
    state['parts'].extend([second,group])
    return state


class Matching(unittest.TestCase):
    def test_only_one_proxy(self):
        job,session=model.make_job(matched(),'test')
        self.assertEqual(len(job['parts']),1)
        packed=job['parts'][0]
        self.assertEqual(packed['quantity'],2)
        self.assertEqual(len(packed['holes']),1)
        self.assertEqual(packed['allowedAngles'],[0,180])
        self.assertEqual(session['poses']['pair']['angle'],-90)
        self.assertEqual(session['poses']['plate']['angle'],0)

    def test_validate_edits(self):
        for case in ('orphan','repeat','single','unequal','spacing','outside','overlap'):
            with self.subTest(case=case):
                s=matched()
                group=s['parts'][-1]
                if case=='orphan': group['members'][1]['id']='ghost'
                if case=='repeat': group['members'][1]['id']='plate'
                if case=='single': group['members'].pop()
                if case=='unequal': s['parts'][0]['quantity']=1
                if case=='spacing':
                    s['settings']['spacing']=3
                    model.validate(s)
                if case=='outside': group['members'][1]['x']=63
                if case=='overlap': group['members'][1]['x']=59
                with self.assertRaises(ValueError): model.make_job(s,'test')

    def test_preview(self):
        state=matched()
        group=state['parts'][-1]
        for grain,key in [('None','perimeter.matched'),('Y','perimeter.with_grain')]:
            group['grain']=grain
            layout=preview.layout(state['parts'])
            self.assertEqual(len(layout),1)
            self.assertEqual(layout[0]['key'],key)
            poses=layout[0]['placements']
            self.assertCountEqual([p['id'] for p in poses],['plate','b'])
            self.assertEqual({p['owner'] for p in poses},{'pair'})
            a,b=poses
            axis='x' if grain=='None' else 'y'
            self.assertAlmostEqual(abs(a[axis]-b[axis]),32)
            self.assertEqual(model.make_job(state,'qty')[0]['parts'][0]['quantity'],2)

    def test_group_rotation(self):
        s=model.validate(matched())
        for angle in (90,180,-90,45):
            s['parts'][-1]=matching.rotate_group(s['parts'][-1],'Z',angle)
            model.make_job(s,'test')
            self.assertAlmostEqual(model.area(s['parts'][-1]['points']),1240,places=4)

    @unittest.skipUnless((ROOT/'clinesting/windows-x86_64/clinesting.exe').is_file(), 'Install the Windows CLI-nesting test engine (see README)')
    def test_cli(self):
        for mode in ('first','continuous','too-small'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
                s=matched()
                if mode=='continuous':
                    s['settings'].update(mode=mode,timeLimit=1)
                    s['parts'][-1].update(customAngle=True,angle=5)
                if mode=='too-small':
                    s['stock'][0].update(width=50,height=40,points=[[0,0],[50,0],[50,40],[0,40]])
                engine=Engine(ROOT/'clinesting/windows-x86_64/clinesting.exe',tmp)
                try:
                    engine.start(s)
                    deadline=time.monotonic()+25
                    while engine.busy and time.monotonic()<deadline:
                        engine.poll()
                        time.sleep(.04)
                    engine.poll()
                    self.assertEqual(engine.status,'completed',engine.error)
                    original=copy.deepcopy(engine.result)
                    data=report.presentation(engine.result,engine.session)
                    self.assertEqual(engine.result,original)
                    if mode=='too-small':
                        self.assertEqual(data['unplacedCount'],4)
                        self.assertCountEqual([p['source'] for p in data['unplaced']],['plate','b']*2)
                        continue
                    self.assertEqual(data['placed'],4)
                    self.assertEqual(data['unplacedCount'],0)
                    self.assertAlmostEqual(data['occupiedArea'],4*600-2*9)
                    self.assertAlmostEqual(data['netArea'],4*(600-9))
                    sheet=data['sheets'][0]
                    self.assertEqual(sheet['occupiedArea'],data['occupiedArea'])
                    for a,b in zip(sheet['parts'][::2],sheet['parts'][1::2]):
                        self.assertEqual((a['source'],b['source']),('plate','b'))
                        self.assertAlmostEqual((a['rotation']-b['rotation'])%360,180)
                        self.assertAlmostEqual(a['rotation']%180,85 if mode=='continuous' else 90)
                        self.assertTrue(matching.clear(a['points'],b['points'],2))
                        for part in (a,b):
                            self.assertEqual(len(part['holes']),1)
                            self.assertTrue(all(model.inside(p,sheet['points']) for p in part['points']))
                    self.assertIsNotNone(data['reusableOffcutInfo'])
                    svg=report.svg_report(engine.result,engine.session)
                    self.assertIn('#008c55',svg)
                    self.assertIn('Occupied area',svg)
                finally:
                    engine.close()
