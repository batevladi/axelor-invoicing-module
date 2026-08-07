#!/usr/bin/env python3
"""
Axelor Invoice Generator — GNOME Desktop App
GTK4 frontend for generating Bulgarian bilingual invoice PDFs.
"""

import os
import sys
import threading

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw, GLib, Gio, Pango

from decimal import Decimal, InvalidOperation

# realpath (not abspath) so the script resolves correctly when run via the
# /usr/local/bin symlink — matches the sibling GTK apps.
SCRIPT_DIR = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, SCRIPT_DIR)

from generate_invoice import (
    AxelorClient, fetch_invoice_data, render_invoice_html,
    load_rules, load_env_file, get_config, detect_tax_zone,
)
from weasyprint import HTML

# Config keys owned by the .env.* files. When switching servers we clear ONLY
# these (not the whole os.environ) so load_env_file's setdefault re-reads them
# fresh, without discarding HOME/DISPLAY/PATH/DBUS_SESSION_BUS_ADDRESS/etc.
_MANAGED_ENV_KEYS = ("AXELOR_URL", "AXELOR_USER", "AXELOR_PASS", "INVOICE_OUTPUT_DIR")


def _reset_server_env():
    for _k in _MANAGED_ENV_KEYS:
        os.environ.pop(_k, None)


class InvoiceApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id="com.axelor.invoice-generator")
        self.connect("activate", self.on_activate)

    def on_activate(self, app):
        self.win = InvoiceWindow(application=app)
        self.win.present()


