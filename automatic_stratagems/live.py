"""Track HUD evidence, record selected crops and render live keys."""
import json
import os
import re
import signal
import subprocess
from threading import Thread
from time import time

from gi.repository import GLib
from loguru import logger
from src.backend.PluginManager.InputBases import KeyAction

from .go_cli import BINARY
from .host import FeatureUnavailable
from .scan_artwork import hud_icon


VARIANT_PAIRS = {
    'CarryData': 'CyborgCarryData',
    'FRV_Flamethrower': 'FRV_Flamethrower_Extended',
}


def resolved_variants(tiles, view):
    """Use only unambiguous watch evidence for known shared icons."""
    replacements = {}
    for default, alternate in VARIANT_PAIRS.items():
        family = (default, alternate)
        resolved = {t.get('id') for t in tiles if t.get('variant_default') == default
                    and t.get('id') in family and t['id'] in view.stratagems
                    and (t['id'] == alternate if t['state'] != 'arrows'
                         else tuple(t.get('directions', ())) == view.stratagems[t['id']])}
        if len(resolved) == 1:
            key = resolved.pop()
            replacements[alternate if key == default else default] = key
    return replacements


class CompanionKey(KeyAction):
    # StreamController passes event data even to unused key callbacks.
    def on_key_down(self, data=None):
        pass

    def on_key_up(self, data=None):
        pass

    def on_key_short_up(self, data=None):
        pass

    def on_key_hold_start(self, data=None):
        pass

    def on_key_hold_stop(self, data=None):
        pass


