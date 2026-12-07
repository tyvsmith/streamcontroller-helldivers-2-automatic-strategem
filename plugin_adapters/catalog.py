"""Read and fingerprint the upstream catalog used by a scan."""
from hashlib import sha256
import json
from pathlib import Path
import re

UPSTREAM_ID = 'net_jslay_helldivers_2'


class CompatibilityError(ValueError):
    pass


def read_snapshot(root, language=None):
    root = Path(root)
    fingerprint = sha256()

    def read(path):
        data = path.read_bytes()
        fingerprint.update(path.relative_to(root).as_posix().encode() + b'\0')
        fingerprint.update(sha256(data).digest())
        return data

    try:
        manifest = json.loads((root / 'manifest.json').read_text())
        if not isinstance(manifest, dict) or manifest.get('id') != UPSTREAM_ID:
            raise ValueError('wrong plugin ID')
        sequences = json.loads(read(root / 'assets/data/stratagems.json'))
        locales = {p.stem: read(p) for p in sorted((root / 'locales').glob('*.json'))}
        names = json.loads(locales['en_US'])
        if not isinstance(names, dict):
            raise ValueError('invalid name catalog')
        if not isinstance(sequences, dict) or not sequences:
            raise ValueError('empty or invalid catalog')
        entries = {}
        for key, sequence in sequences.items():
            if not re.fullmatch(r'[A-Za-z0-9_]+', key):
                raise ValueError('invalid catalog key')
            name = names[f'actions.{key}.name']
            if (not isinstance(name, str) or not isinstance(sequence, list) or not sequence
                    or any(direction not in ('UP', 'DOWN', 'LEFT', 'RIGHT') for direction in sequence)):
                raise ValueError(f'invalid entry: {key}')
            icon = root / 'assets/icons' / f'{key}.png'
            read(icon)
            entries[key] = {'name': name, 'sequence': sequence, 'icon': str(icon)}
        if language in locales and language != 'en_US':
            names.update(json.loads(locales[language]))
        return entries, names, fingerprint.digest()
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise CompatibilityError(f'Install or update HELLDIVERS 2 in the Store, restart StreamController, then Retry. {error}') from error


def read_catalog(root):
    entries, _, _ = read_snapshot(root)
    return entries
