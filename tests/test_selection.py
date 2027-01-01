"""Selection regressions using the Fusion collection/cast contract."""
import importlib
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock,patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


class Collection:
    def __init__(self,values=()): self.values=list(values)
    @property
    def count(self): return len(self.values)
    def item(self,index): return self.values[index]


class Entity:
    @classmethod
    def cast(cls,value): return value if isinstance(value,cls) else None


class Body(Entity):
    def __init__(self,name,native=None,context=None):
        self.name=name;self.entityToken=name;self.nativeObject=native;self.assemblyContext=context


class Face(Entity):
    def __init__(self,body): self.body=body


class Profile(Body): pass


class Occurrence(Entity):
    def __init__(self,name,bodies=(),children=()):
        self.name=name;self.fullPathName=name
        self.bRepBodies=Collection(bodies);self.childOccurrences=Collection(children)


class Component(Entity):
    def __init__(self,name,bodies=(),children=()):
        self.name=name;self.bRepBodies=Collection(bodies);self.occurrences=Collection(children)


adsk=types.ModuleType('adsk');adsk.core=types.ModuleType('adsk.core');adsk.fusion=types.ModuleType('adsk.fusion')
adsk.fusion.Occurrence=Occurrence;adsk.fusion.Component=Component
adsk.fusion.BRepBody=Body;adsk.fusion.BRepFace=Face;adsk.fusion.Profile=Profile
with patch.dict(sys.modules,{'adsk':adsk,'adsk.core':adsk.core,'adsk.fusion':adsk.fusion}):
    geometry_module=importlib.import_module('1stNesting.adapters.fusion_geometry')


