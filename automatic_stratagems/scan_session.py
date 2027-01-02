"""Scan assignments, independent of GTK and capture transport."""

from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from threading import Lock
from types import MappingProxyType
from typing import Mapping


SLOT_COLORS = ('any', 'red', 'blue', 'green', 'yellow')


REINFORCE = 'ReinforcementBeacon'
REARMS = ('EagleRearm', 'BomberRearm')


VARIANT_PAIRS = {
    'CarryData': 'CyborgCarryData',
    'FRV_Flamethrower': 'FRV_Flamethrower_Extended',
}


def _mission_priority(key):
    if key == REINFORCE:
        return 1
    if key == 'AmmoRack':
        return 2
    if key in REARMS:
        return 3
    return 5 if key == 'SOSBeacon' else 4


def _rearm_ids(ids):
    return [family + 'Rearm' for family in ('Eagle', 'Bomber')
            if any(key and key.startswith(family) and key != family + 'Rearm' for key in ids)]


def _fill_empty(assignments, filters, pending, colors, blocked=()):
    # Reserve constrained slots before unrestricted ones, in numeric order.
    for slot in sorted(filters, key=lambda slot: (filters[slot] == 'any', slot)):
        if assignments.get(slot) is not None or slot in blocked:
            continue
        key = next((key for key in pending if filters[slot] in ('any', colors.get(key))), None)
        if key is not None:
            assignments[slot] = key
            pending.remove(key)


@dataclass(frozen=True)
class ScanSnapshot:
    assignments: Mapping[int, str | None]
    unknown_slots: frozenset[int] = frozenset()
    unconfirmed_slots: frozenset[int] = frozenset()
    replacing: bool = False
    status: str = 'idle'
    message: str = ''
    revision: int = 0
    recognized: int = 0
    unknown: int = 0
    overflow: int = 0
    last_scan_at: str | None = None


