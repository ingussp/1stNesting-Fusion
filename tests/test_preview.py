import copy
import importlib
from pathlib import Path
import random
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
preview=importlib.import_module('1stNesting.domain.preview')
model=importlib.import_module('1stNesting.domain.model')


def part(identity='p',w=100,h=60,**kwargs):
    return dict(id=identity,name=identity,quantity=1,grain='None',rotations='4',points=[[0,0],[w,0],[w,h],[0,h]],holes=[],**kwargs)


class PreviewLayoutTests(unittest.TestCase):
    def check_layout(self,groups):
        for g in groups:
            self.assertGreater(g['labelY'],g['top'])
            for p in g['placements']:
                self.assertGreaterEqual(p['x'],0);self.assertLessEqual(p['x']+p['width'],g['side']+1e-6)
                self.assertGreaterEqual(p['y'],g['top']-g['side']-1e-6);self.assertLessEqual(p['y']+p['height'],g['top']+1e-6)
            for i,a in enumerate(g['placements']):
                for b in g['placements'][:i]:
                    self.assertTrue(a['x']+a['width']<=b['x'] or b['x']+b['width']<=a['x'] or a['y']+a['height']<=b['y'] or b['y']+b['height']<=a['y'])
        if len(groups)==2:self.assertLess(groups[1]['labelY'],groups[0]['top']-groups[0]['side'])

    def test_fits_mixed_parts_without_overlap_in_true_squares(self):
        rng=random.Random(21);parts=[part(str(i),rng.uniform(10,1500),rng.uniform(10,1500)) for i in range(60)]
        for p in parts[::3]:p['grain']='Y';p['quantity']=2
        original=copy.deepcopy(parts);groups=preview.layout(parts)
        self.check_layout(groups);self.assertEqual(parts,original)
        self.assertEqual([g['grain'] for g in groups],[False,True]);self.assertEqual(sum(len(g['placements']) for g in groups),60)

    def test_grain_toggle_moves_between_groups_and_removal_clears_it(self):
        a,b=part('a'),part('b');groups=preview.layout([a,b]);self.assertEqual(len(groups),1)
        a['grain']='X';groups=preview.layout([a,b]);self.check_layout(groups)
        self.assertEqual([p['id'] for p in groups[1]['placements']],['a'])
        a['grain']='None';self.assertEqual(len(preview.layout([a,b])),1)
        a['quantity']=0;self.assertEqual(len(preview.layout([a,b])[0]['placements']),1)
        self.assertEqual(preview.layout([]),[])

    def test_dial_turn_keeps_texture_horizontal_after_accept(self):
        for grain,base in [('X',0),('Y',90)]:
            for angle in [0,5,45,91,179,187,317.25,359]:
                p=part()
                p.update(grain=grain,customAngle=True,angle=angle)
                pose=preview.layout([p])[0]['placements'][0]
                self.assertAlmostEqual(pose['angle']+base+angle,0)
        self.assertEqual(model.grain_rotation(dict(grain='None',angle=20,customAngle=True)),0)

    def test_y_and_custom_angle_match_engine_pose(self):
        p=part();p.update(grain='Y',customAngle=True,angle=23)
        state=dict(schema=1,parts=[p],settings=dict(model.DEFAULTS),stock=[dict(id='s',name='s',quantity=1,grain='None',points=[[0,0],[500,0],[500,500],[0,500]],holes=[])])
        _,session=model.make_job(state,'j');pose=preview.layout([p])[0]['placements'][0]
        self.assertEqual(pose['angle'],session['poses']['p']['angle']);self.assertEqual(pose['offset'],session['poses']['p']['offset'])
        p['customAngle']=False;_,session=model.make_job(state,'j')
        self.assertEqual(preview.layout([p])[0]['placements'][0]['angle'],-90);self.assertEqual(session['poses']['p']['angle'],-90)

    def test_positive_qty_keeps_one_preview_and_full_production_quantity(self):
        parts=[part('long',5000,20),part('small',20,40,kind='profile')]
        expected=preview.layout(parts)
        self.check_layout(expected)
        self.assertEqual(len(expected[0]['placements']),2)
        parts[0]['quantity']=100000
        parts[1]['quantity']=90
        self.assertEqual(preview.layout(parts),expected)
        sheet=dict(id='s',quantity=1,points=[[0,0],[6000,0],[6000,500],[0,500]])
        job,_=model.make_job(dict(schema=1,parts=parts,stock=[sheet]),'qty')
        self.assertEqual([p['quantity'] for p in job['parts']],[100000,90])
        for p in parts:p['quantity']=0
        self.assertEqual(preview.layout(parts),[])

    def test_large_lower_group_caption_cannot_overlap_small_upper_square(self):
        standard,grain=part('small',10,10),part('large',5000,3000);grain['grain']='Y'
        self.check_layout(preview.layout([standard,grain]))

    def test_both_perimeter_captions_exist_in_all_fifty_source_languages(self):
        import json
        translations=importlib.import_module('1stNesting.i18n')
        folder=Path(__file__).resolve().parents[1]/'1stNesting/ui/lng'
        languages=json.loads((folder/'index.json').read_text(encoding='utf-8'))
        self.assertEqual(len(languages),50)
        for language in languages:
            for key in ('perimeter.with_grain','perimeter.without_grain'):
                self.assertTrue(translations.text(key,language['code']).strip())


if __name__=='__main__':unittest.main(verbosity=2)
