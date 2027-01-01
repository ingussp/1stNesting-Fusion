import copy
import importlib
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET
import subprocess
from test_core import model, fixture, ROOT, SCRATCH
from test_matching import matched
from test_svg_report import sample
from test_sessions import module as controller

contours=importlib.import_module('1stNesting.domain.contours')
svg=importlib.import_module('1stNesting.services.svg_import')
preview=importlib.import_module('1stNesting.domain.preview')
report=importlib.import_module('1stNesting.services.report')
annotations=importlib.import_module('1stNesting.domain.result_view')
gpu=importlib.import_module('1stNesting.services.gpu')
bridges=importlib.import_module('1stNesting.domain.bridges')


def rect(x,y,w,h):
    return [[x,y],[x+w,y],[x+w,y+h],[x,y+h]]


class IntegrationTests(unittest.TestCase):
    def test_fill_direction_and_grain_are_independent(self):
        for mode in ('first','continuous'):
            for direction in ('wide-to-narrow','narrow-to-wide'):
                state=matched()
                state['settings'].update(mode=mode,fillDirection=direction)
                state['stock'][0]['grain']='Y'
                job,session=model.make_job(state,'test')
                self.assertEqual(job['config']['fillDirection'],direction)
                self.assertEqual(job['parts'][0]['allowedAngles'],[0,180])
                self.assertEqual(session['poses']['pair']['angle'],-90)
        state['settings']['fillDirection']='unknown'
        with self.assertRaises(ValueError):model.make_job(state,'test')

    def test_profile_parity_duplicates_overlaps_and_islands(self):
        outer=rect(0,0,100,100)
        hole=rect(10,10,50,50)
        island=rect(20,20,20,20)
        rings=[hole,island,rect(22,22,3,3),outer,list(reversed(hole)),rect(90,60,30,30),
               [outer[2],outer[3],outer[0],[25,0],outer[1]]]
        self.assertEqual(contours.material_regions(rings),[(1,[2]),(3,[0]),(5,[])])
        self.assertEqual(len(contours.material_regions([outer,rect(0,1,1,2)])),2)
        pieces=[[outer[0],outer[1]],[outer[0],outer[3]],[outer[2],outer[1]],[outer[3],outer[2]]]
        self.assertEqual(contours.closed_chains(pieces)[0][0],outer)
        with self.assertRaises(ValueError):contours.closed_chains(pieces[:-1])

    def test_svg_straight_segment_and_implicit_commands(self):
        xml='<svg><path d="M1 0Q1.5 0 1.5 0L2 0Z"/></svg>'
        self.assertEqual(svg.normalize_svg(xml),xml.replace('Q1.5 0 1.5 0','L1.5 0'))
        for command in ('Q1 2 3 4','Q1 1 1 1T3 2','Q1 1 1 1 2 3 3 4','q1 1 1 1'):
            data=xml.replace('Q1.5 0 1.5 0',command)
            self.assertEqual(svg.normalize_svg(data),data)
        with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
            file=Path(tmp)/'a.svg'
            file.write_text(xml)
            with svg.svg_source(file) as copyfile:
                self.assertNotEqual(Path(copyfile),file)
                self.assertIn('L1.5 0',Path(copyfile).read_text())
            self.assertFalse(Path(copyfile).exists())
            self.assertEqual(file.read_text(),xml)

    def test_rotate_tracks_physical_hole_and_rejects_lost_projection(self):
        part=dict(points=rect(0,0,20,10),holes=[rect(1,2,2,3),rect(11,2,2,3)],selectedHoles=[1])
        for axis,angle,first,second in [('X',180,rect(11,5,2,3),rect(1,5,2,3)),
                                         ('Y',180,rect(7,2,2,3),rect(17,2,2,3)),
                                         ('Z',90,rect(5,11,3,2),rect(5,1,3,2))]:
            target=dict(points=rect(0,0,10,20) if axis=='Z' else part['points'],holes=[first[::-1],second])
            contours.retain_marks(part,target,axis,angle,.01)
            self.assertEqual(target['selectedHoles'],[0])
        for angle in (90,180):
            with self.assertRaisesRegex(ValueError,'rotation_marks'):
                contours.retain_marks(part,dict(points=part['points'],holes=[]),'X',angle,.01)

    def test_group_frame_once_and_linked_unplaced_are_not_cut(self):
        state=matched()
        groups=preview.layout(state['parts'])
        self.assertEqual([p['id'] for g in groups for p in g['frames']],['pair'])
        _,session=model.make_job(state,'x')
        result=report.presentation(dict(sheets=[],unplaced=[dict(source='pair')]*2),session)
        self.assertEqual(result['usedSheets'],0)
        self.assertEqual(result['waste'],0)
        _,_,bottom,frame=annotations.annotations(result,session)
        samples=frame['placements']
        self.assertLess(frame['labelY'],bottom)
        self.assertGreater(frame['labelY'],frame['top'])
        self.assertEqual(len(samples),2)
        for row in samples:
            self.assertEqual((row['owner'],row['count']),('pair',2))
            self.assertLess(row['y']+row['height'],frame['top'])
            self.assertGreater(row['y'],frame['top']-frame['side'])
            self.assertGreater(row['x'],0)
            self.assertLess(row['x']+row['width'],frame['side'])
        self.assertEqual(bridges.freeze(result,session)['sheets'],[])

    def test_reserved_area_vs_net_and_only_used_stock(self):
        state=fixture()
        part=state['parts'][0]
        part.update(points=rect(0,0,20,20),holes=[rect(5,5,10,10)])
        stock=dict(points=rect(0,0,100,100),holes=[],parts=[dict(source='plate',rotation=0,points=part['points'])])
        raw=dict(sheets=[stock,dict(stock,parts=[])],unplaced=[])
        for selected,expected in [([],400),([0],300)]:
            part['selectedHoles']=selected
            _,session=model.make_job(state,'x')
            result=report.presentation(raw,session)
            self.assertEqual((result['sheetArea'],result['usedSheets']),(10000,1))
            self.assertEqual((result['occupiedArea'],result['netArea']),(expected,300))
            self.assertAlmostEqual(result['utilisation'],expected/100)
            self.assertEqual(result['netUtilisation'],3)
        stock['holes']=[rect(50,50,10,10)]
        self.assertEqual(report.presentation(raw,session)['sheetArea'],9900)

    def test_preferences_do_not_restore_work_and_recover_bad_setting(self):
        with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
            c=controller.Controller(tmp)
            data=fixture()
            c.state=copy.deepcopy(data)
            data['settings'].update(fillDirection='wide-to-narrow',margin=18,units='inch',mode='continuous',
                                    gpuDevice=3,language='lv',gpuEnabled=True,holeClearance=6.9,areaUnit='mm2')
            c.accept(data)
            file=Path(tmp)/'data/preferences.json'
            saved=json.loads(file.read_text('utf8'))
            self.assertNotIn('parts',saved)
            saved['settings'].update(spacing=-1,job_id='stale')
            file.write_text(json.dumps(saved))
            second=controller.Controller(tmp)
            self.assertEqual(second.state['settings'],dict(data['settings'],spacing=model.DEFAULTS['spacing']))
            self.assertEqual(second.state['parts']+second.state['stock'],[])
            self.assertIsNone(second.engine.result)

    def test_area_rounding_and_change_after_job(self):
        raw,session=sample()
        result=report.presentation(raw,session)
        settings=session['state']['settings']
        self.assertEqual(settings['areaUnit'],'m2')
        self.assertEqual(annotations.area_value(1234500,settings),('1.235','m²'))
        self.assertEqual(annotations.area_value(2500000,settings),('2.500','m²'))
        self.assertIn('0.008 m²',annotations.summary_lines(result,settings)[6])
        with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
            c=controller.Controller(tmp)
            c.engine.session=session
            c.state['settings'].update(areaUnit='mm2',units='inch')
            changed=c.display_session()
            self.assertEqual(settings['areaUnit'],'m2')
            display=changed['state']['settings']
            self.assertEqual(annotations.area_value(82.5,display),('83','mm²'))
            self.assertEqual(annotations.area_value(82.49,display),('82','mm²'))
            summary=annotations.summary_lines(result,display)
            for i,value in enumerate([8000,1200,1104,4000],6):
                self.assertIn(str(value)+' mm²',summary[i])
            self.assertIn('50.00',summary[-1])
            svg=ET.fromstring(report.svg_report(raw,changed))
            self.assertIn('8\u202f000 mm²',' '.join(svg.itertext()))
            self.assertEqual(json.loads(svg.find('{*}metadata').text)['display_area_units'],'mm2')
            c.state['settings']['areaUnit']='unsupported'
            with self.assertRaises(ValueError):model.validate(c.state)

    def test_export_metadata_language_and_summary(self):
        raw,session=sample()
        session['created_at']='2026-10-15T21:15:00+03:00'
        result=report.presentation(raw,session)
        for lang in json.loads((ROOT/'ui/lng/index.json').read_text('utf8')):
            settings=dict(session['state']['settings'],units='inch',language=lang['code'])
            self.assertEqual(len(annotations.summary_lines(result,settings)),10)
            self.assertIn('0.004 m²',annotations.summary_lines(result,settings)[-1])
            doc=ET.fromstring(report.svg_report(raw,dict(session,state=dict(session['state'],settings=settings))))
            info=json.loads(doc.find('{*}metadata').text)
            self.assertEqual(info['display_units'],'in')
            self.assertEqual(info['created_at'],session['created_at'])
            self.assertEqual(info['net_area'],result['netArea'])
            self.assertEqual((info['placed'],info['unplaced'],info['used_sheets']),(2,1,1))
            self.assertIn(session['created_at'],list(doc.itertext()))

    def test_gpu_cancel_timeout_and_success(self):
        for phase in ('cancelled','timeout','completed'):
            with patch.object(gpu.subprocess,'Popen') as launch:
                proc=launch.return_value
                proc.poll.return_value=None
                def read(timeout):
                    if timeout==2 or phase=='completed':
                        proc.poll.return_value=0
                        proc.returncode=0
                        return b'2: Test GPU: 8 GB',b''
                    time.sleep(.01)
                    raise subprocess.TimeoutExpired('gpu',timeout)
                proc.communicate.side_effect=read
                discovery=gpu.Discovery(lambda:'cli',timeout=.25)
                if phase=='cancelled':
                    for _ in range(50):
                        if proc.communicate.called:break
                        time.sleep(.002)
                    discovery.cancel()
                discovery.thread.join(1)
                self.assertEqual(discovery.status['phase'],phase)
                if phase=='completed':
                    self.assertEqual(discovery.status['devices'],[[2,'Test GPU: 8 GB']])
                else:
                    proc.kill.assert_called_once()
                    self.assertFalse(discovery.busy)
