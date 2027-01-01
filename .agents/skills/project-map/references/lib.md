# lib/

Shared framework-agnostic and Qt utilities used across multiple windows. The two main spines are the file/selection model and the template/expression language.

- **`filelist.py`** — the file list model: loaded files, current file, selection, display order, per-file data, listener subscriptions, and abortable folder scanning. This is the single source of truth for loaded files.
- **`captionfile.py`** — per-media caption sidecars: the caption/tag/prompt document model and the single read/write path shared by the Caption window, Gallery, Batch, and CLI.
- **`cascade.py`** — headless cascading-update engine for templates inherited through the folder hierarchy; the GUI integration lives in `caption/`.
- **`template_parser.py`** — the template and expression language used by prompts, cascade templates, export paths, and the caption rules bridge. Template functions/arguments are mirrored in `ui/autocomplete.py` (see `ui.md`); keep them in sync.
- **`mask_macro.py`**, **`mask_macro_vis.py`** — mask macro format, replay and inference-aware execution, and macro visualization.
- **`qtlib.py`** — shared widget toolbox and image/UI conversion helpers.
- **`colorlib.py`** — theme-aware color globals and color helpers for groups, bubbles, and text highlighting.
- **`imagerw.py`**, **`videorw.py`** — image and video loading, metadata, frame extraction, thumbnails, and video export.
- **`metadata_reader/`** — extracts generation prompts embedded in image/video metadata across common generative tools and container formats; used by the Caption window's List tab.
- **`csv.py`** — header-based CSV loader abstractions (tag implications, autocomplete sources).
- **`threadlib.py`**, **`util.py`** — shared concurrency primitives and general utilities.
