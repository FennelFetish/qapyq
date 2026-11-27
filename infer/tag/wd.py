import numpy as np
import onnxruntime as ort
import torch # Not used directly, but required for GPU inference
from typing_extensions import override

from host.imagecache import ImageFile
from config import Config
from lib.csv import ColumnNameCsvLoader
from infer.devmap import DevMap
from .tag import CategoryBuilder, TagBackend, ThresholdContext, ThresholdMode


class WDTag(TagBackend):
    DEFAULT_GENERAL_THRESH = 0.35
    DEFAULT_CHAR_THRESH = 0.85

    def __init__(self, config: dict):
        super().__init__()
        self.categories = SelectedTagsLoader.loadLabels(config["csv_path"])
        self.setConfig(config)

        # https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html#preload-dlls
        #ort.preload_dlls(cuda=True, cudnn=True, msvc=True, directory="")

        sessOpts = ort.SessionOptions()
        sessOpts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

        # https://onnxruntime.ai/docs/api/python/api_summary.html
        # https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html#configuration-options
        # CUDAExecutionProvider needs 'import torch'
        providers = DevMap.getOnnxProviders()

        self.model = ort.InferenceSession(config["model_path"], sess_options=sessOpts, providers=providers)
        _, height, width, _ = self.model.get_inputs()[0].shape
        self.modelTargetSize = height

        self.inputName = self.model.get_inputs()[0].name
        self.outputNames = [self.model.get_outputs()[0].name]


    @override
    def setConfig(self, config: dict):
        sample: dict = config.get(Config.INFER_PRESET_SAMPLECFG_KEY, {})

        customThresholds = sample.get("group_thresholds", [])
        self.categories.update(customThresholds)

        general = self.categories["general"]
        general.include = bool(sample.get("include_general", True))
        general.mode = ThresholdMode.fromConfig(sample, "threshold", "threshold_mode", self.DEFAULT_GENERAL_THRESH)
        general.minThreshold = self.MIN_THRESH

        character = self.categories["character"]
        character.include = bool(sample.get("include_characters", True))
        character.onlyMax = bool(sample.get("character_only_max", True))
        character.mode = ThresholdMode.fromConfig(sample, "character_threshold", "character_threshold_mode", self.DEFAULT_CHAR_THRESH)
        character.minThreshold = self.MIN_CHAR_THRESH

        rating = self.categories["rating"]
        rating.include = bool(sample.get("include_ratings", False))
        rating.onlyMax = True
        rating.minThreshold = 0.0


    def _loadImage(self, imgFile: ImageFile) -> np.ndarray:
        img = self.loadImageSquare(imgFile, self.modelTargetSize)
        img = np.expand_dims(img, axis=0)
        return img

    def _loadVideo(self, imgFile: ImageFile) -> list[np.ndarray]:
        return self.loadVideoSquare(imgFile, self.modelTargetSize)


    @override
    def tag(self, imgFile: ImageFile) -> str:
        preds: np.ndarray = None

        if imgFile.isVideo():
            for batch in self._loadVideo(imgFile):
                predsBatch: np.ndarray = self.model.run(self.outputNames, {self.inputName: batch})[0]
                predsBatch = predsBatch.mean(axis=0)
                preds = predsBatch if preds is None else np.maximum(preds, predsBatch, out=preds)

        else:
            img = self._loadImage(imgFile)
            preds = self.model.run(self.outputNames, {self.inputName: img})[0][0]

        threshCtx = ThresholdContext(self.categories.tagNames, preds)
        groups = [threshCtx.getGroupTags(group) for group in self.categories.sortGroups]
        return self.SEP.join(filter(None, groups))



class SelectedTagsLoader(ColumnNameCsvLoader):
    CATEGORIES     = ("general", "character", "rating")
    CATEGORY_ORDER = ("rating", "character", "general")
    CATEGORY_INDEX = {
        0: 0,  # general
        4: 1,  # character
        9: 2,  # rating
    }

    RENAMES = {
        "general":      "rating general",
        "sensitive":    "rating sensitive",
        "questionable": "rating questionable",
        "explicit":     "rating explicit"
    }

    def __init__(self):
        super().__init__()
        self.setColumnNames("name", "category")

        self.tagNames = list[str]()
        self.tagCategories = list[int]()

    def processRow(self, rowIndex: int, values: list[str]):
        name, categoryStr = values

        name = TagBackend.removeUnderscore(name)
        name = self.RENAMES.get(name, name)
        self.tagNames.append(name)

        try:
            category = int(categoryStr)
            category = self.CATEGORY_INDEX[category]
            self.tagCategories.append(category)
        except (KeyError, ValueError):
            raise ValueError(f"Invalid category in CSV file on row {rowIndex+1}: {categoryStr!r}")

    @classmethod
    def loadLabels(cls, csvPath: str) -> CategoryBuilder:
        loader = SelectedTagsLoader()
        loader.load(csvPath)
        return CategoryBuilder(cls.CATEGORIES, cls.CATEGORY_ORDER, loader.tagNames, loader.tagCategories)
