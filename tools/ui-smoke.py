"""Exercise generated pages on StreamController's virtual deck and GTK main loop.

Run in a dedicated D-Bus session with --nodevice=all, --devel, -b,
--skip-load-hardware-decks and --data from prepare-sandbox.py.
"""
import json
import os
from pathlib import Path
import sys
import time
import traceback

if not {'--devel', '--skip-load-hardware-decks', '--data'}.issubset(sys.argv):
    raise SystemExit('pass the isolated data and hardware-disabled launch options')
data = Path(sys.argv[sys.argv.index('--data') + 1]).resolve()
if not (data / '.hd2-smoke').is_file():
    raise SystemExit('prepare a test data directory first')
if os.environ.get('HD2_SMOKE_PRIVATE_BUS') != '1':
    raise SystemExit('run under dbus-run-session with HD2_SMOKE_PRIVATE_BUS=1')
settings = data / 'settings/settings.json'
settings.parent.mkdir(exist_ok=True)
config = json.loads(settings.read_text()) if settings.exists() else {}
config.setdefault('dev', {})['n-fake-decks'] = 1
settings.write_text(json.dumps(config))
(data / 'pages').mkdir(exist_ok=True)
source = Path('/app/bin/StreamController')
sys.path.insert(0, str(source))
os.chdir(source)
import main as streamcontroller
import globals as gl
from gi.repository import GLib, Gtk

streamcontroller.create_cache_folder()
streamcontroller.create_global_objects()
if os.environ.get('HD2_TRY_INTERACTIVE') == '1':
    streamcontroller.load()
    raise SystemExit
source_page = data / 'pages/Virtual Deck Source.json'
owners = ['net_jslay_helldivers_2', 'net_ty_helldivers_2_companion']
plugins = [gl.plugin_manager.get_plugin_by_id(owner_id, include_disabled=False)
           for owner_id in owners]
features = [plugin for plugin in plugins if hasattr(plugin, '_automatic_integration')]
assert features, 'no feature plugins loaded'
keys = {}
for index, plugin in enumerate(features):
    for row, suffix in enumerate(('AutoStratagems', 'ScanStratagems')):
        keys[f'{index}x{row}'] = {'states': {'0': {'actions': [{
            'id': plugin.get_plugin_id() + '::' + suffix,
            'settings': {'capture_backend': 'screenshot', 'group': 'Cancel check'}
        }]}}}
source_page.write_text(json.dumps({'keys': keys}))
completed = False
started = time.monotonic()


def check_labels(slot, upstream):
    coordinator = slot.coordinator
    session = coordinator.session(slot)
    token = session.begin([slot.slot()])
    assert session.finish(token, {'status': 'matched', 'rows': [{'id': 'Reinforce'}]},
                          coordinator.resources.stratagems)
    settings = upstream.get_settings()
    try:
        for visible in (False, True):
            upstream.set_settings({**settings, 'show_labels': visible})
            slot.on_update()
            expected = 'Reinforce' if visible else ''
            deadline = time.monotonic() + 3
            while (coordinator.resources.show_labels != visible or
                   slot.labels.get('bottom', {}).get('text') != expected):
                if time.monotonic() >= deadline:
                    raise AssertionError((visible, coordinator.resources.show_labels, slot.labels))
                GLib.MainContext.default().iteration(False)
                time.sleep(.005)
    finally:
        upstream.set_settings(settings)