class LiveHUD(CompanionKey):
    process = None
    arrivals = None
    _label = 'Live OFF'
    recording = False
    charges = None
    restrictions = None
    in_mission = False
    last_record = None
    group_ids = None

    noise_frame = 0

    def effect(self, warning):
        return self.noise_frame if warning == 'JAMMED' else warning or None

    def warning(self, key):
        restrictions = self.restrictions or {}
        if restrictions.get('global') == 'jammed':
            return 'JAMMED'
        if restrictions.get('stratagems', {}).get(key) == 'anti_air':
            return 'AA'
        return ''

    def on_ready(self):
        self.set_top_label('● REC' if self.recording else '', update=False)
        self.set_center_label(self._label)

    latest = None

    def scan_report(self, view):
        snapshot, proc = self.latest, self.process
        if (not snapshot or proc is None or proc.poll() is not None
                or not 0 <= time() * 1000 - snapshot['frame_ms'] < 1000
                or (snapshot.get('restrictions') or {}).get('global') == 'jammed'):
            return None
        lobby = snapshot['layout'] == 'loadout'
        if lobby:
            if not snapshot.get('loadout_confirmed'):
                return None
        elif (snapshot['layout'] != 'mission' or self.frame_ms != snapshot['frame_ms']
              or self.frame_ms <= self.block_until):
            return None
        rows = [dict(id=t.get('id'), candidates=t.get('candidates', []))
                for t in snapshot['tiles']]
        # A replacement scan can discard bindings. Only tolerate known shared icons.
        known = {r['id'] for r in rows if r['id'] in view.stratagems}
        if len(known) < 2 or any(r['id'] not in known and not r['candidates'] for r in rows):
            return None
        return dict(mode='selection' if lobby else 'mission', rows=rows,
                    status='matched' if all(r['id'] in known for r in rows) else 'partial')

    def on_key_short_up(self, data=None):
        GLib.idle_add(self.toggle)

    def on_key_hold_start(self, data=None):
        GLib.idle_add(self.toggle_recording, self.process)

    def toggle_recording(self, proc):
        if proc is None or not self.check_page(proc) or self._label == 'Select':
            self.show_error(duration=2)
            return
        try:
            proc.stdin.write(b'stop\n' if self.recording else b'start\n')
            proc.stdin.flush()
        except (OSError, ValueError):
            self.show_error(duration=2)

    def visible(self):
        return (self.get_is_present() and self.deck_controller.active_page is self.page
                and self.get_input().state == self.state
                and self.plugin_base.scan_coordinator.enabled)

    def toggle(self):
        plugin = self.plugin_base
        if plugin.live is not None:
            plugin.live.stop()
            return
        if not self.visible():
            return
        try:
            proc = subprocess.Popen(
                [BINARY, 'watch', '--heartbeat', '--fps', '3', '--backend', 'pipewire',
                 '--exit-on-eof', '--no-refresh', '--pre-roll', '10s',
                 '--record-dir', plugin.host.root.parent / 'recordings',
                 '--catalog', plugin.host.root],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, start_new_session=True,
                env={**os.environ, 'GOMAXPROCS': '2'})
        except OSError:
            logger.exception('Cannot start HUD capture')
            self.show_error(duration=3)
            return
        self.latest = None
        self.process = proc
        self.restrictions = {}
        self.in_mission = False
        self.last_record = None
        self.group_ids = {}
        self.arrivals = {}
        self.charges = {}
        self.levels = {}
        self.frame_ms = 0
        self.block_until = 0
        plugin.live = self
        self._label = 'Select'
        self.on_ready()
        Thread(target=self.read, args=(proc,), daemon=True).start()
        GLib.timeout_add(250, self.tick, proc)

    def check_page(self, proc):
        if proc is not self.process:
            return False
        if not self.visible():
            self.stop()
            return False
        return True

    def tick(self, proc):
        if not self.check_page(proc):
            return False
        if (self.restrictions or {}).get('global') == 'jammed':
            self.noise_frame = (self.noise_frame + 1) % 8
            self.redraw()
        return True

    def read(self, proc):
        try:
            with proc.stdout:
                for line in proc.stdout:
                    snapshot = json.loads(line)
                    if snapshot['schema_version'] != 1 or 'timers' not in snapshot:
                        raise ValueError('Unsupported HUD stream')
                    GLib.idle_add(self.update_hud, proc, snapshot)
        except Exception:
            logger.exception('Invalid HUD stream')
        finally:
            self.terminate(proc)
            proc.stdin.close()
            proc.wait()
            GLib.idle_add(self.ended, proc)

    def update_hud(self, proc, snapshot):
        if not self.check_page(proc):
            return
        if snapshot.get('catalog_changed') is True:
            integration = self.plugin_base._automatic_integration
            integration.resources_changed()
            integration.refresh_setup_row()
        self.latest = snapshot
        recording = snapshot.get('recording', False)
        if self.recording != recording:
            self.recording = recording
            self.on_ready()
        if snapshot.get('recording_error'):
            logger.warning('HUD recording stopped: {}', snapshot['recording_error'])
            self.show_error(duration=3)
        layout, tiles = snapshot['layout'], snapshot['tiles']
        frame_ms = snapshot['frame_ms']
        states = {t['id']: t['state'] for t in tiles if t.get('id')}
        expanded = layout == 'mission' and 'arrows' in states.values()
        self.frame_ms = frame_ms if expanded else 0
        label = 'Live ON' if expanded else 'Tracking' if layout == 'mission' else 'No HUD'
        if self._label != label:
            self.set_center_label(label)
            self._label = label
        coordinator = self.plugin_base.scan_coordinator
        view = coordinator.resources
        fresh = 0 <= time() * 1000 - frame_ms < 1000
        if fresh and layout == 'mission':
            self.in_mission = True
        if fresh and self.in_mission and snapshot.get('loadout_confirmed'):
            if coordinator.reset_mission(self.page):
                self.in_mission = False
        reinforce = fresh and snapshot.get('reinforce_confirmed')
        menu = expanded and self.menu_open()
        variants = {}
        if (view and fresh and layout == 'mission' and frame_ms > self.block_until
                and (snapshot.get('restrictions') or {}).get('global') != 'jammed'):
            variants = resolved_variants(tiles, view)
        if view and (menu or reinforce or variants):
            ids = [t['id'] for t in tiles if menu and t.get('id') in view.stratagems
                   and t['state'] == 'arrows'
                   and tuple(t.get('directions', ())) == view.stratagems[t['id']]]
            if reinforce and 'ReinforcementBeacon' in view.mission and 'ReinforcementBeacon' not in ids:
                ids.append('ReinforcementBeacon')
            if variants:
                coordinator.observe_mission(self.page, ids, variants)
            else:
                coordinator.observe_mission(self.page, ids)
        if recording and snapshot.get('recording_session'):
            self.record_assignments(snapshot)
        restrictions = snapshot.get('restrictions') or {}
        charges = {t['id']: t['charges'] for t in tiles
                   if expanded and t.get('id') and t.get('charges')}
        charges = dict(snapshot.get('charges', charges))
        timers = dict(snapshot['timers'])
        # Closed-menu frames can still carry a timer or count under the prior ID.
        for default, alternate in VARIANT_PAIRS.items():
            for values in (charges, timers):
                if default in values:
                    values.setdefault(alternate, values[default])
                elif alternate in values:
                    values[default] = values[alternate]
        levels = {key: t['percent'] for key, t in timers.items()}
        arrivals = {key: t.get('remaining_seconds', 0) for key, t in timers.items()
                    if t['state'] == 'inbound'}
        if (levels != self.levels or arrivals != self.arrivals or charges != self.charges
                or restrictions != self.restrictions):
            self.restrictions = restrictions
            self.charges = charges
            self.levels, self.arrivals = levels, arrivals
            self.redraw()

    def record_assignments(self, snapshot):
        name = snapshot['recording_session']
        if not re.fullmatch(r'[0-9]{8}T[0-9]{6}Z-[0-9]+', name):
            return
        coordinator = self.plugin_base.scan_coordinator
        slots = []
        for action in list(coordinator.actions):
            if action.page is not self.page or not action.get_is_present() or not hasattr(action, 'slot'):
                continue
            shown = action.displayed
            if shown and isinstance(shown[0], int) and shown[1]:
                group = coordinator.context(action)[2]
                number = self.group_ids.setdefault(group, len(self.group_ids) + 1)
                slots.append((number, shown[1], shown[2] or ''))
        slots.sort()
        if self.last_record == (name, slots):
            return
        self.last_record = name, slots
        path = self.plugin_base.host.root.parent / 'recordings' / name / 'assignments.jsonl'
        try:
            fd = os.open(path, os.O_APPEND | os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, 'a') as log:
                if os.fstat(fd).st_size < 1024 * 1024:
                    print(json.dumps({'frame_ms': snapshot['frame_ms'], 'slots': slots}), file=log)
        except OSError:
            logger.warning('Cannot save HUD assignment changes')

    def menu_open(self):
        # Standalone notifications never authorize arrows alone.
        stamp = self.frame_ms
        proc = self.process
        return (proc is not None and proc.poll() is None
                and stamp > self.block_until and 0 <= time() * 1000 - stamp < 800
                and self.visible())

    def input_finished(self):
        self.block_until = time() * 1000 + 500

    def redraw(self):
        for action in list(self.plugin_base.scan_coordinator.actions):
            if action.page is self.page and action.get_is_present():
                action.render()

        for action in list(getattr(self.plugin_base, 'saved_actions', ())):
            if action.page is self.page and action.get_is_present():
                action.render()

    @staticmethod
    def terminate(proc):
        if proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass

    def ended(self, proc):
        if proc is self.process:
            self.stop()
            if self.get_is_present():
                self.show_error(duration=3)

    def stop(self):
        proc = self.process
        if proc is not None:
            self.process = self.plugin_base.live = None
            self._label = 'Live OFF'
            self.recording = False
            self.charges = {}
            self.terminate(proc)
            if self.get_is_present():
                self.on_ready()
                self.redraw()

    on_disconnect = on_remove = on_removed_from_cache = stop


