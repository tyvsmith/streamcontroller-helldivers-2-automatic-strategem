"""Discover the active HELLDIVERS 2 dependency through StreamController."""
from ..automatic_stratagems.host import FeatureUnavailable
from .catalog import UPSTREAM_ID
from .execution import NativeHost


class CompanionHost(NativeHost):
    def __init__(self, config, manager, disabled_plugins):
        super().__init__(config)
        self.manager = manager
        self.disabled_plugins = disabled_plugins

    def active_plugin(self):
        if UPSTREAM_ID in self.disabled_plugins:
            raise FeatureUnavailable('HELLDIVERS 2 is disabled or incompatible. Enable or update '
                                     'it in the Store, restart StreamController, then Retry.')
        plugin = self.manager.get_plugin_by_id(UPSTREAM_ID, include_disabled=False)
        if plugin is None or not getattr(plugin, 'registered', False):
            raise FeatureUnavailable('HELLDIVERS 2 is required. Install it to use automatic stratagems.')
        return plugin