class InvoiceWindow(Adw.ApplicationWindow):
    def __init__(self, **kwargs):
        super().__init__(**kwargs, title="Axelor Invoice Generator", default_width=720, default_height=560)
        self.client = None
        self.invoices = []
        self.rules = load_rules()

        # Main layout
        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.set_content(vbox)

        # Header bar
        header = Adw.HeaderBar()
        vbox.append(header)

        # Content area with margins
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                          margin_top=16, margin_bottom=16, margin_start=16, margin_end=16)
        vbox.append(content)

        # --- Server selection row ---
        server_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        content.append(server_row)

        server_row.append(Gtk.Label(label="Server:"))
        self.server_combo = Gtk.DropDown.new_from_strings(["production", "local"])
        self.server_combo.set_selected(0)
        self.server_combo.connect("notify::selected", self.on_server_changed)
        server_row.append(self.server_combo)

        self.connect_btn = Gtk.Button(label="Connect")
        self.connect_btn.add_css_class("suggested-action")
        self.connect_btn.connect("clicked", self.on_connect)
        server_row.append(self.connect_btn)

        self.status_label = Gtk.Label(label="Not connected", hexpand=True, xalign=1)
        self.status_label.add_css_class("dim-label")
        server_row.append(self.status_label)

        # --- Output folder row ---
        folder_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        content.append(folder_row)

        folder_row.append(Gtk.Label(label="Output:"))
        self.folder_entry = Gtk.Entry(hexpand=True, placeholder_text="PDF output folder")
        folder_row.append(self.folder_entry)

        browse_btn = Gtk.Button(icon_name="folder-open-symbolic", tooltip_text="Browse...")
        browse_btn.connect("clicked", self.on_browse_folder)
        folder_row.append(browse_btn)

        # Set default folder from config
        self._load_server_config()

        # --- Filter row (invoice states) ---
        filter_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        content.append(filter_row)

        filter_row.append(Gtk.Label(label="Show:"))
        self.filter_checks = {}
        filter_states = [
            ("Draft", False),
            ("Validated", False),
            ("Ventilated", True),
            ("Paid", False),
            ("Cancelled", False),
        ]
        for label, active in filter_states:
            check = Gtk.CheckButton(label=label, active=active)
            check.connect("toggled", self.on_filter_changed)
            filter_row.append(check)
            self.filter_checks[label] = check

        # --- Search row ---
        search_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        content.append(search_row)

        search_row.append(Gtk.Label(label="Search:"))
        self.search_entry = Gtk.Entry(hexpand=True, placeholder_text="Customer name or invoice number...")
        self.search_entry.connect("activate", self.on_search)
        search_row.append(self.search_entry)

        search_btn = Gtk.Button(label="Search")
        search_btn.connect("clicked", self.on_search)
        search_row.append(search_btn)

        refresh_btn = Gtk.Button(label="Load All")
        refresh_btn.connect("clicked", self.on_load_all)
        search_row.append(refresh_btn)

        # --- Invoice list ---
        scrolled = Gtk.ScrolledWindow(vexpand=True, hexpand=True)
        scrolled.set_min_content_height(250)
        content.append(scrolled)

        # List store: id, invoiceId, partnerName, date, total, status, taxZone
        self.store = Gtk.ListStore(int, str, str, str, str, str, str)
        self.treeview = Gtk.TreeView(model=self.store)
        self.treeview.set_headers_visible(True)
        self.treeview.get_selection().set_mode(Gtk.SelectionMode.MULTIPLE)

        columns = [
            ("Invoice #", 1, 100),
            ("Customer", 2, 250),
            ("Date", 3, 90),
            ("Total", 4, 90),
            ("Status", 5, 80),
            ("Zone", 6, 60),
        ]
        for title, col_idx, width in columns:
            renderer = Gtk.CellRendererText()
            if title == "Total":
                renderer.set_property("xalign", 1.0)
            col = Gtk.TreeViewColumn(title, renderer, text=col_idx)
            col.set_fixed_width(width)
            col.set_resizable(True)
            self.treeview.append_column(col)

        scrolled.set_child(self.treeview)

        # --- Action row ---
        action_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        content.append(action_row)

        self.info_label = Gtk.Label(label="Select invoices and click Generate", hexpand=True, xalign=0)
        self.info_label.add_css_class("dim-label")
        action_row.append(self.info_label)

        self.generate_btn = Gtk.Button(label="Generate PDF")
        self.generate_btn.add_css_class("suggested-action")
        self.generate_btn.connect("clicked", self.on_generate)
        self.generate_btn.set_sensitive(False)
        action_row.append(self.generate_btn)

        self.open_btn = Gtk.Button(label="Open PDF")
        self.open_btn.connect("clicked", self.on_open_pdf)
        self.open_btn.set_sensitive(False)
        action_row.append(self.open_btn)

        self.open_folder_btn = Gtk.Button(icon_name="folder-open-symbolic", tooltip_text="Open output folder")
        self.open_folder_btn.connect("clicked", self.on_open_folder)
        action_row.append(self.open_folder_btn)

        # --- Progress bar ---
        self.progress = Gtk.ProgressBar(visible=False)
        content.append(self.progress)

        # Track generated files: {invoice_record_id: filepath}
        self.generated_files = {}

        # Enable generate when selection changes
        self.treeview.get_selection().connect("changed", self.on_selection_changed)

    def _get_server_name(self):
        idx = self.server_combo.get_selected()
        return ["production", "local"][idx]

    def _load_server_config(self):
        _reset_server_env()
        load_env_file(self._get_server_name())
        cfg = get_config()
        self.folder_entry.set_text(cfg["output_dir"])

    def on_server_changed(self, combo, param):
        self._load_server_config()
        self.client = None
        self.store.clear()
        self.status_label.set_text("Not connected")
        self.generate_btn.set_sensitive(False)

    def on_connect(self, btn):
        server = self._get_server_name()
        self.status_label.set_text("Connecting...")
        btn.set_sensitive(False)

        def do_connect():
            try:
                _reset_server_env()
                load_env_file(server)
                cfg = get_config()
                client = AxelorClient(cfg["url"], cfg["user"], cfg["password"])
                # Test with a quick search
                results = client.search(
                    "com.axelor.apps.account.db.Invoice",
                    fields=["invoiceId"],
                    limit=1,
                )
                GLib.idle_add(self._on_connected, client, cfg)
            except Exception as e:
                GLib.idle_add(self._on_connect_error, str(e))

        threading.Thread(target=do_connect, daemon=True).start()

    def _on_connected(self, client, cfg):
        self.client = client
        self.status_label.set_text(f"Connected to {cfg['url']}")
        self.connect_btn.set_sensitive(True)
        self._refresh_invoices()

    def _on_connect_error(self, error):
        self.status_label.set_text(f"Error: {error[:50]}")
        self.connect_btn.set_sensitive(True)

    def on_browse_folder(self, btn):
        dialog = Gtk.FileDialog(title="Select Output Folder")
        current = self.folder_entry.get_text()
        if current and os.path.isdir(current):
            dialog.set_initial_folder(Gio.File.new_for_path(current))
        dialog.select_folder(self, None, self._on_folder_selected)

    def _on_folder_selected(self, dialog, result):
        try:
            folder = dialog.select_folder_finish(result)
            if folder:
                self.folder_entry.set_text(folder.get_path())
        except GLib.Error:
            pass

    def on_filter_changed(self, check):
        if self.client:
            self._refresh_invoices()

    def on_search(self, widget):
        if not self.client:
            self.status_label.set_text("Connect first")
            return
        self._refresh_invoices()

    def on_load_all(self, btn):
        if not self.client:
            return
        self.search_entry.set_text("")
        self._refresh_invoices()

    def _build_status_domain(self):
        """Build domain filter from checked state checkboxes."""
        parts = []
        if self.filter_checks["Draft"].get_active():
            parts.append("self.statusSelect = 1")
        if self.filter_checks["Validated"].get_active():
            parts.append("self.statusSelect = 2")
        if self.filter_checks["Ventilated"].get_active() and self.filter_checks["Paid"].get_active():
            # Both checked — show all ventilated (paid and unpaid)
            parts.append("self.statusSelect = 3")
        elif self.filter_checks["Ventilated"].get_active():
            parts.append("(self.statusSelect = 3 AND self.amountRemaining > 0)")
        elif self.filter_checks["Paid"].get_active():
            parts.append("(self.statusSelect = 3 AND self.amountRemaining = 0)")
        if self.filter_checks["Cancelled"].get_active():
            parts.append("self.statusSelect = 4")

        if not parts:
            # Nothing checked — show nothing
            return "self.id < 0"
        return "(" + " OR ".join(parts) + ")"

    def _refresh_invoices(self):
        """Fetch invoices applying both search query and state filters."""
        domain_parts = []

        # Customer invoices only — exclude supplier (purchase) invoices.
        # operationTypeSelect: 1=supplier purchase, 2=supplier refund,
        # 3=customer sale, 4=customer refund. Keep the customer side (3, 4).
        domain_parts.append("self.operationTypeSelect IN (3, 4)")

        # State filter
        status_domain = self._build_status_domain()
        domain_parts.append(status_domain)

        # Search filter
        query = self.search_entry.get_text().strip()
        if query:
            # Escape single quotes (double them) so the search term cannot break
            # out of the quoted string literal in the Axelor/JPQL domain filter.
            # Backslash is a literal character under PostgreSQL's default
            # standard_conforming_strings, so only the quote needs escaping.
            safe_query = query.replace("'", "''")
            domain_parts.append(
                f"(self.invoiceId LIKE '%{safe_query}%' "
                f"OR self.partner.fullName LIKE '%{safe_query}%')"
            )

        domain = " AND ".join(domain_parts)
        self._fetch_invoices(domain)

    def _fetch_invoices(self, domain):
        self.status_label.set_text("Loading...")
        # Guard against out-of-order results: a rapid second search must not be
        # overwritten by a slower earlier one. Each fetch stamps a generation id.
        self._fetch_gen = getattr(self, "_fetch_gen", 0) + 1
        gen = self._fetch_gen

        def do_fetch():
            try:
                results = self.client.search(
                    "com.axelor.apps.account.db.Invoice",
                    domain=domain,
                    fields=[
                        "invoiceId", "partner.fullName", "partner.name",
                        "invoiceDate", "inTaxTotal", "statusSelect",
                        "partnerTaxNbr", "partner.taxNbr",
                        "currency.symbol", "amountRemaining",
                    ],
                    limit=100,
                )
                GLib.idle_add(self._populate_list, results, gen)
            except Exception as e:
                # Evaluate the message eagerly: Python 3 unbinds `e` when the
                # except block exits, so a deferred lambda would raise NameError.
                msg = str(e)[:50]
                GLib.idle_add(lambda: self.status_label.set_text(f"Error: {msg}"))

        threading.Thread(target=do_fetch, daemon=True).start()

    def _populate_list(self, results, gen=None):
        # Drop stale results from a superseded fetch.
        if gen is not None and gen != getattr(self, "_fetch_gen", gen):
            return
        self.store.clear()
        self.invoices = results
        status_map = {1: "Draft", 2: "Validated", 3: "Ventilated", 4: "Cancelled"}

        for inv in results:
            inv_id = inv.get("id", 0)
            inv_num = inv.get("invoiceId", "")
            # Use partner.name (company name only) not fullName (which includes sequence prefix)
            partner_ref = inv.get("partner")
            if isinstance(partner_ref, dict):
                partner = partner_ref.get("name") or partner_ref.get("fullName", "")
            else:
                partner = inv.get("partner.name") or inv.get("partner.fullName", "")
            date = inv.get("invoiceDate", "") or ""
            # Axelor stores these keys present-but-None, so a .get(k, default)
            # default is ignored — use `or` to apply the fallback on None.
            total = inv.get("inTaxTotal") or "0"
            currency = (inv.get("currency.symbol")
                        or (inv.get("currency") or {}).get("symbol")
                        or "€")
            status_code = inv.get("statusSelect", 0)
            try:
                amount_remaining = Decimal(str(inv.get("amountRemaining") or 0))
            except (InvalidOperation, ValueError):
                amount_remaining = Decimal(0)
            if status_code == 3 and amount_remaining == 0:
                status = "Paid"
            else:
                status = status_map.get(status_code, "?")
            vat = inv.get("partnerTaxNbr") or inv.get("partner.taxNbr") or ""
            zone = detect_tax_zone(vat, self.rules).get("id", "?")

            self.store.append([inv_id, inv_num, partner, date, f"{currency}{total}", status, zone])

        self.status_label.set_text(f"{len(results)} invoice(s)")

    def on_selection_changed(self, selection):
        model, paths = selection.get_selected_rows()
        count = len(paths)
        self.generate_btn.set_sensitive(count > 0 and self.client is not None)

        # Check if any selected invoice has a generated PDF
        has_pdf = False
        if count > 0:
            for path in paths:
                rec_id = model[path][0]
                if rec_id in self.generated_files and os.path.exists(self.generated_files[rec_id]):
                    has_pdf = True
                    break
        self.open_btn.set_sensitive(has_pdf)

        if count > 0:
            self.info_label.set_text(f"{count} invoice(s) selected")
        else:
            self.info_label.set_text("Select invoices and click Generate")

    def on_generate(self, btn):
        selection = self.treeview.get_selection()
        model, paths = selection.get_selected_rows()
        if not paths:
            return

        output_dir = self.folder_entry.get_text().strip()
        if not output_dir:
            self.info_label.set_text("Set an output folder first")
            return

        os.makedirs(output_dir, exist_ok=True)
        invoice_ids = []
        for path in paths:
            row = model[path]
            invoice_ids.append((row[0], row[1], row[2]))  # id, invoiceId, partnerName

        self.generate_btn.set_sensitive(False)
        self.progress.set_visible(True)
        self.progress.set_fraction(0)
        total = len(invoice_ids)

        def do_generate():
            generated = []  # list of (rec_id, filepath_or_error)
            for i, (rec_id, inv_num, partner_name) in enumerate(invoice_ids):
                try:
                    GLib.idle_add(self.info_label.set_text, f"Generating {inv_num}...")
                    data = fetch_invoice_data(self.client, rec_id)
                    html = render_invoice_html(data, self.rules)
                    safe_partner = "".join(c for c in partner_name if c.isalnum() or c in " _-").strip().replace(" ", "_")
                    # Draft invoices have no invoiceId (Axelor assigns it at
                    # ventilation); fall back to the unique record id so two
                    # drafts for the same partner don't overwrite each other.
                    inv_label = inv_num or f"DRAFT{rec_id}"
                    filename = f"INVOICE_{inv_label}_{safe_partner}.pdf"
                    filepath = os.path.join(output_dir, filename)
                    HTML(string=html).write_pdf(filepath)
                    generated.append((rec_id, filepath))
                except Exception as e:
                    generated.append((rec_id, f"ERROR {inv_num}: {e}"))

                GLib.idle_add(self.progress.set_fraction, (i + 1) / total)

            GLib.idle_add(self._on_generate_done, generated)

        threading.Thread(target=do_generate, daemon=True).start()

    def _on_generate_done(self, results):
        self.generate_btn.set_sensitive(True)
        self.progress.set_visible(False)

        errors = []
        success = []
        for rec_id, path in results:
            if path.startswith("ERROR"):
                errors.append(path)
            else:
                success.append(path)
                self.generated_files[rec_id] = path

        if errors:
            self.info_label.set_text(f"{len(success)} generated, {len(errors)} failed")
        else:
            self.info_label.set_text(f"{len(success)} PDF(s) generated in {self.folder_entry.get_text()}")

        # Enable open button and auto-open if single invoice
        self.open_btn.set_sensitive(len(success) > 0)
        if len(success) == 1:
            self._open_file(success[0])

    def _open_file(self, filepath):
        """Open a file/folder with the system default application via GIO."""
        try:
            uri = Gio.File.new_for_path(filepath).get_uri()
            Gtk.show_uri(self, uri, 0)
        except Exception as e:
            self.info_label.set_text(f"Cannot open: {e}")

    def on_open_pdf(self, btn):
        """Open generated PDFs for selected invoices."""
        selection = self.treeview.get_selection()
        model, paths = selection.get_selected_rows()
        opened = 0
        for path in paths:
            rec_id = model[path][0]
            filepath = self.generated_files.get(rec_id)
            if filepath and os.path.exists(filepath):
                self._open_file(filepath)
                opened += 1
        if opened:
            self.info_label.set_text(f"Opened {opened} PDF(s)")
        else:
            self.info_label.set_text("No generated PDFs for selection — generate first")

    def on_open_folder(self, btn):
        """Open the output folder in the file manager."""
        folder = self.folder_entry.get_text().strip()
        if folder:
            os.makedirs(folder, exist_ok=True)
            self._open_file(folder)


def main():
    app = InvoiceApp()
    app.run(sys.argv)


if __name__ == "__main__":
    main()
