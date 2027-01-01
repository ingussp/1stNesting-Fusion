"""User-initiated engine updates. No Fusion API calls on the worker thread."""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
import uuid

from .engine_runtime import NAME, probe, version_key

REPO = 'ingussp/CLI-nesting'
ASSET = 'clinesting-windows-x86_64'
GITHUB = f'https://api.github.com/repos/{REPO}/releases/latest'


def fetch(url, limit):
    request = Request(url, headers={'User-Agent':'1stNesting-Fusion'})
    with urlopen(request, timeout=20) as response:
        if urlsplit(response.geturl()).scheme != 'https':
            raise ValueError('HTTPS required')
        content = response.read(limit + 1)
    if len(content) > limit:
        raise ValueError('Download too large')
    return content


@dataclass(frozen=True)
class Release:
    source: str
    version: str
    url: str
    digest: str


def latest(source):
    if source != 'github':
        raise ValueError('Invalid source')
    data = json.loads(fetch(GITHUB, 2_000_000))
    tag = data['tag_name']
    version = tag.removeprefix('v')
    filename = ASSET + '.tar.gz'
    asset = next((a for a in data['assets'] if a['name'] == filename), None)
    if not asset or data.get('draft') or data.get('prerelease'):
        raise ValueError(filename)
    url = f'https://github.com/{REPO}/releases/download/{tag}/{filename}'
    digest = (asset.get('digest') or '').removeprefix('sha256:')
    if not re.fullmatch(r'[0-9]+(?:\.[0-9]+)+', version) or not re.fullmatch(r'[a-fA-F0-9]{64}', digest):
        raise ValueError('Invalid release version or SHA-256')
    return Release(source, version, url, digest.lower())


def unpack_github(archive, target):
    import tarfile
    with tarfile.open(archive, 'r:gz') as package:
        for entry in package:
            # Only copy the expected regular files, never archive paths or links.
            name = entry.name.removeprefix(ASSET+'/')
            if not (name in (NAME, 'LICENSE.txt') or re.fullmatch(r'licenses/[\w.-]+\.(?:txt|MIT)', name)):
                continue
            if not entry.isfile() or not 0 < entry.size <= 64_000_000:
                raise ValueError('Invalid CLI-nesting archive member')
            dest = target / name
            dest.parent.mkdir(exist_ok=True)
            with package.extractfile(entry) as src, dest.open('xb') as out:
                out.write(src.read())
    return target / NAME


def install(root, release):
    if release.source != 'github':
        raise ValueError('Invalid source')
    base = root / 'data' / 'engines'
    base.mkdir(parents=True,exist_ok=True)
    target = base / release.source
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        folder = Path(tmp)
        payload = fetch(release.url, 32_000_000)
        if hashlib.sha256(payload).hexdigest() != release.digest:
            raise ValueError('SHA-256 mismatch')
        archive = folder / release.url.rsplit('/',1)[1]
        archive.write_bytes(payload)
        stage = folder / 'stage'
        stage.mkdir()
        binary = unpack_github(archive,stage)
        version = probe(binary)
        if version_key(version)!=version_key(release.version):
            raise ValueError('CLI-nesting version mismatch')
        old = target / binary.relative_to(stage)
        if old.is_file():
            try:
                previous = probe(old)
            except (OSError,ValueError,subprocess.SubprocessError):
                previous = None
            if previous and version_key(version) < version_key(previous):
                raise ValueError('CLI-nesting downgrade')
        record = dict(source=release.source, release=release.version, version=version,
                      sha256=hashlib.sha256(binary.read_bytes()).hexdigest())
        (stage/'installation.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
        # Keep the backup outside temporary cleanup in case a locked folder
        # prevents both activation and rollback on Windows.
        backup = base / (release.source + '.previous-' + uuid.uuid4().hex)
        if target.exists():
            target.rename(backup)
        try:
            stage.rename(target)
        except OSError:
            if backup.exists():
                backup.rename(target)
            raise
        if backup.exists():
            shutil.rmtree(backup, ignore_errors=True)
    return version


def is_current(root, release):
    folder = root/'data'/'engines'/release.source
    binary = folder / NAME
    try:
        record = json.loads((folder/'installation.json').read_text(encoding='utf-8'))
        return (record['source'] == release.source
                and version_key(record['release']) >= version_key(release.version)
                and record['sha256'] == hashlib.sha256(binary.read_bytes()).hexdigest()
                and probe(binary) == record['version'])
    except (OSError,KeyError,ValueError,TypeError,AttributeError,subprocess.SubprocessError):
        return False


class Updates:
    def __init__(self,root):
        self.root = root
        self.offer = None
        self.status = dict(phase='idle')

    @property
    def busy(self):
        return self.status['phase'] in ('checking','installing')

    def begin(self,source,token=None):
        if self.busy:
            raise ValueError('engine.busy')
        if source != 'github':
            raise ValueError('Invalid source')
        if token is not None:
            if (not self.offer or self.status.get('token')!=token or self.offer.source!=source):
                raise ValueError('Invalid update offer')
            release = self.offer
            self.status = dict(phase='installing',source=source,version=release.version)
        else:
            release = None
            self.status = dict(phase='checking',source=source)
        self.offer = None
        threading.Thread(target=self._work,args=(source,release),daemon=True).start()
        return self.status

    def _work(self,source,release):
        try:
            if release:
                result = dict(phase='installed',version=install(self.root,release))
            else:
                release = latest(source)
                if is_current(self.root,release):
                    result = dict(phase='current',version=release.version)
                else:
                    self.offer = release
                    result = dict(phase='offer',version=release.version,token=uuid.uuid4().hex)
            self.status = dict(result,source=source)
        except Exception as exc:
            self.status = dict(phase='error',source=source,error=str(exc)[:650])
