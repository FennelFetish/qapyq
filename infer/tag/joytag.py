import os, torch
import torch.amp.autocast_mode
import torchvision.transforms.functional as functional
import numpy as np
from typing_extensions import override

from host.imagecache import ImageFile
from config import Config
from infer import precision
from infer.devmap import DevMap
from .JoytagModels import VisionModel
from .tag import CategoryBuilder, TagBackend, ThresholdContext, ThresholdMode


class JoyTag(TagBackend):
    CATEGORIES = ("general",)
    DEFAULT_THRESH = 0.4

    MEAN = [0.48145466, 0.4578275,  0.40821073]
    STD  = [0.26862954, 0.26130258, 0.27577711]


    def __init__(self, config: dict):
        super().__init__()

        half, bf16 = precision.Config.getHalfBf16(config)
        self.device, self.dtype = DevMap.getTorchDeviceDtype(half, bf16)

        modelDir: str = config["model_path"]
        self.model = VisionModel.load_model(modelDir).to(self.device).eval()

        modelDtype = precision.getModelMajorityDtype(self.model)
        self.autocastEnabled = (self.dtype != modelDtype)

        self.categories = self._loadCategories(modelDir)
        self.setConfig(config)

        # Log dtype
        msg = f"Loaded JoyTag as {str(modelDtype).removeprefix('torch.')}"
        if self.autocastEnabled:
            msg += f", autocast to {str(self.dtype).removeprefix('torch.')}"
        print(msg)


    def _loadCategories(self, modelDir: str) -> CategoryBuilder:
        tagsPath = os.path.join(modelDir, "top_tags.txt")
        with open(tagsPath, 'r') as file:
            lines = (self.removeUnderscore(line.strip()) for line in file.readlines())
            topTags = list(filter(None, lines))

        tagCategories = [0] * len(topTags)
        return CategoryBuilder(self.CATEGORIES, self.CATEGORIES, topTags, tagCategories)


    @override
    def setConfig(self, config: dict):
        sample: dict = config.get(Config.INFER_PRESET_SAMPLECFG_KEY, {})

        customThresholds = sample.get("group_thresholds", [])
        self.categories.update(customThresholds)

        general = self.categories["general"]
        general.include = True
        general.mode = ThresholdMode.fromConfig(sample, "threshold", "threshold_mode", self.DEFAULT_THRESH)


    @classmethod
    def _prepareTensor(cls, batchMat: np.ndarray) -> torch.Tensor:
        batchMat = batchMat.transpose(0, 3, 1, 2) # BHWC -> BCHW
        batchTensor = torch.tensor(batchMat, dtype=torch.float32)
        batchTensor /= 255.0

        for img in batchTensor:
            functional.normalize(img, mean=cls.MEAN, std=cls.STD, inplace=True)

        return batchTensor


    @override
    def tag(self, imgFile: ImageFile) -> str:
        preds: torch.Tensor = None

        if imgFile.isVideo():
            for batch in self.loadVideoSquare(imgFile, self.model.image_size, rgb=True):
                batchPreds = self._predict(batch).mean(0)
                preds = batchPreds if preds is None else torch.maximum(preds, batchPreds, out=preds)

        else:
            img = self.loadImageSquare(imgFile, self.model.image_size, rgb=True)
            preds = self._predict(img[None])[0]

        return ThresholdContext.getTags(self.categories, preds.cpu().numpy())


    @torch.inference_mode()
    def _predict(self, batchMat: np.ndarray) -> torch.Tensor:
        batchTensor = self._prepareTensor(batchMat)
        batch = { "image": batchTensor.to(self.device) }

        # Autocast keeps LayerNorm and softmax in fp32, which is the only safe 16-bit mode
        with torch.amp.autocast_mode.autocast(self.device.type, dtype=self.dtype, enabled=self.autocastEnabled):
            predictions: dict[str, torch.Tensor] = self.model(batch)
        return predictions["tags"].float().sigmoid()
