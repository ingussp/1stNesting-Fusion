"""Cancellable CLI device discovery. The worker never accesses the Fusion API."""
import os
import subprocess
import threading
import time
import uuid


def parse_devices(output):
    devices=[]
    for line in output.decode('utf-8',errors='replace').splitlines():
        index,separator,label=line.partition(':')
        if separator and index.strip().isdigit():
            devices.append([int(index),label.strip()])
    return devices


class Discovery:
    def __init__(self,resolve,timeout=16):
        self.token=uuid.uuid4().hex
        self.stop=threading.Event()
        self.status=dict(token=self.token,phase='running')
        self.thread=threading.Thread(target=self._run,args=(resolve,timeout),daemon=True)
        self.thread.start()

    @property
    def busy(self):
        return self.thread.is_alive()

    def cancel(self):
        self.stop.set()

    def _run(self,resolve,timeout):
        proc=None
        phase='cancelled'
        devices=[]
        try:
            executable=resolve()
            if self.stop.is_set(): return
            proc=subprocess.Popen([executable,'--list-gpus'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                                  creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
            deadline=time.monotonic()+timeout
            while not self.stop.is_set():
                if time.monotonic()>=deadline:
                    phase='timeout'
                    break
                try: output,_=proc.communicate(timeout=.1)
                except subprocess.TimeoutExpired: continue
                if proc.returncode:
                    phase='failed'
                else:
                    phase='completed'
                    devices=parse_devices(output)
                break
        except (OSError,ValueError,subprocess.SubprocessError):
            phase='failed'
        finally:
            try:
                if proc is not None and proc.poll() is None:
                    proc.kill()
                    proc.communicate(timeout=2)
            except (OSError,subprocess.SubprocessError):
                phase='failed'
            if self.stop.is_set(): phase='cancelled'
            self.status=dict(token=self.token,phase=phase,devices=devices if phase=='completed' else [])
