import numpy as np
import torch
from transformers import AutoConfig, AutoModel, PreTrainedModel
from typing_extensions import override

from config import Config
from host.imagecache import ImageFile
from infer.devmap import DevMap
from infer import precision
from .tag import CategoryBuilder, TagBackend, ThresholdContext, ThresholdMode


class PixAiTagV1(TagBackend):
    """PixAI Tagger v1.0: a ViTDet image classifier with six tag categories.

    The checkpoint stores all tags in `config.tags`, ordered by the contiguous
    category blocks in `config.tags_split`. The model is a fixed-size 1008x1008
    classifier (the attention-pool head has one position per 14px patch), so
    images are resized with aspect ratio preserved and padded with black.

    `tagger_pipeline.py` is loaded from the model directory through `AutoModel`.
    """

    DEFAULT_CATEGORY_THRESH = 0.2

    CATEGORY_ORDER = ("rating", "character", "copyright", "general", "style", "meta")

    RENAMES = {
        "rating:g": "rating general",
        "rating:s": "rating sensitive",
        "rating:q": "rating questionable",
        "rating:e": "rating explicit"
    }


    def __init__(self, config: dict):
        super().__init__()

        half, bf16 = precision.Config.getHalfBf16(config)
        self.device, dtype = DevMap.getTorchDeviceDtype(half, bf16)

        self.model, self.dtype = self._loadModelMixedPrecision(config["model_path"], self.device, dtype)
        self.model.to(device=self.device).eval()

        modelConfig = self.model.config
        self.imgInputSize = int(getattr(modelConfig, "img_size", 1008))
        self.defaultThresholds: dict[str, float] = getattr(modelConfig, "category_best_threshold", None) or {}

        self.categories = self._loadCategories(modelConfig)
        self.setConfig(config)

    @staticmethod
    def _loadModelMixedPrecision(modelPath: str, device: torch.device, dtype: torch.dtype) -> tuple[PreTrainedModel, torch.dtype]:
        # Must pass dtype at load time. Casting afterwards with `to(dtype)` would also cast the complex64 RoPE buffer (attn.freqs_cis)
        # and silently discard the imaginary part of the rotation.

        header = precision.SafetensorsHeader(modelPath)
        dtype = header.resolveType(device, dtype)
        print(f"Loading PixAI Tagger v1.0 as {str(dtype).removeprefix('torch.')}")

        if dtype == torch.float32:
            model = AutoModel.from_pretrained(modelPath, trust_remote_code=True, torch_dtype=dtype)
            return model, dtype

        modelConfig = AutoConfig.from_pretrained(modelPath, trust_remote_code=True)
        classRef = (getattr(modelConfig, "auto_map", None) or {}).get("AutoModel", "tagger_pipeline.ViTDetCls")

        from transformers.dynamic_module_utils import get_class_from_dynamic_module
        modelClass: type[PreTrainedModel] = get_class_from_dynamic_module(classRef, modelPath)

        # Force 'head' as fp32 in either 16bit mode
        patcher = precision.KeepFP32Patcher(header)
        if dtype == torch.float16:
            # Also force 'head_pool' as fp32 for more stable fp16 inference
            patcher.mark(modelClass, "_keep_in_fp32_modules", "head", "head_pool")  # This attr applies to FP16
        else:
            patcher.mark(modelClass, "_keep_in_fp32_modules_strict", "head")        # This attr applies to BF16

        # The loading will now respect `keep_in_fp32_modules/_strict`. It will upcast these modules to fp32 if the checkpoint's dtype is 16bit.
        model: PreTrainedModel = modelClass.from_pretrained(modelPath, config=modelConfig, trust_remote_code=True, torch_dtype=dtype)

        patched, unpatched = patcher.registerCastPreHooks(model)
        if patched:
            print(f"Loaded modules as float32: {', '.join(patched)}")
        if unpatched:
            print(f"Warning: Failed to patch tagging model for mixed precision. Try updating transformers. Unpatched modules: {', '.join(unpatched)}")

        return model, dtype


    def _loadCategories(self, modelConfig) -> CategoryBuilder:
        categorySizes: list[tuple[str, int]] = modelConfig.tags_split
        categories = [cat[0] for cat in categorySizes]

        tagNames: list[str] = []
        for name in modelConfig.tags:
            name = self.removeUnderscore(name)
            name = self.RENAMES.get(name, name)
            tagNames.append(name)

        tagCategories: list[int] = []
        for catIndex, (_, count) in enumerate(categorySizes):
            tagCategories += [catIndex] * count

        if len(tagCategories) != len(tagNames):
            raise ValueError(f"Failed to load tagging config: Tag category sizes do not match the tag list")

        return CategoryBuilder(categories, self.CATEGORY_ORDER, tagNames, tagCategories)


    @override
    def setConfig(self, config: dict):
        sample: dict = config.get(Config.INFER_PRESET_SAMPLECFG_KEY, {})

        customThresholds = sample.get("group_thresholds", [])
        self.categories.update(customThresholds)

        thresholds = self.defaultThresholds
        defaultTresh = self.DEFAULT_CATEGORY_THRESH

        general = self.categories["general"]
        general.include = bool(sample.get("include_general", True))
        general.mode = ThresholdMode.fromConfig(sample, "threshold", "threshold_mode", thresholds.get("general", defaultTresh))

        character = self.categories["character"]
        character.include = bool(sample.get("include_characters", True))
        character.onlyMax = bool(sample.get("character_only_max", True))
        character.mode = ThresholdMode.fromConfig(sample, "character_threshold", "character_threshold_mode", thresholds.get("character", defaultTresh))

        copyright = self.categories["copyright"]
        copyright.include = bool(sample.get("include_copyright", False))
        copyright.onlyMax = bool(sample.get("copyright_only_max", True))
        copyright.mode = ThresholdMode.fromConfig(sample, "copyright_threshold", "copyright_threshold_mode", thresholds.get("copyright", defaultTresh))

        style = self.categories["style"]
        style.include = bool(sample.get("include_style", False))
        style.mode = ThresholdMode.fromConfig(sample, "style_threshold", "style_threshold_mode", thresholds.get("style", defaultTresh))

        meta = self.categories["meta"]
        meta.include = bool(sample.get("include_meta", False))
        meta.mode = ThresholdMode.fromConfig(sample, "meta_threshold", "meta_threshold_mode", thresholds.get("meta", defaultTresh))

        rating = self.categories["rating"]
        rating.include = bool(sample.get("include_ratings", False))
        rating.onlyMax = bool(sample.get("rating_only_max", True))
        rating.mode = ThresholdMode.fromConfig(sample, "rating_threshold", "rating_threshold_mode", thresholds.get("rating", defaultTresh))


    @override
    def tag(self, imgFile: ImageFile) -> str:
        preds: torch.Tensor = None

        if imgFile.isVideo():
            for batch in self.loadVideoSquare(imgFile, self.imgInputSize, rgb=True, padColor=0):
                predsBatch = self._predict(batch).mean(0)
                preds = predsBatch if preds is None else torch.maximum(preds, predsBatch, out=preds)
        else:
            img = self.loadImageSquare(imgFile, self.imgInputSize, rgb=True, padColor=0, blendColor=255)
            preds = self._predict(img[None])[0]

        return ThresholdContext.getTags(self.categories, preds.cpu().numpy())


    @torch.inference_mode()
    def _predict(self, batchMat: np.ndarray) -> torch.Tensor:
        """Return per-tag sigmoid probabilities with shape (batch, numTags)."""
        batchTensor = self._prepareTensor(batchMat).to(self.device, dtype=self.dtype)
        logits: torch.Tensor = self.model(batchTensor)
        return logits.float().sigmoid()


    @staticmethod
    def _prepareTensor(batchMat: np.ndarray) -> torch.Tensor:
        # Normalize, mean=0.5, std=0.5
        batchMat /= 255/2
        batchMat -= 1

        batchMat = batchMat.transpose(0, 3, 1, 2)  # BHWC -> BCHW
        return torch.from_numpy(np.ascontiguousarray(batchMat))
