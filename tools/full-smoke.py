"""Exercise installed StreamController managers and GTK in a prepared sandbox."""
import importlib
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace

source = Path(os.environ.get('SC_SOURCE', '/app/bin/StreamController'))
sys.path.insert(0, str(source))
os.chdir(source)
if '--data' not in sys.argv:
    raise SystemExit('pass --data from tools/prepare-sandbox.py')
data = Path(sys.argv[sys.argv.index('--data') + 1]).resolve()
if not (data / '.hd2-smoke').is_file():
    raise SystemExit('prepare a disposable data directory before running host checks')

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, Gdk
Adw.init()
assert Gdk.Display.get_default(), 'a GTK display is required'
import globals as gl
from src.Signals.SignalManager import SignalManager
from src.Signals import Signals
from src.backend.SettingsManager import SettingsManager
from src.backend.PageManagement.PageManagerBackend import PageManagerBackend
from src.backend.PageManagement import PageBundle
from src.backend.PluginManager.PluginManager import PluginManager
from src.backend.PluginManager.PluginBase import PluginBase
from src.backend.PluginManager.ActionInputSupport import ActionInputSupport
from src.backend.DeckManagement.InputIdentifier import Input

assert Path(gl.PLUGIN_DIR).resolve() == data / 'plugins'
gl.settings_manager = SettingsManager()
gl.signal_manager = SignalManager()
gl.page_manager = PageManagerBackend(gl.settings_manager)
gl.deck_manager = SimpleNamespace(deck_controller=[])
gl.plugin_manager = PluginManager()
gl.plugin_manager.load_plugins()
gl.plugin_manager.generate_action_index()
companion_id = 'net_ty_helldivers_2_companion'
upstream_id = 'net_jslay_helldivers_2'
lookup = gl.plugin_manager.get_action_holder_from_id
companion = gl.plugin_manager.get_plugin_by_id(companion_id, include_disabled=False)
upstream = gl.plugin_manager.get_plugin_by_id(upstream_id, include_disabled=False)
case = os.environ.get('HD2_SMOKE_CASE', 'fresh')
page_path = data / 'pages' / 'Preserved.json'
legacy_id = companion_id + '::ScanSavedHUD'
slot_id = companion_id + '::AutomaticStratagem'
action_settings = {'group': 'Saved slots', 'slot': 2}
legacy_settings = {'automatic_stratagems_enabled': False, 'scan_workers': 3}


def seed_upgrade():
    assert companion.plugin_version == '0.2.1'
    companion.set_settings(legacy_settings)
    page_path.parent.mkdir(exist_ok=True)
    page_path.write_text(json.dumps({'keys': {'0x0': {'states': {'0': {'actions': [
        {'id': legacy_id, 'settings': {}}, {'id': slot_id, 'settings': action_settings}
    ]}}}}}))
    assert lookup(slot_id).plugin_base is companion and lookup(legacy_id).plugin_base is companion
    print('PASS 0.2.1 registered and persisted settings and page')


def exercise(plugin):
    integration = plugin._automatic_integration
    owner = plugin.get_plugin_id()
    assert Path(plugin.PATH).resolve() == data / 'plugins' / owner
    assert type(integration).__name__ == 'AutomaticIntegration', type(integration).__name__
    assert integration.coordinator.compatibility_error is None, integration.coordinator.compatibility_error
    assert integration.coordinator.temporary_pages is not None
    assert integration.page_callback in gl.signal_manager.connected_signals[Signals.ChangePage]
    assert integration.quit_callback in gl.signal_manager.connected_signals[Signals.AppQuit]
    group = plugin.get_settings_area()
    assert isinstance(group, Adw.PreferencesGroup)
    if plugin is companion:
        assert integration.enable_row is None and integration.settings_section is None
        assert integration.setup_row.get_visible() and integration.setup_button is not None
        assert lookup(legacy_id).action_core is lookup(owner + '::AutoStratagems').action_core
        assert lookup(legacy_id).action_support[Input.Key] == ActionInputSupport.SUPPORTED
    else:
        enabled = plugin.get_settings().get('automatic_stratagems_enabled') is True
        assert integration.coordinator.enabled == enabled
        assert integration.enable_row.get_active() == enabled
        assert integration.settings_section.get_sensitive() == enabled
    specs = importlib.import_module(f'plugins.{owner}.automatic_stratagems.integration').ACTION_SPECS
    for suffix, _, icon in specs.values():
        holder = lookup(f'{owner}::{suffix}')
        assert holder.plugin_base is plugin
        assert holder.action_support[Input.Key] == ActionInputSupport.SUPPORTED
        assert (Path(plugin.PATH) / icon).is_file(), icon
    print('PASS real GTK settings, registration, artwork, page and quit signals', owner)


