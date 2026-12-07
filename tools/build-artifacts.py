#!/usr/bin/env python3
"""Write local install archives for both StreamController distributions."""
import argparse
import io
import json
from pathlib import Path
import runpy
import subprocess
import tarfile
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]


def archive(root, output):
    plugin_id = json.loads((root / 'manifest.json').read_text())['id']
    with ZipFile(output / f'{plugin_id}.zip', 'x') as bundle:
        for path in sorted(root.rglob('*')):
            if not path.is_file():
                continue
            relative = path.relative_to(root)
            if plugin_id == 'net_jslay_helldivers_2' and relative.as_posix() in (
                    'test_key_mapping.py', 'test_stratagems.py'):
                continue
            info = ZipInfo(f'{plugin_id}/{relative.as_posix()}')
            info.create_system = 3
            info.external_attr = ((0o100755 if path.stat().st_mode & 0o111 else 0o100644) << 16)
            bundle.writestr(info, path.read_bytes(), compress_type=ZIP_DEFLATED)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--upstream', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT):
        parser.error('commit the companion source before building archives')
    output = args.output.resolve()
    if output.exists() or output.is_relative_to(ROOT) or output.is_relative_to(args.upstream.resolve()):
        parser.error('choose a new output directory outside the source checkouts')
    with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
        work = Path(temporary)
        companion = work / 'companion'
        companion.mkdir()
        raw = subprocess.check_output(['git', 'archive', '--format=tar', 'HEAD'], cwd=ROOT)
        with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
            tar.extractall(companion, filter='data')
        embedded = work / 'embedded'
        runpy.run_path(str(ROOT / 'tools/build-embedded.py'))['build'](args.upstream, embedded)
        # Apply the Store's shared feature file selection to the embedded archive.
        for path in (embedded / 'automatic_stratagems').rglob('*'):
            if path.is_file() and not (companion / path.relative_to(embedded)).is_file():
                path.unlink()
        result = work / 'artifacts'
        result.mkdir()
        for root in (companion, embedded):
            archive(root, result)
        output.mkdir()
        result.replace(output)


if __name__ == '__main__':
    main()
