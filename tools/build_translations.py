"""Reuse FreeCAD catalogs without English fill-ins.

Aliases use existing workbench wording. Short headings strip field formatting;
combined labels join existing translations. Source catalogs remain unchanged.
The Fusion-only separate-tab label has explicit wording in all 50 languages.
"""
import json
import re
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/'1stNesting'
ALIASES={
 'parts':'bridge.parts','materials':'sheet_offcut_materials','nesting':'run_nesting','results':'result_info',
 'selected_parts':('b_selected_parts_preview_mode_b',),'parts_hint':'default_rotations_tooltip',
 'thickness':('thickness.row_tooltip',),'no_parts':'at_least_one_part_must_be_added',
 'select_hint':'no_selection_to_add','selection_tools':'general_parameters',
 'apply':'common.apply','match_texture':'grain_match.title',
 'preview':('b_selected_parts_preview_mode_b',),'preview_hint':'mark_holes_select_part_first',
 'stock_hint':'added_sheets_and_offcuts_grain_direction_is_relative_to_the_material_local_axes',
 'dimensions':'units','no_stock':'at_least_one_sheet_or_offcut_must_be_added',
 'stock_empty_hint':'add_rectangular_sheets_or_dxf_offcuts_for_nesting',
 'hole_clearance':'hole_to_part_clearance','clearance_mode':'hole_to_part_clearance',
 'same_spacing':'same_as_part_spacing','clearance':'hole_to_part_clearance',
 'nest_hint':'search_mode_tooltip','sheet_margin':('sheet_margin_mm',),'part_spacing':('part_spacing_mm',),
 'mode':'search_mode','fast':'mode.fast_first','continuous':'mode.continuous',
 'time_limit':'time_limit_seconds','round_seconds':'continuous_round_seconds',
 'unlimited_hint':'time_limit_seconds_tooltip',
 'off':'common.no','on':'common.yes','automatic':'none_6eef66','gpu_hint':'gpu_device_tooltip',
 'job_summary':'result_info','result_hint':'result_info','no_result':'no_nesting_result_to_export',
 'run_hint':'add_rectangular_sheets_or_dxf_offcuts_for_nesting','show_in_fusion':'show',
 'ready':'common.ok','diagnostics':'ip_nesting_debug','save_diagnostics':'save_debug_text',
 'save':'common.save','settings':'settings.title','language':'settings.language',
 'invalid_number':'input_generation_failed','rotation_error':'default_rotations_tooltip',
 'timeout':'nesting_failed','vertices':('vertices_d',),'thickness_warning':'thickness.warning_title',
 'contour':'dxf_offcut','sheets':'sheets_and_offcuts','placed':('result_info_placed_total',),
 'unplaced':'unplaced_parts','utilisation':('result_info_utilisation',),
 'running':'waiting_for_result_json','cancelling':'common.cancel','completed':'nesting_completed',
 'cancelled':'common.cancel','failed':'nesting_failed','select_parts':'mark_holes_select_part_first',
 'select_stock':'select_at_least_one_sheet_or_offcut_first',
 'positive_dimensions':'sheet_width_and_height_must_be_greater_than_zero','name_required':('name_s',),
 'width':('sheet_width_x_s',),'height':('sheet_height_y_s',),
 'contour_tolerance':'boundary_resolution_mm','bitmap_resolution':'resolution_mm_per_px',
 'search_step':'bitmap_search_step_px','contact_simplification':'contact_simplification_mm',
 'batch_size':'gpu_batch_size','check_updates':'engine.check_updates',
 'angle_hint':'to_set_a_custom_angle_select_the_custom_angle_checkbox_for_the_part_s_you_want_to_modify',
 'one_part':'mark_holes_select_part_first','hole':'mark_holes','no_holes':'mark_holes_no_inner_contours',
 'remove_matching':'grain_match.remove','bridge_hint':'bridge.choose_first',
 'thickness_continue':'thickness.warning','loaded':'common.ok',
 'no_gpu':'common.no','solid':'body','profile':'body','offcut':'dxf_offcut',
 'select':'select_for_rotation','rotation_angle':'angle','move_up':'move_material_up',
 'workspace':'nesting_tool','selected_contour':'mark_holes_dialog_title','result_sheet':'sheet',
 'layout':'result_info','opencl_gpu':'gpu_enabled','error':'nesting_failed',
}


