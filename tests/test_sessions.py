import importlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock,patch

BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE))
adsk=types.ModuleType('adsk');adsk.core=types.ModuleType('adsk.core');adsk.fusion=types.ModuleType('adsk.fusion')
for name in ('HTMLEventHandler','UserInterfaceGeneralEventHandler','CommandEventHandler','CommandCreatedEventHandler','ActiveSelectionEventHandler'):setattr(adsk.core,name,type(name,(),{}))
geometry=types.ModuleType('1stNesting.adapters.fusion_geometry');geometry.Geometry=Mock()
geometry.Geometry.return_value.uses_inches.return_value=False
with patch.dict(sys.modules,{'adsk':adsk,'adsk.core':adsk.core,'adsk.fusion':adsk.fusion,'1stNesting.adapters.fusion_geometry':geometry}):
    module=importlib.import_module('1stNesting.controller')
    spec=importlib.util.spec_from_file_location('1stNesting.session_test_entry',BASE/'1stNesting/1stNesting.py')
    entry=importlib.util.module_from_spec(spec);spec.loader.exec_module(entry)


class SessionTests(unittest.TestCase):
    def setUp(self):
        scratch=BASE/'tests/scratch';scratch.mkdir(exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=scratch);self.root=Path(self.temp.name)
        (self.root/'data').mkdir()
    def test_fusion_inches_seed_new_session(self):
        controller=module.Controller(self.root)
        with patch.object(controller.geometry,'uses_inches',return_value=True):
            controller.new_session()
            self.assertEqual(controller.state['settings']['units'],'inch')
        controller.new_session()
        self.assertEqual(controller.state['settings']['units'],'mm')

    def test_engine_dispatch_is_session_scoped_and_guards_active_installs(self):
        controller=module.Controller(self.root)
        request=dict(sessionId=controller.session_id)
        with self.assertRaisesRegex(ValueError,'Stale session'):
            controller.dispatch('engine_update',dict(sessionId='old',source='github'))
        self.assertIsNone(controller.updates)
        runtime=importlib.import_module('1stNesting.services.engine_runtime')
        binary=runtime.Binary(self.root/runtime.NAME,'1.06','manual')
        with patch.object(runtime,'find_engine',return_value=binary):
            self.assertEqual(controller.dispatch('engine_info',request)['binary'],binary.info())
        with patch.object(controller.updates,'begin',return_value=dict(phase='checking')) as begin:
            response=controller.dispatch('engine_update',dict(request,source='github'))
            self.assertEqual(response['phase'],'checking')
            begin.assert_called_once_with('github',None)
        controller.updates.status=dict(phase='installing',source='github')
        for action in ('engine_info','engine_status'):
            self.assertEqual(controller.dispatch(action,request),controller.updates.status)
        for action in ('gpus','run'):
            with self.assertRaisesRegex(ValueError,'engine.busy'):
                controller.dispatch(action,request)

    def test_cad_dxf_dispatch(self):
        controller=module.Controller(self.root)
        request=dict(sessionId=controller.session_id)
        adapter=Mock()
        controllers=importlib.import_module('1stNesting.adapters')
        with patch.object(controllers,'fusion_dxf',adapter,create=True):
            controller.save_dialog=Mock(return_value=None)
            adapter.source.return_value=None
            with self.assertRaisesRegex(ValueError,'No validated result'):
                controller.dispatch('export_dxf',request)
            controller.save_dialog.assert_not_called()
            curves=importlib.import_module('1stNesting.services.cad_dxf').Contours()
            curves.arc((10,20),5)
            adapter.source.return_value=('Nesting_Bridges.dxf',[(1,'Joined',curves)])
            self.assertFalse(controller.dispatch('export_dxf',request)['message'])
            controller.save_dialog.assert_called_once_with(controller.tr('dxf.export')+' (mm)','DXF (*.dxf)','Nesting_Bridges.dxf')
            target=self.root/'chosen.DXF'
            controller.save_dialog.return_value=str(target)
            response=controller.dispatch('export_dxf',request)
            self.assertIn(str(target),response['message'])
            self.assertIn('Sheet_2_Part_1_Joined',target.read_text())
            self.assertIn('(mm)',response['message'])
            self.assertIn('$INSUNITS\n 70\n4\n',target.read_text())
            state=dict(controller.state,settings=dict(controller.state['settings'],units='inch'))
            response=controller.dispatch('export_dxf',dict(request,state=state))
            controller.save_dialog.assert_called_with(controller.tr('dxf.export')+' (in)','DXF (*.dxf)','Nesting_Bridges.dxf')
            self.assertIn('(in)',response['message'])
            self.assertIn('$INSUNITS\n 70\n1\n',target.read_text())
            adapter.source.side_effect=RuntimeError('Bad geometry')
            with self.assertRaisesRegex(ValueError,'dxf.failed'):
                controller.dispatch('export_dxf',request)
            self.assertIn('Sheet_2_Part_1_Joined',target.read_text())

    def test_grain_dial_drafts_are_transient_and_per_part(self):
        controller=module.Controller(self.root)
        controller.geometry=Mock()
        rows=[dict(id=k,angle=a,grain='X',customAngle=True) for k,a in [('a',15),('b',270)]]
        controller.state['parts']=rows
        session=controller.storage/'session.json'
        before=session.read_bytes()
        def draft(angle,ids=('a','b')):
            controller.dispatch('angle_preview',dict(sessionId=controller.session_id,angle=angle,ids=list(ids)))
        draft(30)
        controller.geometry.preview.preview_angles.assert_called_once_with({'a':15,'b':-240})
        draft(None)
        controller.geometry.preview.reset_angles.assert_called_once()
        self.assertEqual([p['angle'] for p in rows],[15,270])
        controller.geometry.sync_preview.assert_not_called()
        self.assertEqual(before,session.read_bytes())
        with self.assertRaises(ValueError):draft(50,['a','missing'])
        with self.assertRaises(ValueError):draft(float('nan'))
        rows[0]['customAngle']=False
        with self.assertRaises(ValueError):draft(40)
        with patch.object(entry,'controller',controller):
            entry.PaletteClosed().notify(None)
        self.assertEqual(controller.geometry.preview.reset_angles.call_count,2)

    def test_match_dispatch(self):
        from test_matching import matched
        import copy
        controller=module.Controller(self.root)
        controller.geometry=Mock()
        request=matched()
        controller.state=module.validate(dict(request,parts=request['parts'][:2]))
        def call(action,state):
            return controller.dispatch(action,dict(sessionId=controller.session_id,state=state))['state']
        with self.assertRaises(ValueError):
            call('save',request)
        original=copy.deepcopy(controller.state)
        controller.geometry.sync_preview.side_effect=ValueError('CAD unavailable')
        with self.assertRaisesRegex(ValueError,'CAD unavailable'):
            call('match',request)
        self.assertEqual(controller.state,original)
        controller.geometry.sync_preview.side_effect=None
        state=call('match',request)
        self.assertEqual(len(state['parts']),3)
        edited=copy.deepcopy(state)
        edited['parts'][-1]['members'][0]['x']=300
        self.assertEqual(call('save',edited)['parts'][-1]['members'][0]['x'],0)
        state['settings']['spacing']=10
        call('save',state)
        state['parts'].pop()
        self.assertEqual(len(call('match',state)['parts']),2)

    def tearDown(self): self.temp.cleanup()

    def test_legacy_session_does_not_restore_parts_stock_or_results(self):
        (self.root/'data/session.json').write_text(json.dumps({'parts':[{'name':'old'}],'stock':[{'name':'old stock'}],'result':{'placed':1},'settings':{'language':'lv','spacing':42}}))
        controller=module.Controller(self.root)
        state=controller.snapshot()
        self.assertEqual(state['parts'],[]);self.assertEqual(state['stock'],[]);self.assertIsNone(state['result'])
        self.assertEqual(state['settings']['language'],'lv');self.assertEqual(state['settings']['spacing'],module.DEFAULTS['spacing'])

    def test_last_added_sheet_is_a_preference_not_a_restored_job(self):
        controller=module.Controller(self.root)
        entered=dict(width=2000.125,height=2800,quantity=3)
        stock=dict(entered,id='rect',name='Stock',kind='sheet',grain='Y',
                   points=[[0,0],[2000.125,0],[2000.125,2800],[0,2800]],holes=[])
        current=dict(controller.state,stock=[stock])
        result=controller.dispatch('save',dict(sessionId=controller.session_id,state=current,lastSheet=entered))
        self.assertEqual(result['state']['lastSheet'],entered)
        # Another save (including an edit or a removal) must not change Add defaults.
        controller.dispatch('save',dict(sessionId=controller.session_id,state=dict(current,stock=[])))
        controller.new_session()
        self.assertEqual(controller.snapshot()['lastSheet'],entered)
        second=module.Controller(self.root)
        self.assertEqual(second.snapshot()['lastSheet'],entered)
        self.assertEqual(second.state['stock'],[])
        self.assertNotIn('lastSheet',second.state)
        self.assertIsNone(second.engine.result)

    def test_broken_sheet_preferences_do_not_block_startup(self):
        path=self.root/'data/preferences.json'
        path.write_text(json.dumps(dict(language='lv',lastSheet=dict(width=-1,quantity=0))))
        controller=module.Controller(self.root)
        self.assertEqual(controller.language,'lv')
        self.assertIsNone(controller.snapshot()['lastSheet'])

    def test_new_session_stops_old_engine_and_clears_all_job_state(self):
        controller=module.Controller(self.root);old=controller.session_id
        controller.state['parts']=[{'name':'old'}];controller.state['stock']=[{'name':'old stock'}]
        engine=Mock();controller.engine=engine
        controller.new_session();engine.close.assert_called_once()
        self.assertNotEqual(controller.session_id,old);self.assertEqual(controller.state['parts'],[])
        self.assertIsNone(controller.engine.result);self.assertIsNone(controller.engine.job);self.assertEqual(controller.engine.status,'idle')

    def test_language_is_retained_but_old_browser_requests_are_rejected(self):
        controller=module.Controller(self.root);state=controller.state.copy();state['settings']=dict(state['settings'],language='de')
        controller.accept(state);old=controller.session_id;controller.new_session()
        self.assertEqual(controller.state['settings']['language'],'de')
        with self.assertRaisesRegex(ValueError,'Stale session'):controller.dispatch('save',{'sessionId':old,'state':state})
        second=module.Controller(self.root);self.assertEqual(second.state['settings']['language'],'de')

    def test_reopen_hidden_palette_recreates_browser_and_resets_session(self):
        controller=Mock();controller.session_id='new-id';controller.language='de';entry.controller=controller
        old=Mock();old.isVisible=False;new=Mock();ui=Mock();ui.palettes.itemById.return_value=old;ui.palettes.add.return_value=new
        adsk.core.Application=types.SimpleNamespace(get=lambda:types.SimpleNamespace(userInterface=ui))
        entry.show_palette(settings=True)
        old.deleteMe.assert_called_once();controller.new_session.assert_called_once()
        self.assertIn('?session=new-id&lang=de&settings=1',ui.palettes.add.call_args.args[2]);self.assertTrue(new.isVisible)

    def test_settings_on_visible_palette_preserve_current_work(self):
        controller=Mock();entry.controller=controller;palette=Mock();palette.isVisible=True;ui=Mock();ui.palettes.itemById.return_value=palette
        adsk.core.Application=types.SimpleNamespace(get=lambda:types.SimpleNamespace(userInterface=ui))
        entry.show_palette(settings=True)
        controller.new_session.assert_not_called();palette.deleteMe.assert_not_called();palette.sendInfoToHTML.assert_called_once_with('open_settings','{}')

    def test_initial_selection_is_added_once_and_ready_is_idempotent(self):
        controller=module.Controller(self.root)
        record=dict(id='selected',name='Roof',quantity=1,rotations='4',grain='None',points=[[0,0],[20,0],[20,10],[0,10]],holes=[])
        controller.geometry=Mock();controller.geometry.add_selection.return_value=([record],[])
        entities=[object()];controller.add_initial_selection(entities)
        for _ in range(3):self.assertEqual(len(controller.dispatch('ready',{})['state']['parts']),1)
        controller.geometry.add_selection.assert_called_once_with(controller.state['settings'],entities)
        controller.new_session();self.assertEqual(controller.state['parts'],[]);self.assertEqual(controller.opening_message,'')

    def test_empty_initial_selection_keeps_a_fresh_empty_session(self):
        controller=module.Controller(self.root);controller.geometry=Mock()
        controller.add_initial_selection([]);controller.geometry.add_selection.assert_not_called();self.assertEqual(controller.state['parts'],[])

    def test_reopen_uses_captured_selection_for_new_session(self):
        controller=Mock();entry.controller=controller;entities=[object()];controller.geometry.current_selection.return_value=entities
        old=Mock();old.isVisible=False;ui=Mock();ui.palettes.itemById.return_value=old
        adsk.core.Application=types.SimpleNamespace(get=lambda:types.SimpleNamespace(userInterface=ui))
        entry.show_palette(selection=entities)
        controller.new_session.assert_called_once();controller.add_initial_selection.assert_called_once_with(entities)

    def test_command_created_captures_entities_before_execute(self):
        controller=Mock();entry.controller=controller;entities=[object()];controller.geometry.current_selection.return_value=entities
        args=Mock();entry.Created().notify(args)
        handler=args.command.execute.add.call_args.args[0]
        controller.geometry.current_selection.return_value=[]
        with patch.object(entry,'show_palette') as show:
            handler.notify(None);show.assert_called_once_with(False,entities)

    def test_automatic_startup_registers_commands_without_touching_palette_area(self):
        controller=Mock();ui=Mock();panel=ui.workspaces.itemById.return_value.toolbarPanels.itemById.return_value
        ui.commandDefinitions.itemById.return_value=None;panel.controls.itemById.return_value=None
        ui.palettes.itemById.side_effect=RuntimeError('InternalValidationError : pArea')
        app=types.SimpleNamespace(userInterface=ui)
        adsk.core.Application=types.SimpleNamespace(get=lambda:app)
        with patch.object(entry,'controller',controller),patch.object(entry,'log_error') as log:
            entry.run({'IsApplicationStartup':True})
        self.assertEqual(ui.commandDefinitions.addButtonDefinition.call_count,2)
        self.assertEqual(panel.controls.addCommand.call_count,2)
        controller.geometry.current_selection.assert_not_called()
        controller.new_session.assert_not_called();ui.palettes.itemById.assert_not_called()
        ui.messageBox.assert_not_called();log.assert_not_called()

    def test_manual_run_still_opens_panel_and_captures_current_selection(self):
        for context in ({'IsApplicationStartup':False},{},None):
            with self.subTest(context=context):
                controller=Mock();controller.session_id='manual';controller.language='en'
                entities=[object()];controller.geometry.current_selection.return_value=entities
                ui=Mock();ui.palettes.itemById.return_value=None
                adsk.core.Application=types.SimpleNamespace(get=lambda:types.SimpleNamespace(userInterface=ui))
                with patch.object(entry,'controller',controller),patch.object(entry,'log_error') as log:
                    entry.run(context)
                controller.geometry.current_selection.assert_called_once()
                controller.add_initial_selection.assert_called_once_with(entities)
                controller.new_session.assert_called_once();ui.palettes.add.assert_called_once()
                ui.messageBox.assert_not_called();log.assert_not_called()

    def test_editing_and_removing_parts_refreshes_native_preview(self):
        controller=module.Controller(self.root);controller.geometry=Mock()
        controller.state['parts']=[dict(id='p',name='Panel',quantity=1,rotations='4',grain='None',points=[[0,0],[100,0],[100,60],[0,60]],holes=[])]
        incoming=json.loads(json.dumps(controller.state));incoming['parts'][0].update(grain='Y',quantity=2)
        controller.dispatch('save',dict(sessionId=controller.session_id,state=incoming))
        self.assertEqual(controller.geometry.sync_preview.call_args.args[0]['parts'][0]['grain'],'Y')
        self.assertEqual(controller.geometry.sync_preview.call_args.args[0]['parts'][0]['quantity'],2)
        incoming['parts']=[];controller.dispatch('save',dict(sessionId=controller.session_id,state=incoming))
        self.assertEqual(controller.geometry.sync_preview.call_args.args[0]['parts'],[])

    def test_table_selection_is_transient_and_available_during_calculation(self):
        controller=module.Controller(self.root);controller.geometry=Mock();controller.engine=Mock()
        controller.engine.busy=True;controller.state['parts']=[{'id':'a'},{'id':'b'}]
        self.assertEqual(controller.dispatch('select_parts',dict(sessionId=controller.session_id,ids=['b','unknown'],state={})),{})
        controller.geometry.preview.select.assert_called_once_with({'b'})
        controller.engine.poll.assert_not_called();controller.geometry.sync_preview.assert_not_called()
        with self.assertRaisesRegex(ValueError,'Stale session'):controller.dispatch('select_parts',dict(sessionId='old',ids=[]))

    def test_native_selection_notifies_current_palette_without_echo(self):
        controller=Mock();controller.state={'parts':[{'id':'a'},{'id':'b'}]};controller.session_id='session'
        preview=controller.geometry.preview;preview.selected_ids=set();preview.selection_from_canvas.return_value={'a','b','deleted'}
        ui=Mock();ui.palettes.itemById.return_value.isVisible=True
        adsk.core.Application=types.SimpleNamespace(get=lambda:types.SimpleNamespace(userInterface=ui))
        with patch.object(entry,'controller',controller):
            entry.SelectionChanged().notify(None)
            action,raw=ui.palettes.itemById.return_value.sendInfoToHTML.call_args.args
            self.assertEqual(action,'selection');self.assertEqual(json.loads(raw),dict(sessionId='session',ids=['a','b']))
            preview.selection_from_canvas.return_value={'a','b'}
            entry.SelectionChanged().notify(None)
            self.assertEqual(ui.palettes.itemById.return_value.sendInfoToHTML.call_count,1)
            entry.HTMLHandler().notify(types.SimpleNamespace(action='selection',data='{}'))
            controller.dispatch.assert_not_called()
            preview.selection_from_canvas.return_value=None;entry.SelectionChanged().notify(None)
            self.assertEqual(ui.palettes.itemById.return_value.sendInfoToHTML.call_count,1)

    def test_selection_handler_registers_once_and_disconnects_on_stop(self):
        controller=Mock();ui=Mock()
        adsk.core.Application=types.SimpleNamespace(get=lambda:types.SimpleNamespace(userInterface=ui))
        with patch.object(entry,'controller',controller),patch.object(entry,'selection_handler',None),patch.object(entry,'log_error') as log:
            entry.run({'IsApplicationStartup':True});handler=entry.selection_handler
            entry.run({'IsApplicationStartup':True})
            ui.activeSelectionChanged.add.assert_called_once_with(handler)
            entry.stop({});ui.activeSelectionChanged.remove.assert_called_once_with(handler)
            self.assertIsNone(entry.selection_handler);log.assert_not_called()


if __name__=='__main__':unittest.main(verbosity=2)