class SavedStratagem(CompanionKey):
    """A button exported by scan.py stores only the catalog ID."""

    def on_ready(self):
        self.plugin_base.saved_actions.add(self)
        self._binding = None
        key = self.get_settings().get('stratagem')
        try:
            view = self.plugin_base.host.refresh_resources()
        except FeatureUnavailable:
            self.set_center_label('See setup')
            return
        if key not in view.stratagems:
            self.set_center_label('Rescan')
            return
        self._binding = view, key
        self._last = None
        self.render()

    def render(self):
        if not self._binding:
            return
        view, key = self._binding
        live = self.plugin_base.live
        active = live is not None and live.page is self.page
        level = live.levels.get(key) if active else None
        arrival = live.arrivals.get(key) if active else None
        count = (live.charges or {}).get(key) if active else None
        warning = live.warning(key) if active else ''
        effect = live.effect(warning) if warning else None
        if self._last == (level, arrival, count, effect):
            return
        size = self.deck_controller.get_key_image_size() or (72, 72)
        for pos in ('top', 'center', 'bottom'):
            text = view.locale.get(f'actions.{key}.labels.{pos}', '') if view.show_labels else ''
            if pos == 'center' and warning:
                text = warning
            elif pos == 'center' and arrival:
                text = f'IN {arrival}s'
            getattr(self, f'set_{pos}_label')(text, update=False)
        self.set_media(image=hud_icon(view, key, size, level, count, effect), size=1.0)
        self._last = level, arrival, count, effect

    def on_key_down(self, data=None):
        key = self.get_settings().get('stratagem')
        coordinator = self.plugin_base.scan_coordinator
        if not hasattr(coordinator, "current_resources"):
            self.show_error(duration=3)
            return
        view = coordinator.current_resources(self)
        if view and not coordinator.dispatch(key, view, self.get_is_present, self.page):
            self.show_error(duration=3)
