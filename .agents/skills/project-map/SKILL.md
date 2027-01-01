---
name: project-map
description: Navigate this repository and identify relevant directories, source files, entry points, and persistent formats.
  Use when exploring unfamiliar code, locating functionality, or assessing module dependencies.
---

# Project navigation

Use the reference documents to navigate the repository.

1. Read only the reference documents needed for the task.
2. Use the listed documents as starting points for exploration.
3. Inspect source with Serena: fetch a file's symbol overview and read only relevant symbols instead of reading the whole file as text.
4. Verify paths and descriptions against the actual source code.

Do not read all reference documents unless the task genuinely spans the entire project.

The maps are navigation aids, not authoritative descriptions of the current implementation.

## Project map

The repository root **is** the Python package (`__init__.py` at the root), so imports are absolute from
the root: `from lib.filelist import FileList`, never `from qapyq.lib...`. Scripts are run from the repo
root and the relative paths in `config.py` (`./res/...`, `./user/...`) resolve against it.

All `.md` reference docs live in the `references` subfolder inside this skill's directory.

| Path | Contents | Reference |
|---|---|---|
| `main.py`, `main_inference.py`, `main_host.py`, `main_setup.py`, `run*.sh` / `run*.bat`, `setup.sh` / `setup.bat` | Entry points, launchers, and venv setup | `entry-points.md` |
| `config.py` | Persisted settings, defaults, user paths, and format owners | `persistent-formats.md` |
| `lib/` | Framework-agnostic + shared Qt layer: file model, template language, caption/mask IO, media/util helpers | `lib.md` |
| `ui/` | Main window, tabs, image/video view, export pipeline, and shared widgets | `ui.md` |
| `tools/` | Image-viewer tools, mask operations, and rendering overview | `tools.md` |
| `caption/` | Caption window: editor, rules engine, groups, conditionals, focus, generate, cascade | `caption.md` |
| `gallery/` | Gallery window: thumbnails, selection, inline captions, semantic sort | `gallery.md` |
| `stats/` | Stats window: one tab per summary table; multiprocessing data gathering | `stats.md` |
| `batch/` | Batch window: one tab per whole-folder task | `batch.md` |
| `scripts/` | Headless CLI front-ends over batch tasks | `scripts.md` |
| `infer/` | Model backends and the inference session/process layer | `infer.md` |
| `host/` | Protocol, inference service, image cache, host config window | `host.md` |
| `res/` | Bundled assets: icons, font, Qt palettes, CLIP tokenizer, VAE configs, llama.cpp chat templates | — |
| `user/` | User data: autocomplete tag CSVs, embedding prompt templates, mask macros, tag-implication CSVs; seed-only `.gitignore` | — |
| `requirements/` | pip lists composed by `main_setup.py` per compute platform | — |
| `test/` | Standalone `unittest` scripts | — |
| GitHub wiki | User docs and workflow explanations (external links) | `wiki.md` |

Keep the maps in sync with the code: when adding, removing, renaming, or repurposing a module, directory,
entry point, window, format owner, or major integration point, update the affected reference and this
index in the same change. Keep these documents at navigation level with brief keyword-like descriptions;
implementation details belong in the source and docstrings.

## Where to change things

| To add a… | Touch |
|---|---|
| Tool | a `ViewTool` subclass in `tools/`, registration in the tab's tool factory, and the tool list in the main menu and toolbar (keep all three in sync) |
| Mask operation | `tools/mask_ops.py` and the `tools/mask_toolbar.py` registry; recordable operations also need support in the mask macro format |
| Batch task | task class based on the batch task framework and a tab wired into the batch container |
| Stats table | table model/proxy/load task using the shared stats base and a tab in the stats container |
| Caption rule stage | a stage in the caption rules engine, plus settings and preset serialization |
| Model architecture | backend in `infer/<task>/`, a registry entry in `infer/backend_config.py`, and loader dispatch; extend model settings only for new configuration fields. Mask box detection support also needs the caption-to-detect mapping |
| Mask backend | registry entry in `infer/backend_config.py` and loader dispatch; the `-detect` suffix decides whether it appears in the Detect or Segment menu |
| Protocol command | query method on the inference process plus a handler in `host/service_inference.py` |
| Caption sub-tab | `CaptionTab` subclass wired into the caption context |
| Window | new folder, a content class, and registration in the main window |


Reuse before adding: path templates come from the export settings (`ui/export_settings.py`), target
sizes from `ui/size_preset.py`, image saving from `ui/export_settings.py`, and the CLI reuses the GUI's
batch tasks.
