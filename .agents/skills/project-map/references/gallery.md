# gallery/

Gallery auxiliary window with thumbnail/list views of the files Batch will process.

- **`gallery.py`** — window content: caption source selector, view-mode toggle, folder menu tree, and status bar.
- **`gallery_model.py`** — model over the shared file list, folder headers, selection state, and coalescing thumbnail updates.
- **`gallery_view.py`**, **`gallery_delegate.py`**, **`gallery_header.py`** — table view, grid/list delegates, inline caption editor, folder headers, and navigation/context actions. Both view modes share one table view with a swapped delegate.
- **`gallery_caption.py`** — caption loading and layout for thumbnail captions, with optional rules/filtering and truncation.
- **`gallery_sort.py`** — semantic sort: sort controls, embedding task, prompt-template loading, scoring, and the on-disk embedding cache.
- **`thumbnail_cache.py`** — shared thumbnail cache with its own thread pool, decoding on workers and creating GUI pixmaps on the GUI thread.
