from __future__ import annotations
from abc import ABC, abstractmethod
from collections import Counter
from typing import Any, Iterable, Iterator, NamedTuple, Sequence, TypeVar
import cv2 as cv
import numpy as np
from config import Config
from host.imagecache import ImageFile
from infer.backend_config import TagDefault
from lib import videorw


# TODO: Mode in which tags below a threshold are only added if they are a superset of tags above the threshold,
# for refining tags with colors for example.


SEP = ", "

# https://github.com/toriato/stable-diffusion-webui-wd14-tagger/blob/a9eacb1eff904552d3012babfa28b57e1d3e295c/tagger/ui.py#L368
kaomojis = {
    "0_0", "(o)_(o)", "+_+", "+_-", "._.", "<o>_<o>", "<|>_<|>", "=_=", ">_<", "3_3", "6_9", ">_o", "@_@", "^_^", "o_o", "u_u", "x_x", "|_|", "||_||"
}



class ThresholdMode(NamedTuple):
    threshold: float
    adaptive: bool
    strict: bool = False

    @staticmethod
    def fromConfig(config: dict, thresholdKey: str, modeKey: str, defaultThreshold: float) -> ThresholdMode:
        threshold = float(config.get(thresholdKey, defaultThreshold))
        thresholdMode = config.get(modeKey, TagDefault.THRESHOLD_MODE)
        match thresholdMode:
            case "fixed":        return ThresholdMode(threshold, False)
            case "adapt_strict": return ThresholdMode(threshold, True, True)
            case "adapt_lax":    return ThresholdMode(threshold, True, False)

        print(f"WARNING: Unrecognized threshold mode for tagging: '{thresholdMode}'")
        return ThresholdMode(threshold, False)

    def __str__(self) -> str:
        threshStr = f"{self.threshold:.3f}"
        if self.adaptive:
            threshStr += " adaptive strict" if self.strict else " adaptive lax"
        return f"Threshold[{threshStr}]"


class ThresholdContext:
    """Adaptive thresholds are global and computed across all probabilities, once per sample and cached.
    With user-definable categories (tag generation overrides), each additional category would put holes into the original category
    and thus possibly change the thresholds for other categories. Global adaptive thresholds are unaffected by category-splits.
    """

    def __init__(self, labels: np.ndarray, probs: np.ndarray, logForFile: str | None = None):
        self.labels = labels
        self.probs = probs
        self.dtype = probs.dtype.type
        self.logForFile = logForFile

        self._sortedProbs: np.ndarray | None = None
        self._diffs: np.ndarray = None

        self._pos: int = 0
        self._clusters: list[tuple[np.floating, np.floating, np.floating]] = []

    def getGroupTags(self, categories: Iterable[TagCategory]) -> list[str]:
        selections: list[np.ndarray] = []

        for cat in categories:
            if not cat.include:
                continue

            catProbs = cat.probs(self.probs)
            threshold: np.floating = self.dtype(cat.mode.threshold)

            if cat.onlyMax:
                index = catProbs.argmax()
                if catProbs[index] > threshold:
                    selections.append(cat.indexes[index:index+1])  # Keep dims

            else:
                if cat.mode.adaptive:
                    threshold = self.calcAdaptiveThreshold(threshold, cat.mode.strict)
                    threshold = max(threshold, self.dtype(cat.minThreshold))

                #print(f"threshold: {threshold}, clusters: {len(self._clusters)}")
                filtered = cat.indexes[catProbs > threshold]
                if filtered.size:
                    selections.append(filtered)

        if not selections:
            return []

        if len(selections) == 1:
            select = selections[0]
        else:
            # Keep the order independent of settings: Because the sorting of probs is stable with regards to the index order in 'select',
            # and custom groups change this order, tie-breaking might flip when tags are placed into separate categories. Hence, sort the selection.
            select = np.concatenate(selections)
            select.sort()

        order  = np.argsort(-self.probs[select], kind="stable")
        select = select[order]
        tags   = self.labels[select].tolist()

        if self.logForFile:
            scores = self.probs[select].tolist()
            scoreText = "\n".join(f"  {s:.05f}  {t}" for t, s in zip(tags, scores))
            print(f"Tag probabilities for {self.logForFile}:\n{scoreText}")

        return tags

    # Repeat mcut with the probs after the largest gap and include clusters with:
    # - Strict: All scores >= threshold.
    # - Lax:    Highest score >= threshold.
    # When threshold is 1.0, this will act like the original mcut and always return the first cluster.
    def calcAdaptiveThreshold(self, threshold: np.floating, strict: bool) -> np.floating:
        prevCut = None
        for hi, lo, cut in self._getProbsClusters():
            if (hi < threshold) or (strict and lo < threshold):
                return cut if prevCut is None else prevCut  # Always include first cluster
            if lo < threshold:
                return cut

            prevCut = cut

        return self.dtype(0.0)

    def _getProbsClusters(self) -> Iterator[tuple[np.floating, np.floating, np.floating]]:
        sortedProbs = self._sortedProbs
        if sortedProbs is None:
            sortedProbs = np.sort(self.probs)[::-1]           # n    view
            self._diffs = sortedProbs[:-1] - sortedProbs[1:]  # n-1  contiguous
            self._sortedProbs = sortedProbs
        else:
            yield from self._clusters

        diffs = self._diffs
        while self._pos < diffs.size:
            lastPos = self._pos
            self._pos += int(diffs[lastPos:].argmax()) + 1  # argmax per iteration takes 1µs and is faster than global argsort or argpartition
            #print(f"gen cluster: {lastPos} - {self._pos-1}")

            hi  = sortedProbs[lastPos]
            lo  = sortedProbs[self._pos - 1]
            cut = (lo + sortedProbs[self._pos]) / 2

            cluster = (hi, lo, cut)
            self._clusters.append(cluster)
            yield cluster  # Yield after updating self._pos and self._clusters because generator might abort

    # Unused, original implementation for reference
    @staticmethod
    def mcutThreshold(probs: np.ndarray):
        """
        Maximum Cut Thresholding (MCut)
        Largeron, C., Moulin, C., & Gery, M. (2012). MCut: A Thresholding Strategy
        for Multi-label Classification. In 11th International Symposium, IDA 2012
        (pp. 172-183).
        """
        sorted_probs = probs[probs.argsort()[::-1]]
        difs = sorted_probs[:-1] - sorted_probs[1:]
        t = difs.argmax()
        thresh = (sorted_probs[t] + sorted_probs[t + 1]) / 2
        return thresh



