#!/usr/bin/env python3
"""Create a disposable StreamController data directory using local builds."""
import argparse
import io
from pathlib import Path
import runpy
import shutil
import subprocess
import tarfile
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
COMPANION = 'net_ty_helldivers_2_companion'
UPSTREAM = 'net_jslay_helldivers_2'
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--data', type=Path, required=True, help='new isolated data directory')
parser.add_argument('--upstream', type=Path, required=True, help='clean pinned checkout')
parser.add_argument('--artifacts', type=Path, help='use install ZIPs from build-artifacts.py')
parser.add_argument('--mode', choices=('companion', 'embedded', 'both', 'missing'), default='companion')
args = parser.parse_args()
data = args.data.resolve()
if data.is_relative_to(ROOT) or data.is_relative_to(args.upstream.resolve()):
    parser.error('choose a data directory outside the source checkouts')
data.mkdir(exist_ok=False)
plugins = data / 'plugins'
plugins.mkdir()
(data / '.hd2-smoke').touch()
def install_archive(owner):
    with ZipFile(args.artifacts / f'{owner}.zip') as bundle:
        for member in bundle.infolist():
            file = Path(bundle.extract(member, plugins))
            if member.external_attr >> 16 & 0o111:
                file.chmod(file.stat().st_mode | 0o111)


if args.mode in ('embedded', 'both') and args.artifacts:
    install_archive(UPSTREAM)
elif args.mode in ('embedded', 'both'):
    runpy.run_path(str(ROOT / 'tools/build-embedded.py'))['build'](args.upstream, plugins / UPSTREAM)
elif args.mode == 'companion':
    raw = subprocess.check_output(['git', '-C', args.upstream, 'archive',
                                   'e9eaa2e25ae8298342ca2c5adb94c87022c9244e'])
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
        tar.extractall(plugins / UPSTREAM, filter='data')
if args.mode in ('companion', 'both', 'missing'):
    if args.artifacts:
        install_archive(COMPANION)
    else:
        shutil.copytree(ROOT, plugins / COMPANION, ignore=shutil.ignore_patterns(
            '.git', '.venv', 'runtime', '__pycache__', '*.pyc'))
print(data)
