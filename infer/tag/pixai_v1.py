import numpy as np
import torch
from transformers import AutoModel
from typing_extensions import override

from config import Config
from host.imagecache import ImageFile
from infer.devmap import DevMap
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

        device, dtype = DevMap.getTorchDeviceDtype()
        self.device = device
        self.dtype = dtype

        modelPath = config["model_path"]
        self.model = AutoModel.from_pretrained(modelPath, trust_remote_code=True, dtype=dtype)
        self.model.to(device).eval()

        modelConfig = self.model.config
        self.imgInputSize = int(modelConfig.img_size)
        self.defaultThresholds: dict[str, float] = modelConfig.category_best_threshold or {}

        self.categories = self._loadCategories(modelConfig)
        self.setConfig(config)

    def _loadCategories(self, modelConfig) -> CategoryBuilder:
        categorySizes: list[tuple[str, int]] = list(modelConfig.tags_split)
        categories = [cat[0] for cat in categorySizes]

        tagNames: list[str] = []
        for name in modelConfig.tags:
            name = self.removeUnderscore(name)
            name = self.RENAMES.get(name, name)
            tagNames.append(name)

        tagCategories: list[int] = []
        for catIndex, (_, count) in enumerate(categorySizes):
            tagCategories.extend(catIndex for _ in range(count))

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
        preds: np.ndarray = None

        if imgFile.isVideo():
            for batch in self.loadVideoSquare(imgFile, self.imgInputSize, rgb=True, padColor=0):
                predsBatch = self._predict(batch).mean(0)
                preds = predsBatch if preds is None else np.maximum(preds, predsBatch, out=preds)
        else:
            img = self.loadImageSquare(imgFile, self.imgInputSize, rgb=True, padColor=0, blendColor=255)
            preds = self._predict(img[None])[0]

        threshCtx = ThresholdContext(self.categories.tagNames, preds)
        groups = [threshCtx.getGroupTags(group) for group in self.categories.sortGroups]
        return self.SEP.join(filter(None, groups))


    @torch.inference_mode()
    def _predict(self, batchMat: np.ndarray) -> np.ndarray:
        """Return per-tag sigmoid probabilities with shape (batch, numTags)."""
        batchTensor = self._prepareTensor(batchMat).to(self.device, dtype=self.dtype)
        logits: torch.Tensor = self.model(batchTensor)
        return logits.sigmoid().to("cpu", dtype=torch.float32).numpy()


    @staticmethod
    def _prepareTensor(batchMat: np.ndarray) -> torch.Tensor:
        # Normalize, mean=0.5, std=0.5
        batchMat /= 255/2
        batchMat -= 1

        batchMat = batchMat.transpose(0, 3, 1, 2)  # BHWC -> BCHW
        return torch.from_numpy(np.ascontiguousarray(batchMat))
