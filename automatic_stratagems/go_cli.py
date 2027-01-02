"""Bridge the Go catalog and tile evidence to automatic button assignments."""
from io import BytesIO
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

BINARY = Path(__file__).resolve().parents[1] / 'hd2-stratagem-util'


def entries(document):
    if type(document.get('schema_version')) is not int or document['schema_version'] != 1:
        raise ValueError('Unsupported hd2-stratagem-util schema')
    result = {}
    for item in document['stratagems']:
        key = item['id']
        directions = item.get('directions')
        icon = item.get('icon') or {}
        if not directions or not icon.get('file'):
            continue
        if (not re.fullmatch(r'[A-Za-z0-9_]+', key) or key in result
                or icon['file'] != f'icons/{key}.png'
                or (('hud' in icon or 'disabled' in icon)
                    and (icon.get('hud') != f'hud/{key}.png'
                         or icon.get('disabled') != f'disabled/{key}.png'))
                or not isinstance(directions, list) or len(directions) > 16
                or any(d not in ('UP', 'DOWN', 'LEFT', 'RIGHT') for d in directions)):
            raise ValueError(f'Invalid stratagem: {key}')
        result[key] = item
    return result


def refresh(root, *, force=False):
    # Steam libraries on other disks may be outside Flatpak's filesystem.
    command = ['flatpak-spawn', '--host', '--watch-bus', '--directory=/'] if Path('/.flatpak-info').exists() else []
    flags = ['--refresh-community'] if force else []
    proc = subprocess.run([*command, BINARY, 'catalog', *flags, '--catalog', root],
                          capture_output=True, timeout=90)
    if proc.returncode:
        raise ValueError(proc.stderr.decode(errors='replace')[-500:])
    if not entries(json.loads(proc.stdout)):
        raise ValueError('Empty stratagem catalog')
    return proc.stderr.decode(errors='replace').strip()


def scan(image, root, workers, timeout):
    # The catalog is sorted by ID. Only the evidence report preserves HUD order.
    encoded = image.info.get('hd2_encoded')
    if not isinstance(encoded, bytes):
        output = BytesIO()
        image.save(output, format='PNG', compress_level=1)
        encoded = output.getvalue()
    with TemporaryDirectory() as tmp:
        evidence = Path(tmp) / 'tiles.json'
        proc = subprocess.run([BINARY, 'scan', '--no-refresh', '--catalog', root,
                               '--report', evidence, '-'], input=encoded,
                              env={**os.environ, 'GOMAXPROCS': str(workers)},
                              capture_output=True, timeout=timeout)
        if proc.returncode:
            raise ValueError(proc.stderr.decode(errors='replace')[-500:])
        matches = entries(json.loads(proc.stdout))
        report = json.loads(evidence.read_bytes())
    rows = []
    for tile in report['tiles'] or []:
        item = matches.get(tile.get('id'))
        rows.append(dict(id=item['id'] if item else None, box=tile['box'],
                         name=(item.get('name') or item['id']) if item else 'Unknown',
                         sequence=item['directions'] if item else None,
                         candidates=tile.get("candidates", []), score=tile['score'], reason=tile['reason']))
    count = sum(bool(row['id']) for row in rows)
    status = 'no_detections' if not count else 'matched' if count == len(rows) else 'partial'
    return dict(mode='selection' if report['layout'] == 'loadout' else report['layout'],
                rows=rows, status=status, warnings=[report['warning']] if report.get('warning') else [])
