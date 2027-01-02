"""Use StreamController's interpreter for capture. Recognition runs in Go."""
from dataclasses import dataclass
import os
from pathlib import Path
import sys


class ScanSetupError(RuntimeError):
    pass


@dataclass(frozen=True)
class ScannerRuntime:
    interpreter: Path
    env: dict


def resolve_scanner_runtime(root, *, flatpak):
    return ScannerRuntime(Path(sys.executable), os.environ.copy())
