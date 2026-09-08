"""
main.py — picaloco_agent: the minimal downloadable tool.

Five features, nothing else: configure the FileMaker connection, test both
ends, check what would sync, and sync. No websocket, no remote control, no
auth -- this is deliberately the smallest useful thing (see
filemaker_sync/devlog/worksheet.md Session 18 for why this exists and what
it's a first step toward).
"""
from __future__ import annotations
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
from target_config import TARGET, has_password


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Picaloco Agent")
        self.geometry("640x520")
        self.minsize(560, 420)

        self._busy = False
        self._build_ui()
        self._load_config_into_form()

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        pad = {"padx": 8, "pady": 6}

        config_frame = ttk.LabelFrame(self, text="FileMaker Connection", padding=8)
        config_frame.pack(fill="x", **pad)

        ttk.Label(config_frame, text="DSN:").grid(row=0, column=0, sticky="w")
        self.dsn_var = tk.StringVar()
        ttk.Entry(config_frame, textvariable=self.dsn_var, width=30).grid(row=0, column=1, sticky="w")

        ttk.Label(config_frame, text="User:").grid(row=1, column=0, sticky="w")
        self.user_var = tk.StringVar()
        ttk.Entry(config_frame, textvariable=self.user_var, width=30).grid(row=1, column=1, sticky="w")

        ttk.Label(config_frame, text="Password:").grid(row=2, column=0, sticky="w")
        self.pwd_var = tk.StringVar()
        ttk.Entry(config_frame, textvariable=self.pwd_var, width=30, show="*").grid(row=2, column=1, sticky="w")

        ttk.Button(config_frame, text="Save", command=self._save_config).grid(row=3, column=0, columnspan=2, pady=(6, 0))

        ttk.Separator(config_frame, orient="horizontal").grid(row=4, column=0, columnspan=2, sticky="ew", pady=8)

        ttk.Label(config_frame, text="FileMaker file (Database):").grid(row=5, column=0, sticky="w")
        self.database_var = tk.StringVar()
        ttk.Entry(config_frame, textvariable=self.database_var, width=30).grid(row=5, column=1, sticky="w")

        ttk.Button(config_frame, text="Create / Update ODBC DSN", command=self._setup_odbc).grid(
            row=6, column=0, columnspan=2, pady=(6, 0))
        self.odbc_status = ttk.Label(config_frame, text="Checking…")
        self.odbc_status.grid(row=7, column=0, columnspan=2, sticky="w", pady=(4, 0))

        test_frame = ttk.LabelFrame(self, text="Connections", padding=8)
        test_frame.pack(fill="x", **pad)

        ttk.Button(test_frame, text="Test FileMaker Connection", command=self._test_fmp).grid(row=0, column=0, sticky="w")
        self.fmp_status = ttk.Label(test_frame, text="Not tested")
        self.fmp_status.grid(row=0, column=1, sticky="w", padx=(10, 0))

        ttk.Button(test_frame, text="Test Supabase Connection", command=self._test_target).grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.target_status = ttk.Label(test_frame, text="Not tested")
        self.target_status.grid(row=1, column=1, sticky="w", padx=(10, 0), pady=(4, 0))

        if not has_password():
            warn = ttk.Label(test_frame, text="⚠ No target password baked into this build", foreground="#b45309")
            warn.grid(row=2, column=0, columnspan=2, sticky="w", pady=(4, 0))

        action_frame = ttk.LabelFrame(self, text="Sync", padding=8)
        action_frame.pack(fill="x", **pad)

        self.check_btn = ttk.Button(action_frame, text="Check Sync (dry run)", command=lambda: self._run_sync(dry_run=True))
        self.check_btn.grid(row=0, column=0, sticky="w")
        self.sync_btn = ttk.Button(action_frame, text="Sync", command=lambda: self._run_sync(dry_run=False))
        self.sync_btn.grid(row=0, column=1, sticky="w", padx=(10, 0))

        log_frame = ttk.LabelFrame(self, text="Output", padding=8)
        log_frame.pack(fill="both", expand=True, **pad)

        self.log_text = tk.Text(log_frame, height=12, state="disabled", wrap="word")
        self.log_text.pack(fill="both", expand=True)

    def _load_config_into_form(self):
        cfg = local_config.load()
        self.dsn_var.set(cfg["fmp_dsn"])
        self.user_var.set(cfg["fmp_user"])
        self.pwd_var.set(cfg["fmp_pwd"])
        self.database_var.set(cfg["fmp_database"])
        self._refresh_odbc_status()

    def _refresh_odbc_status(self):
        dsn = self.dsn_var.get().strip()
        try:
            existing = odbc_setup.get_dsn_config(dsn)
        except Exception as e:
            self.odbc_status.configure(text=f"Could not check ODBC registry: {e}", foreground="#b91c1c")
            return
        if existing is None:
            self.odbc_status.configure(
                text=f'No DSN named "{dsn}" found — click "Create / Update ODBC DSN" to set it up.',
                foreground="#b45309")
        else:
            self.odbc_status.configure(
                text=f'DSN "{dsn}" exists → Database={existing.get("Database", "?")}, '
                     f'Server={existing.get("Server", "?")}',
                foreground="#15803d")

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
        for b in (self.check_btn, self.sync_btn):
            b.configure(state=state)

    # -------------------------------------------------------------- config
    def _save_config(self):
        local_config.save(self.dsn_var.get().strip(), self.user_var.get().strip(),
                           self.pwd_var.get(), self.database_var.get().strip())
        messagebox.showinfo("Saved", "FileMaker connection details saved.")

    def _setup_odbc(self):
        dsn = self.dsn_var.get().strip()
        database = self.database_var.get().strip()
        if not dsn or not database:
            messagebox.showwarning("Missing details", "Enter both a DSN name and the FileMaker file name first.")
            return

        ok, msg = odbc_setup.create_or_update_dsn(dsn, database)
        if ok:
            local_config.save(dsn, self.user_var.get().strip(), self.pwd_var.get(), database)
            messagebox.showinfo("ODBC DSN ready", msg)
        else:
            messagebox.showerror("ODBC DSN setup failed", msg)
        self._refresh_odbc_status()

    # ---------------------------------------------------------- connections
    def _test_fmp(self):
        dsn, user, pwd = self.dsn_var.get().strip(), self.user_var.get().strip(), self.pwd_var.get()

        def worker():
            ok, msg = connections.test_filemaker(dsn, user, pwd)
            self.after(0, lambda: self.fmp_status.configure(
                text=("✓ " if ok else "✗ ") + msg, foreground=("#15803d" if ok else "#b91c1c")))

        threading.Thread(target=worker, daemon=True).start()
        self.fmp_status.configure(text="Testing…", foreground="black")

    def _test_target(self):
        def worker():
            ok, msg = connections.test_target()
            self.after(0, lambda: self.target_status.configure(
                text=("✓ " if ok else "✗ ") + msg, foreground=("#15803d" if ok else "#b91c1c")))

        threading.Thread(target=worker, daemon=True).start()
        self.target_status.configure(text="Testing…", foreground="black")

    # ---------------------------------------------------------------- sync
    def _run_sync(self, dry_run: bool):
        if self._busy:
            return
        if not local_config.is_configured():
            messagebox.showwarning("Not configured", "Set and save your FileMaker connection details first.")
            return
        if not has_password():
            messagebox.showerror("Not configured", "This build has no Supabase target password baked in — contact support.")
            return

        self._set_busy(True)
        self._log(f"--- {'Check Sync' if dry_run else 'Sync'} starting ---")

        def worker():
            try:
                code = sync_runner.run_sync(dry_run, on_line=self._log)
                self._log(f"--- finished (exit {code}) ---")
            except Exception as e:
                self._log(f"ERROR: {e}")
            finally:
                self.after(0, lambda: self._set_busy(False))

        threading.Thread(target=worker, daemon=True).start()


def main():
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
