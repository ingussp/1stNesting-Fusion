"""Preview identity and selection isolation, without a Fusion installation."""
import importlib
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock,patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
adsk=types.ModuleType('adsk');adsk.core=types.ModuleType('adsk.core');adsk.fusion=types.ModuleType('adsk.fusion')
with patch.dict(sys.modules,{'adsk':adsk,'adsk.core':adsk.core,'adsk.fusion':adsk.fusion}):
    view=importlib.import_module('1stNesting.adapters.fusion_preview')


class Collection:
    def __init__(self,items=()):self.items=list(items)
    @property
    def count(self):return len(self.items)
    def item(self,i):return self.items[i]
    def clear(self):self.items.clear()
    def add(self,item):self.items.append(types.SimpleNamespace(entity=item));return True


class Entity:
    def __init__(self,identity=None):
        self.attributes=types.SimpleNamespace(itemByName=lambda owner,key:types.SimpleNamespace(value=identity) if identity and owner==view.OWNER and key=='sourceId' else None)
    @classmethod
    def cast(cls,item):return item if isinstance(item,cls) else None


class Component(Entity):
    def __init__(self,bodies=(),sketches=(),children=()):
        super().__init__();self.bRepBodies=Collection(bodies);self.sketches=Collection(sketches);self.occurrences=Collection(children)


class Occurrence(Entity):
    def __init__(self,component):
        super().__init__();self.component=component;self.bRepBodies=component.bRepBodies;self.childOccurrences=component.occurrences


class PreviewSelectionTests(unittest.TestCase):
    def setUp(self):
        self.selections=Collection();self.doc=types.SimpleNamespace(isValid=True)
        self.app=types.SimpleNamespace(activeDocument=self.doc,userInterface=types.SimpleNamespace(activeSelections=self.selections),activeViewport=Mock())
        self.doc.activate=lambda:setattr(self.app,'activeDocument',self.doc)
        fake=types.SimpleNamespace(core=types.SimpleNamespace(Application=types.SimpleNamespace(get=lambda:self.app)),fusion=types.SimpleNamespace(Occurrence=Occurrence,Component=Component))
        self.patch=patch.object(view,'adsk',fake);self.patch.start();self.addCleanup(self.patch.stop)
        self.preview=view.Preview(None,None);self.preview.doc=self.doc

    def test_faces_edges_and_sketch_curves_resolve_to_row(self):
        body=Entity('panel');sketch=Entity('profile')
        self.assertEqual(view.source_ids(types.SimpleNamespace(body=body)),{'panel'})
        self.assertEqual(view.source_ids(types.SimpleNamespace(parentSketch=sketch)),{'profile'})
        proxy=Entity();proxy.nativeObject=body
        self.assertEqual(view.source_ids(types.SimpleNamespace(body=proxy)),{'panel'})
        self.assertEqual(view.source_ids(Entity()),set())

    def test_tree_branch_collects_nested_bodies_and_profiles_once(self):
        group=Occurrence(Component([Entity('a'),Entity('a')],[Entity('profile')],[Occurrence(Component([Entity('b')]))]))
        self.assertEqual(view.source_ids(group),{'a','b','profile'})

    def test_canvas_selection_ignores_source_documents_and_internal_updates(self):
        self.selections.add(types.SimpleNamespace(body=Entity('a')));self.selections.add(Entity('b'))
        self.assertEqual(self.preview.selection_from_canvas(),{'a','b'})
        self.app.activeDocument=object();self.assertIsNone(self.preview.selection_from_canvas())
        self.app.activeDocument=self.doc;self.preview.changing_selection=True
        self.assertIsNone(self.preview.selection_from_canvas())
        self.preview.changing_selection=False;self.selections.clear()
        self.assertEqual(self.preview.selection_from_canvas(),set())

    def test_table_selection_highlights_all_group_members_and_profiles(self):
        a,b,a2=Entity('a'),Entity('b'),Entity('a');sketch=Entity('profile');proxy=Entity('profile')
        sketch.createForAssemblyContext=Mock(return_value=proxy)
        self.preview.root=types.SimpleNamespace(allOccurrences=Collection([Occurrence(Component([a,b,a2],[sketch]))]))
        self.app.activeDocument=object();self.selections.add(Entity('unrelated'))
        self.preview.select({'a','profile'})
        self.assertIs(self.app.activeDocument,self.doc)
        self.assertEqual([s.entity for s in self.selections.items],[a,a2,proxy])
        self.assertFalse(self.preview.changing_selection)
        self.preview.select(set());self.assertEqual(self.selections.count,0)

    def test_rebuild_retains_existing_rows_and_removes_deleted_selection(self):
        self.preview.selected_ids={'a','removed'};self.preview._sync=Mock(return_value=True)
        self.preview._apply_selection=Mock()
        self.preview.sync({'parts':[{'id':'a'}]})
        self.assertEqual(self.preview.selected_ids,{'a'});self.preview._apply_selection.assert_called_once()
        self.preview.invalidate();self.assertEqual(self.preview.selected_ids,set())

    def test_failed_selection_releases_event_guard(self):
        self.preview._apply_selection=Mock(side_effect=RuntimeError('Closed document'))
        with self.assertRaises(RuntimeError):self.preview.select({'a'})
        self.assertFalse(self.preview.changing_selection)


if __name__=='__main__':unittest.main()
