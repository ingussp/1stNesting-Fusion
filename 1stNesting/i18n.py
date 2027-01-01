"""Shared native Fusion / HTML translations from the FreeCAD workbench."""
import json
from functools import lru_cache
from pathlib import Path

FOLDER=Path(__file__).resolve().parent/'ui/lng'


@lru_cache(maxsize=50)
def catalog(language):
    allowed={entry['code'] for entry in json.loads((FOLDER/'index.json').read_text(encoding='utf-8'))}
    language=language if language in allowed else 'en'
    source=json.loads((FOLDER/(language+'.json')).read_text(encoding='utf-8'))
    source.update(json.loads((FOLDER/'fusion'/(language+'.json')).read_text(encoding='utf-8')))
    return source


def text(key,language='en',*args):
    value=catalog(language)[key].replace('&&','&').replace('FreeCAD','Fusion').strip()
    return value % args if args else value


def error_text(error,language='en'):
    """Technical exceptions remain in diagnostics; the UI uses catalog messages."""
    message=str(error)
    if message=='rotation_marks':
        return (text('failed_to_update_contour_state',language)+' '+text('mark_holes_button',language)+
                ' → '+text('clear_all',language)+' → '+text('rotate',language)+' → '+text('mark_holes',language))
    if message.startswith(('bridge.','dxf.','engine.')) and message in catalog('en'): return text(message,language)
    if message.startswith('grain_match.') or message=='failed_to_update_contour_state':
        return text(message,language)
    for key,value in catalog('en').items():
        if value.strip()==message: return text(key,language)
    if 'No bodies found' in message or 'Select components' in message:
        return text('no_selection_to_add',language)
    if any(word in message for word in ('contour','planar','solid','silhouette','footprint','geometry','body','Body')):
        return text('mark_holes_no_contours',language)
    if 'already running' in message or 'active job' in message:
        return text('a_nesting_process_is_already_running',language)
    if 'No validated result' in message: return text('no_nesting_result_to_export',language)
    if 'custom angle' in message: return text('angle_hint',language)
    if 'executable is missing' in message:
        return text('nesting_cli_executable_was_not_found_expected_location_s',language,'CLI-nesting')
    if any(word in message.lower() for word in ('numeric','number','quantity','value','rotations','settings','state')):
        return text('input_generation_failed',language)
    return text('nesting_failed',language)
