import os
from itertools import chain
from typing import NamedTuple
import numpy as np
import cv2 as cv
import torch # Not used directly, but required for GPU inference
import onnxruntime as ort
from tokenizers import Tokenizer
from host.imagecache import ImageFile
from infer.devmap import DevMap


# An encoder output: OrtValue that stays on the GPU with the CUDA provider. Numpy with other providers.
OrtTensor = ort.OrtValue | np.ndarray


class OnnxFiles(NamedTuple):
    imgEncoder: str
    langEncoder: str
    decoder: str

    @classmethod
    def findPaths(cls, modelDir: str, providerName: str) -> 'OnnxFiles':
        """Finds the ONNX model files in the folder: image_encoder, language_encoder, decoder"""

        allExclude = []
        if "CUDA" not in providerName:
            allExclude.append("fused")
        if "CPU" in providerName:
            allExclude.append("fp16")

        with os.scandir(modelDir) as dir:
            files = [entry.name for entry in dir if entry.is_file() and entry.name.lower().endswith(".onnx")]

        imgEncoder  = cls._getFile(files, allExclude, "image", "encoder")
        langEncoder = cls._getFile(files, allExclude, "language", "encoder")
        decoder     = cls._getFile(files, allExclude, "decoder", exclude=["point"])

        return OnnxFiles(
            os.path.join(modelDir, imgEncoder),
            os.path.join(modelDir, langEncoder),
            os.path.join(modelDir, decoder),
        )

    @classmethod
    def _getFile(cls, files: list[str], allExclude: list[str], *parts: str, exclude: list[str] | None = None) -> str:
        withParts  = [f for f in files     if (fLower := f.lower()) and all((p in fLower) for p in parts)]
        candidates = [f for f in withParts if (fLower := f.lower()) and all((e not in fLower) for e in chain(allExclude, exclude or ()))]

        if candidates:
            candidates.sort(key=cls._sortKey)
            return candidates[0]

        msg = f"Could not find {'_'.join(parts)!r} ONNX file for SAM3."
        if invalid := sorted(f"  {f}" for f in withParts):
            msg += f" Not eligible for this device:\n" + "\n".join(invalid)
        raise FileNotFoundError(msg)

    @staticmethod
    def _sortKey(file: str) -> tuple:
        file = file.lower()
        return (
            0 if "fp16" in file else 1,  # Prioritize fp16 for GPU
            0 if "fused" in file else 1, # Prioritize fused for CUDA
            0 if "int8" in file else 1,  # Prioritize int8 for CPU
        )



class ImgFeatures(NamedTuple):
    file: str
    size: tuple[int, int]  # w, h
    features: dict[str, OrtTensor]

class PromptCache(NamedTuple):
    classes: list[str]
    encodings: list[tuple[OrtTensor, OrtTensor]]



