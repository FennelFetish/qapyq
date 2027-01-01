# tools/

Image-viewer tools integrated into the main window toolbar.
Tools receive input through hooks, never by installing event filters.

- **`tool.py`** — the tool lifecycle and input contract, plus media events.
- **`view.py`** — `ViewTool`: viewport↔image coordinate mapping and default navigation, status info, and drop behavior. New tools should subclass `ViewTool`, not the raw tool base.
- **`slideshow.py`**, **`measure.py`**, **`compare.py`** — slideshow playback, drag-to-measure, and split/difference comparison with the VAE roundtrip.
- **`crop.py`**, **`crop_toolbar.py`** — rotation-aware image/video crop selection and export, with the crop side panel and video time-range controls.
- **`scale.py`** — scale tool and reusable scaling-mode widgets shared with batch scale.
- **`mask.py`**, **`mask_toolbar.py`** — mask layers, undo history, export, and the mask side panel (layer list, operations, history, macro recording); detect/segment menus come from mask inference presets, and detection can reuse a Caption preset via the caption-detect mask backend.
- **`mask_ops.py`** — mask operations and worker runnables for detect, segment, and macro replay. Operations are pluggable and independently testable; mutating operations also record macro steps and undo history. Large file (~2k lines): inspect its symbols with Serena instead of reading it as text.

## Rendering

Media lives in one scaled scene; all non-scaling chrome (crop rects, rulers, video controls, cursor, etc.) lives in an unscaled overlay scene.
