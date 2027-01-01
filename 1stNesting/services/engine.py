import json
import os
from pathlib import Path
import subprocess
import time
import uuid
from ..domain.model import make_job, validate_result


def atomic_json(path, data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix(path.suffix+'.tmp')
    temporary.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    os.replace(temporary,path)


class Engine:
    def __init__(self, executable, storage):
        # An explicit executable pins standalone callers. The add-in resolves
        # its candidates on demand, never during Fusion startup.
        self.storage=Path(storage);self.process=None
        self.auto=executable is None
        self.executable=None if self.auto else Path(executable)
        self.binary=None
        self.status='idle';self.result=None;self.folder=None;self.job=None;self.session=None
        self.started=0.;self.cancelled_at=None;self.error='';self.signature=None

    @property
    def busy(self): return self.process is not None and self.process.poll() is None

    def refresh(self):
        if self.auto and not self.busy:
            from .engine_runtime import find_engine
            self.binary=find_engine(self.storage.parent)
            self.executable=self.binary.path if self.binary else None

    def _resolve(self):
        self.refresh()
        if not self.executable or not self.executable.is_file():
            raise ValueError('CLI-nesting executable is missing')
        return str(self.executable)

    def start(self,state):
        if self.busy: raise ValueError('A nesting process is already running')
        executable=self._resolve()
        job_id=uuid.uuid4().hex
        job,session=make_job(state,job_id)
        from datetime import datetime
        session['created_at']=datetime.now().astimezone().isoformat(timespec='seconds')
        folder=self.storage/'jobs'/job_id;folder.mkdir(parents=True,exist_ok=False)
        if self.binary: session['engine']=self.binary.info()
        atomic_json(folder/'input.json',job);atomic_json(folder/'session.json',session)
        with (folder/'engine.log').open('wb') as log:
            process=subprocess.Popen([executable,'--input',str((folder/'input.json').resolve())],cwd=folder,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        self.job=job;self.session=session;self.folder=folder;self.process=process
        self.status='running';self.result=None;self.error='';self.started=time.monotonic();self.cancelled_at=None;self.signature=None

    def cancel(self):
        if self.busy and self.cancelled_at is None:
            (self.folder/self.job['output']['cancelFile']).write_text(self.job['job_id'],encoding='utf-8')
            self.cancelled_at=time.monotonic();self.status='cancelling'

    def poll(self):
        if self.process is None: return
        if self.cancelled_at and self.busy and time.monotonic()-self.cancelled_at>10:
            self.process.terminate()
        path=self.folder/'result.json'
        if path.exists():
            signature=(path.stat().st_mtime_ns,path.stat().st_size)
            if signature!=self.signature:
                try:
                    result=json.loads(path.read_text(encoding='utf-8'));validate_result(result,self.job)
                    self.result=result;self.signature=signature
                except (ValueError,KeyError,TypeError,OSError) as exc:
                    if not self.busy: self.error='Invalid result: '+str(exc)
        code=self.process.poll()
        if code is not None:
            if self.error or code and self.cancelled_at is None:
                self.status='failed'
                if not self.error: self.error='Engine exit code '+str(code)+': '+(self.folder/'engine.log').read_text(encoding='utf-8',errors='replace')[-3000:]
            elif self.cancelled_at: self.status='cancelled'
            elif self.result is None: self.status='failed';self.error='Engine completed without a valid result'
            else: self.status='completed'

    def snapshot(self):
        return dict(status=self.status,jobId=self.job['job_id'] if self.job else None,folder=str(self.folder or ''),error=self.error)

    def close(self):
        self.cancel()
        if self.process:
            try: self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.process.terminate()
                try: self.process.wait(timeout=2)
                except subprocess.TimeoutExpired: self.process.kill();self.process.wait(timeout=2)

    def gpu_devices(self):
        completed=subprocess.run([self._resolve(),'--list-gpus'],capture_output=True,timeout=16,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        if completed.returncode: raise ValueError(completed.stdout.decode('utf-8',errors='replace'))
        from .gpu import parse_devices
        return parse_devices(completed.stdout)
