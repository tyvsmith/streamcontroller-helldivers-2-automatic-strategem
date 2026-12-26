"""Export one screenshot as a StreamController page of saved stratagems."""
import argparse
import json
import os
from pathlib import Path

from automatic_stratagems.scanner.image_source import read_image_source
from automatic_stratagems.go_cli import refresh, scan
from core import make_page, write_page


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    data = Path(os.getenv('XDG_DATA_HOME', Path.home() / '.local/share'))
    parser.add_argument('--catalog', type=Path, default=data / 'hd2-stratagem-util/catalog')
    parser.add_argument('--capture', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    refresh(args.catalog)
    image, _ = read_image_source('file', str(args.capture.absolute()))
    rows = scan(image, args.catalog, 2, 110)['rows']
    matches = {row['id']: row['name'] for row in rows if row['id']}
    write_page(args.output, make_page(matches, matches))
    print(json.dumps(dict(ids=list(matches), names=list(matches.values()),
                          unknown_rows=sum(not row['id'] for row in rows), output=str(args.output))))


if __name__ == '__main__':
    main()
