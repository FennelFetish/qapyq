from enum import Enum, auto # StrEnum available in python >=3.11
from PySide6.QtGui import QPainter, QPen, QBrush, QColor, QLinearGradient
from PySide6.QtCore import Qt, QPoint
import os, json, re
import numpy as np
from config import Config
import tools.mask_ops as mask_ops
from lib import qtlib
from lib.filelist import sortKey
from infer.inference import InferenceChain
from infer.inference_proc import InferenceProcess



class MacroOp(Enum):
    @staticmethod
    def _generate_next_value_(name, start, count, last_values):
        return name

    SetLayer        = auto()    # index
    AddLayer        = auto()
    #AddSetLayer     = auto()   # Add and select new layer. Determined while recording.
    DeleteLayer     = auto()    # index
    #RenameLayer     = auto()    # index, name TODO

    Brush           = auto()    # strokes...
    Rectangle       = auto()    # color, x0, y0, x1, y1 (float 0..1)
    FloodFill       = auto()    # color, lowerDiff, upperDiff, x, y
    Clear           = auto()    # color (int)
    Invert          = auto()
    Threshold       = auto()    # color
    Normalize       = auto()    # colorMin, colorMax  # TODO: rename to minColor, maxColor
    Quantize        = auto()    # mode, gridSize
    Morph           = auto()    # mode, radius
    GaussBlur       = auto()    # mode, radius
    BlendLayers     = auto()    # mode, srcLayer

    DetectPad       = auto()    # minColor, maxColor, tolerance, fillColor
    CentroidRect    = auto()    # aspectRatio (float), color

    CondColor       = auto()    # minColor, maxColor (float)
    CondArea        = auto()    # minArea, maxArea (float)
    CondRegions     = auto()    # minRegions, maxRegions (int)

    Macro           = auto()    # name
    Detect          = auto()    # preset, color, threshold, classes
    Segment         = auto()    # preset, color, (threshold), (classes)

    #ClearVram       = auto()    # ??


class MacroOpItem:
    OP_KEY = "op"

    def __init__(self, op: MacroOp, args: dict):
        self.op = op
        self.args = args
        self.enabled = True

    def toDict(self):
        data = {self.OP_KEY: self.op.name}
        data.update(self.args)
        return data

    @classmethod
    def fromDict(cls, data: dict):
        opName = data.pop(cls.OP_KEY)
        return MacroOpItem(MacroOp[opName], data)

    def __str__(self) -> str:
        return f"{self.op.name}: {self.args}"



class MacroLoadException(Exception):
    def __init__(self, message: str):
        msg = f"Error while loading macro: {message}"
        super().__init__(msg)

class MacroRunException(Exception):
    def __init__(self, message: str):
        msg = f"Error while running macro: {message}"
        super().__init__(msg)



# https://stackoverflow.com/a/72611442/1442598
def jsonIndentLimit(indent, limit):
    return re.compile(f'\n({indent}){{{limit}}}(({indent})+|(?=(}}|])))')