class TagCategory:
    "minThreshold is only used in adaptive mode"

    __slots__ = ("indexes", "_select", "include", "onlyMax", "mode", "minThreshold")

    def __init__(self, indexes: list[int], mode: ThresholdMode):
        """Precondition: `indexes` are sorted"""
        self.indexes: np.ndarray = np.array(indexes, dtype=np.intp)

        try:
            start = indexes[0]
            end   = indexes[-1] + 1
            contiguous = (end - start == len(indexes))
            self._select = slice(start, end) if contiguous else self.indexes
        except IndexError:
            # Empty categories are not used (not part of CategoryBuilder.sortGroups)
            self._select = slice(0, 0)

        self.include: bool          = True
        self.onlyMax: bool          = False
        self.mode: ThresholdMode    = mode
        self.minThreshold: float    = TagDefault.MIN_THRESHOLD

    def probs(self, probs: np.ndarray) -> np.ndarray:
        return probs[self._select]


    class Builder:
        __slots__ = ("indexes", "include", "onlyMax", "mode")

        def __init__(self):
            self.indexes: list[int]  = []
            self.onlyMax: bool       = False
            self.mode: ThresholdMode = ThresholdMode(0.0, False)

        def build(self) -> TagCategory:
            cat = TagCategory(self.indexes, self.mode)
            cat.onlyMax = self.onlyMax
            return cat



