"""Validate the exported document independently of the Fusion UI."""
import copy
import importlib
import json
import unittest
from xml.etree import ElementTree as ET

from test_core import fixture, make_job, ROOT

reports = importlib.import_module('1stNesting.services.report')
svg = importlib.import_module('1stNesting.services.svg_report')
NS = {'s':'http://www.w3.org/2000/svg'}


def rectangle(x,y,w,h):
    return [[x,y],[x+w,y],[x+w,y+h],[x,y+h]]


def sample():
    state = fixture()
    state['parts'][0].update(name='A & B <panel>',holes=[rectangle(12,6,6,8)])
    state['stock'][0].update(quantity=2,grain='X')
    _,session = make_job(state,'test')
    parts = [dict(source='plate',id=i,x=x,y=5,rotation=0,points=rectangle(x,5,30,20))
             for i,x in enumerate((5,40))]
    stock = dict(source='sheet_1',id=1,points=rectangle(0,0,100,80),holes=[],parts=parts)
    return dict(job_id='test',sheets=[stock],placed=2,unplacedCount=1,unplaced=[dict(source='plate')],
                reusableOffcut=dict(evaluated=True,sheetId=1,area=4000,minWidthMm=3,
                                    points=rectangle(0,40,100,40))),session


class SvgReportTests(unittest.TestCase):
    def test_grouped_rows_and_transparent_holes(self):
        data,session = sample()
        old = copy.deepcopy((data,session))
        root = ET.fromstring(reports.svg_report(data,session))
        self.assertEqual((data,session),old)
        self.assertEqual(len(root.findall('.//s:g[@class="family"]',NS)),1)
        self.assertIsNotNone(root.find('.//s:g[@id="unplaced"]',NS))
        pieces = root.findall('.//s:path[@class="piece"]',NS)
        self.assertEqual(len(pieces),2)
        self.assertTrue(all(p.get('d').count('M')==2 for p in pieces))
        self.assertIn('A & B <panel>',pieces[0].find('s:title',NS).text)
        self.assertIn('X 40 mm',pieces[1].find('s:title',NS).text)
        self.assertIn('2 / 3',list(root.itertext()))
        self.assertEqual(len(root.findall('.//s:path[@class="reusable-offcut"]',NS)),1)
        self.assertEqual(root.findall('.//s:script',NS),[])
        self.assertIn('Texture',list(root.itertext()))

    def test_inch_display_and_geometry_scale(self):
        data,session = sample()
        session['state']['settings']['units']='inch'
        result = reports.svg_report(data,session)
        root = ET.fromstring(result)
        content = ' '.join(root.itertext())
        self.assertNotIn(' mm',content)
        self.assertIn(' m²',content)
        self.assertNotIn('in²',content)
        self.assertIn('X 0.1969 in',content)
        self.assertIn('3.937 in',content)
        self.assertIn('5.000000,5.000000',result)
        self.assertAlmostEqual(float(root.get('width')[:-2])*688/1200,100,places=5)

    def test_stable_ids_and_only_one_offcut_across_sheets(self):
        data,session = sample()
        more = copy.deepcopy(data['sheets'][0])
        more.update(id=2,parts=more['parts'][:1])
        data.update(placed=3,unplacedCount=0,unplaced=[])
        data['sheets'].append(more)
        root = ET.fromstring(reports.svg_report(data,session))
        groups = root.findall('.//s:g[@class="family"]',NS)
        self.assertEqual([g.get('data-part') for g in groups],['01','01'])
        self.assertEqual(len(root.findall('.//s:path[@class="reusable-offcut"]',NS)),1)
        self.assertIsNone(root.find('.//s:g[@id="unplaced"]',NS))

    def test_label_avoids_void_and_tiny_pieces(self):
        plate = dict(points=rectangle(0,0,100,60),holes=[rectangle(40,20,20,20)])
        x,y,_ = svg.number_position(plate,2,2)
        self.assertFalse(svg.inside((x,y),plate['holes'][0]))
        self.assertIsNone(svg.number_position(plate,.05,2))

    def test_all_languages_and_unavailable_offcut(self):
        data,session = sample()
        data.pop('reusableOffcut')
        session['state']['parts'][0]['name']='very long '*90+'\x03<&'
        for language in json.loads((ROOT/'ui/lng/index.json').read_bytes()):
            with self.subTest(language=language['code']):
                session['state']['settings']['language']=language['code']
                root = ET.fromstring(reports.svg_report(data,session))
                self.assertIsNone(root.find('.//s:path[@class="reusable-offcut"]',NS))

    def test_empty_layout(self):
        data,session = sample()
        data.update(placed=0,sheets=[],unplacedCount=3,unplaced=[dict(source='plate')]*3)
        root = ET.fromstring(reports.svg_report(data,session))
        self.assertIn('0 / 3',list(root.itertext()))
        self.assertIsNotNone(root.find('.//s:g[@id="unplaced"]',NS))
