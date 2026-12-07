#!/usr/bin/env python3
"""Build a local embedded plugin from the pinned, clean upstream checkout."""
import argparse
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile


ROOT = Path(__file__).resolve().parents[1]
PACKAGING = ROOT / 'packaging/embedded'
ADAPTERS = ('__init__.py', 'catalog.py', 'execution.py', 'embedded.py')


def build(upstream, output):
    upstream = upstream.resolve(strict=True)
    output = output.absolute()
    if os.path.lexists(output):
        raise ValueError(f'output already exists: {output}')
    if any(output.resolve().is_relative_to(root) for root in (upstream, ROOT)):
        raise ValueError('choose an output outside the source checkouts')
    revision = json.loads((PACKAGING / 'base.json').read_text())['revision']

    def git(*args):
        return subprocess.check_output(['git', '-C', upstream, *args])

    if Path(os.fsdecode(git('rev-parse', '--show-toplevel')).strip()).resolve() != upstream:
        raise ValueError('pass the root of the upstream checkout')
    if git('rev-parse', 'HEAD').decode().strip() != revision:
        raise ValueError(f'expected upstream revision {revision}')
    if git('status', '--porcelain', '--untracked-files=all'):
        raise ValueError('upstream checkout has local changes')
    archive = git('archive', '--format=tar', revision)
    with tempfile.TemporaryDirectory(prefix='.hd2-build-', dir=output.parent) as directory:
        stage = Path(directory) / 'plugin'
        stage.mkdir()
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(stage, filter='data')
        patch = PACKAGING / 'integration.patch'
        for flags in (['--check'], []):
            subprocess.run(['git', 'apply', *flags, patch], cwd=stage, check=True)
        for path in ('automatic_stratagems', 'plugin_adapters', '__install__.py'):
            if (stage / path).exists():
                raise ValueError(f'upstream already supplies {path}')
        shared = subprocess.check_output(['git', 'ls-files', '-z', '--', 'automatic_stratagems'],
                                         cwd=ROOT)
        for name in shared.split(b'\0'):
            if name:
                relative = Path(os.fsdecode(name))
                destination = stage / relative
                destination.parent.mkdir(exist_ok=True, parents=True)
                shutil.copy2(ROOT / relative, destination)
        (stage / 'plugin_adapters').mkdir()
        for filename in ADAPTERS:
            shutil.copy2(ROOT / 'plugin_adapters' / filename, stage / 'plugin_adapters' / filename)
        hook = (ROOT / '__install__.py').read_text()
        marker = 'MODE = "companion"'
        if hook.count(marker) != 1:
            raise ValueError('install hook no longer declares companion mode')
        (stage / '__install__.py').write_text(hook.replace(marker, 'MODE = "embedded"'))
        # Reserve the name with mkdir so a competing builder cannot replace an empty output.
        output.mkdir()
        try:
            stage.replace(output)
        except BaseException:
            output.rmdir()
            raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--upstream', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        build(args.upstream, args.output)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'embedded build failed: {error}\n')