class SelectionTests(unittest.TestCase):
    def test_fusion_display_units(self):
        manager=types.SimpleNamespace(distanceDisplayUnits=3)
        app=types.SimpleNamespace(activeProduct=types.SimpleNamespace(fusionUnitsManager=manager))
        with patch.object(adsk.core,'Application',types.SimpleNamespace(get=lambda:app),create=True), \
             patch.object(adsk.fusion,'Design',types.SimpleNamespace(cast=lambda p:p),create=True), \
             patch.object(adsk.fusion,'DistanceUnits',types.SimpleNamespace(InchDistanceUnits=3),create=True):
            self.assertTrue(geometry_module.Geometry.uses_inches())
            manager.distanceDisplayUnits=0
            self.assertFalse(geometry_module.Geometry.uses_inches())
            app.activeProduct=None
            self.assertFalse(geometry_module.Geometry.uses_inches())

    def test_top_face_compares_only_two_largest_faces_and_prefers_more_openings(self):
        def face(area,holes):return types.SimpleNamespace(area=area,loops=Collection([types.SimpleNamespace(isOuter=True)]+[types.SimpleNamespace(isOuter=False) for _ in range(holes)]))
        top,bottom,side=face(95,3),face(90,1),face(10,9)
        self.assertIs(geometry_module.display_face([side,bottom,top]),top)
        top,bottom=face(90,1),face(100,1)
        self.assertIs(geometry_module.display_face([bottom,top]),top)

    def select(self,*entities):
        selections=Collection(types.SimpleNamespace(entity=e) for e in entities)
        adsk.core.Application=types.SimpleNamespace(get=lambda:types.SimpleNamespace(userInterface=types.SimpleNamespace(activeSelections=selections)))
        geometry=geometry_module.Geometry.__new__(geometry_module.Geometry)
        def capture(body,settings,face=None):
            if body.name=='Invalid': raise ValueError('A body must be solid')
            return {'name':body.name,'context':body.assemblyContext.fullPathName if body.assemblyContext else '', 'face':face}
        geometry.body_record=capture
        return geometry.add_selection({})

    def test_nested_component_and_direct_bodies(self):
        roof=Body('Roof');shelf=Body('Shelf');outside=Body('Outside')
        parent=Occurrence('Jumts', [roof], [Occurrence('Part',children=[Occurrence('Deep part',[shelf])])])
        # The unselected branch must never be visited.
        root=Component('Cabinet',children=[parent,Occurrence('Other',[outside])])
        records,errors=self.select(root.occurrences.item(0))
        self.assertEqual([r['name'] for r in records],['Roof','Shelf']);self.assertEqual(errors,[])

    def test_root_component(self):
        records,errors=self.select(Component('Root',[Body('Root body')],[Occurrence('Child',[Body('Child body')])]))
        self.assertEqual([r['name'] for r in records],['Root body','Child body']);self.assertEqual(errors,[])

    def test_overlapping_parent_child_body_and_face_only_add_once(self):
        context=Occurrence('Jumts:1+Part:1');body=Body('Plate',context=context)
        child=Occurrence('Part',[body]);parent=Occurrence('Jumts',children=[child])
        records,errors=self.select(parent,child,body,Face(body))
        self.assertEqual(len(records),1);self.assertEqual(errors,[])

    def test_separate_occurrences_of_same_body_are_preserved(self):
        native=Body('Native');a=Occurrence('Part:1');b=Occurrence('Part:2')
        a.bRepBodies=Collection([Body('Plate',native,a)]);b.bRepBodies=Collection([Body('Plate',native,b)])
        records,errors=self.select(Component('Root',children=[a,b]))
        self.assertEqual([r['context'] for r in records],['Part:1','Part:2']);self.assertEqual(errors,[])

    def test_invalid_body_does_not_skip_valid_siblings(self):
        records,errors=self.select(Occurrence('Parent',[Body('Invalid'),Body('Valid')], [Occurrence('Child',[Body('Nested valid')])]))
        self.assertEqual([r['name'] for r in records],['Valid','Nested valid'])
        self.assertEqual(len(errors),1);self.assertIn('Invalid',errors[0])

    def test_empty_component_reports_why_nothing_was_added(self):
        records,errors=self.select(Occurrence('Empty',children=[Occurrence('Also empty')]))
        self.assertEqual(records,[]);self.assertIn('No bodies found',errors[0])

    def test_deep_tree_does_not_hit_python_recursion_limit(self):
        node=Occurrence('Leaf',[Body('Plate')])
        for i in range(1100): node=Occurrence(str(i),children=[node])
        records,errors=self.select(node)
        self.assertEqual(len(records),1);self.assertEqual(errors,[])

    def test_captured_entities_survive_cleared_fusion_selection(self):
        with self.assertRaises(ValueError):self.select()  # Fusion has cleared activeSelections.
        geometry=geometry_module.Geometry.__new__(geometry_module.Geometry)
        geometry.body_record=lambda body,settings,face:dict(name=body.name)
        records,errors=geometry.add_selection({},[Occurrence('Parent',children=[Occurrence('Child',[Body('Plate')])])])
        self.assertEqual(records,[dict(name='Plate')]);self.assertEqual(errors,[])

    def test_stock_import_never_creates_a_fusion_document(self):
        app=Mock();dialog=app.userInterface.createFileDialog.return_value
        dialog.showOpen.return_value=1;dialog.filenames=['offcut.dxf']
        adsk.core.Application=types.SimpleNamespace(get=lambda:app)
        adsk.core.DialogResults=types.SimpleNamespace(DialogOK=1)
        geometry=geometry_module.Geometry.__new__(geometry_module.Geometry)
        with patch.object(geometry_module,'read_stock',return_value={'kind':'offcut'}) as read:
            records,errors=geometry.import_files('dxf',{'language':'en','tolerance':.01},stock=True)
        self.assertEqual(records,[{'kind':'offcut'}]);self.assertEqual(errors,[])
        read.assert_called_once_with('offcut.dxf',.01);app.documents.add.assert_not_called();app.importManager.importToTarget.assert_not_called()

    def test_stock_import_cancel_has_no_document_side_effect(self):
        app=Mock();app.userInterface.createFileDialog.return_value.showOpen.return_value=0
        adsk.core.Application=types.SimpleNamespace(get=lambda:app)
        adsk.core.DialogResults=types.SimpleNamespace(DialogOK=1)
        geometry=geometry_module.Geometry.__new__(geometry_module.Geometry)
        self.assertEqual(geometry.import_files('dxf',{'language':'lv'},stock=True),([],[]));app.documents.add.assert_not_called()


if __name__=='__main__': unittest.main(verbosity=2)