class ScanSession:
    """Guard assignments with scan tokens; transient scans preserve source state."""

    def __init__(self):
        self._lock = Lock()
        self._serial = 0
        self._active = None
        self._unconfirmed_since = {}
        self._filters = {}
        self._last_report = None
        self._transient = None
        self._scan_slots = frozenset()
        self._selection_ids = frozenset()
        self._snapshot = ScanSnapshot(MappingProxyType({}))

    def snapshot(self) -> ScanSnapshot:
        with self._lock:
            return self._snapshot

    def is_active(self, token):
        with self._lock:
            return token is not None and token == self._active

    def is_transient(self, token=None):
        with self._lock:
            return (self._transient is not None
                    and (token is None or token == self._active))

    def _publish(self, **changes):
        self._snapshot = replace(
            self._snapshot, revision=self._snapshot.revision + 1, **changes)

    def latest_report(self):
        with self._lock:
            return deepcopy(self._last_report)

    def checkpoint(self):
        with self._lock:
            if self._transient is None:
                s, report, filters, ages = (self._snapshot, self._last_report,
                                             self._filters, self._unconfirmed_since)
            else:
                _, s, filters, report, ages = self._transient
            return dict(scan_number=self._serial, status=s.status, message=s.message,
                        last_report=deepcopy(report),
                        last_scan_at=s.last_scan_at, recognized=s.recognized,
                        unknown=s.unknown, overflow=s.overflow,
                        slots={str(slot): dict(id=key, filter=filters.get(slot, 'any'),
                               unknown=slot in s.unknown_slots,
                               unconfirmed=slot in s.unconfirmed_slots,
                               unconfirmed_since_scan=ages.get(slot))
                               for slot, key in s.assignments.items()})

    def restore(self, data, catalog):
        """Restore a validated checkpoint; saved sequences never authorize execution."""
        with self._lock:
            assignments, unknown, unconfirmed, ages, filters = {}, set(), set(), {}, {}
            seen = set()
            for number, row in data['slots'].items():
                slot, key = int(number), row['id']
                if key is not None and (key not in catalog or key in seen):
                    key = None
                    unknown.add(slot)
                assignments[slot] = key
                filters[slot] = row['filter']
                if key is not None:
                    seen.add(key)
                    if row['unconfirmed']:
                        unconfirmed.add(slot)
                        ages[slot] = row['unconfirmed_since_scan']
                elif row['unknown']:
                    unknown.add(slot)
            status = data['status']
            message = data['message']
            if status in ('scanning', 'idle'):
                status = 'partial' if any(assignments.values()) else 'idle'
                message = 'Restored assignments; previous scan interrupted' if status == 'partial' else 'No scan yet'
            if unknown and status == 'ready':
                status = 'partial'
            self._selection_ids = frozenset()
            self._last_report = deepcopy(data.get('last_report'))
            self._serial = data['scan_number']
            self._active = None
            self._transient = None
            self._filters, self._unconfirmed_since = filters, ages
            self._publish(assignments=MappingProxyType(assignments),
                          unknown_slots=frozenset(unknown), unconfirmed_slots=frozenset(unconfirmed),
                          replacing=False, status=status, message=message,
                          recognized=data['recognized'], unknown=data['unknown'], overflow=data['overflow'],
                          last_scan_at=data['last_scan_at'])

    def begin(self, slots, *, replace=False, transient=False, keep=()) -> int | None:
        """Start a scan over ``slots``.

        Existing ``keep`` slots stay assigned, with their filters and badges,
        but sit outside the scan; every other slot not in ``slots`` is dropped.
        """
        with self._lock:
            if self._active is not None:
                return None
            if any(type(slot) is not int or slot < 1 for slot in slots):
                raise ValueError('Slot numbers must be positive integers')
            filters = dict(slots) if isinstance(slots, Mapping) else dict.fromkeys(slots, 'any')
            if any(color not in SLOT_COLORS for color in filters.values()):
                raise ValueError('Invalid slot color')
            preserved = ((self._snapshot, dict(self._filters), deepcopy(self._last_report),
                          dict(self._unconfirmed_since)) if transient else None)
            kept = {slot for slot in keep
                    if slot not in filters and slot in self._snapshot.assignments}
            self._scan_slots = frozenset(filters)
            self._filters = {**{slot: self._filters.get(slot, 'any') for slot in kept},
                             **filters}
            assignments = {slot: self._snapshot.assignments.get(slot)
                           for slot in sorted(kept.union(filters))}
            self._unconfirmed_since = {slot: age for slot, age in self._unconfirmed_since.items()
                                       if slot in assignments}
            self._serial += 1
            self._active = self._serial
            self._transient = ((self._active,) + preserved) if preserved is not None else None
            self._publish(
                assignments=MappingProxyType(assignments),
                unknown_slots=self._snapshot.unknown_slots.intersection(assignments),
                unconfirmed_slots=self._snapshot.unconfirmed_slots.intersection(assignments),
                replacing=replace, status='scanning',
                message='Replacing stratagems' if replace else 'Scanning stratagems')
            return self._active

    def _restore_transient(self):
        if self._transient is None or self._transient[0] != self._active:
            return False
        _, snapshot, filters, report, ages = self._transient
        self._active = None
        self._transient = None
        self._filters = filters
        self._last_report = report
        self._unconfirmed_since = ages
        self._snapshot = replace(snapshot, revision=self._snapshot.revision + 1)
        return True

    def finish_transient(self, token: int) -> bool:
        with self._lock:
            if token is None or token != self._active:
                return False
            return self._restore_transient()

    def reconcile(self, slots, *, affected=None) -> bool:
        """Keep only assignments whose current slot and filter still match."""
        with self._lock:
            filters = dict(slots) if isinstance(slots, Mapping) else dict.fromkeys(slots, 'any')
            if any(type(slot) is not int or slot < 1 for slot in filters):
                raise ValueError('Slot numbers must be positive integers')
            if any(color not in SLOT_COLORS for color in filters.values()):
                raise ValueError('Invalid slot color')
            stable_filters = self._transient[2] if self._transient is not None else self._filters
            affected = set(filters).union(stable_filters) if affected is None else set(affected)
            if self._transient is not None:
                if all(stable_filters.get(slot) == filters.get(slot) for slot in affected):
                    return False
                self._restore_transient()
            assignments = dict(self._snapshot.assignments)
            next_filters = dict(self._filters)
            unknown = set(self._snapshot.unknown_slots)
            unconfirmed = set(self._snapshot.unconfirmed_slots)
            for slot in affected:
                if slot not in filters:
                    assignments.pop(slot, None)
                    next_filters.pop(slot, None)
                    unknown.discard(slot)
                    unconfirmed.discard(slot)
                    continue
                color = filters[slot]
                if self._filters.get(slot) != color:
                    assignments[slot] = None
                    unknown.discard(slot)
                    unconfirmed.discard(slot)
                else:
                    assignments.setdefault(slot, None)
                next_filters[slot] = color
            ages = {slot: age for slot, age in self._unconfirmed_since.items()
                    if slot in unconfirmed}
            if (next_filters == self._filters
                    and assignments == dict(self._snapshot.assignments)
                    and frozenset(unknown) == self._snapshot.unknown_slots
                    and frozenset(unconfirmed) == self._snapshot.unconfirmed_slots):
                return False
            self._active = None
            self._filters = next_filters
            self._unconfirmed_since = ages
            self._publish(
                assignments=MappingProxyType(assignments),
                unknown_slots=frozenset(unknown),
                unconfirmed_slots=frozenset(unconfirmed),
                replacing=False,
                status='partial' if any(assignments.values()) or unknown else 'idle',
                message='Configuration changed; scan required',
                recognized=sum(key is not None for key in assignments.values()),
                unknown=len(unknown), overflow=0)
            return True

    def finish(self, token: int, report: Mapping, catalog: Mapping, colors: Mapping = None,
               mission=frozenset()) -> bool:
        with self._lock:
            if self._active is None or token != self._active:
                return False
            if self._transient is not None:
                return False
            status = report.get('status')
            rows = report.get('rows')
            if status not in ('matched', 'partial') or not isinstance(rows, list) or not rows:
                error = report.get('error') or 'No stratagems detected'
                self._finish_failure(str(error))
                return True

            # Unknown rows occupy space, but provide no identity to preserve.
            detected = []
            recognized = set()
            unknown = 0
            unknown_choices = []
            for row in rows:
                key = row.get('id') if isinstance(row, Mapping) else None
                if not isinstance(key, str) or key not in catalog:
                    unknown_choices.append(row.get('candidates', []) if isinstance(row, Mapping) else [])
                    detected.append(None)
                    unknown += 1
                elif key not in recognized:
                    detected.append(key)
                    recognized.add(key)

            self._last_report = dict(status=status, rows=[{'id': key} for key in detected])
            colors = colors or {}
            def accepts(slot, key):
                return self._filters[slot] == 'any' or self._filters[slot] == colors.get(key)

            rearm = [key for key in _rearm_ids(recognized) if key in catalog]
            # Kept slots sit outside the scan: unchanged, but their IDs are placed.
            kept = {slot: key for slot, key in self._snapshot.assignments.items()
                    if slot not in self._scan_slots}
            previous = {slot: key for slot, key in self._snapshot.assignments.items()
                        if slot in self._scan_slots}
            selection = report.get('mode') == 'selection'
            # A missed row in a replacement scan must not remove Reinforce.
            assignments = {slot: key if key in catalog and accepts(slot, key)
                           and (not self._snapshot.replacing or key == REINFORCE) else None
                           for slot, key in previous.items()}
            if selection and status == 'matched' and recognized:
                for slot, key in assignments.items():
                    if (key in mission or key in REARMS) and key not in recognized and key not in rearm:
                        assignments[slot] = None
            surviving = {key for key in (*assignments.values(), *kept.values())
                         if key is not None}
            unconfirmed = {slot for slot, key in assignments.items()
                           if key is not None and key not in recognized and key != REINFORCE}
            unconfirmed_since = {slot: self._unconfirmed_since.get(slot, token)
                                 for slot in unconfirmed}
            pending = [key for key in detected if key is not None and key not in surviving]
            filters = {slot: self._filters[slot] for slot in assignments}
            # Keep HUD order when every new item has an unrestricted vacancy.
            free = sum(key is None and filters[slot] == 'any' for slot, key in assignments.items())
            if mission and len(pending) > free:
                pending.sort(key=lambda key: _mission_priority(key) if key in mission or key in REARMS else 0)
            _fill_empty(assignments, filters, pending, colors)
            # Give every new item a same-color opportunity before cross-color eviction.
            for same_color in (True, False):
                for key in pending[:]:
                    candidates = [slot for slot in unconfirmed if accepts(slot, key)]
                    if same_color:
                        candidates = [slot for slot in candidates if colors.get(key) is not None
                                      and colors.get(assignments[slot]) == colors[key]]
                    else:
                        candidates = [slot for slot in candidates if self._filters[slot] == 'any']
                    if not candidates:
                        continue
                    slot = min(candidates, key=lambda slot: (unconfirmed_since[slot], slot))
                    assignments[slot] = key
                    pending.remove(key)
                    unconfirmed.remove(slot)
                    del unconfirmed_since[slot]
            # Unknown screen rows have no reliable color or previous identity.
            available = [slot for slot, key in assignments.items()
                         if key is None and self._filters[slot] == 'any']
            rebuilding = self._snapshot.replacing or not any(previous.values())
            unknown_slots = set(available[:unknown]) if rebuilding else set()
            if rebuilding and any(unknown_choices):
                self._last_report['ambiguous'] = {
                    str(slot): options for slot, options in zip(available, unknown_choices)
                    if options and isinstance(options, list)}
            # Rearms are optional shortcuts. Never displace an observed tile for one.
            for slot in list(unconfirmed):
                if assignments[slot] in rearm:
                    unconfirmed.remove(slot)
                    del unconfirmed_since[slot]
            extras = [key for key in rearm if key not in assignments.values() and key not in kept.values()]
            _fill_empty(assignments, filters, extras, colors, unknown_slots)
            # Recognized IDs left without an accepting slot did not fit; what fit stays.
            overflow = len(pending)
            if overflow:
                result = 'failed'
                message = (f'{overflow} stratagem{"s" if overflow != 1 else ""} did not fit; '
                           'add more Automatic slots')
            else:
                result = 'partial' if unknown or unconfirmed or status == 'partial' else 'ready'
                message = (f'{len(recognized)} recognized, {len(unconfirmed)} unconfirmed, '
                           f'{unknown} unknown, {overflow} overflow')
            kept_unknown = self._snapshot.unknown_slots.intersection(kept)
            kept_unconfirmed = self._snapshot.unconfirmed_slots.intersection(kept)

            # A delayed live loadout confirmation must not remove the new scan's own rows.
            self._selection_ids = frozenset(recognized) if selection else frozenset()
            self._active = None
            self._unconfirmed_since = {
                **{slot: age for slot, age in self._unconfirmed_since.items()
                   if slot in kept_unconfirmed},
                **unconfirmed_since}
            self._publish(
                assignments=MappingProxyType(dict(sorted({**kept, **assignments}.items()))),
                unknown_slots=frozenset(unknown_slots) | kept_unknown,
                unconfirmed_slots=frozenset(unconfirmed) | kept_unconfirmed, replacing=False,
                status=result, message=message,
                recognized=len(recognized), unknown=unknown, overflow=overflow,
                last_scan_at=datetime.now(timezone.utc).isoformat())
            return True

    def reset_mission(self, mission, catalog):
        """Forget contextual bindings only after a confirmed transition to loadout."""
        with self._lock:
            snapshot = self._snapshot
            removed = {slot for slot, key in snapshot.assignments.items()
                       if key in mission and key not in REARMS and key not in self._selection_ids}
            if self._active is not None or not removed:
                return False
            assignments = dict(snapshot.assignments)
            defaults = {alt: key for key, alt in VARIANT_PAIRS.items()
                        if key in catalog and key not in mission}
            for slot in sorted(removed):
                default = defaults.get(assignments[slot])
                assignments[slot] = default if default not in assignments.values() else None
                self._unconfirmed_since.pop(slot, None)
            self._publish(assignments=MappingProxyType(assignments),
                          unconfirmed_slots=snapshot.unconfirmed_slots - removed)
            return True

    def observe_mission(self, filters, ids, catalog, colors, mission, variants=None):
        """Add live shortcuts without changing the last scan or moving any binding."""
        with self._lock:
            if self._active is not None:
                return False
            self._selection_ids = frozenset()
            snapshot = self._snapshot
            if snapshot.status == 'idle' or snapshot.last_scan_at is None:
                return False
            assignments = dict(snapshot.assignments)
            # A resolved variant replaces its sibling even when the group is full.
            blocked = set()
            for slot, previous in assignments.items():
                current = (variants or {}).get(previous)
                if current is None:
                    continue
                blocked.add(current)
                if (slot in filters and current in catalog and current not in assignments.values()
                        and filters[slot] in ('any', colors.get(current))):
                    assignments[slot] = current
            confirmed = [assignments.get(slot) for slot in filters
                         if slot not in snapshot.unconfirmed_slots]
            pending = [key for key in dict.fromkeys([*ids, *_rearm_ids(confirmed)])
                       if key in catalog and key not in blocked and key not in assignments.values()]
            pending.sort(key=_mission_priority)
            unknown = set(snapshot.unknown_slots)
            # Only resolve an unknown with one of its own arrow-confirmed candidates.
            for slot in sorted(snapshot.unknown_slots.intersection(filters)):
                options = (self._last_report or {}).get('ambiguous', {}).get(str(slot), [])
                matches = [key for key in pending if key in ids and key in options
                           and filters[slot] in ('any', colors.get(key))]
                if len(matches) == 1:
                    assignments[slot] = matches[0]
                    pending.remove(matches[0])
                    unknown.remove(slot)
            pending = [key for key in pending if key in mission or key in REARMS]
            _fill_empty(assignments, filters, pending, colors, unknown)
            if assignments == snapshot.assignments:
                return False
            self._filters.update({slot: color for slot, color in filters.items()
                                  if assignments.get(slot) != snapshot.assignments.get(slot)})
            self._publish(assignments=MappingProxyType(assignments), unknown_slots=frozenset(unknown))
            return True

    def _finish_failure(self, error: str):
        self._active = None
        self._publish(status='failed', replacing=False, message=error,
                      last_scan_at=datetime.now(timezone.utc).isoformat())

    def fail(self, token: int, error: str) -> bool:
        with self._lock:
            if self._active is None or token != self._active:
                return False
            if self._restore_transient():
                return True
            self._finish_failure(str(error))
            return True

    def cancel(self):
        with self._lock:
            if self._restore_transient():
                return
            self._active = None
            self._publish(status='idle', replacing=False, message='Scan cancelled')

    def clear(self):
        with self._lock:
            self._restore_transient()
            self._active = None
            self._transient = None
            self._last_report = None
            self._selection_ids = frozenset()
            self._unconfirmed_since = {}
            self._publish(
                assignments=MappingProxyType(dict.fromkeys(self._snapshot.assignments)),
                unknown_slots=frozenset(), unconfirmed_slots=frozenset(),
                replacing=False, status='idle', message='Selections cleared',
                recognized=0, unknown=0, overflow=0, last_scan_at=None)