class MaskingMacro:
    VERSION = "1.0"
    OP_FUNC = {}
    COMPACT_JSON_PATTERN = jsonIndentLimit("    ", 2)

    def __init__(self):
        self.operations: list[MacroOpItem] = list()
        self.recording = False

        if not MaskingMacro.OP_FUNC:
            MaskingMacro.OP_FUNC.update({
                MacroOp.Rectangle:      mask_ops.DrawRectangleMaskOperation.operate,
                MacroOp.Clear:          mask_ops.ClearMaskOperation.operate,
                MacroOp.Invert:         mask_ops.InvertMaskOperation.operate,
                MacroOp.Threshold:      mask_ops.ThresholdMaskOperation.operate,
                MacroOp.Normalize:      mask_ops.NormalizeMaskOperation.operate,
                MacroOp.Quantize:       mask_ops.QuantizeMaskOperation.operate,
                MacroOp.Morph:          mask_ops.MorphologyMaskOperation.operate,
                MacroOp.GaussBlur:      mask_ops.BlurMaskOperation.operate,
                MacroOp.CentroidRect:   mask_ops.CentroidRectMaskOperation.operate,

                MacroOp.CondColor:      mask_ops.ColorConditionMaskOperation.operate,
                MacroOp.CondArea:       mask_ops.AreaConditionMaskOperation.operate,
                MacroOp.CondRegions:    mask_ops.RegionConditionMaskOperation.operate
            })

    def addOperation(self, op: MacroOp, **kwargs) -> MacroOpItem | None:
        if not self.recording:
            return None

        item = MacroOpItem(op, kwargs)
        self.operations.append(item)
        return item

    def clear(self):
        self.operations = list()


    def needsInference(self) -> bool:
        inferenceOps = (MacroOp.Detect, MacroOp.Segment)
        return any((opItem.op in inferenceOps) for opItem in self.operations)


    def saveTo(self, path: str):
        operations: list[dict] = []
        for item in self.operations:
            # Ignore operations that were undone through history
            if not item.enabled:
                continue
            # Flatten repeated SetLayer ops
            if item.op == MacroOp.SetLayer and operations and operations[-1][MacroOpItem.OP_KEY] == MacroOp.SetLayer.name:
                operations[-1] = item.toDict()
            else:
                operations.append(item.toDict())

        # TODO: Store summary of used detection/segmentation presets + classes.
        #       On loading, try to find existing presets that use the same model file. (macros can be shared)

        data = dict()
        data["version"] = self.VERSION
        data["operations"] = operations

        jsonStr = json.dumps(data, indent=4)
        jsonStr = self.COMPACT_JSON_PATTERN.sub(" ", jsonStr)
        with open(path, 'w') as file:
            file.writelines(jsonStr)

    def loadFrom(self, path: str):
        with open(path, 'r') as file:
            data = json.load(file)

        self.clear()
        operations = data.get("operations", [])
        for opData in operations:
            try:
                self.operations.append( MacroOpItem.fromDict(opData) )
            except KeyError as ex:
                raise MacroLoadException(f"Invalid operation name: {ex}")

    @staticmethod
    def loadMacros() -> list[tuple[str, str]]:
        "Returns tuples of (name, path)."
        entries = list[tuple[str, str]]()

        basePath = os.path.abspath(Config.pathMaskMacros)
        for root, dirs, files in os.walk(basePath):
            root = os.path.normpath(root)
            for path in (os.path.join(root, f) for f in files if f.endswith(".json")):
                name, ext = os.path.splitext( os.path.relpath(path, basePath) )
                entries.append((name, path))

        entries.sort(key=lambda entry: sortKey(entry[0]))
        return entries


    # TODO: Macros that use scratch layers may expect a fixed number of input layers (like 1)
    #       and blend the results from wrong layers when starting with 2 layers.
    def run(self, imgPath: str, layers: list[np.ndarray], currentLayerIndex=0) -> tuple[list[np.ndarray], list[bool]]:
        layers = list(layers)
        changed = [False] * len(layers)
        shape = layers[0].shape
        layerIndex = currentLayerIndex

        #print("Running macro:")
        for opItem in self.operations:
            args = opItem.args.copy()
            #print(f"  {opItem}")

            match opItem.op:
                case MacroOp.SetLayer:
                    index = int(args["index"])
                    if 0 <= index < len(layers):
                        layerIndex = index
                    else:
                        raise MacroRunException(f"Failed to set active layer to index {index}")

                case MacroOp.AddLayer:
                    layers.append( np.zeros(shape, dtype=np.uint8) )
                    changed.append(True)

                case MacroOp.DeleteLayer:
                    index = int(args["index"])
                    if 0 <= index < len(layers):
                        del layers[index]
                        del changed[index]
                    else:
                        raise MacroRunException(f"Failed to delete layer at index {index}")

                case MacroOp.BlendLayers:
                    layers[layerIndex] = self.opBlendLayers(layers[layerIndex], layers, args)
                    changed[layerIndex] = True

                case _:
                    layers[layerIndex] = self._runOp(layers[layerIndex], imgPath, opItem.op, args)
                    changed[layerIndex] = True

        return (layers, changed)


    @classmethod
    def _runOp(cls, mat: np.ndarray, imgPath: str, op: MacroOp, args: dict) -> np.ndarray:
        if func := cls.OP_FUNC.get(op):
            return func(mat, **args)

        match op:
            case MacroOp.Brush:
                return cls.opBrush(mat, args)
            case MacroOp.FloodFill:
                return cls.opFloodFill(mat, args)
            case MacroOp.DetectPad:
                return cls.opDetectPad(mat, imgPath, args)

        raise MacroRunException(f"Unrecognized operation: {op}")


    @staticmethod
    def opFloodFill(mat: np.ndarray, args: dict) -> np.ndarray:
        h, w = mat.shape
        args["x"] = round(args["x"] * (w-1))
        args["y"] = round(args["y"] * (h-1))
        return mask_ops.FillMaskOperation.operate(mat, **args)

    @staticmethod
    def opBlendLayers(mat: np.ndarray, layers: list[np.ndarray], args: dict) -> np.ndarray:
        srcMat = layers[ int(args.pop("srcLayer")) ]
        return mask_ops.BlendLayersMaskOperation.operate(srcMat, mat, **args)

    @staticmethod
    def opDetectPad(mat: np.ndarray, imgPath: str, args: dict) -> np.ndarray:
        import lib.imagerw as imagerw
        image = imagerw.loadMatBGR(imgPath)
        return mask_ops.DetectPadMaskOperation.operate(mat, image, **args)

    @staticmethod
    def opBrush(mat: np.ndarray, args: dict) -> np.ndarray:
        strokeColor  = args["color"]
        strokeSize   = args["size"]
        strokeSmooth = args["smooth"]
        strokePoints = args["stroke"]

        if not strokePoints:
            return mat

        height, width = mat.shape
        image = qtlib.numpyToQImage(mat)

        # Prepare painter
        pen = QPen()
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setWidth(strokeSize)
        gradient = QLinearGradient()

        x, y, pressure = strokePoints[0]
        x = round(x * width)
        y = round(y * height)
        lastPoint = QPoint(x, y)

        color = pressure * strokeColor
        lastColor = QColor.fromRgbF(color, color, color, 1.0)

        painter = QPainter()
        painter.begin(image)

        if strokeColor > 0.0:
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Lighten)
        else: # erase
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)

        if strokeSmooth:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Draw point
        if len(strokePoints) == 1:
            pen.setColor(lastColor)
            painter.setPen(pen)
            painter.drawPoint(lastPoint)

        # Draw stroke
        for x, y, pressure in strokePoints[1:]:
            x: int = round(x * width)
            y: int = round(y * height)
            currentPoint = QPoint(x, y)

            color = pressure * strokeColor
            currentColor = QColor.fromRgbF(color, color, color, 1.0)
            gradient.setStops([(0.0, lastColor), (1.0, currentColor)])

            pen.setBrush(QBrush(gradient))
            painter.setPen(pen)
            painter.drawLine(lastPoint, currentPoint)
            lastPoint = currentPoint
            lastColor = currentColor

        painter.end()

        # Convert QImage to numpy
        return qtlib.qimageToNumpy(image)



