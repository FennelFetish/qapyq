import os, torch
import torch.amp.autocast_mode
import torchvision.transforms.functional as functional
import numpy as np
from typing_extensions import override

from host.imagecache import ImageFile
from config import Config
from infer.devmap import DevMap
from .JoytagModels import VisionModel
from .tag import CategoryBuilder, TagBackend, ThresholdContext, ThresholdMode


class JoyTag(TagBackend):
    CATEGORIES = ("general",)
    DEFAULT_THRESH = 0.4

    def __init__(self, config: dict):
        super().__init__()

        self.device, _ = DevMap.getTorchDeviceDtype()

        modelDir: str = config["model_path"]
        self.model = VisionModel.load_model(modelDir).to(self.device).eval()

        tagsPath = os.path.join(modelDir, "top_tags.txt")
        with open(tagsPath, 'r') as file:
            lines = (self.removeUnderscore(line.strip()) for line in file.readlines())
            topTags = [line for line in lines if line]

        tagCategories = [0] * len(topTags)
        self.categories = CategoryBuilder(self.CATEGORIES, self.CATEGORIES, topTags, tagCategories)
        self.setConfig(config)


    @override
    def setConfig(self, config: dict):
        sample: dict = config.get(Config.INFER_PRESET_SAMPLECFG_KEY, {})

        customThresholds = sample.get("group_thresholds", [])
        self.categories.update(customThresholds)

        general = self.categories["general"]
        general.include = True
        general.mode = ThresholdMode.fromConfig(sample, "threshold", "threshold_mode", self.DEFAULT_THRESH)
        general.minThreshold = self.MIN_THRESH


    @staticmethod
    def _prepareTensor(batchMat: np.ndarray) -> torch.Tensor:
        batchMat = batchMat.transpose(0, 3, 1, 2) # BHWC -> BCHW
        batchTensor = torch.tensor(batchMat, dtype=torch.float32)
        batchTensor /= 255.0

        for img in batchTensor:
            functional.normalize(img, mean=[0.48145466, 0.4578275, 0.40821073], std=[0.26862954, 0.26130258, 0.27577711], inplace=True)

        return batchTensor


    @override
    def tag(self, imgFile: ImageFile):
        preds: torch.Tensor = None

        if imgFile.isVideo():
            for batch in self.loadVideoSquare(imgFile, self.model.image_size, rgb=True):
                batchPreds = self._predict(batch).mean(0)
                preds = batchPreds if preds is None else torch.maximum(preds, batchPreds, out=preds)

        else:
            img = self.loadImageSquare(imgFile, self.model.image_size, rgb=True)
            preds = self._predict(img[None])[0]

        threshCtx = ThresholdContext(self.categories.tagNames, preds.cpu().numpy())
        groups = [threshCtx.getGroupTags(group) for group in self.categories.sortGroups]
        return self.SEP.join(filter(None, groups))


    @torch.inference_mode()
    def _predict(self, batchMat: np.ndarray) -> torch.Tensor:
        batchTensor = self._prepareTensor(batchMat)
        batch = { "image": batchTensor.to(self.device) }

        with torch.amp.autocast_mode.autocast(self.device.type, enabled=True):
            predictions: dict[str, torch.Tensor] = self.model(batch)
            return predictions["tags"].sigmoid()