class Sam3Mask:
    """SAM 3 image text-prompt segmentation via the wkentaro/sam3-onnx graphs.

    Loads the image encoder, language encoder and detector graphs from a model directory.
    Only the image text-prompt path is implemented: no box/point prompts, no video tracking.

    The image encoder is the expensive stage and its features are cached for the last file.
    Prompt encodings are cached for the last prompt list.
    """

    IMAGE_SIZE  = 1008
    TEXT_LENGTH = 32
    MAX_BOXES   = 16

    TOKENIZER_PATH = "./res/tokenizer/clip-vit-large-patch14/tokenizer.json"

    # Image encoder outputs the text detector consumes. Fetching these alone skips
    # vision_pos_enc_0/1, which nothing on the image path reads.
    IMAGE_FEATURES   = ("vision_pos_enc_2", "backbone_fpn_0", "backbone_fpn_1", "backbone_fpn_2")
    LANGUAGE_OUTPUTS = ("text_attention_mask", "text_memory")
    DECODER_OUTPUTS  = ("scores", "masks")


    def __init__(self, config: dict):
        self._providers = DevMap.getOnnxProviders()
        requestedProvider = self._providers[0] if isinstance(self._providers[0], str) else self._providers[0][0]

        self.paths = OnnxFiles.findPaths(config["model_path"], requestedProvider)

        self._sessOpts = ort.SessionOptions()
        self._sessOpts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self._sessOpts.add_session_config_entry("session.use_env_allocators", "1")  # Slightly reduces VRAM usage for CUDA

        # CLIP BPE tokenizer, matching the text encoder's vocabulary
        self.tokenizer: Tokenizer = Tokenizer.from_file(self.TOKENIZER_PATH)

        self._imageEncoder: ort.InferenceSession | None     = None
        self._languageEncoder: ort.InferenceSession | None  = None
        self._decoder: ort.InferenceSession | None          = None

        # For text-only prompts: all box slots are padding, so their labels don't matter.
        self._boxCoords = np.zeros((self.MAX_BOXES, 1, 4), dtype=np.float32)
        self._boxLabels = np.ones((self.MAX_BOXES, 1), dtype=np.int64)
        self._boxMasks  = np.ones((1, self.MAX_BOXES), dtype=np.bool_)

        # Cache of the encoded prompt list. A batch reuses the same prompts for every file.
        self._promptCache: PromptCache | None = None

        # Cache of the last encoded image, so repeated runs on the same file skip the vision encoder.
        self._imageCache: ImgFeatures | None = None

        # Preload models
        print("Loading SAM3 ONNX models:\n"
             f"  Image encoder:    {self.paths.imgEncoder}\n"
             f"  Language encoder: {self.paths.langEncoder}\n"
             f"  Decoder:          {self.paths.decoder}",
             flush=True)

        _ = self.imageEncoder, self.languageEncoder, self.decoder

        # Only CUDA can pass its outputs to the next graph without a copy: MIGraphX and ROCm have no device binding here.
        actualProviders = set(self.imageEncoder.get_providers())
        self._outputDevice: str | None = "cuda" if "CUDAExecutionProvider" in actualProviders else None

        if requestedProvider not in actualProviders:
            print(f"Warning: Could not initialize the requested {requestedProvider}")


    def setConfig(self, config: dict):
        """Worker contract hook. The sampling configuration doesn't apply to this backend."""
        pass


    @property
    def imageEncoder(self) -> ort.InferenceSession:
        """The vision encoder session, reloaded on demand after an unload."""
        if self._imageEncoder is None:
            self._imageEncoder = ort.InferenceSession(self.paths.imgEncoder, sess_options=self._sessOpts, providers=self._providers)
        return self._imageEncoder

    @property
    def languageEncoder(self) -> ort.InferenceSession:
        """The CLIP text encoder session, reloaded on demand after an unload."""
        if self._languageEncoder is None:
            self._languageEncoder = ort.InferenceSession(self.paths.langEncoder, sess_options=self._sessOpts, providers=self._providers)
        return self._languageEncoder

    @property
    def decoder(self) -> ort.InferenceSession:
        """The detector/segmentation head session."""
        # ONNX Runtime's CUDA ScatterND kernel warns once at kernel creation that reduction=='none' is only correct if indices are not duplicated.
        # The only ScatterND in the loaded graphs is the geometry encoder scattering its 17 prompt tokens (16 box slots + CLS) into the sequence buffer.
        # ORT cannot analyze the indices, but that scatter enumerates its (17, 1, 256) buffer exactly once, so the warning is expected and harmless.
        if self._decoder is None:
            self._decoder = ort.InferenceSession(self.paths.decoder, sess_options=self._sessOpts, providers=self._providers)
        return self._decoder


    def _runOnDevice(self, session: ort.InferenceSession, outputNames: tuple[str, ...], inputs: dict[str, np.ndarray]) -> list[OrtTensor]:
        """Run a graph and keep its outputs on the GPU when it runs on CUDA.

        Assumes every input is a CPU numpy array. The decoder takes OrtValues in its
        input feed, so with CUDA the encoder features and prompt encodings go straight
        into the next graph instead of being copied to the CPU and back.
        Other providers return numpy arrays, as `session.run` does.
        """
        if self._outputDevice is None:
            return session.run(outputNames, inputs)

        binding = session.io_binding()
        for name, value in inputs.items():
            binding.bind_cpu_input(name, value)
        for name in outputNames:
            binding.bind_output(name, self._outputDevice)

        session.run_with_iobinding(binding)
        return binding.get_outputs()


    def mask(self, imgFile: ImageFile, threshold: float, classes: list[str]) -> bytes:
        """Segment every instance of every prompt and return one union mask.

        Assumes `classes` holds short noun phrases (one concept each).
        Returns a greyscale uint8 mask (0/255) at the image's original size,
        row-major, as raw bytes. Images only.
        """
        if imgFile.isVideo():
            raise NotImplementedError("SAM3 segmentation is only implemented for images")

        if not classes:
            raise ValueError("SAM3 segmentation requires at least one prompt (class)")

        features, w, h = self._getImageFeatures(imgFile)

        # Union of all instances of all prompts, each prompt resized once.
        union = np.zeros((h, w), dtype=np.float32)
        for langMask, langFeatures in self._getPromptEncodings(classes):
            scores, masks = self._decodePrompt(features, langMask, langFeatures)
            if len(scores) == 0:
                continue

            # The exported decoder already discards detections below 0.5 at export time, so any value <= 0.5 behaves exactly like 0.5.
            selected = scores >= threshold
            if not selected.any():
                continue

            # Union of all instances of this concept, then upscale in one step.
            mask = np.max(masks[selected, 0], axis=0)
            mask = cv.resize(mask, (w, h), interpolation=cv.INTER_LINEAR)
            np.maximum(union, mask, out=union)

        result = np.asarray(union > 0.5, dtype=np.uint8)
        result *= 255
        return result.tobytes()


    def _getImageFeatures(self, imgFile: ImageFile) -> tuple[dict[str, OrtTensor], int, int]:
        """Return the decoder features and original size (width, height) of the image.

        Re-encodes only when the file changed, so repeated runs on the same
        image with different prompts skip the vision encoder. The features are
        cached as returned by the encoder, which keeps them on the GPU with CUDA.
        """
        cache = self._imageCache
        if (cache is not None) and (cache.file == imgFile.file):
            return cache.features, *cache.size

        mat = imgFile.openCvMat(rgb=True, forceRGB=True)
        h, w = mat.shape[:2]

        interp  = cv.INTER_LINEAR if min(w, h) < self.IMAGE_SIZE else cv.INTER_AREA
        mat = cv.resize(mat, (self.IMAGE_SIZE, self.IMAGE_SIZE), interpolation=interp)
        mat = mat.transpose(2, 0, 1) # HWC -> CHW

        # The graph casts to float32, scales by 1/255 and normalizes with mean=std=0.5
        outputs = self._runOnDevice(self.imageEncoder, self.IMAGE_FEATURES, {"image": mat})
        features = dict(zip(self.IMAGE_FEATURES, outputs))
        self._imageCache = ImgFeatures(imgFile.file, (w, h), features)
        return features, w, h


    def _getPromptEncodings(self, classes: list[str]) -> list[tuple[OrtTensor, OrtTensor]]:
        """Return the encoded (language_mask, language_features) per prompt, cached for the last classes."""
        cache = self._promptCache
        if (cache is not None) and (cache.classes == classes):
            return cache.encodings

        # Tokenize all prompts before the first graph run, so an over-long prompt fails before any inference.
        # NOTE: CLIP's BPE was trained on lowercase text; the reference tokenizer doesn't normalize case, this one does.
        tokens = [self._tokenize(prompt) for prompt in classes]
        encodings = [self._encodePrompt(promptTokens) for promptTokens in tokens]

        self._promptCache = PromptCache(list(classes), encodings)
        return encodings

    def _tokenize(self, text: str) -> np.ndarray:
        """Tokenize one prompt into the graph's [1, 32] int64 token ids.

        Follows the reference: start token + BPE tokens + end token,
        then zero-padded (not padded with the end token).
        """
        tokenIds = self.tokenizer.encode(text, add_special_tokens=True).ids
        if len(tokenIds) > self.TEXT_LENGTH:
            raise ValueError(f"SAM3 prompt exceeds {self.TEXT_LENGTH} tokens ({len(tokenIds)}): '{text}'")

        tokens = np.zeros((1, self.TEXT_LENGTH), dtype=np.int64)
        tokens[0, :len(tokenIds)] = tokenIds
        return tokens


    def _encodePrompt(self, tokens: np.ndarray) -> tuple[OrtTensor, OrtTensor]:
        """Run the language encoder for one tokenized prompt. The graph is batch size 1."""
        langMask, langFeatures = self._runOnDevice(self.languageEncoder, self.LANGUAGE_OUTPUTS, {"tokens": tokens})
        return langMask, langFeatures

    def _decodePrompt(self, features: dict[str, OrtTensor], langMask: OrtTensor, langFeatures: OrtTensor) -> tuple[np.ndarray, np.ndarray]:
        """Run the detector for one prompt.

        Takes the encoder outputs as returned by `_runOnDevice`, so on CUDA they
        are still on the GPU and are not copied back. The scores and masks are
        returned as numpy arrays, as the mask math needs them on the CPU.
        Returns the instance scores and their sigmoid masks [N, 1, 288, 288].
        Detections below the decoder's hardcoded 0.5 are dropped.
        """
        inputs = {
            **features,
            "language_mask": langMask,
            "language_features": langFeatures,
            "box_coords": self._boxCoords,
            "box_labels": self._boxLabels,
            "box_masks": self._boxMasks,
        }
        scores, masks = self.decoder.run(self.DECODER_OUTPUTS, inputs)
        return scores, masks
