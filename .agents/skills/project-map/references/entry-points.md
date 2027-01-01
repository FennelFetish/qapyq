# Entry points

Navigation overview for the application entry points. Verify current behavior in the listed files.

- **`main.py`** — GUI entry point. Handles startup, single-instance behavior, logging, and global UI setup.
- **`main_inference.py`** — inference worker process. Spawned by the inference process layer; never run by hand.
- **`main_host.py`** — remote-inference daemon. Lazily starts the local inference worker and relays requests while holding the remote image cache.
- **`main_setup.py`** — interactive text-based dependency installer (no Qt). Composes pip installs from `requirements/` for the selected compute platform and component set.
- **`scripts/batch_apply_cli.py`**, **`scripts/batch_file_cli.py`** — headless CLI front-ends that reuse the GUI batch tasks; see `scripts.md`.
- **Launchers and setup wrappers** (`run*.sh`, `run*.bat`, `setup.sh`, `setup.bat`) — activate or create the venv and launch an entry point. All run scripts `cd` to the repository root so relative `res/` and `user/` paths resolve.
