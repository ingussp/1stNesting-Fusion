import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE/'tools'))
import version_hook


class VersioningTests(unittest.TestCase):
    def test_numeric_rollover(self):
        self.assertEqual(version_hook.next_version('1.09'),'1.10')
        self.assertEqual(version_hook.next_version('1.99'),'2.00')

    def test_each_commit_and_partial_staging(self):
        with tempfile.TemporaryDirectory() as work:
            root=Path(work)

            def git(*args):
                return subprocess.check_output(['git',*args],cwd=root,stderr=subprocess.STDOUT).decode()

            git('init','-q')
            git('config','user.name','Local Test')
            git('config','user.email','test@example.invalid')
            git('config','commit.gpgsign','false')
            git('config','core.hooksPath','.git/hooks')
            hook=root/'.git/hooks/pre-commit'
            hook.parent.mkdir(exist_ok=True)
            shutil.copyfile(BASE/'tools/version_hook.py',hook)
            hook.chmod(0o755)
            manifest=root/version_hook.MANIFEST
            manifest.parent.mkdir()
            manifest.write_text('{"version": "1.00"}')
            (root/'package.json').write_text('{"description":"1stNesting Fusion add-in v1.00"}')
            guide=root/'README.md'
            guide.write_text('Autodesk Fusion add-in **v1.00**')
            git('add','.')
            git('commit','-qm','First light')
            for n in range(3):
                if n:
                    (root/'change.txt').write_text(str(n))
                    git('add','change.txt')
                    guide.write_text(guide.read_text()+' draft')
                    git('commit','-qm','Update')
                expected='1.0'+str(n)
                self.assertEqual(json.loads(git('show','HEAD:'+version_hook.MANIFEST))['version'],expected)
                self.assertEqual(json.loads(manifest.read_text())['version'],expected)
                self.assertIn(expected,git('show','HEAD:package.json'))
                self.assertIn(expected,git('show','HEAD:README.md'))
                self.assertNotIn('draft',git('show','HEAD:README.md'))
                self.assertEqual(guide.read_text().count('draft'),n)
