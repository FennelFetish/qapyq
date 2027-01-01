# qapyq

AI-assisted media curator for large image/video datasets. Streamlined captioning, cropping, masking for LoRA/diffusion training workflows.
The project is hosted on GitHub: https://github.com/FennelFetish/qapyq

It supports manually editing captions and greyscale masks, and AI automation.

For the detailed hierarchical project map (directories, modules, entry points, persistent formats, and where to change things),
load the bundled `project-map` skill (`.agents/skills/project-map/`).
For feature descriptions and workflows, see `README.md` and the wiki (links in the `project-map` skill).

## Tech Stack

- Python 3.10 and above
- OS targets: Linux, Windows
- GUI: Qt / PySide6
- Processing: PIL, OpenCV, numpy, PyAV, ffmpeg (external)
- Inference: transformers, torch, llama-cpp-python (fork), onnxruntime-gpu
- venv, pip with custom setup script

## Architecture overview

- **The UI is split into windows:** Main (tabbed; toolbar, tools, status bar), Gallery, Stats, Batch,
  Caption. Auxiliary windows are per-tab: content is cached in the tab and re-bound when switching tabs.
- **The tab is the unit of state.** Each tab (`ui/tab.py`) owns its own file list, media view, status bar,
  and live tool instances (so per-tool state survives tool switching).
  "The current image" always means *the current tab's current file*.
- **`FileList` (`lib/filelist.py`) is the single source of truth** for loaded files, current file/index,
  selection, display order, and per-file data. Consumers subscribe through duck-typed listener channels,
  not Qt signals. Notification methods: `onFileChanged`, `onFileListChanged`, `onFileSelectionChanged`
  Per-file state that must outlive a view (edited caption, mask layers, thumbnail, etc.)
  belongs in per-file data, not in a local map.
- **Everything heavy is a task on the global `QThreadPool`.** Long jobs expose mutex-guarded
  abort state and run off the GUI thread. A private pool exists where thread count should be limited (I/O).
  `stats/` is the only user of `multiprocessing`.
- **AI inference never runs in the GUI process.** Inference hands out workers running `main_inference.py`
  locally or on remote hosts via SSH, speaking a length-prefixed msgpack protocol (`host/protocol.py`).
  VRAM is only released with the process, so changing model configuration restarts the worker. Local and
  remote behavior stays aligned through the host image abstraction. Mask box detection can reuse a
  caption preset. The GUI never imports inference libraries.

Cross-window communication uses Qt signals; a small number of module-level signal singletons serve global
buses. Workers that must not block the GUI thread use queued connections.

## Gotchas

- **Lazy function-local imports are load-bearing, not style.** They keep GUI startup fast. Don't hoist them to module scope.
- **Deliberate circular-import breaks in `gallery/`** (thumbnail cache, view/delegate, and inference imports) must be preserved.
- **Images are BGR by default.** Qt/image conversion helpers and BGR image loaders expect the flag to be
  respected instead of assuming RGB. Saving always goes through `ui/export_settings.py`.
- **`Service` handlers must be defined in the concrete class's own `__dict__`** — they are not inherited.
- **Only one backend per type can be loaded at the same time, on the same host.** `InferenceProcess` restarts the worker
  on config change. Exceptions: Multiple mask and upscale models can be loaded for macros/upscale levels.
- **The worker caches backends by `model_path` only.** Mask/upscale commands use whatever backend is loaded
  for that model path rather than reloading from the config's backend field.
- **Mask undo history and macro recording are linked.**  Undoing a step also disables that step in any macro
  currently being recorded. The history is compressed asynchronously.

## Development environment

- Dev happens inside a Docker container: bare Ubuntu 26.04 LTS, user `ubuntu` (uid 1000).
  The container is headless: run GUI imports/tests with `QT_QPA_PLATFORM=offscreen`.
- The project is bind-mounted from the host at /data/qapyq.
  The container's venv is separate from the host's and uses Python 3.14, bind-mounted separately over
  the `.venv` folder. All components for the CPU platform are installed.
- Use Serena for language server features and symbol-level edits. Lookup and edits through Serena
  may be incomplete because `ty` cannot see dynamic/duck-typed uses; grep for old/deleted symbol
  names and verify edits finally via git diff.
- **Do NOT commit** until the user has run and tested the changes on the HOST.
  Make the changes, verify in the container, then wait for the user's go-ahead before committing.
- **Do NOT stage files** to allow viewing the diff vs. other stages files.
  Generally, do not alter any git state unless explicitly asked.
- **Use the `question` tool** any time you need to ask the user for clarification, a decision, or preferences — don't guess or assume.
  This also applies to user suggestions: don't overthink them, and don't follow them blindly — the user may not have considered every consequence.
  If a suggestion seems off, flag it and ask via the `question` tool before implementing.
- Keep the user in the loop: If you need more specification, abort your thinking immediately and call
  the `question` tool without further processing. In that case you may output only the question itself.
  After the user has answered your questions, you will be able to continue where you've left off.

