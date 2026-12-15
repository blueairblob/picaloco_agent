# Picaloco Agent — modern UI (design)

Date: 2026-12-15 · Branch: `modern-ui` · Status: approved in conversation

## Intent and why

Volunteers download the agent from the picaloco website, which looks modern
(React 19, Tailwind 4, shadcn/ui, lucide icons, three colour themes). The
agent's Tkinter window feels dated next to it. The goal is **looks**: the
agent should feel like it came from the same place as the website. Nothing
about what the agent does should change.

## Goals

- Replace the Tkinter UI (`src/main.py`) with an HTML/React UI that uses the
  website's own colour tokens and component style.
- Sidebar layout (chosen from mockups, option C): Sync · Images ·
  Connections · Registration · About, with a theme menu.
- All three website themes, Light, Dark and Bespoke (RAT: cream, maroon,
  serif), plus System (follows the Windows light/dark setting), chosen from a
  menu. System is the default. The choice persists across launches.
- Every behaviour of today's agent is kept (see "Behaviour inventory").

## Non-goals

- No new features, no remote control, no websocket, no background service.
- No change to the Python backend's behaviour: `sync_runner.py`,
  `odbc_setup.py`, `connections.py`, `target_config.py`, `local_config.py`
  (except one added `theme` key), `workers/`, `vendor/scripts/`.
- Not a fix for the Norton false positive or code signing (still open,
  Session 22).

## Anti-goals (failure even if it works)

- A UI that looks modern but loses an existing safeguard: the FileMaker test
  running in its own process, Sync/Upload gated on registration, the Action
  area gated on all three connections, confirmations before Upload Images and
  Clear Cache, or a copyable connection-error dialog.
- A second runtime for volunteers to install (no Electron, no Node at run time).
- The agent's UI code depending on `picaloco_web` at build time, so a change
  there can break the agent.

## Constraints

- Windows only at run time. FileMaker ODBC needs native Windows.
- The frozen GUI exe is still built by PyInstaller `--onedir`. The vendored
  scripts still run through the bundled embeddable `runtime/python.exe`.
- Per-user, no-admin install (Inno Setup, `PrivilegesRequired=lowest`).
- Dev happens in WSL. The UI must be runnable and testable from WSL in a
  browser with a mocked backend. Real end-to-end runs happen on Windows.

## Approaches considered

| | Approach | Trade-off | Verdict |
|---|---|---|---|
| A | **pywebview + React UI**, Python stays the backend via the pywebview JS bridge | +few MB. Uses Edge WebView2, already on Win 10/11. Installer bootstraps it if missing | **Chosen** |
| B | Electron + React UI, Python sidecar | Same look. +~150 MB, two runtimes, Node↔Python IPC, two unsigned exes for AV to flag | Rejected: cost with no visible benefit |
| C | Native Python toolkit (PySide6 / CustomTkinter) | No reuse of site components; only approximates the look | Rejected: misses the goal |

Layout: mockups A (restyled tabs), B (one-screen dashboard) and C (sidebar)
were shown. **C was picked.** Theme: **all three, with a menu.**

## Design

### Architecture

```
PicalocoAgent.exe (PyInstaller --onedir)
  src/app.py            entry point: creates the pywebview window, serves ui/dist
  src/bridge.py         Api class exposed as window.pywebview.api (thin, testable)
  src/ (unchanged)      sync_runner, connections, odbc_setup, target_config, local_config…
  ui_dist/              built React app (Vite output), bundled as data
runtime/  vendor/  workers/   unchanged
```

- **`src/bridge.py`**: one `Api` class whose methods map 1:1 to today's
  actions. It holds no UI state beyond the three connection states and a busy
  flag. Long-running actions (`check_sync`, `sync`, `upload_images`,
  `clear_image_cache`, the tests, saving the key) start a background thread
  and return straight away. Progress goes to the UI through an injected
  `emit(event, payload)` callable. In production that is
  `window.evaluate_js("window.__agent.emit(...)")`. In tests and dev it is a
  recorder. Result summaries (`_summarize_result`,
  `_summarize_upload_result`) move here unchanged, as module functions.
- **`src/app.py`** replaces `main.py` as the entry point. It creates a window
  of about 900×600, min 760×520, titled "Picaloco Agent", backend `edgechromium`.
  It loads `ui_dist/index.html`, or `PICALOCO_UI_DEV_URL` when set for dev.
  Native dialogs (yes/no confirmations) are done in the UI, not with pywebview
  dialogs, so they match the theme.
