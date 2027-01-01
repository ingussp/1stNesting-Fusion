"""Autodesk Fusion add-in entry point. All CAD callbacks run on the UI thread."""
import json
from pathlib import Path
from urllib.parse import urlencode
import traceback
import adsk.core
import adsk.fusion
from .controller import Controller
from .i18n import text

ROOT=Path(__file__).resolve().parent
PALETTE='IngussFusionNestingPalette'
PANEL='IngussFusionNestingPanel'
COMMAND='IngussFusionNestingOpen'
SETTINGS='IngussFusionNestingSettings'
handlers=[]
controller=None
selection_handler=None


def log_error():
    path=ROOT/'data'/'addin-errors.log';path.parent.mkdir(exist_ok=True)
    with path.open('a',encoding='utf-8') as stream: stream.write(traceback.format_exc()+'\n')


class HTMLHandler(adsk.core.HTMLEventHandler):
    def notify(self,args):
        # Fusion reports the return value of sendInfoToHTML through this same
        # event. Acknowledging that acknowledgement creates an endless loop.
        if args.action in ('response','selection'):
            return
        request={}
        try:
            request=json.loads(args.data)
            if not isinstance(request,dict) or not isinstance(request.get('data',{}),dict): raise ValueError('Invalid request')
            response=dict(id=str(request.get('id','')),ok=True,data=controller.dispatch(args.action,request.get('data',{})))
            if args.action=='save':
                definitions=adsk.core.Application.get().userInterface.commandDefinitions
                for identity,key in ((COMMAND,'nesting_tool'),(SETTINGS,'settings.title')):
                    definition=definitions.itemById(identity)
                    if definition:
                        definition.name=controller.tr(key)
                        definition.tooltip=controller.tr('open_the_nesting_configuration_panel' if identity==COMMAND else 'settings.tooltip')
        except Exception as exc:
            log_error();response=dict(id=str(request.get('id','')),ok=False,error=controller.user_error(exc))
        palette=adsk.core.Application.get().userInterface.palettes.itemById(PALETTE)
        if palette: palette.sendInfoToHTML('response',json.dumps(response,ensure_ascii=False,allow_nan=False))


class PaletteClosed(adsk.core.UserInterfaceGeneralEventHandler):
    def notify(self,args):
        if controller:
            if controller.discovery: controller.discovery.cancel()
            controller.geometry.preview.reset_angles()


def show_palette(settings=False,selection=None):
    ui=adsk.core.Application.get().userInterface;palette=ui.palettes.itemById(PALETTE)
    if palette and palette.isVisible:
        if settings: palette.sendInfoToHTML('open_settings','{}')
        return palette
    if selection is None: selection=controller.geometry.current_selection()
    # Closing the palette ends the working session. Recreate the browser too,
    # so old selections, dialogs, result SVGs and pending requests cannot return.
    if palette: palette.deleteMe()
    controller.new_session()
    controller.add_initial_selection(selection)
    palette=None
    if not palette:
        query=dict(session=controller.session_id,lang=controller.language)
        if settings: query['settings']='1'
        url=(ROOT/'ui/index.html').as_uri()+'?'+urlencode(query)
        palette=ui.palettes.add(PALETTE,'1st Nesting',url,True,True,True,1050,850,True)
        handler=HTMLHandler();palette.incomingFromHTML.add(handler);handlers.append(handler)
        closed=PaletteClosed();palette.closed.add(closed);handlers.append(closed)
    palette.isVisible=True
    return palette


class Execute(adsk.core.CommandEventHandler):
    def __init__(self,settings=False,selection=None): super().__init__();self.settings=settings;self.selection=selection
    def notify(self,args):
        try:
            show_palette(self.settings,self.selection)
        except Exception as exc: log_error();adsk.core.Application.get().userInterface.messageBox(controller.user_error(exc))


class Created(adsk.core.CommandCreatedEventHandler):
    def __init__(self,settings=False): super().__init__();self.settings=settings
    def notify(self,args):
        # Capture before Fusion's command execution can clear tree selection.
        selection=controller.geometry.current_selection()
        handler=Execute(self.settings,selection);args.command.execute.add(handler);handlers.append(handler)


class SelectionChanged(adsk.core.ActiveSelectionEventHandler):
    def notify(self,args):
        try:
            if controller is None:return
            preview=controller.geometry.preview
            identities=preview.selection_from_canvas()
            if identities is None or identities==preview.selected_ids:return
            palette=adsk.core.Application.get().userInterface.palettes.itemById(PALETTE)
            if not palette or not palette.isVisible:return
            allowed={p['id'] for p in controller.state['parts']}
            identities=identities&allowed;preview.selected_ids=identities
            palette.sendInfoToHTML('selection',json.dumps(dict(sessionId=controller.session_id,ids=sorted(identities))))
        except Exception:log_error()


def run(context):
    global controller,selection_handler
    try:
        app=adsk.core.Application.get();ui=app.userInterface
        if controller is None: controller=Controller(ROOT)
        workspace=ui.workspaces.itemById('FusionSolidEnvironment')
        panel=workspace.toolbarPanels.itemById(PANEL)
        if not panel: panel=workspace.toolbarPanels.add(PANEL,'1st Nesting')
        for identity,name,is_settings in [(COMMAND,controller.tr('nesting_tool'),False),(SETTINGS,controller.tr('settings.title'),True)]:
            definition=ui.commandDefinitions.itemById(identity)
            if not definition:
                definition=ui.commandDefinitions.addButtonDefinition(identity,name,controller.tr('open_the_nesting_configuration_panel' if not is_settings else 'settings.tooltip'),str(ROOT/'resources'))
                handler=Created(is_settings);definition.commandCreated.add(handler);handlers.append(handler)
            if not panel.controls.itemById(identity): panel.controls.addCommand(definition)
        if selection_handler is None:
            selection_handler=SelectionChanged();ui.activeSelectionChanged.add(selection_handler)
        # During automatic loading Fusion has not finished creating its palette
        # area (pArea) or active selection. Register commands now; open the panel
        # through the toolbar once the user is ready to start a job.
        if not (context or {}).get('IsApplicationStartup',False):
            show_palette()
    except Exception:
        log_error();adsk.core.Application.get().userInterface.messageBox(text('nesting_failed',controller.language if controller else 'en'))


def stop(context):
    global controller,selection_handler
    try:
        ui=adsk.core.Application.get().userInterface
        if selection_handler is not None:
            ui.activeSelectionChanged.remove(selection_handler);selection_handler=None
        if controller: controller.close();controller=None
        palette=ui.palettes.itemById(PALETTE)
        if palette: palette.deleteMe()
        workspace=ui.workspaces.itemById('FusionSolidEnvironment');panel=workspace.toolbarPanels.itemById(PANEL)
        if panel: panel.deleteMe()
        for identity in (COMMAND,SETTINGS):
            definition=ui.commandDefinitions.itemById(identity)
            if definition: definition.deleteMe()
        handlers.clear()
    except Exception: log_error()