class CategoryBuilder:
    def __init__(self, categories: Sequence[str], categoryOrder: Sequence[str], tagNames: Sequence[str], tagCategories: Sequence[int]):
        self.categories: tuple[str, ...]        = tuple(categories)
        self.tagCategories: tuple[int, ...]     = tuple(tagCategories)
        self.tagNames: np.ndarray               = np.array(tagNames, dtype=object)

        self._tagIndices: dict[str, int]        = {tag: i for i, tag in enumerate(tagNames)}
        self._categoryOrder: tuple[int, ...]    = tuple(categories.index(name) for name in categoryOrder)

        self.origCategories: dict[str, TagCategory] = {}
        self.sortGroups: list[list[TagCategory]]    = []

        self._customThresholds: list[dict] | None = None

        if len(self.tagCategories) != self.tagNames.size:
            raise ValueError("Number of tag names and tag categories do not match")

        if len(self._tagIndices) != self.tagNames.size:
            duplicates = Counter(tagNames) - Counter(self._tagIndices.keys())
            duplicates = ", ".join(x[0] for x in duplicates.most_common(20)) + (", ..." if len(duplicates) > 20 else "")
            raise ValueError(f"Duplicate tag names: {duplicates}")

        if len(set(self._categoryOrder)) != len(categoryOrder):
            raise ValueError(f"Duplicate category names in requested category order")


    def __getitem__(self, categoryName: str) -> TagCategory:
        return self.origCategories[categoryName]

    def update(self, customThresholds: list[dict]):
        """Rebuilds all categories if the given `customThresholds` differ from the last ones.
        The categories will be reset to default values, so they must be reconfigured after calling `update()`.
        """
        # Initially set to sentinel 'None' so it always rebuilds on first update
        if self._customThresholds == customThresholds:
            return

        if self._customThresholds is not None:
            mode = "Rebuilding" if customThresholds else "Clearing"
            print(f"{mode} tag generation overrides")

        self._rebuild(customThresholds)
        self._customThresholds = customThresholds

    def _rebuild(self, customThresholds: list[dict]):
        categoriesFlat = [TagCategory.Builder() for _ in self.categories]
        tagCategories  = list(self.tagCategories)

        # Build custom group categories
        for group in customThresholds:
            groupTags: list[str] = group["tags"]
            if not (groupTags and group.get("enabled")):
                continue

            knownTags: set[str] = self._tagIndices.keys() & groupTags
            if len(knownTags) < len(groupTags):
                # unknownTags can be empty when groupTags contains duplicates (e.g. due to wildcards)
                if unknownTags := ", ".join(sorted(set(groupTags) - knownTags)):
                    print(f"Warning: Tagging model does not know group tags, ignoring: {unknownTags}")
                if not knownTags:
                    continue

            cat = TagCategory.Builder()
            cat.onlyMax = bool(group.get("only_max", TagDefault.GROUP_ONLY_MAX))
            cat.mode = ThresholdMode.fromConfig(group, "threshold", "threshold_mode", TagDefault.GROUP_THRESHOLD)

            groupCatIndex = len(categoriesFlat)
            categoriesFlat.append(cat)

            for tag in knownTags:
                tagCategories[self._tagIndices[tag]] = groupCatIndex

        # Build category index lists, sorted. Each tag is assigned to exactly one category, so it can't generate twice.
        for i, cat in enumerate(tagCategories):
            categoriesFlat[cat].indexes.append(i)

        # Build sortGroups: Tags of custom categories are sorted together with the original category.
        # Filter empty categories: If a tag is defined in multiple groups, last category gets the tag. The others may be empty in this case.
        origCategories = {name: cat.build() for cat, name in zip(categoriesFlat, self.categories, strict=False)}
        sortGroups = [[cat] if cat.indexes.size else [] for cat in origCategories.values()]

        for cat in categoriesFlat[len(self.categories):]:  # Only custom categories
            if not cat.indexes:
                continue

            # Assign tag group to original category for sorting
            catCounts = Counter(self.tagCategories[i] for i in cat.indexes)
            origCatIndex = catCounts.most_common(1)[0][0]
            sortGroups[origCatIndex].append(cat.build())

            # Log
            catStr = self.categories[origCatIndex]
            maxStr = " (only max)" if cat.onlyMax else ""
            tagStr = ", ".join(sorted(self.tagNames[cat.indexes]))
            print(f"Tag generation override with {cat.mode}{maxStr}, sorting into category {catStr!r}:\n  {tagStr}")

        # Sort groups into concatenation order, filter empty
        self.sortGroups = [group for i in self._categoryOrder if (group := sortGroups[i])]
        self.origCategories = origCategories



T = TypeVar("T")

