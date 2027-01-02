"""Action chooser integration; retain holders so saved pages still load."""

from .streamcontroller_adapter import (
    StreamControllerCompatibilityError, chooser_action_rows)

class ChooserCompatibilityError(RuntimeError):
    """The tested StreamController chooser structure is unavailable."""


class ChooserRowsPending(Exception):
    """The chooser has not built rows for this plugin's actions yet."""


def update_visibility(chooser, enabled, owner_id):
    # StreamController has no holder visibility flag. Refresh rows on each map
    # because the chooser can rebuild them after plugin changes.
    public = {f'{owner_id}::{suffix}' for suffix in
              ('ScanStratagems', 'AutoStratagems', 'AutomaticStratagem')}
    required = public | {f'{owner_id}::TemporaryScanBack'}
    public.add(f'{owner_id}::LiveHUD')
    legacy = f'{owner_id}::ScanSavedHUD'
    targets = []
    found = set()
    try:
        rows = chooser_action_rows(chooser)
    except StreamControllerCompatibilityError as error:
        raise ChooserCompatibilityError(str(error)) from error
    for row in rows:
        holder = getattr(row, 'action_holder', None)
        if holder is not None and (holder.action_id in public or holder.action_id in required or holder.action_id == legacy):
            if not callable(getattr(row, 'set_visible', None)):
                raise ChooserCompatibilityError('Automatic action visibility is unsupported')
            targets.append((row, holder.action_id))
            if holder.action_id in required:
                found.add(holder.action_id)
    if not found:
        raise ChooserRowsPending('Automatic action rows are not in the chooser yet')
    if found != required:
        raise ChooserCompatibilityError('Automatic action visibility is unsupported')
    for row, action_id in targets:
        row.set_visible(enabled and action_id in public)
    return len(found)
