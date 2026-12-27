"""Observe the current page's bindings without changing what a button executes."""
import json
import os
import signal
import subprocess
from threading import Thread
from time import monotonic, time

from gi.repository import GLib
from loguru import logger
from src.backend.PluginManager.InputBases import KeyAction

from .cooldowns import Cooldowns
from .go_cli import BINARY


class LiveHUD(KeyAction):
    process = None
    arrivals = None

    def on_ready(self):
        self.set_center_label('Live OFF' if self.process is None else 'Live ON')

    def on_key_down(self, data=None):
        GLib.idle_add(self.toggle)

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
                 '--exit-on-eof', '--no-refresh',
                 '--catalog', plugin.host.root],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, start_new_session=True,
                env={**os.environ, 'GOMAXPROCS': '2'})
        except OSError:
            logger.exception('Cannot start HUD capture')
            self.show_error(duration=3)
            return
        self.process = proc
        self.arrivals = {}
        self.cooldowns = Cooldowns()
        self.levels = {}
        self.sequence = None
        self.frame_ms = 0
        self.block_until = 0
        plugin.live = self
        self._label = None
        self.set_center_label('Select')
        Thread(target=self.read, args=(proc,), daemon=True).start()
        GLib.timeout_add(500, self.check_page, proc)

    def check_page(self, proc):
        if proc is not self.process:
            return False
        if not self.visible():
            self.stop()
            return False
        self.refresh_buttons()
        return True

    def refresh_buttons(self):
        now = monotonic()
        levels = self.cooldowns.levels(now)
        arrivals = self.cooldowns.arrivals(now)
        if levels != self.levels or arrivals != self.arrivals:
            self.levels, self.arrivals = levels, arrivals
            self.redraw()

    def read(self, proc):
        try:
            with proc.stdout:
                for line in proc.stdout:
                    snapshot = json.loads(line)
                    if snapshot['schema_version'] != 1:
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
        layout, tiles = snapshot['layout'], snapshot['tiles']
        frame_ms, sequence = snapshot['frame_ms'], snapshot['sequence']
        states = {t['id']: t['state'] for t in tiles if t.get('id')}
        if sequence != self.sequence:
            self.sequence = sequence
            if layout == 'loadout':
                self.cooldowns = Cooldowns()
            elif layout == 'mission':
                self.cooldowns.observe(tiles, monotonic() - max(0, time() - frame_ms / 1000))
        expanded = layout == 'mission' and 'arrows' in states.values()
        self.frame_ms = frame_ms if expanded else 0
        label = 'Live ON' if expanded else 'Tracking' if layout == 'mission' else 'No HUD'
        if getattr(self, '_label', None) != label:
            self.set_center_label(label)
            self._label = label
        self.refresh_buttons()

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
            self.terminate(proc)
            if self.get_is_present():
                self.on_ready()
                self.redraw()

    on_disconnect = on_remove = on_removed_from_cache = stop