class TagBackend(ABC):
    VIDEO_SAMPLE_FPS = 0.5
    VIDEO_MAX_FRAMES = 48
    VIDEO_BATCH_SIZE = 8

    def __init__(self, config: dict, categories: CategoryBuilder):
        self.categories = categories
        self.sampleCfg: dict[str, Any] = {}
        self.verboseLogs: bool = False

        self.setConfig(config)


    def setConfig(self, config: dict):
        self.sampleCfg = config.get(Config.INFER_PRESET_SAMPLECFG_KEY) or {}
        self.verboseLogs = self.sampleCfg.pop("verbose", False)

    @abstractmethod
    def tag(self, imgFile: ImageFile) -> str:
        ...

    def getTags(self, imgFile: ImageFile, probs: np.ndarray) -> str:
        logForFile = imgFile.file if self.verboseLogs else None
        ctx = ThresholdContext(self.categories.tagNames, probs, logForFile)
        return SEP.join(
            tag
            for group in self.categories.sortGroups
            for tag in ctx.getGroupTags(group)
        )


    @staticmethod
    def loadImageSquare(imgFile: ImageFile, targetSize: int, rgb: bool = False, padColor: int = 255, blendColor: int = 255) -> np.ndarray:
        "Returns channels-last (HWC), fp32 in range [0, 255]"

        imgSrc = imgFile.openCvMat(rgb=rgb, allowGreyscale=False)
        srcHeight, srcWidth, srcChannels = imgSrc.shape

        # Alpha-blend in original resolution
        if srcChannels == 4:
            alpha = imgSrc[:, :, 3:4].astype(np.float32)
            alpha /= 255

            imgSrc = imgSrc[:, :, :3].astype(np.float32)
            imgSrc *= alpha

            if blendColor != 0:
                imgSrc += (1 - alpha) * blendColor

        if srcHeight < srcWidth:
            scaledHeight = round(targetSize * (srcHeight / srcWidth))
            scaledWidth  = targetSize
            padLeft = 0
            padTop  = (targetSize - scaledHeight) // 2
        else:
            scaledHeight = targetSize
            scaledWidth  = round(targetSize * (srcWidth / srcHeight))
            padLeft = (targetSize - scaledWidth) // 2
            padTop  = 0

        interpolation = cv.INTER_LINEAR if max(srcWidth, srcHeight) < targetSize else cv.INTER_AREA
        imgScaled = cv.resize(src=imgSrc, dsize=(scaledWidth, scaledHeight), interpolation=interpolation)

        imgTarget = np.full((targetSize, targetSize, 3), padColor, dtype=np.float32)
        imgTarget[padTop:padTop+scaledHeight, padLeft:padLeft+scaledWidth, :] = imgScaled
        return imgTarget


    @classmethod
    def loadVideoSquare(cls, imgFile: ImageFile, targetSize: int, rgb: bool = False, padColor: int = 255) -> list[np.ndarray]:
        def converterFactory(w: int, h: int):
            scale = min(targetSize/w, targetSize/h)
            w = round(w * scale)
            h = round(h * scale)
            interp = videorw.Interpolation.AREA if scale < 1.0 else videorw.Interpolation.BILINEAR
            format = "rgb24" if rgb else "bgr24"
            return videorw.createFrameConverter(w, h, interpolation=interp, format=format)

        frames = imgFile.getVideoFramesCvMat(cls.VIDEO_SAMPLE_FPS, cls.VIDEO_MAX_FRAMES, converterFactory)
        h, w = frames[0].shape[:2]

        if h < w:
            padLeft = 0
            padTop  = int(targetSize - h) // 2
        else:
            padLeft = int(targetSize - w) // 2
            padTop = 0

        batches = []
        for batchFrames in cls.getVideoBatches(frames):
            imgTarget = np.full((len(batchFrames), targetSize, targetSize, 3), padColor, dtype=np.float32)
            batches.append(imgTarget)

            for i, frame in enumerate(batchFrames):
                imgTarget[i, padTop:padTop+h, padLeft:padLeft+w, :] = frame

        return batches

    @classmethod
    def getVideoBatches(cls, frames: list[T]) -> Iterator[list[T]]:
        numFrames  = len(frames)
        numBatches = np.ceil(numFrames / cls.VIDEO_BATCH_SIZE)
        batchSize  = int(np.ceil(numFrames / numBatches))

        for i in range(0, numFrames, batchSize):
            yield frames[i:i+batchSize]


    @staticmethod
    def removeUnderscore(tag: str) -> str:
        return tag if (tag in kaomojis) else tag.replace("_", " ")