def heading(value):
    value=re.sub(r'<[^>]*>','',value)
    value=re.split(r'[:：]',value,maxsplit=1)[0]
    value=re.sub(r'\s*[（(][^()（）]*[）)]','',value)
    return re.sub(r'%[-+0-9.]*[sdf]|%%','',value).strip(' :：.\n')


def build():
    folder=ROOT/'ui/lng'
    languages=json.loads((folder/'index.json').read_text(encoding='utf-8'))
    catalogs={};extra=folder/'fusion';extra.mkdir(exist_ok=True)
    labels=json.loads((Path(__file__).parent/'fusion_labels.json').read_text(encoding='utf-8'))
    hardware=json.loads((Path(__file__).parent/'hardware_labels.json').read_text(encoding='utf-8'))
    occupied=json.loads((Path(__file__).parent/'occupied_area_labels.json').read_text(encoding='utf-8'))
    net=json.loads((Path(__file__).parent/'net_area_labels.json').read_text(encoding='utf-8'))
    stock_hints=json.loads((Path(__file__).parent/'stock_hole_hints.json').read_text(encoding='utf-8'))
    for language in languages:
        code=language['code'];source=json.loads((folder/(code+'.json')).read_text(encoding='utf-8'))
        def clean(value): return value.replace('&&','&').strip()
        aliases={key:heading(source[value[0]]) if isinstance(value,tuple) else clean(source[value]) for key,value in ALIASES.items()}
        aliases.update({
            'select_all':clean(source['select_all'])+' / '+clean(source['clear_all']),
            'connected':'Fusion · '+clean(source['common.ok']),
            'browser_preview':'Fusion · '+clean(source['common.no']),
            'fusion_required':'Fusion · '+clean(source['common.no']),
            'adapter_pending':'CAD · '+clean(source['common.no']),
            'automatic':'—',
        })
        if code=='lv': aliases['select_all']='Izvēlēties/noņemt visu'
        aliases['hardware']=hardware[code]
        aliases['occupied_area']=occupied[code]
        aliases['net_area']=net[code]
        aliases['waste']=heading(source['result_info_waste'])
        aliases['sheet_area']=heading(source['result_info_sheet_area'])
        aliases['reusable_offcut']='Viena gabala izmantojamās loksnes atgriezuma laukums' if code=='lv' else heading(source['result_info_single_piece_offcut'])
        aliases['show_in_fusion']=labels[code]
        aliases['dimensions']=aliases['width']+' × '+aliases['height']
        aliases['sheet_width']=aliases['width']+' (X)'
        aliases['sheet_height']=aliases['height']+' (Y)'
        aliases['stock_hole_hint']=stock_hints[code]
        (extra/(code+'.json')).write_text(json.dumps(aliases,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
        # Product names are not translated; adapt only the CAD host's name.
        catalogs[code]={k:v.replace('FreeCAD','Fusion').replace('&&','&') for k,v in {**source,**aliases}.items()}
    (ROOT/'ui/catalogs.js').write_text('window.CATALOGS='+json.dumps(catalogs,ensure_ascii=False)+';\nwindow.LANGUAGES='+json.dumps(languages,ensure_ascii=False)+';\n',encoding='utf-8',newline='\n')
    print(f'Bundled {len(catalogs)} FreeCAD catalogs with {len(aliases)} Fusion aliases each; no English fallback fill-ins.')


if __name__=='__main__': build()
