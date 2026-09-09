"""tooltip.py — minimal hover-hint helper. Tkinter has no built-in tooltip
widget; this is the standard bind-on-Enter/Leave pattern, kept deliberately
small since it's the only thing this app needs it for."""
from __future__ import annotations
import tkinter as tk


class Tooltip:
    def __init__(self, widget: tk.Widget, text):
        """text may be a fixed string, or a zero-arg callable returning one
        -- evaluated fresh each time the tooltip is shown, for hints whose
        wording depends on something that can change (e.g. a field's
        current value)."""
        self.widget = widget
        self.text_source = text
        self._tip: tk.Toplevel | None = None
        widget.bind("<Enter>", self._show)
        widget.bind("<Leave>", self._hide)

    @property
    def text(self) -> str:
        return self.text_source() if callable(self.text_source) else self.text_source

    def _show(self, _event=None):
        if self._tip or not self.text:
            return
        x = self.widget.winfo_rootx() + 12
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
        self._tip = tk.Toplevel(self.widget)
        self._tip.wm_overrideredirect(True)
        self._tip.wm_geometry(f"+{x}+{y}")
        tk.Label(self._tip, text=self.text, background="#ffffe0", relief="solid",
                 borderwidth=1, wraplength=280, font=("Segoe UI", 9),
                 justify="left", padx=6, pady=4).pack()

    def _hide(self, _event=None):
        if self._tip:
            self._tip.destroy()
            self._tip = None
