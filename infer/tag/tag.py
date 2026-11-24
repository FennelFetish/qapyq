from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Iterable, NamedTuple, TypeVar
import cv2 as cv
import numpy as np
from host.imagecache import ImageFile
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
        thresholdMode = config.get(modeKey, "fixed")
        match thresholdMode:
            case "fixed":        return ThresholdMode(threshold, False)
            case "adapt_strict": return ThresholdMode(threshold, True, True)
            case "adapt_lax":    return ThresholdMode(threshold, True, False)

        print(f"WARNING: Unrecognized threshold mode for tagging: '{thresholdMode}'")
        return ThresholdMode(threshold, False)


    # Repeat mcut with the probs after the largest gap and include clusters with:
    # - Strict: All scores >= threshold.
    # - Lax:    Highest score >= threshold.
    # When threshold is 1.0, this will act like the original mcut and always return the first cluster.
    def calcAdaptiveThreshold(self, probs: np.ndarray) -> float:
        lastThresh = float("inf")
        for clusterHi, clusterLo, nextHi in self._getProbsClusters(probs):
            if (clusterHi < self.threshold) or (self.strict and clusterLo < self.threshold):
                # Always include first cluster
                if lastThresh > 1.0:
                    lastThresh = float(clusterLo + nextHi) / 2
                break

            lastThresh = float(clusterLo + nextHi) / 2
            if clusterLo < self.threshold:
                break

        #print(f"> Adaptive Threshold: {lastThresh}")
        return lastThresh

    @staticmethod
    def _getProbsClusters(probs: np.ndarray):
        sortedProbs = probs[probs.argsort()[::-1]]  # n
        difs = sortedProbs[:-1] - sortedProbs[1:]   # n-1
        count = len(sortedProbs)

        idx = 0
        while idx < count:
            i = int(difs.argmax())

            #print(f"prob cluster[{idx}-{idx+i}]: {sortedProbs[idx]} - {sortedProbs[idx+i]}")
            yield sortedProbs[idx], sortedProbs[idx+i], sortedProbs[idx+i+1]

            idx += i + 1
            difs = difs[i+1:]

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

    def __init__(self, indexes: list[int], minThreshold: float):
        self.indexes: list[int]     = indexes
        self.include: bool          = False
        self.onlyMax: bool          = False
        self.mode: ThresholdMode    = ThresholdMode(0.0, False)
        self.minThreshold: float    = minThreshold

    def getPredictedTags(self, labelScores: list[tuple[str, float]]) -> str:
        if not self.include:
            return ""

        if self.onlyMax:
            tag, score = max(self.nameScores(labelScores), key=self.scoreKey)
            return tag if score > self.mode.threshold else ""
        else:
            return self.processPreds(labelScores)

    def processPreds(self, labels: list[tuple[str, float]]) -> str:
        """Join all tag names above the threshold, highest score first.

        Adaptive modes compute the threshold from the scores in `indexes` only.
        """
        if self.mode.adaptive:
            probs = np.fromiter((x[1] for x in self.nameScores(labels)), dtype=float, count=len(self.indexes))
            threshold = self.mode.calcAdaptiveThreshold(probs)
            threshold = max(threshold, self.minThreshold)
        else:
            threshold = self.mode.threshold

        sortedNames = sorted(
            (x for x in self.nameScores(labels) if x[1] > threshold),
            key=self.scoreKey,
            reverse=True,
        )
        return SEP.join(x[0] for x in sortedNames)

    def nameScores(self, labels: list[tuple[str, float]]) -> Iterable[tuple[str, float]]:
        return (labels[i] for i in self.indexes)

    @staticmethod
    def scoreKey(x: tuple[str, float]) -> float:
        return x[1]



T = TypeVar("T")

class TagBackend(ABC):
    SEP = SEP

    MIN_THRESH = 0.01
    MIN_CHAR_THRESH = 0.15

    VIDEO_SAMPLE_FPS = 0.5
    VIDEO_MAX_FRAMES = 48
    VIDEO_BATCH_SIZE = 8


    @abstractmethod
    def setConfig(self, config: dict):
        ...

    @abstractmethod
    def tag(self, imgFile: ImageFile) -> str:
        ...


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
    def getVideoBatches(cls, frames: list[T]) -> Iterable[list[T]]:
        numFrames  = len(frames)
        numBatches = np.ceil(numFrames / cls.VIDEO_BATCH_SIZE)
        batchSize  = int(np.ceil(numFrames / numBatches))

        for i in range(0, numFrames, batchSize):
            yield frames[i:i+batchSize]


    @staticmethod
    def removeUnderscore(tag: str) -> str:
        return tag if (tag in kaomojis) else tag.replace("_", " ")
