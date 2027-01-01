# Persistent formats and configuration

All persisted application settings live in `config.py`; on-disk data formats are owned by the modules listed below. Treat the owning modules as authoritative for schemas and loading/saving behavior.

## Configuration

`config.py` stores the application's persisted settings: user paths and defaults, export and inference presets, remote hosts, and window state/geometry. It is the central place for settings that must survive restarts.

## On-disk formats

| Format | Owner | Purpose |
|---|---|---|
| `qapyq_config.json` | `config.py` | Application settings, presets, host configuration, and window state |
| `<media>.json` + `<media>.txt` | `lib/captionfile.py` | Per-media caption/tag/prompt sidecars; the caption file module is the single read/write path |
| `qapyq_cascade.json` | `lib/cascade.py` | Per-folder cascade templates inherited by subfolders |
| Caption rules preset | `caption/caption_preset.py` | Saved caption rules, groups, wildcards, and conditionals |
| Mask macro | `lib/mask_macro.py` | Recorded mask operations for replay |
| Inference presets | `infer/model_settings.py` | Saved model presets per task family and backend; caption-based mask detection presets reference a Caption preset |
