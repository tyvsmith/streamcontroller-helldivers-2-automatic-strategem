"""Read resources and call the registered stratagem action on its owning plugin."""
import logging
from pathlib import Path
from threading import local
from types import MappingProxyType, SimpleNamespace

from ..automatic_stratagems.host import FeatureUnavailable, ResourceView
from .catalog import UPSTREAM_ID, read_snapshot

log = logging.getLogger(__name__)


def action_callback(plugin, key):
    holder = plugin.action_holders[f'{UPSTREAM_ID}::{key}']
    action = getattr(holder, 'action_core', None) or getattr(holder, 'action_base', None)
    return action.on_key_down


class NativeHost:
    def __init__(self, config):
        self.config = config
        self._caller = local()
        self._binding = None

    def active_plugin(self):
        raise NotImplementedError

    def refresh_resources(self):
        try:
            plugin = self.active_plugin()
            root = Path(plugin.PATH)
            language = getattr(plugin.lm, 'locales', None)
            entries, names, fingerprint = read_snapshot(root, language)
            if not all(callable(action_callback(plugin, key)) and
                       plugin.stratagems.get(key) == entry['sequence']
                       for key, entry in entries.items()):
                raise ValueError('registered actions differ from the catalog')
            if not callable(getattr(plugin.lm, 'get', None)):
                raise ValueError('localized action names unavailable')
            sequences = MappingProxyType({key: tuple(e['sequence']) for key, e in entries.items()})
            locale = MappingProxyType(names) if isinstance(language, str) else plugin.lm
            previous = self._binding
            identity = previous[1] if previous and previous[0] is plugin else object()
            view = ResourceView((identity, fingerprint, language), root,
                                sequences, locale, plugin.get_show_labels())
            if self.active_plugin() is not plugin:
                raise FeatureUnavailable('HELLDIVERS 2 changed while reading its catalog. Retry.')
            self._binding = (plugin, identity, view)
            # GTK and deck events may refresh concurrently. A slot must dispatch
            # against the generation its own event observed before admission.
            self._caller.generation = view.generation
            return view
        except FeatureUnavailable:
            self._binding = None
            raise
        except Exception as error:
            self._binding = None
            raise FeatureUnavailable(
                f'HELLDIVERS 2 is incompatible: {error}. Restart StreamController '
                'after updating HELLDIVERS 2, then Retry.') from error

    def dispatch(self, key, sequence):
        """True means the upstream callback returned; it can swallow input errors."""
        try:
            binding = self._binding
            plugin = self.active_plugin()
            if not binding or binding[0] is not plugin or plugin.executing or plugin.ui is None:
                return False
            if binding[2].generation != getattr(self._caller, 'generation', None):
                return False
            sequence = tuple(sequence)
            if binding[2].stratagems.get(key) != sequence or tuple(plugin.stratagems[key]) != sequence:
                return False
            action = SimpleNamespace(plugin_base=plugin, stratagem_key=key, stratagem=list(sequence))
            action_callback(plugin, key)(action)
            return True
        except FeatureUnavailable:
            return False
        except Exception:
            log.exception('Unable to dispatch stratagem %s', key)
            return False
