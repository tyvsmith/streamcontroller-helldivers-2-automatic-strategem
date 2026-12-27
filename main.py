"""StreamController entry point for the automatic-stratagem companion."""
from weakref import WeakSet
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, Gtk
import globals as gl
from src.backend.PluginManager.PluginBase import PluginBase
from src.backend.PluginManager.ActionHolder import ActionHolder
from src.backend.PluginManager.ActionInputSupport import ActionInputSupport
from src.backend.DeckManagement.InputIdentifier import Input

from .automatic_stratagems.live import LiveHUD, SavedStratagem
from .automatic_stratagems.host import FeatureConfig
from .automatic_stratagems.integration import create_integration
from .plugin_adapters.companion import CompanionHost, MODIFIERS
from src.backend.PluginManager.InputBases import KeyAction


class CompanionPlugin(PluginBase):
    def __init__(self):
        super().__init__()
        self.has_plugin_settings = True
        config = FeatureConfig.for_plugin(self.get_plugin_id(), self.PATH, gl.DATA_PATH, 'companion')
        self.host = CompanionHost(config, self)
        self.saved_actions = WeakSet()
        self._automatic_integration = create_integration(self, self.host)
        self._automatic_integration.install()
        page = self.action_holders[self.get_plugin_id() + '::AutoStratagems']
        self.add_action_holder(ActionHolder(
            plugin_base=self, action_base=page.action_core, action_id_suffix='ScanSavedHUD',
            action_name='Automatic Stratagem Page (legacy)',
            action_support={Input.Key: ActionInputSupport.SUPPORTED}))
        self.add_action_holder(ActionHolder(
            plugin_base=self, action_base=HeroToggle, action_id_suffix='StratagemHeroToggle',
            action_name='Stratagem Hero', action_support={Input.Key: ActionInputSupport.SUPPORTED}))
        self.add_action_holder(ActionHolder(
            plugin_base=self, action_base=SavedStratagem, action_id_suffix='SavedStratagem',
            action_name='Saved Stratagem', action_support={Input.Key: ActionInputSupport.SUPPORTED}))
        self.live = None
        self.add_action_holder(ActionHolder(
            plugin_base=self, action_base=LiveHUD, action_id_suffix='LiveHUD',
            action_name='Live HUD', action_support={Input.Key: ActionInputSupport.SUPPORTED}))
        self.register()
        self._automatic_integration.resources_changed()
        self._automatic_integration.schedule_visibility()
        if hasattr(self._automatic_integration, "prepare_runtime"):
            self._automatic_integration.prepare_runtime()

    def automatic_resources_changed(self):
        for action in list(self.saved_actions):
            if action.get_is_present():
                action.on_ready()

    def get_settings_area(self):
        group = Adw.PreferencesGroup(title='HELLDIVERS 2 Companion')
        settings = self.get_settings()

        def save(key, value):
            self.set_settings({**self.get_settings(), key: value})
            if key == 'show_labels':
                self._automatic_integration.resources_changed()

        def choice(title, key, values):
            row = Adw.ComboRow(title=title, model=Gtk.StringList.new(values))
            current = settings.get(key)
            row.set_selected(values.index(current) if current in values else 0)
            row.connect('notify::selected', lambda r, _: save(key, values[r.get_selected()]))
            group.add(row)

        def toggle(title, key):
            row = Adw.SwitchRow(title=title, active=settings.get(key, True))
            row.connect('notify::active', lambda r, _: save(key, r.get_active()))
            group.add(row)

        choice('Direction keys', 'direction_key_layout', ('arrow_keys', 'wasd'))
        choice('Modifier', 'modifier_key', MODIFIERS)
        toggle('Hold modifier', 'hold_modifier')
        toggle('Show labels', 'show_labels')
        delay = Adw.SpinRow.new_with_range(10, 200, 5)
        delay.set_title('Key delay (ms)')
        delay.set_value(settings.get('key_delay', .03) * 1000)
        delay.connect('notify::value', lambda r, _: save('key_delay', r.get_value() / 1000))
        group.add(delay)
        for row in self._automatic_integration.settings_rows():
            group.add(row)
        return group

    def on_uninstall(self):
        self._automatic_integration.shutdown(uninstall=True)
        super().on_uninstall()


class HeroToggle(KeyAction):
    def on_ready(self):
        self.set_center_label('Hero ON' if self.plugin_base.host.hero else 'Hero OFF')

    def on_key_down(self, data=None):
        host = self.plugin_base.host
        host.hero = not host.hero
        self.on_ready()
