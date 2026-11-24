import numpy as np
import onnxruntime as ort
import torch # Not used directly, but required for GPU inference
from typing_extensions import override

from host.imagecache import ImageFile
from config import Config
from lib.csv import ColumnNameCsvLoader
from infer.devmap import DevMap
from .tag import TagBackend, TagCategory, ThresholdMode


class WDTag(TagBackend):
    DEFAULT_GENERAL_THRESH = 0.35
    DEFAULT_CHAR_THRESH = 0.85

    def __init__(self, config: dict):
        super().__init__()
        self.tagNames, indexes = SelectedTagsLoader.loadLabels(config["csv_path"])

        self.general   = TagCategory(indexes.general, self.MIN_THRESH)
        self.character = TagCategory(indexes.character, self.MIN_CHAR_THRESH)
        self.ratings   = TagCategory(indexes.rating, 0.0)
        self.ratings.onlyMax = True

        self.setConfig(config)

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
        config = config.get(Config.INFER_PRESET_SAMPLECFG_KEY, {})

        self.general.include = bool(config.get("include_general", True))
        self.general.mode = ThresholdMode.fromConfig(config, "threshold", "threshold_mode", self.DEFAULT_GENERAL_THRESH)

        self.character.include = bool(config.get("include_characters", True))
        self.character.onlyMax = bool(config.get("character_only_max", True))
        self.character.mode = ThresholdMode.fromConfig(config, "character_threshold", "character_threshold_mode", self.DEFAULT_CHAR_THRESH)

        self.ratings.include = bool(config.get("include_ratings", False))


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

        tagGroups = self.predsToTags(preds)
        tags = self.SEP.join(filter(None, tagGroups))
        return tags


    def predsToTags(self, preds: np.ndarray) -> tuple[str, ...]:
        labels: list[tuple[str, float]] = list(zip(self.tagNames, preds.tolist()))

        # Rating: Only max, no threshold
        if rating := self.ratings.getPredictedTags(labels):
            rating = "rating " + rating

        generalTags = self.general.getPredictedTags(labels)
        characterTags = self.character.getPredictedTags(labels)

        return rating, characterTags, generalTags



class SelectedTagsLoader(ColumnNameCsvLoader):
    class CategoryIndexes:
        def __init__(self):
            self.general: list[int]   = []
            self.character: list[int] = []
            self.rating: list[int]    = []

    def __init__(self):
        super().__init__()
        self.setColumnNames("name", "category")

        self.tagNames = list[str]()
        self.indexes = self.CategoryIndexes()

    def processRow(self, rowIndex: int, values: list[str]):
        name, category = values
        self.tagNames.append(TagBackend.removeUnderscore(name))

        try:
            match int(category):
                case 0: self.indexes.general.append(rowIndex)
                case 4: self.indexes.character.append(rowIndex)
                case 9: self.indexes.rating.append(rowIndex)
                case _:
                    raise ValueError()

        except ValueError:
            raise ValueError(f"Invalid category in CSV file on row {rowIndex+1}: {category}")

    @staticmethod
    def loadLabels(csvPath: str) -> tuple[list[str], CategoryIndexes]:
        loader = SelectedTagsLoader()
        loader.load(csvPath)
        return loader.tagNames, loader.indexes
