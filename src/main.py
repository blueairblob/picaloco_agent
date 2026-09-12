"""
main.py — picaloco_agent: the minimal downloadable tool.

Five features, nothing else: configure the FileMaker connection, set up the
ODBC DSN, test both ends, check what would sync, and sync. No websocket, no
remote control, no auth -- this is deliberately the smallest useful thing
(see filemaker_sync/devlog/worksheet.md Session 18 for why this exists).

Two tabs: Config (connection setup + both tests) and Action (Check Sync /
Sync + collapsible output log) -- each tab's own label carries a small
status glyph, same idea as filemaker_sync's own tkinter GUI's tabbed layout.
"""
from __future__ import annotations
import json
import os
import re
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk, messagebox

sys.path.insert(0, str(Path(__file__).resolve().parent))

import local_config
import connections
import sync_runner
import odbc_setup
import target_config
from local_config import DSN_NAME
from target_config import has_storage_access
from tooltip import Tooltip
from version import __version__

OK, WARN, BAD, UNKNOWN = "✓", "⚠", "✗", "?"
GREEN, AMBER, RED, GREY = "#15803d", "#b45309", "#b91c1c", "#666666"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Picaloco Agent")
        self.geometry("580x430")
        self.minsize(560, 400)

        style = ttk.Style(self)
        style.configure("TNotebook.Tab", padding=(14, 3))

        self._busy = False
        self._fmp_state = (None, "Not tested")     # (ok: bool|None, detail: str)
        self._odbc_state = (None, "Not checked")
        self._target_state = (None, "Not tested")

        self._build_menu()
        self._build_ui()
        self._load_config_into_form()
        self._refresh_odbc_status()
        self._refresh_registration_gate()

    # ------------------------------------------------------------ menu bar
    def _build_menu(self):
        menubar = tk.Menu(self)
        self.config(menu=menubar)
        tools_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Tools", menu=tools_menu)
        tools_menu.add_command(label="Open Export Folder", command=self._open_export_folder)
        tools_menu.add_command(label="Clear Local Image Cache...", command=self._clear_image_cache)
        help_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Help", menu=help_menu)
        help_menu.add_command(label="Registration...", command=self._show_registration_dialog)
        help_menu.add_separator()
        help_menu.add_command(label="About", command=self._show_about)

    def _show_registration_dialog(self):
        dlg = tk.Toplevel(self)
        dlg.title("Registration")
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.grab_set()

        frame = ttk.Frame(dlg, padding=12)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="Registration Key:").grid(row=0, column=0, sticky="w", padx=(0, 8))
        entry = ttk.Entry(frame, textvariable=self.registration_key_var, width=40)
        entry.grid(row=0, column=1, sticky="w")

        status = ttk.Label(frame, text="", foreground=AMBER, wraplength=340, justify="left")
        status.grid(row=1, column=0, columnspan=2, sticky="w", pady=(8, 0))

        hint = ("The registration key you were given for this install -- unlocks the "
                "Supabase/oci connection needed for Sync and Upload Images. Ask whoever "
                "set this up if you don't have one.")
        ttk.Label(frame, text=hint, wraplength=340, foreground=GREY, justify="left").grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(8, 0))

        btn_row = ttk.Frame(frame)
        btn_row.grid(row=3, column=0, columnspan=2, pady=(12, 0))
        ttk.Button(btn_row, text="Save Key",
                   command=lambda: self._save_registration_key(status)).pack(side="left", padx=(0, 6))
        ttk.Button(btn_row, text="Close", command=dlg.destroy).pack(side="left")

        if target_config.has_credential_source():
            status.configure(text="A key is already saved for this install.", foreground=GREY)
        entry.focus_set()

    def _open_export_folder(self):
        # Where the image cache AND any rejects_*.xlsx report land --
        # same folder sync_runner.py already writes both to.
        folder = local_config.config_dir() / "export"
        folder.mkdir(parents=True, exist_ok=True)
        try:
            os.startfile(folder)  # Windows-only, same as this whole app
        except Exception as e:
            messagebox.showerror("Open Export Folder", f"Couldn't open {folder}: {e}")

    def _clear_image_cache(self):
        count, total_bytes = sync_runner.image_cache_stats()
        if count == 0:
            messagebox.showinfo("Clear Local Image Cache", "Nothing cached locally right now.")
            return
        mb = total_bytes / (1024 * 1024)
        if not messagebox.askyesno(
            "Clear Local Image Cache",
            f"This deletes {count} locally-cached image file(s) ({mb:.0f} MB) from this "
            f"computer only -- oci's Storage is unaffected, nothing already uploaded is lost.\n\n"
            f"The next Sync or Upload Images will simply re-pull whatever it needs from "
            f"FileMaker Pro again (a routine Sync's own delta is small; a full Upload Images "
            f"backfill re-walks the whole archive over ODBC, same as any other cold-cache run).\n\n"
            f"Clear it now?",
        ):
            return

        def worker():
            try:
                sync_runner.clear_image_cache()
                self.after(0, lambda: messagebox.showinfo(
                    "Clear Local Image Cache", f"Freed {mb:.0f} MB."))
            except Exception as e:
                self.after(0, lambda: messagebox.showerror("Clear Local Image Cache", f"Failed: {e}"))

        threading.Thread(target=worker, daemon=True).start()

    def _show_about(self):
        messagebox.showinfo(
            "About Picaloco Agent",
            f"Picaloco Agent\nVersion {__version__}\n\n"
            "A minimal sync tool for the RAT FileMaker Pro desktop.\n"
            "Configure, test, check, and sync -- nothing else.",
        )

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=6, pady=6)

        self.config_tab = ttk.Frame(self.notebook, padding=8)
        self.action_tab = ttk.Frame(self.notebook, padding=8)
        self.notebook.add(self.config_tab, text="Config")
        self.notebook.add(self.action_tab, text="Action")

        self._build_config_tab(self.config_tab)
        self._build_action_tab(self.action_tab)

        self._action_tooltip = None
        self.notebook.bind("<Motion>", self._on_notebook_motion)
        self.notebook.bind("<Leave>", lambda e: self._hide_action_tooltip())

        self._refresh_tab_labels()
        self._update_action_tab_state()

    def _on_notebook_motion(self, event):
        try:
            idx = self.notebook.index(f"@{event.x},{event.y}")
        except tk.TclError:
            idx = None
        action_idx = self.notebook.index(self.action_tab)
        disabled = str(self.notebook.tab(self.action_tab, "state")) == "disabled"
        if idx == action_idx and disabled:
            self._show_action_tooltip(event)
        else:
            self._hide_action_tooltip()

    def _show_action_tooltip(self, event):
        if self._action_tooltip:
            return
        x = self.notebook.winfo_rootx() + event.x + 12
        y = self.notebook.winfo_rooty() + event.y + 18
        tip = tk.Toplevel(self)
        tip.wm_overrideredirect(True)
        tip.wm_geometry(f"+{x}+{y}")
        tk.Label(tip, text="Fix connection problems on the Config tab first.",
                 background="#ffffe0", relief="solid", borderwidth=1,
                 font=("Segoe UI", 9), padx=6, pady=4).pack()
        self._action_tooltip = tip

    def _hide_action_tooltip(self):
        if self._action_tooltip:
            self._action_tooltip.destroy()
            self._action_tooltip = None

    def _update_action_tab_state(self):
        all_ok = all(s[0] is True for s in
                     (self._fmp_state, self._odbc_state, self._target_state))
        self.notebook.tab(self.action_tab, state=("normal" if all_ok else "disabled"))

    # --------------------------------------------------------- config tab
    def _build_config_tab(self, parent):
        details = ttk.LabelFrame(parent, text="FileMaker Pro Details", padding=8)
        details.pack(fill="x")

        def field(row, label, var, hint, show=None):
            ttk.Label(details, text=label).grid(row=row, column=0, sticky="w", pady=2, padx=(0, 14))
            entry = ttk.Entry(details, textvariable=var, width=26, show=show or "")
            entry.grid(row=row, column=1, sticky="w", pady=2)
            info = ttk.Label(details, text="ⓘ", foreground="#2563eb", cursor="question_arrow")
            info.grid(row=row, column=2, sticky="w", padx=(4, 0))
            Tooltip(info, hint)
            Tooltip(entry, hint)
            return entry

        self.database_var = tk.StringVar()
        self.user_var = tk.StringVar()
        self.pwd_var = tk.StringVar()
        self.dsn_var = tk.StringVar()

        field(0, "Database Name:", self.database_var,
              "This is the name of the FileMaker Database you want to import.")
        field(1, "User:", self.user_var,
              "The name of a FileMaker Pro user who has admin access. "
              "You may need to create one.")
        field(2, "Password:", self.pwd_var,
              "The user's FileMaker Pro password, if assigned.", show="*")
        field(3, "DSN:", self.dsn_var,
              "This is the name of the ODBC connector.")

        ttk.Button(details, text="Save", command=self._save_config).grid(
            row=4, column=0, columnspan=3, pady=(8, 0))

        # Registration key lives in its own Help -> Registration... dialog, not here --
        # it's a one-time, set-and-forget value, not something that needs permanent
        # screen real estate on the tab the admin looks at every time.
        self.registration_key_var = tk.StringVar()

        ttk.Separator(parent, orient="horizontal").pack(fill="x", pady=8)

        test_frame = ttk.LabelFrame(parent, text="Test Connections", padding=8)
        test_frame.pack(fill="x")

        header = ttk.Frame(test_frame)
        header.pack(fill="x")
        ttk.Button(header, text="⟳ Refresh All", command=self._refresh_all).pack(side="right")

        chain = ttk.Frame(test_frame)
        chain.pack(pady=(4, 0))

        odbc_col = ttk.Frame(chain)
        odbc_col.grid(row=0, column=2)
        ttk.Button(odbc_col, text="Create / Update\nODBC DSN", command=self._setup_odbc,
                   width=16).pack()

        self.fmp_node, self.fmp_icon = self._make_node(
            chain, "FileMaker Pro", self._test_fmp, col=0)
        Tooltip(self.fmp_node, lambda: (
            f'Make sure FileMaker Pro has "{self.database_var.get().strip() or "your database"}" '
            f"open before testing."))
        ttk.Label(chain, text="－－－－", foreground=GREY).grid(row=1, column=1, padx=4)
        self.odbc_node, self.odbc_icon = self._make_node(
            chain, "ODBC", self._refresh_odbc_status, col=2)
        ttk.Label(chain, text="－－－－", foreground=GREY).grid(row=1, column=3, padx=4)
        self.target_node, self.target_icon = self._make_node(
            chain, "Supabase", self._test_target, col=4)

        self.overall_status = ttk.Label(test_frame, text="", cursor="hand2")
        self.overall_status.pack(pady=(8, 0))
        self.overall_status.bind("<Button-1>", lambda e: self._show_status_details())

    def _make_node(self, parent, label, command, col):
        btn = ttk.Button(parent, text=label, command=command, width=14)
        btn.grid(row=1, column=col)
        icon = ttk.Label(parent, text=UNKNOWN, foreground=GREY, font=("Segoe UI", 11, "bold"))
        icon.grid(row=2, column=col, pady=(2, 0))
        return btn, icon

    def _refresh_all(self):
        self._test_fmp()
        self._refresh_odbc_status()
        self._test_target()

    def _load_config_into_form(self):
        cfg = local_config.load()
        self.database_var.set(cfg["fmp_database"])
        self.user_var.set(cfg["fmp_user"])
        self.pwd_var.set(cfg["fmp_pwd"])
        self.dsn_var.set(cfg["fmp_dsn"] or DSN_NAME)
        self.registration_key_var.set(cfg.get("registration_key", ""))

    def _refresh_registration_gate(self):
        """Sync, no network call -- see target_config.has_credential_source()'s
        own docstring for why this is a hint (something IS configured), not a
        real validity check (a saved-but-revoked key still passes this). Real
        validation happens when Sync/Upload Images/Test Supabase Connection
        actually run, via ensure_password(). Enables/disables Sync and Upload
        Images specifically -- Check Sync is left clickable even when
        unregistered, since it's read-only and will just fail informatively,
        same as any other precondition this app doesn't preemptively block."""
        state = "normal" if target_config.has_credential_source() else "disabled"
        self.sync_btn.configure(state=state)
        self.upload_btn.configure(state=state)

    def _registration_required_hint(self):
        if target_config.has_credential_source():
            return ""
        return "Registration key required -- set one via Help → Registration..."

    def _save_registration_key(self, status_label: ttk.Label):
        key = self.registration_key_var.get().strip()
        local_config.save_registration_key(key)
        self._refresh_registration_gate()
        if not key:
            status_label.configure(text="Key cleared.", foreground=GREY)
            return
        status_label.configure(text="Checking key...", foreground=GREY)

        def worker():
            ok, detail = target_config.ensure_password(force=True)

            def update():
                if ok:
                    status_label.configure(text="✓ Key accepted.", foreground=GREEN)
                else:
                    status_label.configure(text=f"⚠ {detail}", foreground=RED)
                self._refresh_registration_gate()
            self.after(0, update)

        threading.Thread(target=worker, daemon=True).start()

    # --------------------------------------------------------- action tab
    def _build_action_tab(self, parent):
        actions = ttk.LabelFrame(parent, text="Actions", padding=8)
        actions.pack(fill="x")

        btn_row = ttk.Frame(actions)
        btn_row.pack(pady=4)
        self.check_btn = ttk.Button(btn_row, text="Check Sync", width=18,
                                     command=lambda: self._run_sync(dry_run=True))
        self.check_btn.grid(row=0, column=0, padx=8)
        self.sync_btn = ttk.Button(btn_row, text="Sync", width=18,
                                    command=lambda: self._run_sync(dry_run=False))
        self.sync_btn.grid(row=0, column=1, padx=8)
        self.upload_btn = ttk.Button(btn_row, text="Upload Images", width=18,
                                      command=self._run_upload_images)
        self.upload_btn.grid(row=0, column=2, padx=8)
        Tooltip(self.sync_btn, self._registration_required_hint)
        Tooltip(self.upload_btn, lambda: (
            self._registration_required_hint()
            or "Checks what's actually missing from storage (a quick database "
               "check, not a full FileMaker scan), then pulls and uploads only "
               "those photos. Run Sync first so the catalog itself is up to "
               "date.\n\nUsually fast -- only slow the first time, or after a "
               "large backlog builds up."))
        self._action_buttons = (self.check_btn, self.sync_btn, self.upload_btn)

        self.action_status = ttk.Label(actions, text="Idle", foreground=GREY)
        self.action_status.pack(pady=(6, 0))

        self.progress = ttk.Progressbar(actions, mode="indeterminate")
        # not packed yet -- only shown while a sync is actually running.

        ttk.Separator(parent, orient="horizontal").pack(fill="x", pady=8)

        log_frame = ttk.LabelFrame(parent, text="Output", padding=6)
        log_frame.pack(fill="both", expand=True)
        self.debug_var = tk.BooleanVar(value=False)
        debug_check = ttk.Checkbutton(log_frame, text="Debug (verbose image-export progress)",
                                       variable=self.debug_var)
        debug_check.pack(anchor="w")
        Tooltip(debug_check, "Off by default because it floods this log -- a full sync's own "
                              "image step, and especially Upload Images' full-catalog pass, "
                              "logs a progress update every few rows. Turn on only when you "
                              "need to see that detail.")
        self.log_text = tk.Text(log_frame, state="disabled", wrap="word")
        self.log_text.pack(fill="both", expand=True)

    # ------------------------------------------------------------- helpers
    def _log(self, line: str):
        def _write():
            self.log_text.configure(state="normal")
            self.log_text.insert("end", line + "\n")
            self.log_text.see("end")
            self.log_text.configure(state="disabled")
        self.after(0, _write)

    def _set_busy(self, busy: bool):
        self._busy = busy
        state = "disabled" if busy else "normal"
        for b in self._action_buttons:
            b.configure(state=state)
        if not busy:
            # The blanket "normal" above would otherwise re-enable Sync/Upload
            # Images even when unregistered -- re-apply the real gate on top.
            self._refresh_registration_gate()
        self._refresh_tab_labels()

    def _refresh_tab_labels(self):
        states = [self._fmp_state[0], self._odbc_state[0], self._target_state[0]]
        if any(s is False for s in states):
            config_icon = BAD
        elif all(s is True for s in states):
            config_icon = OK
        else:
            config_icon = UNKNOWN
        self.notebook.tab(self.config_tab, text=f"Config {config_icon}")

        action_icon = "⏳" if self._busy else "💡"
        self.notebook.tab(self.action_tab, text=f"Action {action_icon}")

    def _refresh_overall_status(self):
        states = {"FileMaker Pro": self._fmp_state, "ODBC": self._odbc_state,
                  "Supabase": self._target_state}
        if all(s[0] is True for s in states.values()):
            self.overall_status.configure(text="✓ All OK!", foreground=GREEN)
        elif any(s[0] is False for s in states.values()):
            self.overall_status.configure(
                text="⚠ There were some problems -- click here for more info", foreground=AMBER)
        else:
            self.overall_status.configure(text="Not all connections tested yet.", foreground=GREY)
        self._refresh_tab_labels()
        self._update_action_tab_state()

    def _show_status_details(self):
        # A plain messagebox.showinfo() renders its text as a static, non-selectable
        # label on some Tk builds -- no way to copy a real error message out (confirmed
        # live, 2026-09-12: relaying a raw psycopg2 error by hand was the only option).
        # A real Text widget + an explicit Copy button guarantees it works regardless
        # of whether text-selection-on-a-disabled-widget behaves on this platform.
        lines = []
        for name, (ok, detail) in (("FileMaker Pro", self._fmp_state),
                                    ("ODBC", self._odbc_state),
                                    ("Supabase", self._target_state)):
            glyph = OK if ok is True else BAD if ok is False else UNKNOWN
            lines.append(f"{glyph} {name}: {detail}")
        text = "\n\n".join(lines)

        dlg = tk.Toplevel(self)
        dlg.title("Connection details")
        dlg.transient(self)
        dlg.grab_set()

        frame = ttk.Frame(dlg, padding=12)
        frame.pack(fill="both", expand=True)

        body = tk.Text(frame, width=64, height=8, wrap="word")
        body.insert("1.0", text)
        body.configure(state="disabled")
        body.pack(fill="both", expand=True)

        def copy_all():
            self.clipboard_clear()
            self.clipboard_append(text)

        btn_row = ttk.Frame(frame)
        btn_row.pack(fill="x", pady=(8, 0))
        ttk.Button(btn_row, text="Copy to Clipboard", command=copy_all).pack(side="left")
        ttk.Button(btn_row, text="Close", command=dlg.destroy).pack(side="right")

    # -------------------------------------------------------------- config
    def _save_config(self):
        dsn = self.dsn_var.get().strip() or DSN_NAME
        local_config.save(dsn, self.user_var.get().strip(),
                           self.pwd_var.get(), self.database_var.get().strip())
        messagebox.showinfo("Saved", "FileMaker connection details saved.")

    def _setup_odbc(self):
        dsn = self.dsn_var.get().strip() or DSN_NAME
        database = self.database_var.get().strip()
        if not database:
            messagebox.showwarning("Missing details", "Enter the FileMaker Database Name first.")
            return

        ok, msg = odbc_setup.create_or_update_dsn(dsn, database)
        if ok:
            local_config.save(dsn, self.user_var.get().strip(), self.pwd_var.get(), database)
            messagebox.showinfo("ODBC DSN ready", msg)
        else:
            messagebox.showerror("ODBC DSN setup failed", msg)
        self._refresh_odbc_status()

    def _refresh_odbc_status(self):
        dsn = self.dsn_var.get().strip() or DSN_NAME
        try:
            existing = odbc_setup.get_dsn_config(dsn)
        except Exception as e:
            self._odbc_state = (False, f"Could not check ODBC registry: {e}")
        else:
            if existing is None:
                self._odbc_state = (False, f'No DSN named "{dsn}" found -- '
                                            f'use "Create / Update ODBC DSN".')
            else:
                self._odbc_state = (True, f'DSN "{dsn}" -> '
                                           f'Database={existing.get("Database", "?")}, '
                                           f'Server={existing.get("Server", "?")}')
        ok, detail = self._odbc_state
        self.odbc_icon.configure(text=(OK if ok else BAD), foreground=(GREEN if ok else RED))
        self._refresh_overall_status()

    # ---------------------------------------------------------- connections
    def _test_fmp(self):
        dsn = self.dsn_var.get().strip() or DSN_NAME
        user, pwd = self.user_var.get().strip(), self.pwd_var.get()
        self.fmp_icon.configure(text=UNKNOWN, foreground=GREY)

        def worker():
            ok, msg = connections.test_filemaker(dsn, user, pwd)
            self._fmp_state = (ok, msg)

            def update():
                self.fmp_icon.configure(text=(OK if ok else BAD),
                                         foreground=(GREEN if ok else RED))
                self._refresh_overall_status()
            self.after(0, update)

        threading.Thread(target=worker, daemon=True).start()

    def _test_target(self):
        self.target_icon.configure(text=UNKNOWN, foreground=GREY)

        def worker():
            ok, msg = connections.test_target()
            self._target_state = (ok, msg)

            def update():
                self.target_icon.configure(text=(OK if ok else BAD),
                                            foreground=(GREEN if ok else RED))
                self._refresh_overall_status()
            self.after(0, update)

        threading.Thread(target=worker, daemon=True).start()

    # ---------------------------------------------------------------- sync
    def _run_sync(self, dry_run: bool):
        label = "Check Sync" if dry_run else "Sync"
        debug = self.debug_var.get()
        self._run_action(label, lambda on_line: sync_runner.run_sync(dry_run, on_line=on_line, debug=debug),
                          summarize=self._summarize_result)

    def _run_upload_images(self):
        if not has_storage_access():
            messagebox.showerror(
                "Not configured",
                "No registration key set and this build has no Storage access baked in — "
                "set a registration key via Help → Registration...")
            return
        if not messagebox.askyesno(
            "Upload Images",
            "Checks what's actually missing from storage first (a quick database check), "
            "then pulls and uploads only those. Usually fast -- only slow if there's a "
            "real backlog (e.g. the very first run, or after clearing the local cache).\n\n"
            "Start now?",
        ):
            return
        debug = self.debug_var.get()
        self._run_action("Upload Images", lambda on_line: sync_runner.run_upload_images(on_line=on_line, debug=debug),
                          summarize=self._summarize_upload_result)

    def _run_action(self, label: str, run_fn, summarize=None):
        """Shared plumbing for every long-running Action button: busy-state,
        progress bar, status line, live log, and a friendly finish message.
        summarize (if given) receives the full list of captured output
        lines and returns the text to show on success."""
        if self._busy:
            return
        if not local_config.is_configured() or not self.database_var.get().strip():
            messagebox.showwarning("Not configured", "Set and save your FileMaker details first.")
            return

        self._set_busy(True)
        self.progress.pack(fill="x", pady=(6, 0))
        self.progress.start(12)
        self.action_status.configure(text=f"⏳ Running {label}...", foreground=GREY)
        self._log(f"--- {label} starting ---")

        lines: list[str] = []

        def capture(line):
            self._log(line)
            lines.append(line)

        def worker():
            try:
                # Resolving the target password can mean a network call now
                # (the activation gate) -- do it here, off the GUI thread,
                # not as a synchronous pre-flight check before this thread
                # even starts.
                ok, detail = target_config.ensure_password()
                if not ok:
                    self._log(f"ERROR: {detail}")
                    self.after(0, lambda: self.action_status.configure(
                        text=f"✗ {label} failed — {detail}", foreground=RED))
                    return
                code = run_fn(capture)
                self._log(f"--- finished (exit {code}) ---")
                if code == 0:
                    msg = summarize(lines) if summarize else "Finished"
                    self.after(0, lambda: self.action_status.configure(text=f"✓ {msg}", foreground=GREEN))
                else:
                    self.after(0, lambda: self.action_status.configure(
                        text=f"✗ {label} failed (exit {code}) — see Output below", foreground=RED))
            except Exception as e:
                self._log(f"ERROR: {e}")
                self.after(0, lambda: self.action_status.configure(
                    text=f"✗ {label} failed — see Output below", foreground=RED))
            finally:
                self.after(0, self._finish_sync_ui)

        threading.Thread(target=worker, daemon=True).start()

    def _finish_sync_ui(self):
        self._set_busy(False)
        self.progress.stop()
        self.progress.pack_forget()

    @staticmethod
    def _summarize_result(lines: list[str]) -> str:
        summary = {}
        for line in reversed(lines):
            try:
                summary = json.loads(line)
                break
            except (ValueError, TypeError):
                continue
        if not summary:
            return "Finished"
        repaired = summary.get("repaired", 0)
        repaired_note = f", {repaired} repaired (missing from target)" if repaired else ""
        # Checked every run now, independent of the catalog delta -- a record
        # can be stable in rat.catalog while its photo has never uploaded
        # (e.g. a permanently-quarantined InvalidKey image_no), and this is
        # the only place left that would still notice and report it.
        missing_images = summary.get("missing_images", 0)
        images_note = f", {missing_images} image(s) missing from Storage" if missing_images else ""
        if summary.get("dry_run"):
            delta = summary.get("delta", 0)
            if not delta and not missing_images:
                return "Check complete — up to date, nothing to sync"
            return f"Check complete — {delta} row(s) would sync{repaired_note}{images_note}"
        verified = summary.get("verified")
        if verified is not None:
            real_changes = summary.get("real_changes", 0)
            rejected = summary.get("rejected", 0)
            rejected_note = (f" — {rejected} rejected, see the rejects report in the export folder"
                              if rejected else "")
            if not verified and not rejected and not missing_images:
                return "Finished — up to date, nothing to sync"
            return f"Finished — {verified} row(s) synced ({real_changes} real change(s){repaired_note}){images_note}{rejected_note}"
        return "Finished"

    @staticmethod
    def _summarize_upload_result(lines: list[str]) -> str:
        # sync_runner.run_upload_images() logs this directly and returns early
        # (exit 0) when step 1's Postgres/Storage diff finds nothing missing --
        # the common case, and now the fast path instead of a multi-hour no-op.
        for line in reversed(lines):
            if "Nothing missing from oci Storage" in line:
                return "Finished — up to date, nothing to upload"

        # Otherwise, upload_images_oci.py's own final line from step 3, e.g.
        # "Done. uploaded=3 skipped(existing)=0 known_invalid_key=46 failed=0"
        # known_invalid_key is a known, permanent data-quality issue (a handful of
        # image_nos with a character Supabase Storage rejects, see
        # filemaker_sync/devlog/worksheet.md Session 16) -- it always reproduces
        # the same way and is deliberately NOT counted as a failure, so it
        # doesn't read as "something's wrong" on an otherwise-healthy run.
        pattern = re.compile(r"uploaded=(\d+)\s+skipped\(existing\)=(\d+)\s+known_invalid_key=(\d+)\s+failed=(\d+)")
        for line in reversed(lines):
            m = pattern.search(line)
            if m:
                uploaded, skipped, known_invalid, failed = m.groups()
                if failed != "0":
                    return f"Finished with problems — {uploaded} uploaded, {failed} failed"
                suffix = (f" ({known_invalid} known data issue(s) skipped, not new — "
                          f"see the report in the export folder)" if known_invalid != "0" else "")
                if uploaded == "0":
                    return f"Finished — no new images to upload{suffix}"
                return f"Finished — {uploaded} image(s) uploaded{suffix}"
        return "Finished"


def main():
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
