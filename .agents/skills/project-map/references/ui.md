# ui/

Main window, tabs, image/video view, and shared UI infrastructure.

UI code relies heavily on `lib/qtlib.py`. It is large: inspect its symbols with Serena instead of reading it as text. Reuse existing shared widgets, or add new ones there. Use `lib/colorlib.py` for theme-aware color helpers.

- **`main_window.py`** — main window shell: tab host, menu and toolbar, auxiliary-window toggles, fullscreen, and quit handling.
- **`tab.py`** — per-tab state and layout: owns the tab's file list, media view, status bar, tool instances, and cached auxiliary-window content. The tab is the unit of state.
- **`imgview.py`** — media viewport: arbitrates input between the active tool and the media item, swaps media items on file changes, and defines the media-item contract.
- **`zoompan_view.py`** — centered zoom/pan view and two-scene overlay rendering (scaling media plus unscaled UI chrome).
- **`video_player.py`** — video items and playback UI: seek bar, keyframes, volume, thumbnails, and frame extraction.
- **`dropview.py`** — drag-and-drop zones shown while files hover over the view.
- **`aux_window.py`** — auxiliary window shell: geometry persistence and binding to the current tab's content.
- **`export_settings.py`** — shared image export pipeline: path templates, formats and quality, scaling presets, anti-aliasing, and export tasks reused by Crop and Scale.
- **`size_preset.py`** — reusable target-size presets and selector widget.
- **`autocomplete.py`** — autocomplete sources, matching, popup, and template-aware text editor base.
- **`edit_table.py`**, **`flow_layout.py`**, **`effect.py`** — generic editable table, flow/tag-bubble widgets, and export confirmation effect.
