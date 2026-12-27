"""Resources and identity supplied by each StreamController distribution."""
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import os
from pathlib import Path
from typing import Literal, Protocol

Mode = Literal['embedded', 'companion']
FEATURE_SETTING = 'automatic_stratagems_enabled'


@dataclass(frozen=True)
class FeatureConfig:
    owner_id: str
    plugin_root: Path
    state_root: Path
    cache_root: Path
    mode: Mode

    @classmethod
    def for_plugin(cls, owner_id, plugin_root, data_root, mode):
        cache = Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache')
        if not cache.is_absolute():
            cache = Path.home() / '.cache'
        return cls(owner_id, Path(plugin_root), Path(data_root) / owner_id / 'scan-state',
                   cache / owner_id, mode)


class Locale(Protocol):
    def get(self, key: str, default: str = '') -> str: ...


@dataclass(frozen=True)
class ResourceView:
    generation: object
    root: Path
    stratagems: Mapping[str, Sequence[str]]
    locale: Locale
    show_labels: bool
    artwork: Mapping[str, tuple[str, str]] | None = None


class FeatureUnavailable(RuntimeError):
    """Actionable reason the resource plugin cannot serve automatic actions."""


class FeatureHost(Protocol):
    config: FeatureConfig

    def refresh_resources(self) -> ResourceView: ...
    def dispatch(self, key: str, sequence: Sequence[str], *, menu_open: bool = False) -> bool: ...


def feature_enabled(config: FeatureConfig, settings: Mapping) -> bool:
    return config.mode == 'companion' or settings.get(FEATURE_SETTING) is True
