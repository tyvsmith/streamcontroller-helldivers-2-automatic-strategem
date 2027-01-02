"""Provide a stable catalog snapshot and serialize local keyboard input."""
import json
import logging
from threading import RLock
from time import sleep
from types import MappingProxyType

from evdev import UInput, ecodes
from evdev.uinput import UInputError

from ..automatic_stratagems.go_cli import entries
from ..automatic_stratagems.host import FeatureUnavailable, ResourceView

FILTER_COLORS = {'offensive': 'red', 'defensive': 'green', 'supply': 'blue'}

MODIFIERS = ('KEY_LEFTCTRL', 'KEY_RIGHTCTRL', 'KEY_LEFTALT', 'KEY_RIGHTALT',
             'KEY_LEFTSHIFT', 'KEY_RIGHTSHIFT')
WASD = dict(UP='W', LEFT='A', DOWN='S', RIGHT='D')


class CompanionHost:
    def __init__(self, config, plugin):
        self.config = config
        self.root = config.state_root.parent / 'catalog'
        self.plugin = plugin
        self.view = None
        self.catalog_lock = RLock()
        self.status = None
        self.lock = RLock()
        self.keyboard = None
        self.closed = False
        self.hero = False

    def refresh_resources(self):
        with self.catalog_lock:
            return self._read_catalog()

    def _read_catalog(self):
        path = self.root / 'catalog.json'
        try:
            stamp = path.stat()
            stamp = (stamp.st_ino, stamp.st_mtime_ns)
            labels = self.plugin.get_settings().get('show_labels', True)
            view = self.view
            if view and view.catalog_stamp == stamp and view.show_labels == labels:
                return view
            document = json.loads(path.read_bytes())
            items = entries(document)
            if not items:
                raise ValueError('Empty catalog')
            names, codes, artwork = {}, {}, {}
            for key, item in items.items():
                icon = item['icon']
                artwork[key] = icon.get('hud', icon['file']), icon.get('disabled', '')
                name = item.get('name') or key
                names[f'actions.{key}.name'] = name
                words = name.split(maxsplit=2)
                if len(words) < 3:
                    words.insert(0, '')
                for position, word in zip(('top', 'center', 'bottom'), words):
                    names[f'actions.{key}.labels.{position}'] = word[:12]
                codes[key] = tuple(item['directions'])
            # Go uses the yellow mission frame for other categories.
            colors = {key: FILTER_COLORS.get(item.get('category'), 'yellow')
                      for key, item in items.items()}
            mission = frozenset(k for k, item in items.items()
                                if item.get('category') in ('mission', 'special')
                                or item.get('provenance', {}).get('id', {}).get('source') == 'mission_hud')
            incomplete = tuple(item.get('name') or item['id'] for item in document['stratagems']
                               if item['id'] not in items)
            # Additions and artwork updates leave in-flight scans and presses valid.
            compatible = view and all(
                codes.get(k) == sequence and colors.get(k) == view.colors[k]
                and (k in mission) == (k in view.mission)
                for k, sequence in view.stratagems.items())
            self.view = ResourceView(
                view.generation if compatible else stamp, self.root, MappingProxyType(codes),
                MappingProxyType(names), labels, MappingProxyType(colors), MappingProxyType(artwork),
                mission, stamp, incomplete)
            return self.view
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            raise FeatureUnavailable(f'Check Scanner setup: {error}') from error

    def prepare_keyboard(self):
        # Give the compositor time to discover the keyboard before the first press.
        with self.lock:
            if not self.closed and self.keyboard is None:
                try:
                    self.keyboard = UInput({ecodes.EV_KEY: range(300),
                                            ecodes.EV_REL: [ecodes.REL_X, ecodes.REL_Y]},
                                           name='HD2 Companion')
                except (OSError, UInputError):
                    logging.exception('Cannot open /dev/uinput')

    def dispatch(self, key, sequence, *, menu_open=False):
        with self.lock:
            if self.closed or not sequence:
                return False
            try:
                view = self.refresh_resources()
            except FeatureUnavailable:
                return False
            if view.stratagems.get(key) != tuple(sequence):
                return False
            settings = self.plugin.get_settings()
            delay = max(.01, min(.2, float(settings.get('key_delay', .03))))
            modifier = settings.get('modifier_key', MODIFIERS[0])
            if modifier not in MODIFIERS:
                return False
            layout = WASD if settings.get('direction_key_layout') == 'wasd' else {}
            codes = [ecodes.ecodes['KEY_' + layout.get(d, d)] for d in sequence]
            held = []

            def send(code, down):
                if down:
                    held.append(code)
                self.keyboard.write(ecodes.EV_KEY, code, int(down))
                self.keyboard.syn()
                if not down:
                    held.remove(code)
                sleep(delay)

            try:
                if self.keyboard is None:
                    self.prepare_keyboard()
                    if self.keyboard is None:
                        return False
                    sleep(.2)
                mod = ecodes.ecodes[modifier]
                hold = settings.get('hold_modifier', True)
                if not self.hero and (hold or not menu_open):
                    send(mod, True)
                    if not hold:
                        send(mod, False)
                for code in codes:
                    send(code, True)
                    send(code, False)
                if mod in held:
                    send(mod, False)
                return True
            except (OSError, UInputError):
                logging.exception('Cannot send stratagem')
                return False
            finally:
                if held:
                    for code in reversed(held):
                        try:
                            self.keyboard.write(ecodes.EV_KEY, code, 0)
                            self.keyboard.syn()
                        except (OSError, UInputError):
                            logging.exception('Cannot release key %s', code)
                    self.keyboard.close()
                    self.keyboard = None

    def close(self):
        with self.lock:
            self.closed = True
            if self.keyboard is not None:
                self.keyboard.close()
                self.keyboard = None
