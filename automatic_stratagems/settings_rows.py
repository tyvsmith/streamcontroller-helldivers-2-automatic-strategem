"""Build the companion settings panel."""
import os

from gi.repository import Adw, Gio, Gtk


def build_settings_rows(integration):
    disclosure = Adw.ActionRow(
        title="Automatic stratagems",
        subtitle="Captures images of the game screen through Gamescope or your screenshot "
                 "hotkey to recognize equipped stratagems.")
    return [disclosure, build_setup_row(integration), build_workers_row(integration),
            *build_screenshot_rows(integration)]


PREPARING_TEXT = "Reading the game catalog…"
VERIFIED_STATES = ("ready", "installed")


def setup_status_text(plugin):
    """Describe the last recorded scanner preparation for the settings row."""
    return _status_text(plugin.host.status, plugin.host.view)


def _status_text(record, view=None):
    status = _source_status(record)
    if view is None:
        return status
    summary = f'{len(view.stratagems)} usable'
    if view.incomplete:
        summary += f" · {len(view.incomplete)} missing icons or codes: {', '.join(view.incomplete)}"
    return f'{summary} · {status}'


def _source_status(record):
    if record is None:
        return "The scanner runtime has not been prepared yet."
    state = record.get("state")
    if state == "disabled":
        return ("The scanner runtime is not prepared while automatic "
                "stratagems are switched off.")
    if state == "error":
        return f"Preparation failed: {record.get('error')}"
    if state in VERIFIED_STATES:
        return record["detail"]
    return "The scanner runtime state is unknown."


def build_setup_row(integration):
    row = Adw.ActionRow(title="Scanner setup", use_markup=False)
    button = Gtk.Button(label="Refresh catalog", valign=Gtk.Align.CENTER)
    button.connect("clicked", integration.prepare_runtime)
    row.add_suffix(button)
    integration.setup_row = row
    integration.setup_button = button
    refresh_setup_row(integration)
    return row


def refresh_setup_row(integration):
    """Show the latest catalog refresh status without blocking GTK."""
    row = integration.setup_row
    if row is None:
        return
    if integration.preparing:
        text = PREPARING_TEXT
    else:
        record = integration.host.status
        if integration.setup_failure:
            prior_status, message = integration.setup_failure
            if record == prior_status:
                record = {'state': 'error', 'error': message}
            else:
                integration.setup_failure = None
        text = _status_text(record, integration.host.view)
    row.set_subtitle(text)
    integration.setup_button.set_visible(True)
    integration.setup_button.set_sensitive(not integration.preparing)


def build_workers_row(integration):
    row = Adw.ActionRow(
        title="Scan workers",
        subtitle="Parallel icon matching. Default 2; use 1 to disable parallel matching.",
    )
    adjustment = Gtk.Adjustment(
        value=integration.scan_workers(
            integration.plugin.get_settings().get("scan_workers", 2)),
        lower=1, upper=32, step_increment=1, page_increment=1,
    )
    spin = Gtk.SpinButton(
        adjustment=adjustment, digits=0, valign=Gtk.Align.CENTER)
    spin.connect(
        "value-changed",
        lambda widget: integration._save_setting(
            "scan_workers", widget.get_value_as_int()),
    )
    row.add_suffix(spin)
    return row


def build_screenshot_rows(integration):
    """Build the screenshot rows, led by a heading row that names the group."""
    settings = integration.screenshot_config(integration.plugin.get_settings())
    heading = Adw.ActionRow(
        title="Screenshot capture",
        subtitle="Configure the screenshot source used by Automatic and Screenshot scans",
    )
    trigger = Adw.ComboRow(
        title="Trigger", subtitle="Choose how the screenshot is saved")
    trigger.set_model(Gtk.StringList.new(["Hotkey", "Script"]))
    trigger.set_selected(integration.screenshot_triggers.index(settings["trigger"]))

    hotkey = Adw.EntryRow(title="Screenshot keycode")
    hotkey.set_text(settings["hotkey"])
    hotkey.set_show_apply_button(True)
    hotkey.set_visible(settings["trigger"] == "hotkey")
    script = Adw.EntryRow(title="Absolute screenshot script path")
    script.set_text(settings["script"])
    script.set_show_apply_button(True)
    script.set_visible(settings["trigger"] == "script")
    folder = Adw.EntryRow(title="Screenshot folder (blank: Steam folder)")
    folder.set_text(settings["path"])
    folder.set_show_apply_button(True)
    browse = Gtk.Button(label="Browse…", valign=Gtk.Align.CENTER)
    folder.add_suffix(browse)
    delete = Adw.SwitchRow(
        title="Delete after successful scan",
        subtitle="Remove the new screenshot and its matching Steam thumbnail after recognition",
    )
    delete.set_active(settings["delete_after_scan"])
    help_row = Adw.ActionRow(
        title="Screenshot setup",
        subtitle=("Configure a hotkey or script that saves an image containing only "
                  "the complete game window. The plugin does not check which application "
                  "is focused. For hotkeys, focus the game before scanning. If using HDR, "
                  "Gamescope or Steam in-game screenshots are preferred. Steam in-game "
                  "screenshots require the Steam overlay to be enabled."),
    )

    def trigger_changed(row, _property):
        value = integration.screenshot_triggers[row.get_selected()]
        hotkey.set_visible(value == "hotkey")
        script.set_visible(value == "script")
        integration._save_screenshot_setting("screenshot_trigger", value)

    trigger.connect("notify::selected", trigger_changed)

    def commit_entry(row, key, default=""):
        value = row.get_text().strip() or default
        if row.get_text() != value:
            row.set_text(value)
        integration._save_screenshot_setting(key, value)

    for row, key, default in (
            (hotkey, "screenshot_hotkey", integration.screenshot_hotkey),
            (script, "screenshot_script", ""),
            (folder, "screenshot_folder", "")):
        row.connect(
            "apply", lambda current, key=key, default=default:
            commit_entry(current, key, default))
        row.connect(
            "entry-activated", lambda current, key=key, default=default:
            commit_entry(current, key, default))
    delete.connect(
        "notify::active",
        lambda row, _property: integration._save_screenshot_setting(
            "screenshot_delete", row.get_active()),
    )

    def browse_clicked(*_args):
        dialog = Gtk.FileDialog.new()
        dialog.set_title("Choose screenshot folder")
        current = folder.get_text().strip()
        if current:
            dialog.set_initial_folder(
                Gio.File.new_for_path(os.path.expanduser(current)))

        def chosen(current_dialog, result):
            try:
                choice = current_dialog.select_folder_finish(result)
                path = choice.get_path()
            except Exception:
                return
            if isinstance(path, str) and path:
                folder.set_text(path)
                commit_entry(folder, "screenshot_folder")

        dialog.select_folder(None, None, chosen)

    browse.connect("clicked", browse_clicked)
    return [heading, trigger, hotkey, script, folder, delete, help_row]


def save_setting(plugin, key, value):
    settings = plugin.get_settings()
    settings[key] = value
    plugin.set_settings(settings)


def save_screenshot_setting(integration, key, value):
    before = integration.screenshot_config(integration.plugin.get_settings())
    integration._save_setting(key, value)
    if integration.screenshot_config(integration.plugin.get_settings()) != before:
        integration.coordinator.screenshot_settings_changed()
