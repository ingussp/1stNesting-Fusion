import copy
import json
from pathlib import Path
import traceback
import uuid
import adsk.core
from .domain.model import DEFAULTS, number, validate
from .services.engine import Engine, atomic_json
from .services.report import presentation, svg_report
from .adapters.fusion_geometry import Geometry
from .i18n import text, error_text


def sheet_defaults(record):
    # Store only original dimensions in mm and the entered count, never a job.
    return dict(width=number(record['width'],1e-7,1e7),
                height=number(record['height'],1e-7,1e7),
                quantity=number(record['quantity'],1,100000,True))


class Controller:
    def __init__(self,root):
        self.root=Path(root);self.storage=self.root/'data';self.storage.mkdir(exist_ok=True)
        self.geometry=Geometry(self.storage)
        self.engine=None
        self.updates=None
        self.discovery=None
        self.language='en'
        self.last_sheet=None
        self.preferences={}
        for path in (self.storage/'preferences.json',self.storage/'session.json'):
            if path.exists():
                try:
                    saved=json.loads(path.read_text(encoding='utf-8'))
                    values=saved.get('settings',{}) if path.name=='preferences.json' else {}
                    if not isinstance(values,dict): values={}
                    for key in DEFAULTS.keys() & values.keys():
                        try: self.preferences[key]=validate(dict(schema=1,parts=[],stock=[],settings={key:values[key]}))['settings'][key]
                        except (TypeError,ValueError,OverflowError): pass
                    language=saved.get('language',saved.get('settings',{}).get('language','en'))
                    if isinstance(language,str) and language.replace('-','').isalpha() and 2<=len(language)<=12:
                        self.language=language
                    if saved.get('lastSheet'):
                        try: self.last_sheet=sheet_defaults(saved['lastSheet'])
                        except (KeyError,ValueError,TypeError,OverflowError): pass
                    break
                except (OSError,ValueError,TypeError,AttributeError): pass
        self.new_session()

    def new_session(self):
        if self.discovery: self.discovery.cancel()
        if self.engine: self.engine.close()
        self.geometry.reset_preview()
        self.engine=Engine(None,self.storage)
        self.session_id=uuid.uuid4().hex
        units='inch' if self.geometry.uses_inches() else DEFAULTS['units']
        self.state=dict(schema=1,parts=[],stock=[],settings={**DEFAULTS,'units':units,**self.preferences,'language':self.language})
        self.opening_message=''
        self.bridge_editor=None
        atomic_json(self.storage/'session.json',self.state)
        atomic_json(self.storage/'preferences.json',dict(language=self.language,lastSheet=self.last_sheet,settings=self.preferences))

    def tr(self,key,*args): return text(key,self.state['settings']['language'],*args)

    def add_initial_selection(self,entities):
        if not entities: return
        added,errors=self.geometry.add_selection(self.state['settings'],entities)
        self.state['parts'].extend(added)
        self.state=validate(self.state)
        self.opening_message=self.selection_message('add_selected',added,errors)
        atomic_json(self.storage/'session.json',self.state)

    def user_error(self,error): return error_text(error,self.state['settings']['language'])

    def display_session(self):
        # Geometry and machining parameters belong to the frozen job.
        job=self.engine.session
        state=job['state']
        settings=dict(state['settings'])
        for key in ('language','units','areaUnit'): settings[key]=self.state['settings'].get(key,DEFAULTS[key])
        return dict(job,state=dict(state,settings=settings))

    def snapshot(self):
        result=presentation(self.engine.result,self.engine.session) if self.engine.result else None
        job=self.engine.snapshot()
        if job['error']: job['error']=self.user_error(job['error'])
        return dict(self.state,sessionId=self.session_id,lastSheet=self.last_sheet,job=job,result=result,engineVersion=self.engine.binary.version if self.engine.binary else '',engineInfo=self.engine.binary.info() if self.engine.binary else None,capabilities=['engine-selection','cad-dxf','cutting-bridges','texture-matching','stock','part-edit','settings','profile-contours','planar-solid-snapshot','thickness','cli-fast','cli-continuous','cancel','svg-report','result-brep','batch-import-basic','preview-brep-groups'])

    def accept(self,incoming,matching=False,last_sheet=None):
        candidate=validate(incoming)
        # CAD identity and geometry are owned by Python, not by HTML edits.
        existing={p['id']:p for p in self.state['parts']}
        editable=('quantity','rotations','grain','customAngle','angle','selectedHoles')
        changed=set()
        for p in candidate['parts']:
            if matching and p.get('kind')=='match':
                previous=existing.get(p['id'],{})
                if any(p.get(key)!=previous.get(key) for key in ('points','members')):
                    changed.add(p['id'])
                if p['id'] in existing and existing[p['id']].get('kind')!='match':
                    raise ValueError('grain_match.single_group')
                for key in ('snapshot','profileSnapshot','sourceId','thickness','displayEdges'):
                    p.pop(key,None)
                continue
            if p['id'] not in existing: raise ValueError('Part must be added through Fusion')
            if (existing[p['id']].get('kind')=='match') != (p.get('kind')=='match'):
                raise ValueError('grain_match.single_group')
            original=copy.deepcopy(existing[p['id']]);original.update({k:p[k] for k in editable if k in p});p.clear();p.update(original)
        candidate=validate(candidate)
        if matching:
            from .domain.matching import check_groups
            # A spacing increase can make several old groups invalid at once.
            # Allow fixing or removing them one by one. make_job checks all.
            edited=[p for p in candidate['parts'] if p.get('kind')!='match' or p['id'] in changed]
            check_groups(edited,candidate['settings']['spacing'])
            self.geometry.sync_preview(candidate)
        if last_sheet is not None:
            self.last_sheet=sheet_defaults(last_sheet)
        for key in DEFAULTS:
            if key!='units' or key in self.preferences or candidate['settings'][key]!=self.state['settings'][key]:
                self.preferences[key]=candidate['settings'][key]
        self.state=candidate
        self.language=self.state['settings']['language']
        atomic_json(self.storage/'preferences.json',dict(language=self.language,lastSheet=self.last_sheet,settings=self.preferences))
        atomic_json(self.storage/'session.json',self.state)

    def selection_message(self,label,added,errors):
        if errors:
            with (self.storage/'selection-errors.log').open('a',encoding='utf-8') as stream:
                stream.write('\n'.join(errors)+'\n')
        return self.tr(label)+': '+str(len(added))+('\n'+'\n'.join(self.user_error(e) for e in errors) if errors else '')

    def bridge_open(self, data):
        from .adapters import fusion_bridges
        self.bridge_editor=None
        # The Results button refers to the displayed calculation. Parts also
        # opens a saved result or a previously joined document for editing.
        frozen=fusion_bridges.active()
        if data.get('useResult') and self.engine.result and frozen:
            # Reopen the edited copy only when it belongs to this calculation.
            if frozen[0].get('job_id')!=self.engine.session['job_id']:
                frozen=None
        if not frozen and self.engine.result:
            result=presentation(self.engine.result,self.engine.session)
            frozen=fusion_bridges.capture(self.geometry,result,self.engine.session)
        if not frozen: raise ValueError('bridge.no_result')
        assembly=fusion_bridges.Assembly(self.geometry,*frozen)
        token=uuid.uuid4().hex
        self.bridge_editor=(token,assembly)
        return dict(token=token,layout=assembly.layout.snapshot())

    def bridge_create(self, data):
        from .domain.bridges import width_mm
        if not self.bridge_editor or self.bridge_editor[0]!=data.get('token'):
            raise ValueError('bridge.no_result')
        assembly=self.bridge_editor[1]
        snapshot=assembly.layout.snapshot()
        if not isinstance(data.get('bridges'),list) or not (snapshot['bridges'] or data['bridges']):
            raise ValueError('bridge.geometry')
        snapshot.update(bridges=data['bridges'],width_mm=width_mm(data['width_mm']))
        assembly.create(snapshot,self.language)
        self.bridge_editor=None
        return {}

    def angle_targets(self,ids):
        if not isinstance(ids,list) or not ids or not all(isinstance(i,str) for i in ids):
            raise ValueError('Invalid selection')
        wanted=set(ids)
        parts=[p for p in self.state['parts'] if p['id'] in wanted]
        if len(parts)!=len(wanted) or any(not p.get('customAngle') or p.get('grain','None')=='None' for p in parts):
            raise ValueError('Enable texture and custom angle for every selected part first')
        return parts

    def dispatch(self,action,data):
        if action=='ready':
            # HTML runs after the toolbar command completes. Creating a Fusion
            # document here also avoids changing documents inside that command.
            self.geometry.sync_preview(self.state)
            self.engine.refresh()
            return dict(state=self.snapshot(),message=self.opening_message)
        if data.get('sessionId')!=self.session_id: raise ValueError('Stale session')
        if action=='angle_preview':
            # Transient graphics only. Never write session data or rebuild solids on a dial tick.
            if data.get('angle') is None:
                self.geometry.preview.reset_angles()
            else:
                angle=number(data['angle'],-360,360)
                parts=self.angle_targets(data.get('ids'))
                self.geometry.preview.preview_angles({p['id']:angle-p.get('angle',0) for p in parts})
            return {}
        if action=='select_parts':
            # Selection is transient UI state. Do not save/rebuild geometry or
            # interrupt a running nesting calculation for a highlight change.
            ids=data.get('ids',[])
            if not isinstance(ids,list) or any(not isinstance(i,str) for i in ids):raise ValueError('Invalid selection')
            allowed={p['id'] for p in self.state['parts']}
            self.geometry.preview.select(allowed.intersection(ids))
            return {}
        if action in ('gpu_status','gpu_cancel'):
            if not self.discovery or self.discovery.token!=data.get('token'):
                return dict(phase='cancelled')
            if action=='gpu_cancel': self.discovery.cancel()
            return self.discovery.status
        if self.discovery and self.discovery.busy and action in ('gpus','run','engine_update'):
            raise ValueError('engine.busy')
        self.engine.poll()
        if self.engine.busy and action not in ('poll','cancel','diagnostics'): raise ValueError('Wait for the active job or cancel it before editing.')
        if action in ('engine_info','engine_update','engine_status'):
            if self.updates is None:
                from .services.engine_updates import Updates
                self.updates=Updates(self.root)
            if action=='engine_update':
                return self.updates.begin(data.get('source'),data.get('token'))
            if action=='engine_status' or self.updates.busy:
                return self.updates.status
            self.engine.refresh()
            return dict(phase='idle',binary=self.engine.binary.info() if self.engine.binary else None,
                        manualPath=str(self.root/'clinesting.exe'))
        if self.updates and self.updates.busy and action in ('run','gpus'):
            raise ValueError('engine.busy')
        if action=='bridge_open': return self.bridge_open(data)
        if action=='bridge_create': return self.bridge_create(data)
        if action=='bridge_cancel':
            if self.bridge_editor and self.bridge_editor[0]==data.get('token'): self.bridge_editor=None
            return {}
        if action not in ('poll','cancel','diagnostics') and 'state' in data:
            self.accept(data['state'],action=='match',data.get('lastSheet') if action=='save' else None)
        message=''
        if action in ('save','match'): pass
        elif action=='add_selected':
            added,errors=self.geometry.add_selection(self.state['settings']);self.state['parts'].extend(added)
            message=self.selection_message('add_selected',added,errors)
        elif action in ('import_dxf','import_svg','import_stock'):
            added,errors=self.geometry.import_files('svg' if action=='import_svg' else 'dxf',self.state['settings'],action=='import_stock')
            self.state['stock' if action=='import_stock' else 'parts'].extend(added)
            message=self.selection_message(action if action!='import_stock' else 'add_dxf_offcut',added,errors)
        elif action=='rotate':
            axis=data.get('axis');angle=number(data.get('angle'),-360,360)
            if axis not in ('X','Y','Z'): raise ValueError('Invalid rotation axis')
            from .domain.matching import owners, rotate_group
            if set(data.get('ids',[])).intersection(owners(self.state['parts'])):
                raise ValueError('grain_match.single_group')
            sources={p['id']:p for p in self.state['parts']}
            updates={}
            for identity in set(data.get('ids',[])):
                p=sources[identity]
                if p.get('kind')!='match':
                    updates[identity]=self.geometry.rotate_body(p,self.state['settings'],axis,angle)
                elif axis=='Z':
                    updates[identity]=rotate_group(p,axis,angle)
                elif angle%90:
                    raise ValueError('grain_match.rotation_blocked')
                else:
                    updates.update(self.geometry.turn_assembly(p,sources,self.state['settings'],axis,angle))
            self.state=validate(dict(self.state,parts=[updates.get(i,p) for i,p in sources.items()]))
        elif action=='angle':
            angle=number(data.get('angle'),-360,360)%360
            parts=self.angle_targets(data.get('ids'))
            candidate=copy.deepcopy(self.state)
            ids={p['id'] for p in parts}
            for p in candidate['parts']:
                if p['id'] in ids:p['angle']=angle
            self.geometry.sync_preview(candidate)
            self.state=candidate
        elif action=='run':
            self.engine.start(self.state);self.engine.session['inputParts']=copy.deepcopy(self.engine.job['parts']);atomic_json(self.engine.folder/'session.json',self.engine.session)
            self.geometry.preview.bind_result(None,None,set())
        elif action=='poll': self.engine.poll()
        elif action=='cancel': self.engine.cancel()
        elif action=='show_result':
            if not self.engine.result: raise ValueError('No validated result')
            session=self.display_session()
            self.geometry.show_result(presentation(self.engine.result,session),session)
        elif action=='export_svg':
            if not self.engine.result: raise ValueError('No validated result')
            path=self.save_dialog(self.tr('export_nesting_result_to_svg'),'SVG (*.svg)','Nesting_Result.svg')
            if path:
                if not path.lower().endswith('.svg'): path+='.svg'
                Path(path).write_text(svg_report(self.engine.result,self.display_session()),encoding='utf-8')
                message=self.tr('common.save')+': '+path
        elif action=='diagnostics':
            path=self.save_dialog(self.tr('diagnostics'),'JSON (*.json)','1stNesting_Diagnostics.json')
            if path: atomic_json(path,dict(sourceCommit='15a6db78b8b4dde7c0b91b452f86771e070d5c6b',job=self.engine.snapshot(),engine=self.engine.binary.info() if self.engine.binary else None,parts=len(self.state['parts']),stock=len(self.state['stock'])));message='Saved '+path
        elif action=='gpus':
            from .services.gpu import Discovery
            # A private resolver cannot mutate the nesting job or cross sessions.
            resolver=Engine(None if self.engine.auto else self.engine.executable,self.storage)
            self.discovery=Discovery(resolver._resolve)
            return self.discovery.status
        elif action=='export_dxf':
            from .adapters import fusion_dxf
            from .services.cad_dxf import save
            try:
                source=fusion_dxf.source(self.geometry,self.engine)
                if source is None:
                    raise ValueError('No validated result')
                filename,parts=source
                units=self.state['settings']['units']
                label=self.tr('dxf.export')+(' (in)' if units=='inch' else ' (mm)')
                path=self.save_dialog(label,'DXF (*.dxf)',filename)
                if path:
                    path=save(path,parts,units)
                    message=label+': '+str(path)
            except Exception as exc:
                if str(exc)=='No validated result': raise
                raise ValueError('dxf.failed') from exc
        else: raise ValueError('Unsupported action: '+action)
        self.state=validate(self.state);atomic_json(self.storage/'session.json',self.state)
        if action in ('save','add_selected','import_dxf','import_svg','rotate'):
            self.geometry.sync_preview(self.state)
        if self.engine.error: message=self.user_error(self.engine.error)
        return dict(state=self.snapshot(),message=message)

    @staticmethod
    def save_dialog(title,filter_string,filename):
        dialog=adsk.core.Application.get().userInterface.createFileDialog();dialog.title=title;dialog.filter=filter_string;dialog.initialFilename=filename
        return dialog.filename if dialog.showSave()==adsk.core.DialogResults.DialogOK else None

    def close(self):
        if self.discovery: self.discovery.cancel()
        self.engine.close()
        self.geometry.preview.reset_angles()
