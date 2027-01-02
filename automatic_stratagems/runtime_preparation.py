"""Refresh the game catalog off the GTK thread."""
from loguru import logger

from .go_cli import refresh


def prepare_scanner_runtime(plugin, *, force=False):
    host = plugin.host
    try:
        host.prepare_keyboard()
        warning = refresh(host.root, force=force)
        host.refresh_resources()
        host.status = dict(state='installed', detail=warning or 'No source warnings')
        if host.keyboard is None:
            host.status['detail'] += ' · Keyboard unavailable. Check /dev/uinput permissions.'
    except Exception as error:
        host.status = dict(state='error', error=str(error))
    logger.info('HD2 Companion catalog: {}', host.status)
    return host.status