class MaskRemoteInferenceContext:
    NONEXIST = object()

    def __init__(self):
        from infer.inference_settings import InferencePresetWidget, RemoteInferenceConfig
        self.getRemoteMaskInferenceConfig = InferencePresetWidget.getRemoteMaskInferenceConfig

        self._remoteConfigs: dict[str, RemoteInferenceConfig | None] = {}

    def resolveConfig(self, hostName: str, maskPresetName: str, maskConfig: dict) -> tuple[dict, bool]:
        remoteConfigs = self._remoteConfigs.get(maskPresetName, self.NONEXIST)
        if remoteConfigs is self.NONEXIST:
            remoteConfigs = self.getRemoteMaskInferenceConfig(maskConfig)
            self._remoteConfigs[maskPresetName] = remoteConfigs
            log = True
        else:
            log = False

        if remoteConfigs is None:
            return maskConfig, False
        return remoteConfigs.getHostConfig(hostName, log=log), True



class ChainedMacroRunner:
    """Runs macros that contain inference ops (detect/segment)."""

    def __init__(
        self, macro: MaskingMacro, maskPath: str, layers: list[np.ndarray], currentLayerIndex: int = 0, *,
        remoteInferenceCtx: MaskRemoteInferenceContext | None = None
    ):
        self.macro = macro
        self.maskPath = maskPath
        self._itOp = iter(macro.operations)

        self.layerIndex = currentLayerIndex
        self.layers = layers
        self.shape = layers[0].shape
        self.changed = [False] * len(layers)

        self.remoteInferenceCtx = remoteInferenceCtx


    def __call__(self, file: str, proc: InferenceProcess):
        while opItem := next(self._itOp, None):
            args = opItem.args.copy()

            match opItem.op:
                case MacroOp.SetLayer:
                    index = int(args["index"])
                    if 0 <= index < len(self.layers):
                        self.layerIndex = index
                    else:
                        raise MacroRunException(f"Failed to set active layer to index {index}")

                case MacroOp.AddLayer:
                    self.layers.append( np.zeros(self.shape, dtype=np.uint8) )
                    self.changed.append(True)

                case MacroOp.DeleteLayer:
                    index = int(args["index"])
                    if 0 <= index < len(self.layers):
                        del self.layers[index]
                        del self.changed[index]
                    else:
                        raise MacroRunException(f"Failed to delete layer at index {index}")

                case MacroOp.BlendLayers:
                    self.layers[self.layerIndex] = self.macro.opBlendLayers(self.layers[self.layerIndex], self.layers, args)
                    self.changed[self.layerIndex] = True

                case MacroOp.Detect:
                    return lambda args=args: self.queueDetect(file, proc, args)

                case MacroOp.Segment:
                    return lambda args=args: self.queueSegment(file, proc, args)

                case _:
                    self.layers[self.layerIndex] = self.macro._runOp(self.layers[self.layerIndex], file, opItem.op, args)
                    self.changed[self.layerIndex] = True

        return InferenceChain.result((self.maskPath, self.layers, self.changed))


    def _setupDetect(self, proc: InferenceProcess, presetName: str, config: dict) -> dict:
        # Context only used for batch tasks
        if self.remoteInferenceCtx is None:
            from infer.inference_settings import InferencePresetWidget
            if (remoteConfigs := InferencePresetWidget.getRemoteMaskInferenceConfig(config)) is not None:
                config = remoteConfigs.getHostConfig(proc.procCfg.hostName)
                captionPreset = True
            else:
                captionPreset = False
        else:
            config, captionPreset = self.remoteInferenceCtx.resolveConfig(proc.procCfg.hostName, presetName, config)

        # Must run setup for registration in proc.currentConfigs 'LLM' slot and reload if necessary.
        # Otherwise it keeps a loaded caption backend, and captioning keeps a mask backend.
        # Non-caption presets never reload the inference subprocess: Multiple masking models can be loaded in a macro.
        # In contrast to other backend types where the config is constant for a batch task and can be prepared once with `proc.setup...()`,
        # batch masking does not prepare the backends because the args are per-op, not per-preset, and may change during execution.
        # Args are explicitly passed with proc.maskBoxes()/proc.mask() which load the backend lazily.
        if captionPreset:
            proc.setupMasking(config)

        return config


    def queueDetect(self, file: str, proc: InferenceProcess, args: dict):
        preset: str = args.pop("preset")
        threshold: float = args.pop("threshold")

        try:
            config: dict = Config.inferMaskPresets[preset]
        except KeyError:
            raise ValueError(f"Mask preset not found: {preset!r}")

        # 2026-07-21: 'classes' added to args
        try:
            classes: list[str] = args.pop("classes")
        except KeyError:
            classes = config.get("classes") or []

        # Resolve caption preset after extracting classes from mask config
        config = self._setupDetect(proc, preset, config)

        def cbDetect(results: list[dict]):
            try:
                boxes = results[-1]["boxes"]  # May contain result of setupMasking() at index 0
            except Exception:
                raise RuntimeError("Failed to retrieve detection result")

            inClasses = set(classes).__contains__ if classes else lambda x: True
            for box in boxes:
                if box["confidence"] < threshold or not inClasses(box["name"]):
                    continue
                self.layers[self.layerIndex] = mask_ops.DetectMaskOperation.operate(self.layers[self.layerIndex], box, **args)
                self.changed[self.layerIndex] = True

            return InferenceChain.queue(self)

        proc.maskBoxes(config, classes, file)
        return InferenceChain.resultCallback(cbDetect)


    def queueSegment(self, file: str, proc: InferenceProcess, args: dict):
        preset = args.pop("preset")
        threshold = args.pop("threshold", 0.0)

        try:
            config: dict = Config.inferMaskPresets[preset]
        except KeyError:
            raise ValueError(f"Mask preset not found: {preset!r}")

        # 2026-12-17: optional 'classes' added to args
        classes: list[str] = args.pop("classes", None)
        if classes is None:
            classes = config.get("classes") or []

        def cbSegment(results: list):
            try:
                maskBytes = results[0]["mask"]
            except Exception:
                raise RuntimeError("Failed to retrieve segmentation result")

            self.layers[self.layerIndex] = mask_ops.SegmentMaskOperation.operate(self.layers[self.layerIndex], maskBytes, **args)
            self.changed[self.layerIndex] = True
            return InferenceChain.queue(self)

        # No setupMasking needed since caption models can't be used here
        proc.mask(config, threshold, classes, file)
        return InferenceChain.resultCallback(cbSegment)
