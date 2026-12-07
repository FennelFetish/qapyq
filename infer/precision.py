from __future__ import annotations
from typing import NamedTuple, TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np
    import torch
    from transformers import PreTrainedModel


class Config:
    FP16    = "fp16"
    BF16    = "bf16"
    AUTO    = "auto"

    DEFAULT = FP16
    KEY     = "precision"

    @classmethod
    def getHalfBf16(cls, config: dict) -> tuple[bool, bool]:
        match val := config.get(cls.KEY):
            case cls.FP16:  return True, False
            case cls.BF16:  return True, True
            case cls.AUTO:  return False, True

        print(f"Warning: Fallback to default precision ({cls.DEFAULT}) due to unknown setting: {val!r}")
        return True, False



class Onnx:
    _ONNX_TO_NUMPY: dict[str, type[np.generic]] = {}

    @classmethod
    def numpyDtype(cls, onnxType: str) -> type[np.generic]:
        if not cls._ONNX_TO_NUMPY:
            import numpy as np
            cls._ONNX_TO_NUMPY = {
                "tensor(float)":    np.float32,
                "tensor(double)":   np.float64,
                "tensor(float16)":  np.float16,
                "tensor(int8)":     np.int8,
                "tensor(uint8)":    np.uint8,
                "tensor(int16)":    np.int16,
                "tensor(uint16)":   np.uint16,
                "tensor(int32)":    np.int32,
                "tensor(uint32)":   np.uint32,
                "tensor(int64)":    np.int64,
                "tensor(uint64)":   np.uint64,
                "tensor(bool)":     np.bool_,
            }

        try:
            return cls._ONNX_TO_NUMPY[onnxType]
        except KeyError:
            raise ValueError(f"Unknown ONNX dtype: {onnxType!r}")



class SafetensorsHeader:
    FLOATING = frozenset(("F32", "BF16", "F16"))
    _SFT_TO_TORCH: dict[str, torch.dtype] = {}

    @classmethod
    def torchDtype(cls, sftType: str) -> torch.dtype:
        if not cls._SFT_TO_TORCH:
            import torch
            cls._SFT_TO_TORCH = {
                "F64":      torch.float64,
                "F32":      torch.float32,
                "F16":      torch.float16,
                "BF16":     torch.bfloat16,
                "F8_E4M3":  torch.float8_e4m3fn,
                "F8_E5M2":  torch.float8_e5m2,
                "I64":      torch.int64,
                "I32":      torch.int32,
                "I16":      torch.int16,
                "I8":       torch.int8,
                "U8":       torch.uint8,
                "BOOL":     torch.bool,
            }

        try:
            return cls._SFT_TO_TORCH[sftType]
        except KeyError:
            raise ValueError(f"Unknown safetensors dtype: {sftType!r}")


    class Layer(NamedTuple):
        shape: tuple[int, ...]
        dtype: str


    def __init__(self, modelPath: str):
        self.modelPath = modelPath
        self._layers: dict[str, SafetensorsHeader.Layer] | None = None


    @property
    def layers(self) -> dict[str, Layer]:
        if self._layers is None:
            self._layers = self._loadLayers()
        return self._layers

    def _loadLayers(self) -> dict[str, Layer]:
        try:
            from safetensors import safe_open
            sft: safe_open

            layers = {}
            for shardPath in self._getSafetensorsShards(self.modelPath):
                with safe_open(shardPath, framework="pt", device="cpu") as sft:
                    for key in sft.keys():
                        view = sft.get_slice(key)
                        layers[key] = self.Layer(tuple(view.get_shape()), view.get_dtype())

            return layers

        except Exception as ex:
            print(f"Warning: Could not inspect safetensors file: {ex} ({type(ex).__name__})")
            return {}

    @staticmethod
    def _getSafetensorsShards(modelPath: str) -> list[str]:
        import os
        if os.path.isfile(modelPath):
            return [modelPath]
        if not os.path.isdir(modelPath):
            return []

        indexPath = os.path.join(modelPath, "model.safetensors.index.json")
        if os.path.isfile(indexPath):
            try:
                import json
                with open(indexPath) as file:
                    if shardNames := {name for name in json.load(file)["weight_map"].values()}:
                        return [os.path.join(modelPath, name) for name in sorted(shardNames)]

            except Exception as ex:
                print(f"Warning: Failed to read shard index {indexPath}: {ex} ({type(ex).__name__})")

        singlePath = os.path.join(modelPath, "model.safetensors")
        return [singlePath] if os.path.isfile(singlePath) else []


    def hasPrefix(self, prefix: str) -> bool:
        prefix += "."
        return any(name.startswith(prefix) for name in self.layers)


    def getMajorityDtype(self) -> str:
        import math
        from collections import Counter

        dtypes = Counter()
        for layer in self.layers.values():
            if layer.dtype in self.FLOATING:
                dtypes[layer.dtype] += math.prod(layer.shape)

        return dtypes.most_common(1)[0][0] if dtypes else "F32"


    def resolveType(self, device: torch.device, requestType: torch.dtype) -> torch.dtype:
        """`device` and `requestType` as returned by `DevMap.getTorchDeviceDtype`."""
        # Force CPU inference in F32 (as requested), regardless of checkpoint dtype
        if device.type == "cpu":
            return requestType

        # For 32bit checkpoints, weights can be (down)cast freely to the requested type
        fileType = self.getMajorityDtype()
        if fileType == "F32":
            return requestType

        # For 16bit checkpoints, keep their dtype. But force F16 if the device doesn't support BF16.
        # Because the passed requestType can be F32 which doesn't say anything about device capabilities, we must recheck for BF16.
        import torch
        if fileType == "BF16" and requestType != torch.bfloat16:
            from infer.devmap import DevMap
            requestType = DevMap.getTorchDeviceDtype()[1]

        if requestType == torch.float16:
            return requestType

        if fileType in ("BF16", "F16"):
            return self.torchDtype(fileType)

        return requestType



