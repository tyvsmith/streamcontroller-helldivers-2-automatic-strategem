"""Companion dependency status and installation controls on the GTK thread."""
import asyncio
from pathlib import Path
import threading

from gi.repository import Adw, GLib, Gtk
import globals as gl
from src.backend.PluginManager.PluginBase import PluginBase

from .catalog import UPSTREAM_ID
from .dependency import InstallationUnavailable, install_upstream


class DependencyControls:
    def __init__(self, plugin):
        self.plugin = plugin
        self.installing = False
        self.dependency_checked = False
        self.upstream_ready = False
        self.install_button = None
        self.status = None
        self.message = 'Checking the required HELLDIVERS 2 plugin.'

    def changed(self):
        if self.installing:
            return
        coordinator = self.plugin.scan_coordinator
        view = getattr(coordinator, 'resources', None)
        self.upstream_ready = view is not None
        if view is not None:
            message = f'Ready: {len(view.stratagems)} stratagems. Key settings and Hero mode come from HELLDIVERS 2.'
        else:
            message = (getattr(coordinator, 'resource_error', None) or
                       coordinator.compatibility_error or 'Checking HELLDIVERS 2.')
            if (Path(gl.PLUGIN_DIR) / UPSTREAM_ID).exists() and 'is required' in message:
                message = 'HELLDIVERS 2 files exist but the plugin could not load. Repair it in the Store, restart, then Retry.'
        self.set_status(message)

    def retry(self, *_):
        if not self.installing:
            self.plugin._automatic_integration.resources_changed()
        return False

    def set_status(self, message):
        self.message = message
        if self.status is not None:
            self.status.set_subtitle(message)
        self.refresh_controls()

    def _dependency_present(self):
        if UPSTREAM_ID in PluginBase.disabled_plugins or (Path(gl.PLUGIN_DIR) / UPSTREAM_ID).exists():
            return True
        try:
            return gl.plugin_manager.get_plugin_by_id(UPSTREAM_ID, include_disabled=False) is not None
        except Exception:
            # Retry reports discovery failures. Installing over an unknown state is unsafe.
            return True

    def refresh_controls(self):
        present = self._dependency_present()
        if self.install_button is not None:
            label = ('Installing…' if self.installing else 'Installed' if self.upstream_ready
                     else 'Repair in Store' if present else 'Install HELLDIVERS 2')
            self.install_button.set_label(label)
            self.install_button.set_sensitive(not (self.installing or present or self.upstream_ready))

    def notify(self, title, message):
        notify = getattr(gl.app, 'send_notification', None)
        if callable(notify):
            try:
                notify('dialog-information-symbolic', title, message)
            except Exception:
                pass

    def ensure_dependency(self):
        if self.dependency_checked or self.plugin._automatic_integration.closed:
            return False
        self.dependency_checked = True
        # Run after plugin discovery, never recursively inside PluginBase construction.
        if self._dependency_present():
            self.retry()
        else:
            self.install_dependency()
        return False

    def notify_missing(self):
        notify = getattr(gl.app, 'send_missing_plugin_notification', None)
        if callable(notify):
            try:
                notify(UPSTREAM_ID)
            except Exception:
                pass  # Settings and the project link remain available without notifications.

    def install_dependency(self, *_):
        if self.installing or self.plugin._automatic_integration.closed:
            return False
        try:
            existing = gl.plugin_manager.get_plugin_by_id(UPSTREAM_ID, include_disabled=False)
        except Exception:
            self.retry()
            return False
        if existing is not None or UPSTREAM_ID in PluginBase.disabled_plugins:
            self.retry()
            return False
        if (Path(gl.PLUGIN_DIR) / UPSTREAM_ID).exists():
            self.upstream_ready = False
            self.set_status('HELLDIVERS 2 files exist but the plugin could not load. Restart StreamController; if it still fails, repair or update it in the Store, then Retry. Existing files were preserved.')
            return False
        self.installing = True
        if self.install_button is not None:
            self.install_button.set_sensitive(False)
        self.upstream_ready = False
        self.set_status('Installing HELLDIVERS 2 from the Store. Scanning is unavailable until installation finishes.')
        self.notify('Installing HELLDIVERS 2', 'The companion is installing its required plugin. Progress and results appear in Companion settings.')
        def worker():
            fallback = False
            try:
                asyncio.run(install_upstream(gl.store_backend, gl.plugin_manager))
                error = None
            except InstallationUnavailable as failure:
                error, fallback = str(failure), True
            except Exception as failure:
                error = str(failure)
            GLib.idle_add(self.finish_install, error, fallback)
        threading.Thread(target=worker, daemon=True).start()
        return False

    def finish_install(self, error, fallback=False):
        self.installing = False
        if self.plugin._automatic_integration.closed:
            return False
        if self.install_button is not None:
            self.install_button.set_sensitive(True)
        if error is None:
            self.retry()
            self.notify('HELLDIVERS 2 installed' if self.upstream_ready else 'HELLDIVERS 2 setup needs attention', self.message)
        else:
            self.upstream_ready = False
            self.set_status(error)
            if fallback:
                self.notify_missing()
            else:
                notify = getattr(gl.app, 'send_notification', None)
                if callable(notify):
                    try:
                        notify('dialog-warning-symbolic', 'HELLDIVERS 2 setup needs attention', error + ' Open Companion settings for recovery options.')
                    except Exception:
                        pass
        return False

    def add_controls(self, group):
        self.status = Adw.ActionRow(title='Required plugin', subtitle=self.message)
        group.add(self.status)
        for title, callback in [('Install HELLDIVERS 2', self.install_dependency),
                                ('Retry upstream check', self.retry)]:
            row = Adw.ActionRow(title=title)
            control = Gtk.Button(label=title, valign=Gtk.Align.CENTER)
            if callback == self.install_dependency:
                self.install_button = control
            control.connect('clicked', callback)
            row.add_suffix(control)
            group.add(row)
        link_row = Adw.ActionRow(title='HELLDIVERS 2 dependency',
            subtitle='Keep both plugins installed. Configure direction keys, modifier, delay and Hero mode in HELLDIVERS 2.')
        link_row.add_suffix(Gtk.LinkButton(uri='https://github.com/jslay88/streamcontroller_helldivers_2',
                                          label='Open project', valign=Gtk.Align.CENTER))
        group.add(link_row)
        self.refresh_controls()