## Conventions

### System/Architectural

- Paths are OS-agnostic: use `os.path` for any path transformation and never split/join on a hardcoded `/`.
- One folder per window: `gallery/`, `stats/`, `batch/`, `caption/` map to the auxiliary windows, and
  `tools/` holds everything the main window's tool bar can select.
- The code that runs inside the inference worker stays Qt-free: `infer/backend.py`, `backend_config.py`,
  `devmap.py`, `quant.py`, everything under `infer/{caption,tag,mask,misc,embedding}/`,
  and `host/protocol.py`, `service_inference.py`, `imagecache.py`.
  GUI requirements are optional for headless-server installs, so anything the worker imports must not need them.
  Note that `infer/` also holds GUI-side modules (the session client, the `*_settings.py` widgets, `prompt.py`).
  The split is by role, not by folder.
- The GUI must not import the model backends; importing the GUI-side parts of `infer/`
  (`Inference`, `InferenceProcess`, `InferenceChain`, `ModelSettingsWindow`, `PromptWidget`, …)
  is expected and keeps torch/transformers/llama-cpp out of the GUI process.

### Code Style

- camelCase for variables and functions (aligned with Qt/PySide6).
- Line length should stay below 160.
- Type hints on all functions and attributes. On local variables too if it narrows the type.
- Keep static typing and IDE autocomplete working with proper annotations. Symbol-level replacement/refactoring relies on complete type information.
- Annotate every method that overrides a base-class method with `@override` (from `typing_extensions`).
- Prefer simple/empty `__init__.py` files (docstring at most — no re-exports); import symbols directly from their defining module.
- Prefer guards and early-exit at the top of functions instead of nesting.
- The walrus operator (`:=`) is explicitly allowed and preferred in `if`/`while` conditions when it is the only statement,
  i.e. the paren-free form (e.g. `while chunk := f.read(8192):`). Use it where it makes the code more concise;
  don't force it where plain code is clearer.
- Avoid allocation of temporary objects. E.g. use defaultdict: `groups[k].append(x)` instead of `groups.setdefault(k, []).append(x)`.
  Use lazy evaluation (i.e. generators) instead of materializing large data structures.
- Instead of adding checks at every layer, let code crash and fail loudly when preconditions aren't met or assumptions are violated.
  Example: Every inference preset has a "backend" key. Let a violation crash with `preset["backend"]` instead of `preset.get("backend")`.
  In other places, assertions can be used as documentation. AssertionErrors must be unreachable, but they guide development.
- Do not defend against manual edits of the config file.
- Prefer full churn over shims: when a signature or data model changes, update every call site and keep passing arguments by position
  instead of kwargs. Refactor when necessary and merge similar code paths into one. Treat this as a solo project: no merge conflicts to fear,
  no external consumers to protect. A second way to do the same thing is permanent complexity, while a clean break is one commit.
  Design for extensibility in the future instead of short-circuiting in the present, so the next change builds on one canonical path
  rather than routing around yesterday's shortcut.

### Documentation

- Document every assumption you make IN THE CODE, right where it matters:
  add a short comment explaining the "why", any preconditions you rely on, and
  invariants that must hold. Prefer context next to the code over prose in `.md` docs.
- Every function gets a docstring, even a single sentence: what it does, its
  assumptions/preconditions, and what it returns. Private helpers too.
- Comment every shape of tensors/ndarrays.
- Add section comments for vertical separation in long functions.
- Keep docs, docstrings and comments concise and to the point. Needing to think about
  certain aspects is a good hint that it should be documented to remember your findings.
- Document what the code does NOW, not why it was changed. State important
  findings as preconditions/invariants instead of referring to the past.
- The goal: information lives where it's relevant (in the code). `AGENTS.md` and the `project-map` skill
  captures cross-cutting architecture, repo-wide conventions, and quirks that
  span files — not implementation details. `.md` docs are for navigation, kept concise to save context memory.
- Remember to keep documentation across files consistent with the feature set.
  Update the relevant docs in the `project-map` skill in the same turn as the implementation - keep it brief and keyword-like.
- A new feature is one of many. Do not over-mention the new feature.
  Match the concise style of the docs when adding new points.

### Testing

- Type checking: `ty` (`uv tool install ty`; Serena's LSP tools use it). Run `ty check [file]` on modified code.
- Plain `unittest`. No pytest, no CI config, no `conftest.py`.
- Every file in `test/` is a **standalone script**: it prepends the repo root to `sys.path` itself and
  ends with `unittest.main(verbosity=2)`. Run one file at a time from the repo root:
  `python test/test_template_parser.py`.
- Only pure-logic modules are covered, and they are tested directly.
  Tests that print large intermediate states are intentional debugging aids.
- `test/test_flashattn.py` is a manual CUDA smoke check, not a real test.
- Nothing tests Qt widgets. For those, verify imports under
  `QT_QPA_PLATFORM=offscreen python -c "import <module>"` and leave the visual check to the user.
