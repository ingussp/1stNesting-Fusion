"""Locate CLI-nesting without relying on the Python package's version number."""
from dataclasses import dataclass
import os
from pathlib import Path
import re
import site
import subprocess

FLAGS = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
NAME = 'clinesting.exe' if os.name == 'nt' else 'clinesting'
PACKAGE_BINARY = Path('clinesting') / 'bin' / NAME
VERSION = re.compile(r'(?im)^[ \t]*(?:clinesting[ \t]+)?v?([0-9]+(?:\.[0-9]+)+)[ \t]*$')


def version_key(version):
    numbers = [int(n) for n in version.split('.')]
    while len(numbers) > 1 and not numbers[-1]:
        numbers.pop()
    return tuple(numbers)


def probe(path):
    result = subprocess.run([str(path), '--version'], stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            encoding='utf-8', errors='replace', timeout=3,
                            check=True, creationflags=FLAGS)
    match = VERSION.search(result.stdout)
    if not match:
        raise ValueError('Unrecognized output from clinesting --version')
    return match.group(1)


def pip_paths():
    # A pip install in the host interpreter exposes this public API.
    try:
        from clinesting import binary_path
        yield Path(binary_path()).absolute()
    except Exception:
        # A damaged or incompatible Python wrapper must not mask a working EXE.
        pass
    # Fusion embeds Python and often has a different sys.path from a terminal.
    # Inspect the wheel layout directly. Never execute a PATH launcher or
    # import code from a different Python installation into Fusion.
    try:
        user_site = site.getusersitepackages()
        if user_site:
            yield Path(user_site) / PACKAGE_BINARY
        for folder in site.getsitepackages():
            yield Path(folder) / PACKAGE_BINARY
    except (AttributeError, OSError, TypeError):
        # Embedded interpreters can have a restricted site module.
        pass
    if os.name != 'nt':
        return
    local = os.environ.get('LOCALAPPDATA')
    roaming = os.environ.get('APPDATA')
    if roaming:
        for folder in (Path(roaming) / 'Python').glob('Python*/site-packages'):
            yield folder / PACKAGE_BINARY
    if local:
        for pattern in ('Programs/Python/Python*/Lib/site-packages',
                        'Python/pythoncore-*/Lib/site-packages'):
            for folder in Path(local).glob(pattern):
                yield folder / PACKAGE_BINARY
    # System-wide Python installations registered with the Windows launcher.
    import winreg
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, r'Software\Python\PythonCore') as root:
                for i in range(winreg.QueryInfoKey(root)[0]):
                    try:
                        tag = winreg.EnumKey(root, i)
                        prefix = winreg.QueryValue(root, tag + r'\InstallPath')
                        if prefix and Path(prefix).is_absolute():
                            yield Path(prefix) / 'Lib' / 'site-packages' / PACKAGE_BINARY
                    except OSError:
                        continue
        except OSError:
            continue


@dataclass(frozen=True)
class Binary:
    path: Path
    version: str
    source: str

    def info(self):
        return dict(path=str(self.path), version=self.version, source=self.source)


def candidates(root):
    managed = root / 'data' / 'engines'
    yield 'manual', root / NAME
    yield 'GitHub', managed / 'github' / NAME
    yield 'bundle', root / 'clinesting' / 'windows-x86_64' / NAME
    yield 'pip', managed / 'pip' / PACKAGE_BINARY
    for path in pip_paths():
        yield 'pip', path


def find_engine(root):
    """Probe on every run. Stable ties favor local binaries over pip."""
    best = None
    seen = set()
    for source, path in candidates(Path(root)):
        try:
            stat = path.stat()
            identity = (stat.st_dev, stat.st_ino) if stat.st_ino else path.resolve()
            if identity in seen or not path.is_file():
                continue
            seen.add(identity)
            version = probe(path)
            if best is None or version_key(version) > version_key(best.version):
                best = Binary(path, version, source)
        except (OSError, ValueError, subprocess.SubprocessError):
            continue
    return best
