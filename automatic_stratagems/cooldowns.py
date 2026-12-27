"""Estimate elapsed cooldown between observations using the local monotonic clock."""
from dataclasses import dataclass
from math import ceil


@dataclass
class Timer:
    end: float
    total: float
    seconds: int = 0  # Zero indicates a wipe-only estimate.
    pending: tuple | None = None


class Cooldowns:
    def __init__(self):
        self.inbound = {}
        self.timers = {}
        self.samples = {}
        self.durations = {}

    def observe(self, tiles, now):
        for tile in tiles:
            key = tile.get('id')
            if not key:
                continue
            if tile['state'] in ('arrows', 'cooldown'):
                self.inbound.pop(key, None)
            if tile['state'] in ('arrows', 'inbound'):
                self.timers.pop(key, None)
                self.samples.pop(key, None)
                if tile['state'] == 'inbound':
                    seconds = tile.get('remaining_seconds')
                    if seconds:
                        end = now + seconds
                        self.inbound[key] = end, end + 3
                    elif key not in self.inbound or now >= self.inbound[key][1]:
                        # Hold gray through a typical delivery without inventing a count.
                        self.inbound[key] = now, now + 15
            elif tile['state'] == 'cooldown':
                progress = tile.get('progress', 0)
                seconds = tile.get('remaining_seconds', 0)
                if seconds:
                    self._digits(key, now, seconds, progress)
                elif .15 < progress < .85:
                    self._wipe(key, now, progress)
                elif key not in self.timers and key not in self.samples:
                    self.samples[key] = now, 0, 0

    def _digits(self, key, now, seconds, progress):
        timer = self.timers.get(key)
        end = now + seconds
        total = self.durations.get(key, seconds)
        confirmed = False
        if timer and timer.seconds:
            if timer.seconds == seconds:
                return
            if abs(end - timer.end) <= 2:
                confirmed = True
                total = timer.total
            else:
                # A different countdown must advance before replacing this one.
                if not timer.pending or abs(timer.pending[0] - end) > 2:
                    timer.pending = end, seconds
                    return
                if seconds >= timer.pending[1]:
                    return
                confirmed = True
                total = seconds
                self.durations.pop(key, None)
        if .15 < progress < .85:
            total = seconds / (1 - progress)
            if confirmed:
                self.durations[key] = total
        self.timers[key] = Timer(end, max(seconds, total), seconds)
        self.samples.pop(key, None)

    def _wipe(self, key, now, progress):
        timer = self.timers.get(key)
        if timer and timer.seconds:
            return
        start, initial, previous = self.samples.get(key, (now, progress, progress))
        if previous - .05 <= progress < previous:
            return
        if not initial or progress < previous or now - start > 60:
            start, initial = now, progress
            if progress < previous:
                self.timers.pop(key, None)
        self.samples[key] = start, initial, progress
        total = self.durations.get(key)
        if not total and now - start >= 4 and progress >= initial + .05:
            total = (now - start) / (progress - initial)
        if total and 1 <= total <= 3600:
            self.timers[key] = Timer(now + total * (1 - progress), total)

    def arrivals(self, now):
        # Bridge the gap between delivery and the first cooldown frame.
        return {key: max(0, ceil(end - now)) for key, (end, expiry) in self.inbound.items()
                if now < expiry}

    def levels(self, now):
        # A lone fill measurement cannot establish a deadline.
        levels = {key: int(100 * sample[2]) for key, sample in self.samples.items()}
        for key, timer in list(self.timers.items()):
            if now >= timer.end:
                del self.timers[key]
                self.samples.pop(key, None)
                levels.pop(key, None)
            else:
                levels[key] = max(0, int(100 * (1 - (timer.end - now) / timer.total)))
        return levels