def resources():
    status = companion.dependency
    status.retry()
    assert status.upstream_ready and companion.scan_coordinator.enabled, status.message
    view = companion.host.refresh_resources()
    assert view.root == Path(upstream.PATH)
    assert len(view.stratagems) == len(upstream.stratagems)
    assert view.show_labels == upstream.get_show_labels()
    assert view.locale.get('actions.Reinforce.name') == upstream.lm.get('actions.Reinforce.name')
    assert lookup(upstream_id + '::Reinforce').action_core.on_key_down.__module__ == upstream.__module__
    assert upstream._refresh_all_actions.__self__ is upstream
    locale_file = Path(upstream.PATH) / 'locales/en_US.json'
    raw_locale = locale_file.read_bytes()
    try:
        names = json.loads(raw_locale)
        names['actions.Reinforce.name'] = 'Changed fixture name'
        locale_file.write_text(json.dumps(names))
        refreshed = companion.host.refresh_resources()
        assert refreshed.generation != view.generation
        assert refreshed.locale.get('actions.Reinforce.name') == 'Changed fixture name'
    finally:
        locale_file.write_bytes(raw_locale)
    if case == 'catalog':
        assert 'ReviewFixture' in view.stratagems
        assert lookup(upstream_id + '::ReviewFixture').plugin_base is upstream
        assert view.locale.get('actions.ReviewFixture.name') == 'Review fixture'
        print('PASS upstream catalog addition registered after restart without a companion rebuild')
    icon = Path(upstream.PATH) / 'assets/icons/Reinforce.png'
    original = icon.read_bytes()
    try:
        icon.write_bytes((icon.parent / 'Resupply.png').read_bytes())
        assert companion.host.refresh_resources().generation != view.generation
    finally:
        icon.write_bytes(original)
    catalog = Path(upstream.PATH) / 'assets/data/stratagems.json'
    raw = catalog.read_bytes()
    try:
        catalog.write_text('{}')
        status.retry()
        assert not status.upstream_ready and status.message
    finally:
        catalog.write_bytes(raw)
    status.retry()
    assert status.upstream_ready
    saved = PluginBase.plugins.pop(upstream_id)
    try:
        status.retry()
        assert not status.upstream_ready and status.message
        PluginBase.disabled_plugins[upstream_id] = saved
        status.retry()
        assert not status.upstream_ready and 'disabled' in status.message.lower()
    finally:
        PluginBase.disabled_plugins.pop(upstream_id, None)
        PluginBase.plugins[upstream_id] = saved
    status.retry()
    assert status.upstream_ready
    print('PASS catalog and icon refresh, missing/disabled/incompatible recovery, native action ownership')


def repair_setup():
    import time
    from gi.repository import GLib

    integration = companion._automatic_integration
    assert companion.dependency.upstream_ready
    assert 'Preparation failed' in integration.setup_row.get_subtitle()
    assert integration.setup_button.get_visible()
    integration.setup_button.emit('clicked')
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        if not integration.preparing and integration.setup_row.get_subtitle().startswith('Ready:'):
            break
        GLib.MainContext.default().iteration(False)
        time.sleep(.02)
    assert integration.setup_row.get_subtitle().startswith('Ready:'), integration.setup_row.get_subtitle()
    assert companion.dependency.upstream_ready and not integration.setup_button.get_visible()
    print('PASS actual scanner setup failure, independent dependency status and recovery via GTK')


def verify_bundle():
    bundle = Path(companion.PATH) / 'starter.scpage'
    manifest = PageBundle.read_manifest(str(bundle))
    assert PageBundle.get_missing_requirements(manifest) == []
    pages = PageBundle.load_bundle(str(bundle))
    for key in pages['HD2 Companion Starter']['keys'].values():
        action = key['states']['0']['actions'][0]
        assert lookup(action['id']) is not None
    print('PASS starter bundle resolved through PageBundle and action index')


if case == 'seed':
    seed_upgrade()
else:
    if companion:
        exercise(companion)
        if upstream:
            resources()
            verify_bundle()
        else:
            companion.dependency.retry()
            assert not companion.dependency.upstream_ready and companion.dependency.message
            assert companion.dependency.install_button.get_sensitive()
            print('PASS missing dependency on fresh install with controls and artwork')
    if upstream and hasattr(upstream, '_automatic_integration'):
        exercise(upstream)
        if companion:
            assert upstream._automatic_integration.host.config.cache_root != companion.host.config.cache_root
            assert upstream._automatic_integration.host.config.state_root != companion.host.config.state_root
            print('PASS both modes loaded in one process with distinct state and cache')
    if case == 'repair':
        repair_setup()
    if case == 'upgrade':
        assert companion.get_settings() == legacy_settings
        actions = gl.page_manager.get_page_data(str(page_path))['keys']['0x0']['states']['0']['actions']
        assert [item['id'] for item in actions] == [legacy_id, slot_id]
        assert actions[1]['settings'] == action_settings
        assert all(lookup(item['id']).plugin_base is companion for item in actions)
        assert companion.scan_coordinator.enabled
        print('PASS upgrade retained 0.2.1 settings, page, slot and alias')
    assert companion or (upstream and hasattr(upstream, '_automatic_integration'))
if os.environ.get('HD2_SMOKE_KEEP_LOADED') != '1':
    for plugin in (companion, upstream):
        if plugin and hasattr(plugin, '_automatic_integration'):
            plugin._automatic_integration.shutdown()
