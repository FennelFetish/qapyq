# scripts/

Headless CLI front-ends that reuse the GUI's batch task classes; processing logic is not duplicated.

- **`scripts_common.py`** — shared CLI bootstrap: builds a real `FileList` from `--src`, runs a batch task, prints progress and a summary, and handles confirmation and log presentation.
- **`batch_apply_cli.py`** — argparse front-end for the batch apply task.
- **`batch_file_cli.py`** — argparse front-end for the batch file task.
