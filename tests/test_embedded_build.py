import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = Path(os.environ['HD2_UPSTREAM']).resolve()


def tree(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob('*') if p.is_file() and '__pycache__' not in p.parts}


class EmbeddedBuildTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.out = self.base / 'output'

    def build(self, source=UPSTREAM, root=ROOT, output=None):
        return subprocess.run([sys.executable, root / 'tools/build-embedded.py',
                               '--upstream', source, '--output', output or self.out],
                              text=True, capture_output=True)

    def clone(self):
        source = self.base / 'source with spaces'
        subprocess.run(['git', 'clone', '-q', '--no-hardlinks', UPSTREAM, source], check=True)
        return source

    def test_deterministic_overlay_preserves_upstream_sources(self):
        second = self.base / 'second'
        for path in (self.out, second):
            result = self.build(output=path)
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(tree(self.out), tree(second))
        tracked = subprocess.check_output(['git', 'ls-files', '-z', 'automatic_stratagems'], cwd=ROOT)
        expected = {}
        for name in tracked.split(b'\0'):
            if name:
                path = Path(os.fsdecode(name))
                expected[path.relative_to('automatic_stratagems').as_posix()] = hashlib.sha256(
                    (ROOT / path).read_bytes()).hexdigest()
        self.assertEqual(tree(self.out / 'automatic_stratagems'), expected)
        for path in ('assets', 'locales'):
            self.assertEqual(tree(self.out / path), tree(UPSTREAM / path))
        ordinary = lambda text: text[text.index('class StratagemHeroButton'):text.index('class HellDiversPlugin')]
        self.assertEqual(ordinary((self.out / 'main.py').read_text()), ordinary((UPSTREAM / 'main.py').read_text()))
        self.assertFalse((self.out / 'plugin_adapters/companion.py').exists())
        self.assertTrue((self.out / 'plugin_adapters/embedded.py').is_file())
        self.assertIn('MODE = "embedded"', (self.out / '__install__.py').read_text())
        self.assertEqual(subprocess.check_output(['git', '-C', UPSTREAM, 'status', '--porcelain']), b'')

    def test_applies_patch_inside_an_unrelated_git_worktree(self):
        subprocess.run(['git', 'init', '-q', self.base], check=True)
        result = self.build()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('create_integration(self,', (self.out / 'main.py').read_text())

    def test_rejects_existing_output_and_source_descendant(self):
        self.out.mkdir()
        result = self.build()
        self.assertIn('already exists', result.stderr)
        self.assertEqual(list(self.out.iterdir()), [])
        result = self.build(output=UPSTREAM / 'new-output')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((UPSTREAM / 'new-output').exists())

    def test_rejects_dirty_source_and_conflicting_overlay_paths(self):
        source = self.clone()
        for path in ('main.py', 'automatic_stratagems/conflict.py'):
            with self.subTest(path=path):
                target = source / path
                target.parent.mkdir(exist_ok=True)
                original = target.read_bytes() if target.exists() else None
                target.write_text('local changes')
                self.assertNotEqual(self.build(source).returncode, 0)
                self.assertEqual(target.read_text(), 'local changes')
                self.assertFalse(self.out.exists())
                if original is None:
                    target.unlink()
                else:
                    target.write_bytes(original)

    def test_wrong_revision_is_rejected(self):
        source = self.clone()
        subprocess.run(['git', '-C', source, 'checkout', '-q', '--detach', 'HEAD~1'], check=True)
        result = self.build(source)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('revision', result.stderr)
        self.assertFalse(self.out.exists())

    def test_unapplicable_patch_leaves_no_output(self):
        project = self.base / 'project'
        for directory in ('tools', 'packaging'):
            shutil.copytree(ROOT / directory, project / directory)
        (project / 'packaging/embedded/integration.patch').write_text('damaged patch')
        result = self.build(root=project)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('patch', result.stderr)
        self.assertFalse(self.out.exists())
