<img src="res/qapyq.png" align="left" />

# qapyq
<sup>(CapPic)</sup><br />
**AI-assisted media curator for large image/video datasets. Streamlined captioning, cropping, masking for LoRA/diffusion training workflows.**

<br clear="left"/>
<br /><br />

![Screenshot of qapyq with its 5 windows open.](https://www.alchemists.ch/qapyq/overview-3.jpg)

<a href="https://camo.githubusercontent.com/d1e5e06816c8618a763167df14257950c278640c818912e841c8c6aa456b9077/68747470733a2f2f7777772e616c6368656d697374732e63682f71617079712f647261672d6e2d64726f702e676966"><img alt="Edit captions quickly with drag-and-drop support" src="https://camo.githubusercontent.com/d1e5e06816c8618a763167df14257950c278640c818912e841c8c6aa456b9077/68747470733a2f2f7777772e616c6368656d697374732e63682f71617079712f647261672d6e2d64726f702e676966" width="30%"></img></a>
<a href="https://camo.githubusercontent.com/d7910b4cd73c24f69d541856298b33d891bb1a1a95ebf0a1df732968eb16d7ee/68747470733a2f2f7777772e616c6368656d697374732e63682f71617079712f7461675f6d75742d6578636c75736976652e676966"><img alt="Select one-of-many" src="https://camo.githubusercontent.com/d7910b4cd73c24f69d541856298b33d891bb1a1a95ebf0a1df732968eb16d7ee/68747470733a2f2f7777772e616c6368656d697374732e63682f71617079712f7461675f6d75742d6578636c75736976652e676966" width="30%"></img></a>
<a href="https://camo.githubusercontent.com/19d92c2bd0d366c270c67de301ba07dadc65dcbcae8efdf027ed9ea627445ccb/68747470733a2f2f7777772e616c6368656d697374732e63682f71617079712f72756c65732e676966"><img alt="Apply sorting and filtering rules" src="https://camo.githubusercontent.com/19d92c2bd0d366c270c67de301ba07dadc65dcbcae8efdf027ed9ea627445ccb/68747470733a2f2f7777772e616c6368656d697374732e63682f71617079712f72756c65732e676966" width="30%"></img></a>

<a href="https://camo.githubusercontent.com/9575dbef8aa21ac5435f888f3ed77b9b40911c4cf5b5c01b89c8d8f959b7d799/68747470733a2f2f7777772e616c6368656d697374732e63682f71617079712f63726f702e676966"><img alt="Quick cropping" src="https://camo.githubusercontent.com/9575dbef8aa21ac5435f888f3ed77b9b40911c4cf5b5c01b89c8d8f959b7d799/68747470733a2f2f7777772e616c6368656d697374732e63682f71617079712f63726f702e676966" width="30%"></img></a>
<a href="https://camo.githubusercontent.com/c4804b66c82287ecaac73e978687f87267d2108f2cd923c11b642fb4ffaf6d4c/68747470733a2f2f7777772e616c6368656d697374732e63682f71617079712f636f6d706172652e676966"><img alt="Image comparison" src="https://camo.githubusercontent.com/c4804b66c82287ecaac73e978687f87267d2108f2cd923c11b642fb4ffaf6d4c/68747470733a2f2f7777772e616c6368656d697374732e63682f71617079712f636f6d706172652e676966" width="30%"></img></a>
<a href="https://camo.githubusercontent.com/fa15925abd069cbc3bb215ad8e0e95e0601f3b4ede3e6e216425e7f76c3fe1c4/68747470733a2f2f7777772e616c6368656d697374732e63682f71617079712f6d61736b2d322e676966"><img alt="Draw masks manually or apply automatic detection and segmentation" src="https://camo.githubusercontent.com/fa15925abd069cbc3bb215ad8e0e95e0601f3b4ede3e6e216425e7f76c3fe1c4/68747470733a2f2f7777772e616c6368656d697374732e63682f71617079712f6d61736b2d322e676966" width="30%"></img></a>


<a href="https://camo.githubusercontent.com/22b97e3c2448a5705e5863d5d07492ba873a786e743b09079adaf8eec9d7f5aa/68747470733a2f2f7777772e616c6368656d697374732e63682f71617079712f636f6e642d666f6f74776561722d686169722d666c6f6f722e676966"><img alt="Transform tags using conditional rules" src="https://camo.githubusercontent.com/22b97e3c2448a5705e5863d5d07492ba873a786e743b09079adaf8eec9d7f5aa/68747470733a2f2f7777772e616c6368656d697374732e63682f71617079712f636f6e642d666f6f74776561722d686169722d666c6f6f722e676966" width="30%"></img></a>
<a href="https://camo.githubusercontent.com/0d8d40219228f30da756400ff3e085fd3453bf29fee29156b74e42d8555c547c/68747470733a2f2f7777772e616c6368656d697374732e63682f71617079712f6d756c7469656469742d666f6375732d636f6d707265737365642e676966"><img alt="Multi-Edit and Focus Mode" src="https://camo.githubusercontent.com/0d8d40219228f30da756400ff3e085fd3453bf29fee29156b74e42d8555c547c/68747470733a2f2f7777772e616c6368656d697374732e63682f71617079712f6d756c7469656469742d666f6375732d636f6d707265737365642e676966" width="60%"></img></a>


## Features

- **🧿 Media Viewer**: Display and navigate images and videos
  - Quick-starting desktop application built with Qt
  - Runs smoothly with a million files
  - Modular interface that lets you place windows on different monitors
  - Open multiple tabs
  - Zoom/pan and fullscreen mode
  - Gallery with thumbnails and captions <sup>[?](https://github.com/FennelFetish/qapyq/wiki/User-Guide#gallery)</sup>
  - Semantic image sorting with text prompts <sup>[?](https://github.com/FennelFetish/qapyq/wiki/User-Guide#semantic-sort)</sup>
  - Load generation prompts from metadata
  - Compare two images <sup>[?](https://github.com/FennelFetish/qapyq/wiki/User-Guide#compare-tool)</sup>
  - Measure size, area and pixel distances <sup>[?](https://github.com/FennelFetish/qapyq/wiki/User-Guide#measure-tool)</sup>
  - Slideshow <sup>[?](https://github.com/FennelFetish/qapyq/wiki/User-Guide#slideshow-tool)</sup>

- **🎨 Image/Mask Editor**: Prepare media for training
  - Crop and save parts of images <sup>[?](https://github.com/FennelFetish/qapyq/wiki/User-Guide#crop-tool)</sup>
  - Scale images, optionally using AI upscale models <sup>[?](https://github.com/FennelFetish/qapyq/wiki/User-Guide#scale-tool)</sup>
  - Crop and scale videos, trimmed to exact frame count
  - Dynamic save paths with template variables <sup>[?](https://github.com/FennelFetish/qapyq/wiki/User-Guide#path-settings)</sup>
  - Manually edit masks with multiple layers <sup>[?](https://github.com/FennelFetish/qapyq/wiki/User-Guide#mask-tool)</sup>
  - Generate masks with AI models <sup>[?](https://github.com/FennelFetish/qapyq/wiki/Setup#mask)</sup>
  - Record masking operations into macros <sup>[?](https://github.com/FennelFetish/qapyq/wiki/User-Guide#macro-recording)</sup>
  - VAE-encode images and check their latent representation <sup>[?](https://github.com/FennelFetish/qapyq/wiki/User-Guide#vae-reconstruction)</sup>

- **✒️ Manual Captioning**: Describe media with text
  - Edit captions manually with drag-and-drop support <sup>[?](https://github.com/FennelFetish/qapyq/wiki/User-Guide-%E2%80%90-Captioning#caption-window)</sup>
  - Save multiple captions in per-media JSON files <sup>[?](https://github.com/FennelFetish/qapyq/wiki/User-Guide-%E2%80%90-Captioning#captions-in-text-files-vs-json-files)</sup>
  - Cascading auto-updates from JSON to TXT files with hierarchical templates <sup>[?](https://github.com/FennelFetish/qapyq/wiki/User-Guide-%E2%80%90-Captioning#cascading-updates)</sup>
  - **Multi-Edit Mode**: Edit captions across multiple files simultaneously <sup>[?](https://github.com/FennelFetish/qapyq/wiki/User-Guide-%E2%80%90-Captioning#multi-edit-mode)</sup>
  - **Focus Mode**: Add the same tags to many files quickly <sup>[?](https://github.com/FennelFetish/qapyq/wiki/User-Guide-%E2%80%90-Captioning#focus-mode)</sup>
  - Autocomplete with tags from your groups and CSV files <sup>[?](https://github.com/FennelFetish/qapyq/wiki/User-Guide-%E2%80%90-Captioning#autocomplete)</sup>
  - Colored text highlighting
  - CLIP Token Counter <sup>[?](https://github.com/FennelFetish/qapyq/wiki/User-Guide-%E2%80%90-Captioning#token-counter)</sup>

- **📜 Auto-Captioning**: Generate or transform tags and prose
  - Automated captioning with support for grounding <sup>[?](https://github.com/FennelFetish/qapyq/wiki/User-Guide-%E2%80%90-Tips-and-Workflows#grounding)</sup>
  - Dynamic prompts with templates and text transformations <sup>[?](https://github.com/FennelFetish/qapyq/wiki/User-Guide-%E2%80%90-Captioning#templates)</sup>
  - Multi-turn conversations with prefilled responses <sup>[?](https://github.com/FennelFetish/qapyq/wiki/User-Guide-%E2%80%90-Captioning#prompts-and-conversations)</sup>
  - Configure tag generation thresholds per group <sup>[?](https://github.com/FennelFetish/qapyq/wiki/User-Guide-%E2%80%90-Captioning#tag-generation-overrides)</sup>
  - Tag grouping, merging, sorting, filtering and replacement rules <sup>[?](https://github.com/FennelFetish/qapyq/wiki/User-Guide-%E2%80%90-Captioning#rules)</sup>
  - Flag common issues in captions for manual inspection <sup>[?](https://github.com/FennelFetish/qapyq/wiki/User-Guide-%E2%80%90-Captioning#sidechain-output-only)</sup>
  - Further refinement with LLMs

- **📐 Stats/Filters**: Summarize your data and get an overview
  - List all tags, media resolutions, masked regions, or size of concept folders <sup>[?](https://github.com/FennelFetish/qapyq/wiki/User-Guide#stats)</sup>
  - Filter media and create subsets <sup>[?](https://github.com/FennelFetish/qapyq/wiki/User-Guide-%E2%80%90-Tips-and-Workflows#training-on-subsets)</sup>
  - Combine and chain filters
  - Export the summaries as CSV

- **🚀 Batch Processing**: Process whole folders at once
  - Flexible batch captioning, tagging and transformation <sup>[?](https://github.com/FennelFetish/qapyq/wiki/User-Guide#batch)</sup>
  - Batch scaling of images
  - Batch masking with user-defined macros
  - Batch cropping of images using your macros
  - Copy, move and rename files, create symlinks, ZIP captions for backups

- **🔮 AI Assistance**:
  - Support for state-of-the-art captioning and masking models
  - Model and sampling settings, GPU acceleration with CPU offload support
  - On-the-fly NF4 and INT8 quantization
  - Run inference locally and/or on multiple remote machines over SSH <sup>[?](https://github.com/FennelFetish/qapyq/wiki/Setup#host-setup-for-remote-inference)</sup>
  - Separate inference subprocess isolates potential crashes and allows complete VRAM cleanup


## Supported Models
These are the supported architectures with links to the original models.<br>
Find more specialized finetuned models on [huggingface.co](https://huggingface.co/models).

- **Tagging**<br>
  Models for generating keyword captions for images and videos.<br>
  Mostly optimized for anime, but they also work well for photos.<br>
  Tip: [Override tag thresholds](https://github.com/FennelFetish/qapyq/wiki/User-Guide-%E2%80%90-Captioning#tag-generation-overrides) in custom groups to ensure your core tags are present.

  - [JoyTag](https://github.com/fpgaminer/joytag)
  - [PixAI Tagger v0.9 (onnx)](https://huggingface.co/deepghs/pixai-tagger-v0.9-onnx), [PixAI Tagger v1.0](https://huggingface.co/pixai-labs/pixai-tagger-v1.0)
  - [WD (onnx)](https://huggingface.co/SmilingWolf/wd-eva02-large-tagger-v3) (eva02 recommended)

- **Captioning**<br>
  Models for generating complete-sentence captions for images.<br>
  Those with 🎦 support video captioning. GGUF models generally load and run faster.<br>
  Tip: Use [grounding tags](https://github.com/FennelFetish/qapyq/wiki/User-Guide-%E2%80%90-Tips-and-Workflows#grounding) to guide the model and improve accuracy.

  - [Florence-2](https://huggingface.co/collections/microsoft/florence-6669f44df0d87d9c3bfb76de)
  - [Gemma 3 (GGUF)](https://huggingface.co/collections/unsloth/gemma-3), [Gemma 4 (GGUF)](https://huggingface.co/collections/unsloth/gemma-4) 🎦
  - [InternVL2](https://huggingface.co/collections/OpenGVLab/internvl-20-667d3961ab5eb12c7ed1463e), [InternVL2.5](https://huggingface.co/collections/OpenGVLab/internvl25-673e1019b66e2218f68d7c1c), [InternVL2.5-MPO](https://huggingface.co/collections/OpenGVLab/internvl25-mpo-6753fed98cd828219b12f849), [InternVL3](https://huggingface.co/collections/OpenGVLab/internvl3-67f7f690be79c2fe9d74fe9d), [InternVL3.5](https://huggingface.co/collections/OpenGVLab/internvl35-core-68b08a936ded8dc59597179c) 🎦 (Github Format)
  - [JoyCaption](https://huggingface.co/fancyfeast/llama-joycaption-beta-one-hf-llava), [JoyCaption (GGUF)](https://huggingface.co/mradermacher/llama-joycaption-beta-one-hf-llava-GGUF) + [mmproj](https://huggingface.co/concedo/llama-joycaption-beta-one-hf-llava-mmproj-gguf)
  - [MiniCPM-V-2.6 (GGUF)](https://huggingface.co/openbmb/MiniCPM-V-2_6-gguf), [MiniCPM-o-2.6 (GGUF)](https://huggingface.co/openbmb/MiniCPM-o-2_6-gguf), [MiniCPM-V-4 (GGUF)](https://huggingface.co/openbmb/MiniCPM-V-4-gguf), [MiniCPM-V-4.6 (GGUF)](https://huggingface.co/collections/openbmb/minicpm-v-46) 🎦
  - [Molmo](https://huggingface.co/collections/allenai/molmo-66f379e6fe3b8ef090a8ca19)
  - [Moondream2 (GGUF)](https://huggingface.co/vikhyatk/moondream2)
  - [Ovis1.6](https://huggingface.co/AIDC-AI/Ovis1.6-Gemma2-9B), [Ovis2](https://huggingface.co/collections/AIDC-AI/ovis2-67ab36c7e497429034874464), [Ovis2.5](https://huggingface.co/collections/AIDC-AI/ovis25-689ec1474633b2aab8809335)
  - [Qwen2-VL](https://huggingface.co/collections/Qwen/qwen2-vl-66cee7455501d7126940800d), [Qwen2.5-VL](https://huggingface.co/collections/Qwen/qwen25-vl-6795ffac22b334a837c0f9a5), [Qwen3-VL](https://huggingface.co/collections/Qwen/qwen3-vl) 🎦 (Instruct/Thinking)
  - [Qwen3.5 (GGUF)](https://huggingface.co/collections/unsloth/qwen35), [Qwen3.6 (GGUF)](https://huggingface.co/collections/unsloth/qwen36) 🎦
  - [Qwen3.8 27B (GGUF)](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF), [Qwen4 (GGUF)](https://huggingface.co/collections/unsloth/qwen4) 🎦 (multi-token prediction included)
  - Possibly other models in GGUF format with embedded chat template, or separate jinja template file.

- **LLM**<br>
  Models for transforming existing captions/tags.
  - Any LLM in GGUF format with embedded chat template, or separate jinja template file.

- **Upscaling**<br>
  Models for resizing images to higher resolutions.
  - Architectures supported by the [spandrel](https://github.com/chaiNNer-org/spandrel?tab=readme-ov-file#model-architecture-support) backend.
  - Find more models at [openmodeldb.info](https://openmodeldb.info/).

- **Masking**<br>
  Models for generating greyscale masks.
  - Detection (Rectangles)
    - YOLO/Adetailer detection models
      - Search for YOLO models on [huggingface.co](https://huggingface.co/models?pipeline_tag=object-detection).
    - [Qwen3-VL](https://huggingface.co/collections/Qwen/qwen3-vl), [Qwen3.5 (GGUF)](https://huggingface.co/collections/unsloth/qwen35), [Qwen3.6 (GGUF)](https://huggingface.co/collections/unsloth/qwen36), [Qwen3.8 27B (GGUF)](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF), [Qwen4 (GGUF)](https://huggingface.co/collections/unsloth/qwen4)
  - Segmentation (Pixel-accurate with prompts)
    - [SAM3](https://huggingface.co/wkentaro/sam3-onnx-models-v0.7.0) (image_encoder, language_encoder, decoder)
  - Background Removal (Pixel-accurate)
    - [InSPyReNet](https://github.com/plemeri/InSPyReNet/blob/main/docs/model_zoo.md) (Plus_Ultra)
    - [RMBG-2.0](https://huggingface.co/briaai/RMBG-2.0)

- **Embedding**<br>
  Models for sorting images by their similarity to a prompt.
  - [CLIP](https://huggingface.co/openai/clip-vit-large-patch14)
  - [SigLIP](https://huggingface.co/google/siglip2-so400m-patch14-384)
  - [SigLIP (ONNX)](https://huggingface.co/onnx-community/siglip2-so400m-patch14-384-ONNX), [SigLIP2-giant-opt (ONNX)](https://huggingface.co/onnx-community/siglip2-giant-opt-patch16-384-ONNX)<br>(recommended: largest text model + fp16 vision model)

- **VAE**<br>
  Models for previewing the latent representation of images.
  - [Flux.1](https://huggingface.co/Comfy-Org/Lumina_Image_2.0_Repackaged/tree/main/split_files/vae), [Flux.2](https://huggingface.co/black-forest-labs/FLUX.2-dev/tree/main/vae), [SD1.5](https://huggingface.co/stable-diffusion-v1-5/stable-diffusion-v1-5/tree/main/vae), [SDXL](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/tree/main/vae), [Qwen](https://huggingface.co/Qwen/Qwen-Image-2512/tree/main/vae)


## Setup

1. [Download](https://github.com/FennelFetish/qapyq/archive/refs/heads/main.zip) this repository or clone it with git:
   - `git clone https://github.com/FennelFetish/qapyq.git`
2. Run `setup.sh` on Linux, `setup.bat` on Windows.
   - Packages are installed into a virtual environment.

The setup script will ask you which components to install:
- On Linux, it lets you to choose between installed Python versions.
- FlashAttention is optional for most models but recommended for speed.
- You can choose to install only the GUI and media processing packages without AI assistance.
- When installing on a headless server for remote inference, you can choose to install only the backend.

If the setup scripts didn't work for you, but you manually got it running, please share your solution and raise an issue.

### Dependencies
#### Requires [Python](https://www.python.org/downloads/) 3.10 or later
- Python 3.14 can run the GUI, but may cause issues with setup and slow inference.
  - Consider installing a lower Python version (3.12 for widest compatibility).

#### External Dependencies
- To run GGUF models with `llama-cpp-python` you may need to install CUDA runtime libraries<br>(e.g. `libcudart12`, `libcublas12` from Ubuntu's package manager).
- For exporting videos you'll need [ffmpeg](https://ffmpeg.org/download.html) added to your `PATH` environment variable.

#### Compute Platform
During setup, select the compute platform that matches your system.
In combination with the Python version, the platform affects the version and availability of prebuilt wheels:

| Platform      | `torch` | `onnxruntime` <sup>1</sup> | [`llama-cpp-python`](https://github.com/JamePeng/llama-cpp-python) <sup>2</sup> | `flash_attn` <sup>3</sup> |
|---------------|---------|---------------|--------------|--------------------|
| **CUDA 12.6** | 2.11    | `onnxruntime-gpu`<br>Python 3.10 - 3.14 | Python 3.10 - 3.14 | Python 3.10 - 3.14 |
| **CUDA 12.8** | 2.11    | `onnxruntime-gpu`<br>Python 3.10 - 3.14 | Python 3.10 - 3.14 | Python 3.10 - 3.14 |
| **CUDA 13.0** | 2.11    | `onnxruntime-gpu`<br>Python 3.11 - 3.14 | Python 3.10 - 3.14 | Python 3.10 - 3-14 |
| **ROCm 6.4**  | 2.9     | `onnxruntime-rocm`<br>Python 3.10 and 3.12 | 🚫<br>[Compilation guide](https://github.com/JamePeng/llama-cpp-python/blob/main/docs/wiki/install.md) | 🚫 |
| **ROCm 7.2**  | 2.11    | `onnxruntime-migraphx`<br>Python 3.10 and 3.12 | 🚫<br>[Compilation guide](https://github.com/JamePeng/llama-cpp-python/blob/main/docs/wiki/install.md) | 🚫 |
| **CPU**       | 2.11    | `onnxruntime`<br>Python 3.10 - 3.14 | Python 3.10 - 3.14 | 🚫 |

<sup>1</sup> For running WD/PixAI v0.9 tagging models, YOLO, SAM3, and semantic sorting<br>
<sup>2</sup> For running GGUF models<br>
<sup>3</sup> Improves inference speed


## Startup
- Linux: `run.sh`
- Windows: `run.bat` or `run-console.bat`

You can open files or folders directly in qapyq by associating the file types with the respective run script in your OS.
For shortcuts, icons are available in the `qapyq/res` folder.

## Update
If you cloned the repository with git, simply use `git pull` to update.<br>
If you downloaded the repository as a zip archive, download it again and replace the installed files.

To update the installed packages in the virtual environment, run the setup script again.

New dependencies may be added. If the program fails to start or crashes, run the setup script to install the missing packages.


## User Guide
More information is available in the [Wiki](https://github.com/FennelFetish/qapyq/wiki).<br>
Use the page index on the right side to navigate and find topics.<br>
Or click on the <sup>[?](#features)</sup> in the feature list above.

**How to**:
- Setup and configure AI models: [Model Setup](https://github.com/FennelFetish/qapyq/wiki/Setup#model-setup)
- Use qapyq: [User Guide](https://github.com/FennelFetish/qapyq/wiki/User-Guide)
- Caption with qapyq: [Captioning](https://github.com/FennelFetish/qapyq/wiki/User-Guide-%E2%80%90-Captioning)
- Use qapyq's features in a workflow: [Tips and Workflows](https://github.com/FennelFetish/qapyq/wiki/User-Guide-%E2%80%90-Tips-and-Workflows)

If you have questions, please ask in the [Discussions](https://github.com/FennelFetish/qapyq/discussions).