def check():
    global completed
    try:
        assert gl.app.main_win is not None
        if any(plugin._automatic_integration.chooser is None for plugin in features):
            errors = [plugin.scan_coordinator.compatibility_error for plugin in features]
            assert time.monotonic() - started < 15 and not any(errors), errors
            return True
        (deck,) = gl.deck_manager.fake_deck_controller
        assert deck.serial_number().startswith('fake-deck-')
        source = gl.page_manager.get_page(str(source_page), deck)
        deck.load_page(source)
        for plugin in features:
            owner = plugin.get_plugin_id()
            integration = plugin._automatic_integration
            plugin.get_settings_area()
            if integration.enable_row is not None:
                integration.enable_row.set_active(True)
                assert integration.coordinator.enabled and integration.settings_section.get_sensitive()
                integration.settings_section.set_expanded(True)
                integration.enable_row.set_active(False)
                assert not integration.settings_section.get_expanded()
                assert not integration.settings_section.get_sensitive()
                integration.enable_row.set_active(True)
            labels = {
                row.action_holder.action_id: row.label.get_label()
                for group in integration.chooser.plugin_group.expander
                for row in group.get_rows()
                if getattr(row, 'action_holder', None) and row.get_visible()
            }
            for suffix, name in (('AutoStratagems', 'Automatic Stratagem'),
                                 ('AutomaticStratagem', 'Automatic Stratagem - Placeholder'),
                                 ('ScanStratagems', 'Automatic Stratagem - Scanner')):
                assert labels.get(f'{owner}::{suffix}') == name, (owner, suffix)
            assert f'{owner}::TemporaryScanBack' not in labels
            assert f'{owner}::ScanSavedHUD' not in labels
            if owner == 'net_ty_helldivers_2_companion':
                icon = plugin.get_selector_icon()
                assert icon.get_paintable().get_intrinsic_width() == 96
                assert icon.measure(Gtk.Orientation.HORIZONTAL, -1).natural == 32
            scanner = next(action for action in deck.active_page.get_all_actions()
                           if action.action_id == owner + '::ScanStratagems')
            assert any('Automatic Stratagem - Placeholder' in row.get_subtitle()
                       for row in scanner.get_config_rows() if hasattr(row, 'get_subtitle')
                       and row.get_subtitle())
            print('PASS picker names, hidden actions and fixed layout instructions', owner, flush=True)
            # Cancel before any capture is requested. Returning to the source must keep working.
            opener = next(action for action in deck.active_page.get_all_actions()
                          if action.action_id == owner + '::AutoStratagems')
            opener.on_key_down()
            opener.on_key_short_up()
            assert plugin.scan_coordinator.operation_lock.locked(), 'scan did not start'
            plugin.scan_coordinator.cancel_all()
            deadline = time.monotonic() + 15
            while plugin.scan_coordinator.operation_lock.locked() and time.monotonic() < deadline:
                GLib.MainContext.default().iteration(False)
                time.sleep(.01)
            assert not plugin.scan_coordinator.operation_lock.locked()
            assert deck.active_page.json_path == str(source_page)
            pages = plugin.scan_coordinator.temporary_pages
            path = pages.create(deck, str(source_page), 'Test', 'gamescope',
                                {'input_type': 'keys', 'identifier': '0x0', 'state': 0, 'index': 0})
            pages.show(deck, path)
            assert deck.active_page.json_path == path and pages.metadata(path)['owner'] == owner
            actions = deck.active_page.get_all_actions()
            assert len(actions) == deck.deck.key_count(), (len(actions), deck.deck.key_count())
            assert all(action.plugin_base is plugin for action in actions)
            slot = next(action for action in actions if action.action_id.endswith('::AutomaticStratagem'))
            check_labels(slot, plugins[0])
            back = next(action for action in actions if action.action_id.endswith('::TemporaryScanBack'))
            back.on_key_short_up()
            assert deck.active_page.json_path == str(source_page)
            pages.discard(path)
            assert not Path(path).exists()
            print('PASS virtual deck scan cancellation, assigned labels on reload, Back and page cleanup', owner, flush=True)
        completed = True
    except Exception:
        traceback.print_exc()
    GLib.idle_add(finish)
    return False


def finish():
    if any(plugin._automatic_integration.preparing for plugin in features):
        if time.monotonic() - started < 120:
            GLib.timeout_add(250, finish)
            return False
        raise RuntimeError('setup failed to finish')
    if completed:
        (data / 'ui-smoke-passed').write_text('\n'.join(p.get_plugin_id() for p in features))
    try:
        gl.app.on_quit()
    except SystemExit as result:
        if not completed:
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(1)
        raise result


gl.app_loading_finished_tasks.append(lambda: GLib.timeout_add(250, check))
streamcontroller.load()
if not completed:
    raise SystemExit('virtual deck smoke did not finish')
