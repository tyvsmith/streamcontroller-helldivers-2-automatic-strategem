"""StreamController entry point for the automatic-stratagem companion."""
from pathlib import Path

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, GLib, Gtk
import globals as gl
from src.backend.PluginManager.PluginBase import PluginBase
from src.backend.PluginManager.ActionHolder import ActionHolder
from src.backend.PluginManager.ActionInputSupport import ActionInputSupport
from src.backend.DeckManagement.InputIdentifier import Input

from .automatic_stratagems.host import FeatureConfig
from .automatic_stratagems.integration import create_integration
from .plugin_adapters.companion import CompanionHost
from .plugin_adapters.onboarding import DependencyControls


class CompanionPlugin(PluginBase):
    def __init__(self):
        super().__init__()
        self.has_plugin_settings = True
        config = FeatureConfig.for_plugin(self.get_plugin_id(), self.PATH, gl.DATA_PATH, 'companion')
        self.host = CompanionHost(config, gl.plugin_manager, PluginBase.disabled_plugins)
        self.dependency = DependencyControls(self)
        self._automatic_integration = create_integration(self, self.host)
        self._automatic_integration.install()
        page = self.action_holders[self.get_plugin_id() + '::AutoStratagems']
        self.add_action_holder(ActionHolder(
            plugin_base=self, action_base=page.action_core, action_id_suffix='ScanSavedHUD',
            action_name='Automatic Stratagem Page (legacy)',
            action_support={Input.Key: ActionInputSupport.SUPPORTED}))
        self.register()
        self._automatic_integration.resources_changed()
        self._automatic_integration.schedule_visibility()
        if gl.app is None:
            gl.app_loading_finished_tasks.append(self.dependency.ensure_dependency)
        else:
            GLib.idle_add(self.dependency.ensure_dependency)

    def automatic_resources_changed(self):
        self.dependency.changed()

    def get_selector_icon(self):
        return Gtk.Image(file=str(Path(self.PATH) / 'store/avatar.png'), pixel_size=32)

    def get_settings_area(self):
        group = Adw.PreferencesGroup(title=self.plugin_name)
        self.dependency.add_controls(group)
        for row in self._automatic_integration.settings_rows():
            group.add(row)
        return group

    def on_uninstall(self):
        self._automatic_integration.shutdown(uninstall=True)
        super().on_uninstall()
