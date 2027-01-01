# caption/

Caption auxiliary window: caption editing, rule processing, and generation.

- **`caption_container.py`** — window controller and layout: source/destination caption selectors, applying rules, loading/saving, and file-list synchronization.
- **`caption_context.py`**, **`caption_tab.py`** — shared sub-tab state and cross-tab signals, and the sub-tab base contract (including multi-edit support).
- **`caption_filter.py`** — caption rules engine and per-stage settings. The stage order is load-bearing; the processor defines the authoritative sequence and behavior.
- **`caption_conditionals.py`** — conditional rules: expressions, conditions, actions, and sidechain mode.
- **`caption_groups.py`** — reorderable tag groups (colors, exclusivity, combined tags, wildcards, filtering); also supplies tag matching used by Gallery filtering. Groups can override the tag-generation threshold; the override is persisted in the caption preset and applied as a separate tag category during generation.
- **`caption_settings.py`**, **`caption_preset.py`** — Rules tab controls and the serializable caption preset document.
- **`caption_multi_edit.py`** — multi-file caption editing and diffing edits back into per-file tags.
- **`caption_highlight.py`** — caption highlighting, data-source adapter, and tag matching trie.
- **`caption_cascade.py`** — Cascade Templates tab with per-folder inheritance, live previews, and cycle validation.
- **`caption_generate.py`** — Generate tab: prompt/inference controls and batch generation written back into captions.
- **`caption_focus.py`** — Focus mode for pinning and toggling focus tags across files.
- **`caption_list.py`** — List tab for editable caption/tag keys and the `.txt` sidecar, plus read-only generation prompts extracted from media metadata via `lib/metadata_reader`, including save conflict checks.
- **`caption_text.py`**, **`caption_bubbles.py`**, **`caption_tokens.py`**, **`caption_wildcard.py`**, **`caption_menu.py`** — caption-aware editor behavior, draggable tag bubbles, CLIP token counting, wildcard expansion, and the window menu.
