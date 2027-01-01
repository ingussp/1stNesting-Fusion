"""Offline checks for FreeCAD-compatible version selection and managed installs."""
import hashlib
import importlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import types
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
runtime=importlib.import_module('1stNesting.services.engine_runtime')
updates=importlib.import_module('1stNesting.services.engine_updates')
Engine=importlib.import_module('1stNesting.services.engine').Engine


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.manual=self.root/runtime.NAME
        self.pip=self.root/'external'/runtime.PACKAGE_BINARY
        self.pip.parent.mkdir(parents=True)
        self.manual.write_text('1.04')
        self.pip.write_text('1.10')
        sources=patch.object(runtime,'pip_paths',return_value=[self.pip,self.manual])
        sources.start()
        self.addCleanup(sources.stop)

    def test_numeric_version_ties_and_reprobe(self):
        with patch.object(runtime,'probe',side_effect=lambda path:path.read_text()) as probe:
            engine=Engine(None,self.root/'data')
            self.assertEqual(engine._resolve(),str(self.pip))
            self.assertEqual(probe.call_count,2)
            self.pip.write_text('1.4.0')
            self.assertEqual(engine._resolve(),str(self.manual))
            self.manual.write_text('1.11')
            self.pip.write_text('1.9')
            self.assertEqual(engine._resolve(),str(self.manual))
            self.manual.unlink()
            self.assertEqual(engine._resolve(),str(self.pip))
            self.pip.unlink()
            with self.assertRaisesRegex(ValueError,'executable is missing'):
                engine._resolve()

    def test_probe_rejects_bad_output_and_accepts_banner(self):
        with patch.object(runtime.subprocess,'run') as run:
            run.return_value.stdout='build 99.0\nclinesting v1.05\n'
            self.assertEqual(runtime.probe(self.manual),'1.05')
            self.assertEqual(run.call_args.args[0],[str(self.manual),'--version'])
            self.assertEqual(run.call_args.kwargs['timeout'],3)
            run.return_value.stdout='error 99.0'
            with self.assertRaises(ValueError):runtime.probe(self.manual)

    def test_gpu_falls_back_after_timeout_and_uses_newer_manual_next_time(self):
        engine=Engine(None,self.root/'data')
        with patch.object(runtime,'probe',side_effect=[subprocess.TimeoutExpired('test',3),'1.6','1.07','1.6']), \
             patch.object(runtime.subprocess,'run',return_value=Mock(returncode=0,stdout=b'0: Test GPU')) as run:
            self.assertEqual(engine.gpu_devices(),[[0,'Test GPU']])
            self.assertEqual(run.call_args.args[0],[str(self.pip),'--list-gpus'])
            engine.gpu_devices()
            self.assertEqual(run.call_args.args[0],[str(self.manual),'--list-gpus'])

    def test_manual_wins_even_with_managed_sources_on_equal_versions(self):
        paths=[self.root/'data'/'engines'/'github'/runtime.NAME,
               self.root/'data'/'engines'/'pip'/runtime.PACKAGE_BINARY,
               self.root/'clinesting'/'windows-x86_64'/runtime.NAME]
        for p in paths:
            p.parent.mkdir(parents=True)
            p.touch()
        with patch.object(runtime,'probe',return_value='1.06'):
            self.assertEqual(runtime.find_engine(self.root).source,'manual')
            self.manual.unlink()
            self.assertEqual(runtime.find_engine(self.root).source,'GitHub')
            paths[0].unlink()
            self.assertEqual(runtime.find_engine(self.root).source,'bundle')

    def test_update_requires_matching_offer_and_blocks_concurrent_install(self):
        manager=updates.Updates(self.root)
        release=updates.Release('github','1.06','https://example.invalid','0'*64)
        with patch.object(updates,'latest',return_value=release), \
             patch.object(updates,'is_current',return_value=False), \
             patch.object(updates,'install',return_value='1.06') as install:
            manager._work('github',None)
            token=manager.status['token']
            for source,wrong in [('github','wrong'),('pip',token)]:
                with self.assertRaises(ValueError):manager.begin(source,wrong)
            install.assert_not_called()
            with patch.object(updates.threading,'Thread'):
                manager.begin('github',token)
                self.assertTrue(manager.busy)
                with self.assertRaisesRegex(ValueError,'engine.busy'):manager.begin('github')
            manager._work('github',release)
            self.assertEqual(manager.status['phase'],'installed')
            self.assertFalse(manager.busy)
            with self.assertRaises(ValueError):manager.begin('github',token)

    def test_only_github_can_check_or_install(self):
        manager=updates.Updates(self.root)
        with patch.object(updates,'fetch') as fetch:
            with self.assertRaises(ValueError): manager.begin('pip')
            with self.assertRaises(ValueError): updates.latest('pip')
            with self.assertRaises(ValueError):
                updates.install(self.root,updates.Release('pip','1.0.6','https://example.invalid','0'*64))
            fetch.assert_not_called()
        data=dict(tag_name='v1.06',assets=[dict(name=updates.ASSET+'.tar.gz',digest='sha256:'+'a'*64)])
        with patch.object(updates,'fetch',return_value=json.dumps(data)) as fetch:
            offer=updates.latest('github')
            fetch.assert_called_once_with(updates.GITHUB,2_000_000)
            self.assertEqual(offer.version,'1.06')
            self.assertTrue(offer.url.startswith('https://github.com/'+updates.REPO+'/releases/download/v1.06/'))

    def test_locked_install_rolls_back(self):
        target=self.root/'data'/'engines'/'github'/runtime.NAME
        target.parent.mkdir(parents=True)
        target.write_bytes(b'old')
        def stage_archive(archive,stage):
            binary=stage/runtime.NAME
            binary.write_bytes(b'new')
            return binary
        rename=Path.rename
        def lock_stage(path,dest):
            if path.name=='stage':
                raise PermissionError('locked')
            return rename(path,dest)
        release=updates.Release('github','1.06','https://example.invalid/a.tar.gz',hashlib.sha256(b'tar').hexdigest())
        with patch.object(updates,'fetch',return_value=b'tar'), patch.object(updates,'unpack_github',stage_archive), \
             patch.object(updates,'probe',side_effect=['1.06','1.05']), patch.object(Path,'rename',lock_stage):
            with self.assertRaisesRegex(PermissionError,'locked'):
                updates.install(self.root,release)
        self.assertEqual(target.read_bytes(),b'old')

    def test_corrupt_download_and_invalid_replacement_keep_previous(self):
        target=self.root/'data'/'engines'/'github'/runtime.NAME
        target.parent.mkdir(parents=True)
        target.write_bytes(b'old')
        buffer=io.BytesIO()
        with tarfile.open(fileobj=buffer,mode='w:gz') as archive:
            for name in ['../bad',updates.ASSET+'/clinesting.exe']:
                item=tarfile.TarInfo(name)
                item.size=3
                archive.addfile(item,io.BytesIO(b'new'))
        payload=buffer.getvalue()
        with patch.object(updates,'fetch',return_value=payload),patch.object(updates,'probe',return_value='1.05') as probe:
            with self.assertRaisesRegex(ValueError,'SHA-256'):
                updates.install(self.root,updates.Release('github','1.06','https://example.invalid/a','0'*64))
            probe.assert_not_called()
            release=updates.Release('github','1.06','https://example.invalid/a',hashlib.sha256(payload).hexdigest())
            with self.assertRaisesRegex(ValueError,'version mismatch'):
                updates.install(self.root,release)
            self.assertEqual(target.read_bytes(),b'old')
            probe.side_effect=['1.06','1.05']
            self.assertEqual(updates.install(self.root,release),'1.06')
            self.assertEqual(target.read_bytes(),b'new')
            self.assertEqual(list(target.parent.parent.iterdir()),[target.parent])


class PipPackageTests(unittest.TestCase):
    def test_use_official_wrapper_binary_path(self):
        path=Path.cwd()/runtime.NAME
        with patch.dict(sys.modules,{'clinesting':types.SimpleNamespace(binary_path=lambda:path)}):
            self.assertEqual(next(runtime.pip_paths()),path)
