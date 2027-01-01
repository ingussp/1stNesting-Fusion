import importlib
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

dxf = importlib.import_module('1stNesting.services.cad_dxf')


class CadDxfTests(unittest.TestCase):
    def setUp(self):
        self.c = dxf.Contours()

    def test_duplicates_and_partial_overlap(self):
        for segment in [((0,0),(5,5)), ((8,8),(3,3)), ((5,5),(0,0)), ((9,9),(10,10))]:
            self.c.line(*segment)
        lines = [dict(t) for k,t in self.c.entities()]
        self.assertEqual(len(lines),2)
        self.assertAlmostEqual(lines[0][11],8)
        self.assertAlmostEqual(lines[1][10],9)

    def test_arc_wrapping_and_duplicate_segments(self):
        for a,b in [(315,90),(0,20),(345,25)]:
            self.c.arc((0,0),3,a,b)
        (kind,values), = self.c.entities()
        self.assertEqual(kind,'ARC')
        self.assertEqual((dict(values)[50],dict(values)[51]),(315,45))
        self.c.arc((0,0),3,45,270)
        self.assertEqual([k for k,t in self.c.entities()],['CIRCLE'])

    def test_units_layers_no_sheet_or_annotation(self):
        self.c.arc((3,4),2)
        data = dxf.encode([(0,'A<>/|\n0',self.c),(1,'A',self.c)]).decode().splitlines()
        tags = [(k.strip(),v) for k,v in zip(data[::2],data[1::2])]
        self.assertEqual(tags[tags.index(('9','$INSUNITS'))+1],('70','4'))
        self.assertEqual([v for k,v in tags if k=='8' and v!='0'],['Sheet_1_Part_1_A_0','Sheet_2_Part_2_A'])
        self.assertEqual(tags.count(('0','CIRCLE')),2)
        self.assertEqual(tags[-1],('0','EOF'))
        self.assertFalse(any((('0',key) in tags) for key in ('TEXT','LINE','LWPOLYLINE')))

    def test_inch_export_scales_lengths_only(self):
        self.c.line((-25.4,50.8),(76.2,50.8))
        self.c.arc((127.,254.),12.7)
        self.c.arc((50.8,25.4),25.4,315.,90.)
        self.c.spline([(0,0),(25.4,50.8),(76.2,0)],2,[0,0,0,4,4,4],[1,.5,1],False)
        parts=[(1,'Part',self.c)]
        before=dxf.encode(parts)
        rows=dxf.encode(parts,'inch').decode().splitlines()
        tags=[(int(k),v) for k,v in zip(rows[::2],rows[1::2])]
        self.assertEqual(tags[tags.index((9,'$INSUNITS'))+1],(70,'1'))
        self.assertEqual(tags[tags.index((9,'$MEASUREMENT'))+1],(70,'0'))
        def fields(kind,code):
            start=tags.index((0,kind))+1
            end=next(i for i in range(start,len(tags)) if tags[i][0]==0)
            return [round(float(v),10) for k,v in tags[start:end] if k==code]
        for kind,codes,values in [('LINE',[10,20,11,21],[-1,2,3,2]),
                                  ('CIRCLE',[10,20,40],[5,10,.5]),
                                  ('ARC',[10,20,40,50,51],[2,1,1,315,45])]:
            self.assertEqual([fields(kind,c)[0] for c in codes],values)
        self.assertEqual(fields('SPLINE',10),[0,1,3])
        self.assertEqual(fields('SPLINE',20),[0,2,0])
        self.assertEqual(fields('SPLINE',40),[0,0,0,4,4,4])
        self.assertEqual(fields('SPLINE',41),[1,.5,1])
        self.assertEqual(dxf.encode(parts,'mm'),before)
        with self.assertRaises(ValueError):
            dxf.encode(parts,'feet')

    def test_round_trip_inch_drawing(self):
        reader=importlib.import_module('1stNesting.services.dxf_stock')
        points=[(0,0),(254,0),(254,127),(0,127)]
        for a,b in zip(points,points[1:]+points[:1]):
            self.c.line(a,b)
        self.c.arc((127,63.5),12.7)
        with tempfile.TemporaryDirectory() as folder:
            for units in ('mm','inch'):
                path=dxf.save(Path(folder)/units,[(0,'Sheet',self.c)],units)
                stock=reader.read_stock(path,.01)
                self.assertAlmostEqual(max(x for x,y in stock['points']),254)
                self.assertAlmostEqual(max(y for x,y in stock['points']),127)
                self.assertEqual(len(stock['holes']),1)
                for x,y in stock['holes'][0]:
                    self.assertAlmostEqual(math.hypot(x-127,y-63.5),12.7,places=5)

    def test_rational_spline(self):
        self.c.spline([(0,0),(1,3),(4,5)],2,[0,0,0,1,1,1],[1,.5,1],False)
        (kind,tags), = self.c.entities()
        self.assertEqual(kind,'SPLINE')
        self.assertEqual([v for k,v in tags if k==41],[1,.5,1])
        self.assertEqual(dict(tags)[70],12)
        with self.assertRaises(ValueError):
            self.c.spline([(0,0),(1,1)],2,[],[],False)

    def test_atomic_save_and_cancelled_projection(self):
        with tempfile.TemporaryDirectory() as folder:
            self.c.arc((1,2),1)
            parts=[(0,'Test',self.c)]
            path=dxf.save(Path(folder)/'Detaļa',parts)
            self.assertEqual(path.suffix,'.dxf')
            before=path.read_bytes()
            with patch.object(dxf.os,'replace',side_effect=PermissionError()):
                with self.assertRaises(PermissionError):
                    dxf.save(path,parts)
            self.assertEqual(list(path.parent.iterdir()),[path])
            with self.assertRaises(ValueError):
                dxf.save(path,[])
            self.c.line((0,0),(math.nan,0))
            with self.assertRaises(ValueError):
                dxf.save(path,parts)
            self.assertEqual(path.read_bytes(),before)
