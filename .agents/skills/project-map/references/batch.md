# batch/

Batch auxiliary window: one tab per whole-folder task, driven by a shared task and log framework.

- **`batch_container.py`** — hosts the task tabs, shared log, progress bars, and running-tab indicator.
- **`batch_task.py`** — the task contract and runnable base, inference task variant, task handler (Start All/Selected/Current, confirmation summary, shared progress), and batch utilities.
- **`batch_log.py`** — per-run log tabs, saving logs to file, and the run-group conflict guard for caption-mutating tasks.
- **`batch_caption.py`** — generate captions/tags into JSON sidecars via inference.
- **`batch_rules.py`** — apply caption rules from one JSON key to another without inference; reuses the rules/conditionals/groups widgets and is exposed to Stats context actions.
- **`batch_transform.py`** — send existing captions to an LLM and store results in another key.
- **`batch_apply.py`** — render templates into `.txt`, JSON keys, or cascade templates, with optional backup and sidecar cleanup; no inference.
- **`batch_scale.py`** — batch resizing via the shared scale mode widgets and export pipeline, with an AI-upscale variant.
- **`batch_mask.py`** — run mask macros over files, with inference-aware execution.
- **`batch_crop.py`** — crop masked regions (or regions produced by macros) to the closest size preset.
- **`batch_file.py`** — copy/move/symlink/zip with destination templates, mask renaming, and caption inclusion; also powers the file CLI.