- **`ui/`** is a standalone Vite + React + TypeScript + Tailwind 4 project. It
  **copies** the site's `:root` / `[data-theme]` tokens from
  `picaloco_web/src/index.css` and the shadcn components it needs, rather than
  importing from `picaloco_web`. `npm run build` outputs `ui/dist`, which
  `build_exe.py` bundles. lucide-react supplies the icons.
- **Dev mode**: `ui/src/lib/agent.ts` wraps `window.pywebview.api`. When it is
  absent (a plain browser in WSL), it falls back to an in-memory mock backend
  so the whole UI can be clicked through with `npm run dev`.

### Pages (sidebar order) — behaviour inventory

1. **Sync** (start page once set up)
   - Header status pill: all connected / problems (click opens Connection
     details) / not tested.
   - Buttons: **Check Sync** (always clickable when not busy), **Sync now**
     (disabled + tooltip "Registration key required…" when no key).
   - The whole Sync and Images action area is disabled, with the hint "Fix
     connection problems on the Connections page first", until FileMaker,
     ODBC and Supabase are all ✓. This matches today's disabled Action tab.
   - Busy: buttons disabled, indeterminate progress bar, status line
     "Running Sync…"; finish shows ✓/✗ summary text (same strings as today).
   - Live log panel (monospace, auto-scroll), shared with Images. "Debug
     (verbose image-export progress)" toggle with today's tooltip text.
2. **Images**
   - **Upload Images**: gated on `has_storage_access()` and registration.
     Confirm dialog with today's text. Same live log and summary.
   - **Open Export Folder** (`os.startfile`).
   - **Clear Local Image Cache**: shows count and MB first; "Nothing cached"
     if empty; confirm dialog with today's text; "Freed N MB".
3. **Connections**
   - FileMaker fields: Database Name, User, Password (masked), DSN, each with
     today's hint text as a help tooltip. **Save** shows a toast "FileMaker
     connection details saved."
   - Connection chain: FileMaker Pro — ODBC — Supabase, each with a status
     icon (? / ✓ / ✗) and a Test button. **Create / Update ODBC DSN** (warns if
     Database Name is empty), **Refresh All**.
   - Overall status line, which opens **Connection details**: selectable text
     plus **Copy to clipboard**.
   - The FileMaker test tooltip reads: Make sure FileMaker Pro has "<db>" open.
4. **Registration**
   - Key field, **Save Key**, then status "Checking key…" → "✓ Key accepted" /
     "⚠ <detail>" / "Key cleared"; "A key is already saved for this install"
     when one exists. Today's hint text.
5. **About**
   - Name, version (`src/version.py`), the one-line description.

**Sidebar footer**: theme menu (System · Light · Dark · Bespoke) applies
`data-theme` on `<html>` immediately and persists via `bridge.set_theme()`
into `config.json`'s new `theme` key (default `"system"`). It uses
`local_config`, not `localStorage`, because the WebView's storage location
can be wiped and isn't the app's config.

**First run**: if no registration key and no saved FileMaker database, the app
opens on Connections, and Registration shows a "needed" dot in the sidebar.
Otherwise it opens on Sync. On launch it runs the ODBC check, as today.

**Sidebar badges**: Connections shows ✓ / ✗ / ? from the three states (today's
Config tab glyph). Sync shows a spinner while busy (today's ⏳).

### Packaging

- `build_exe.py`: run `npm ci && npm run build` in `ui/` (or fail with a clear
  message if `ui/dist` is missing). Freeze `src/app.py` with
  `--add-data ui/dist;ui_dist` and the hidden imports pywebview needs on
  Windows (`webview`, `clr_loader`, `pythonnet`). Everything else as today.
- `requirements.txt`: add `pywebview`.
- `installer.iss`: bundle Microsoft's Evergreen WebView2 bootstrapper. Run it
  silently, per-user, only when WebView2 is not detected (registry check
  under `HKCU`/`HKLM` `...\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}`).
- Version bump to `0.3.0` (`src/version.py` and `installer.iss`).

## Left to the builder

- Exact component breakdown and file layout inside `ui/src/`.
- Spacing and type scale details, beyond matching the site's tokens and the
  approved mockups (`.superpowers/brainstorm/*/content/layout.html`,
  `theme.html`; not committed).
- Whether `main.py` is deleted or kept as a fallback for one release. Default:
  delete it, since git keeps history.
- Test split: pytest for `bridge.py` (pure Python, mocks for `sync_runner`
  and others, runs in WSL); vitest + Testing Library for UI gating logic.
  Final check: a manual run on Windows against real FileMaker and Supabase.
