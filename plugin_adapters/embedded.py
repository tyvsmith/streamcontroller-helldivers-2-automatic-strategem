"""Use the embedded distribution's ordinary stratagem actions and resources."""
from .execution import NativeHost


class EmbeddedHost(NativeHost):
    def __init__(self, plugin, config):
        super().__init__(config)
        self.plugin = plugin

    def active_plugin(self):
        return self.plugin
