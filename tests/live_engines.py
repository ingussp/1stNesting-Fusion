"""Opt-in live Windows smoke test. Downloads only into an isolated test directory."""
import importlib
from pathlib import Path
import shutil
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_core import fixture, ROOT, Engine

updates=importlib.import_module('1stNesting.services.engine_updates')
runtime=importlib.import_module('1stNesting.services.engine_runtime')


def wait(updater):
    until=time.monotonic()+130
    while updater.busy and time.monotonic()<until:
        time.sleep(.1)
    assert updater.status['phase'] not in ('error','checking','installing'),updater.status
    return updater.status


def test_source(updater,source):
    updater.begin(source)
    offer=wait(updater)
    assert offer['phase']=='offer',offer
    print('Offer',source,offer['version'],flush=True)
    updater.begin(source,offer['token'])
    assert wait(updater)['phase']=='installed',updater.status
    updater.begin(source)
    assert wait(updater)['phase']=='current',updater.status


def run_job(engine,source):
    engine.start(fixture())
    try:
        until=time.monotonic()+20
        while engine.busy and time.monotonic()<until:
            time.sleep(.05)
            engine.poll()
        engine.poll()
        assert engine.status=='completed',engine.error
        assert engine.result['placed']==3
        assert engine.binary.source==source,engine.binary
        assert engine.session['engine']==engine.binary.info()
        print('Placed 3:',source,engine.binary.version,flush=True)
    finally:
        engine.close()


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder)
        bundle=Path('clinesting/windows-x86_64/clinesting.exe')
        (root/bundle).parent.mkdir(parents=True)
        shutil.copyfile(ROOT/bundle,root/bundle)
        manager=updates.Updates(root)
        engine=Engine(None,root/'data')
        test_source(manager,'github')
        run_job(engine,'GitHub')
        shutil.copyfile(engine.executable,root/runtime.NAME)
        run_job(engine,'manual')
        (root/runtime.NAME).unlink()
        run_job(engine,'GitHub')
        print('GPU:',engine.gpu_devices(),flush=True)
        assert engine.binary.source=='GitHub'
        engine.executable.write_bytes(b'broken')
        assert engine._resolve()!=str(root/'data'/'engines'/'github'/runtime.NAME)
        print('Live engine smoke test passed.')
