#!/usr/bin/env python
"""Git pre-commit hook for 1stNesting Fusion. Copy to .git/hooks/pre-commit."""
import json
from pathlib import Path
import re
import subprocess


MANIFEST = '1stNesting/1stNesting.manifest'


def git(*args, data=None):
    return subprocess.run(['git', *args], input=data, stdout=subprocess.PIPE, check=True).stdout


def next_version(current):
    major, minor = map(int, current.split('.'))
    major, minor = divmod(major * 100 + minor + 1, 100)
    return f'{major}.{minor:02d}'


def main():
    if subprocess.run(['git','rev-parse','--verify','--quiet','HEAD'], stdout=subprocess.DEVNULL).returncode:
        return  # The root commit supplies version 1.00.
    if not git('diff','--cached','--name-only','HEAD'):
        return
    old = json.loads(git('show','HEAD:'+MANIFEST))['version']
    new = next_version(old)
    patterns = {
        MANIFEST: rb'("version"\s*:\s*")([0-9]+\.[0-9]{2})(?=")',
        'README.md': rb'((?:Autodesk Fusion add-in \*\*v|Run \*\*1stNesting\*\*, version \*\*))([0-9]+\.[0-9]{2})(?=\*\*)',
        'package.json': rb'(1stNesting Fusion add-in v)([0-9]+\.[0-9]{2})',
    }
    def replace(match):
        if match[2].decode() not in (old,new):
            raise SystemExit(f'Expected version {old} or {new} in {name}')
        return match[1]+new.encode()

    updates = []
    for name, pattern in patterns.items():
        staged = git('show',':'+name)
        working = Path(name).read_bytes()
        revised = re.sub(pattern,replace,staged)
        local = re.sub(pattern,replace,working)
        if name == MANIFEST and json.loads(revised)['version'] != new:
            raise SystemExit('Could not update the Fusion manifest version')
        updates.append((name,staged,revised,working,local))

    # Change only the version inside the index, preserving partially staged edits.
    for name,staged,revised,working,local in updates:
        if revised != staged:
            blob = git('hash-object','-w','--stdin',data=revised).decode().strip()
            mode = git('ls-files','-s','--',name).split()[0].decode()
            git('update-index','--cacheinfo',mode,blob,name)
        if working != local:
            Path(name).write_bytes(local)
    print(f'1stNesting Fusion v{new}')


if __name__ == '__main__':
    main()
