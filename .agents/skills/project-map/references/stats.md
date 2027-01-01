# stats/

Stats auxiliary window: one tab per summary table over the loaded files. Data is gathered with multiprocessing (`stats_base.py`).

- **`stats_container.py`** — hosts the tabs and forwards file-list changes to them.
- **`stats_base.py`** — shared stats base for tab models, proxy models, and load tasks, plus the common three-pane layout (filter box/CSV export, table, resulting file list with combine modes, negation, and "With Files..." actions).
- **`stats_tags.py`** — per-tag counts and presence, optional combined-tag splitting via Caption groups, and context actions to push tags into Caption or a Batch rules preset.
- **`stats_json.py`** — counts of flattened JSON keys found in sidecars.
- **`stats_imgsize.py`** — image/video size buckets with aspect and megapixel columns.
- **`stats_mask.py`** — mask white-area and region-count histograms using a configurable mask path template.
- **`stats_filesuffix.py`** — groups images by neighbouring filename suffixes.
- **`stats_folders.py`** — folder tree with counts, percentages, and a repeat-balance estimate.
