import copy
import importlib
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
model=importlib.import_module('1stNesting.domain.model')
placement=importlib.import_module('1stNesting.domain.placement')
reports=importlib.import_module('1stNesting.services.report')


class PlacementTests(unittest.TestCase):
    def source(self):
        return dict(id='p',name='Asymmetric panel',quantity=1,rotations='4',grain='Y',customAngle=True,angle=27,
                    points=[[10,20],[90,20],[90,50],[40,50],[40,80],[10,80]],holes=[[[15,25],[25,25],[25,35],[15,35]]],selectedHoles=[0])

    def test_all_rotations_reconstruct_published_polygons_without_bbox_shift(self):
        source=self.source();pre=-source['angle']-90
        prepared,_=model.rotate_rings(source['points'],source['holes'],pre)
        for rotation in (0,90,180,270,37):
            with self.subTest(rotation=rotation):
                published=placement.transform(prepared[0],rotation,500,300)
                entry=dict(source='p',rotation=rotation,x=500,y=300,points=published)
                angle,x,y=placement.placement_pose(source,{'angle':pre},entry)
                actual=placement.transform(source['points'],angle,x,y)
                for a,b in zip(actual,published):self.assertLess(math.dist(a,b),2e-6)
                self.assertAlmostEqual(model.area(actual),model.area(source['points']),places=4)

    def test_rotation_origin_is_not_lower_left_at_180_degrees(self):
        source=dict(points=[[0,0],[30,0],[30,20],[0,20]])
        entry=dict(rotation=180,x=100,y=100,points=[[100,100],[70,100],[70,80],[100,80]])
        angle,x,y=placement.placement_pose(source,{'angle':0},entry)
        self.assertAlmostEqual(x,100);self.assertAlmostEqual(y,100)
        actual=placement.transform(source['points'],angle,x,y)
        self.assertAlmostEqual(min(p[0] for p in actual),70);self.assertAlmostEqual(min(p[1] for p in actual),80)

    def test_report_holes_share_exact_cad_transform(self):
        source=self.source();pose={'angle':-117};rotation=180
        prepared,_=model.rotate_rings(source['points'],source['holes'],pose['angle'])
        entry=dict(source='p',rotation=rotation,x=600,y=400,points=placement.transform(prepared[0],rotation,600,400))
        result=dict(sheets=[dict(points=[[0,0],[1000,0],[1000,1000],[0,1000]],parts=[entry])])
        shown=reports.presentation(result,dict(state={'parts':[source]},poses={'p':pose}))
        angle,x,y=placement.placement_pose(source,pose,entry)
        self.assertEqual(shown['sheets'][0]['parts'][0]['holes'],[placement.transform(source['holes'][0],angle,x,y)])
        self.assertNotIn('holes',entry)

    def test_separate_sheets_have_a_real_gap_even_with_nonzero_origins(self):
        sheets=[{'points':[[20,0],[120,0],[120,80],[20,80]]},{'points':[[-30,0],[170,0],[170,60],[-30,60]]}]
        offsets=list(placement.sheet_offsets(sheets));self.assertEqual(offsets,[-20,180])
        self.assertEqual(min(x for x,y in sheets[1]['points'])+offsets[1]-(max(x for x,y in sheets[0]['points'])+offsets[0]),50)

    def test_sheet_and_part_grain_y_are_horizontal_and_restricted(self):
        source=self.source()
        state=dict(schema=1,settings=dict(model.DEFAULTS),parts=[source],stock=[dict(id='s',name='Sheet',quantity=1,grain='Y',points=[[0,0],[300,0],[300,200],[0,200]],holes=[],selectedHoles=[])])
        job,session=model.make_job(state,'grain')
        self.assertEqual(job['parts'][0]['allowedAngles'],[0,180])
        self.assertEqual(session['poses']['p']['angle'],-117)
        self.assertEqual(max(p[0] for p in job['sheets'][0]['points']),200)
        self.assertEqual(max(p[1] for p in job['sheets'][0]['points']),300)
        result=dict(job_id='grain',sheets=[dict(points=job['sheets'][0]['points'],parts=[dict(source='p',rotation=90,points=[[0,0],[10,0],[10,10],[0,10]])])])
        with self.assertRaisesRegex(ValueError,'allowed part angles'):model.validate_result(result,job)


if __name__=='__main__':unittest.main()