class KeepFP32Patcher:
    def __init__(self, header: SafetensorsHeader):
        self.header = header
        self._markModules: set[str] = set()
        self._patchModules: set[str] = set()

    def mark(self, modelClass: type[PreTrainedModel], attr: str, *layers: str) -> bool:
        self._markModules.update(layers)

        seed = []
        val = getattr(modelClass, attr, seed)
        if val is seed:
            return False

        patch = [layer for layer in layers if self.header.hasPrefix(layer)]
        if not patch:
            return False

        val = list(val) if val else seed
        setattr(modelClass, attr, val + patch)
        self._patchModules.update(patch)
        return True

    def registerCastPreHooks(self, model: PreTrainedModel) -> tuple[list[str], set[str]]:
        unpatched = set(self._markModules)
        if not self._patchModules:
            return [], unpatched

        import torch
        def castInputToFp32(module, args: tuple):
            return tuple(
                arg.float() if isinstance(arg, torch.Tensor) and arg.is_floating_point() else arg
                for arg in args
            )

        patched = []
        for name, module in model.named_modules():
            if name in self._patchModules:
                module.register_forward_pre_hook(castInputToFp32)
                patched.append(name)
                unpatched.discard(name)

        return patched, unpatched



def printModelDtypes(model: torch.nn.Module):
    """Prints names and dtypes of a model's modules."""
    for name, module in model.named_modules():
        if name.startswith("blocks.") and not name.startswith("blocks.0."):
            continue

        dtypes = {p.dtype for p in module.parameters(recurse=False)}
        dtypes.update(b.dtype for b in module.buffers(recurse=False))
        print(f"{name:30} {dtypes}")


def getModelMajorityDtype(model: torch.nn.Module) -> torch.dtype:
    from collections import Counter

    dtypes = Counter()
    for module in model.modules():
        for p in module.parameters(recurse=False):
            dtypes[p.dtype] += p.numel()

    if dtypes:
        return dtypes.most_common(1)[0][0]
    else:
        import torch
        return torch.float32
