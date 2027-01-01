# infer/

Model backends and the GUI-side inference layer. AI inference runs in a separate worker process; see the Architecture overview in `AGENTS.md`.

GGUF inference uses the [`llama-cpp-python` fork](https://github.com/JamePeng/llama-cpp-python); consult that repo's `docs/` subfolder for fork-specific reference.

- **`inference.py`** — inference singleton, host discovery, sessions and queuing/scheduling, composable per-file inference chains, and remote image upload.
- **`inference_proc.py`** — worker process management: one process per host on a dedicated thread, request/response framing, per-task queries, local/remote process configuration, and restarting the worker when model configuration changes to release VRAM. Caption-based mask detection presets are translated into the matching detection config before loading.
- **`backend_config.py`** — the model registry: backend types, backend definitions, per-task catalogues, caption-to-detect mappings, and backend instantiation. Consult this file when adding a model backend.
- **`backend.py`** — backend base classes and shared sampling, system-prompt, and reasoning-stripping behavior; task backends such as mask/tag/embedding/upscale use a lighter configuration/method contract.
- **`model_settings.py`** — model preset window with one tab per task family. The Mask tab reuses Caption presets for LLM-based detection tasks.
- **`inference_settings.py`** — sampling/preset widgets including per-host overrides.
- **`tag_settings.py`** — tagger settings and per-category thresholds, including tag-generation overrides sourced from a Caption preset and/or the current Caption groups.
- **`devmap.py`**, **`quant.py`**, **`precision.py`** — shared HuggingFace device-map, quantization, and weight-precision helpers for torch backends.
- **`prompt.py`**, **`prompt_struct.py`** — prompt editor widget and the conversation/prompt document format and parser.
- **`caption/`** — VLM caption and caption-based detection backends, one module per architecture. Check the folder for current models and detection support.
- **`tag/`** — tagger backends and their shared thresholding/video-batching base. Probability processing is numpy-based and threshold categories use a shared category builder. The JoyTag module includes a vendored upstream model definition (see its file header).
- **`mask/`** — detection and segmentation backends for masks.
- **`misc/`** — upscale, VAE, and tokenizer backends/utilities.
- **`embedding/`** — embedding backends, shared processing/aggregate presets, and CLIP/SigLIP models including ONNX patch strategies.

Worker-side modules must remain Qt-free; see the Conventions in `AGENTS.md` for the role split inside `infer/`.
