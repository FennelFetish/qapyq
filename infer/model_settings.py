import os.path
from collections import defaultdict
from typing_extensions import override
from PySide6 import QtWidgets
from PySide6.QtCore import Qt, Slot, Signal, QObject, QSignalBlocker, QTimer
from config import Config
from lib import qtlib
from infer import precision
from .embedding import embedding_common as embed
from .backend_config import (
    BackendDef, BackendTypes, BackendPathModes, CAPTION_DETECT_BACKENDS,
    BackendsCaption, BackendsTag, BackendsLLM, BackendsMask, BackendsUpscale, BackendsEmbedding
)


class ModelSettingsSignals(QObject):
    presetListUpdated = Signal(str)
    presetUpdated     = Signal(str)


class ModelSettingsWindow(qtlib.SingletonWindow):
    signals = ModelSettingsSignals()

    @override
    def _init_singleton(self):
        self.setWindowTitle(f"Model Settings - {Config.windowTitle}")
        self.resize(800, self.height())

        self.captionSettings = CaptionModelSettings("inferCaptionPresets", BackendsCaption)
        self.tagSettings     = TagModelSettings("inferTagPresets", BackendsTag)
        self.llmSettings     = LLMModelSettings("inferLLMPresets", BackendsLLM)
        self.scaleSettings   = ScaleModelSettings("inferScalePresets", BackendsUpscale)
        self.maskSettings    = MaskModelSettings("inferMaskPresets", BackendsMask)
        self.embedSettings   = EmbeddingModelSettings("inferEmbeddingPresets", BackendsEmbedding)

        self.tabWidget = QtWidgets.QTabWidget()
        self.tabWidget.addTab(self.captionSettings, "Caption")
        self.tabWidget.addTab(self.tagSettings, "Tags")
        self.tabWidget.addTab(self.llmSettings, "LLM")
        self.tabWidget.addTab(self.scaleSettings, "Scale")
        self.tabWidget.addTab(self.maskSettings, "Mask")
        self.tabWidget.addTab(self.embedSettings, "Embedding")
        self.setCentralWidget(self.tabWidget)

    @classmethod
    def openInstance(cls, parent, configAttr=None, presetName=None):
        alreadyOpen = cls.isWindowOpen()

        win = ModelSettingsWindow(parent)
        win.show()
        win.activateWindow()

        if alreadyOpen:
            return

        match configAttr:
            case "inferCaptionPresets":     index, widget = 0, win.captionSettings
            case "inferTagPresets":         index, widget = 1, win.tagSettings
            case "inferLLMPresets":         index, widget = 2, win.llmSettings
            case "inferScalePresets":       index, widget = 3, win.scaleSettings
            case "inferMaskPresets":        index, widget = 4, win.maskSettings
            case "inferEmbeddingPresets":   index, widget = 5, win.embedSettings
            case _: return

        win.tabWidget.setCurrentIndex(index)
        widget.reloadPresetList(presetName)



class BaseSettingsWidget(QtWidgets.QWidget):
    def __init__(self, configAttr: str, backends: dict[str, BackendDef]):
        super().__init__()
        self.configAttr = configAttr
        self.backends = backends

        self._build()


    def _build(self) -> None:
        layout = QtWidgets.QGridLayout()
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.setColumnMinimumWidth(0, 120)
        layout.setColumnMinimumWidth(2, 20)
        layout.setColumnMinimumWidth(3, 100)
        layout.setColumnStretch(0, 0)
        layout.setColumnStretch(1, 1)
        layout.setColumnStretch(2, 0) # Spacing
        layout.setColumnStretch(3, 0)
        layout.setColumnStretch(4, 1)
        layout.setColumnStretch(5, 0)
        layout.setColumnStretch(6, 0)

        row = 0
        self.cboPreset = QtWidgets.QComboBox()
        self.cboPreset.setEditable(True)
        self.cboPreset.setInsertPolicy(QtWidgets.QComboBox.InsertPolicy.NoInsert)
        self.cboPreset.editTextChanged.connect(self._onPresetNameEdited)
        self.cboPreset.currentIndexChanged.connect(self.loadPreset)
        layout.addWidget(QtWidgets.QLabel("Preset Name:"), row, 0)
        layout.addWidget(self.cboPreset, row, 1, 1, 4)

        self.btnSave = QtWidgets.QPushButton("Create")
        self.btnSave.setEnabled(False)
        #self.btnSave.setFixedWidth(100)
        self.btnSave.clicked.connect(self.savePreset)
        layout.addWidget(self.btnSave, row, 5, Qt.AlignmentFlag.AlignRight)

        self.btnDelete = QtWidgets.QPushButton("Delete")
        self.btnDelete.setEnabled(False)
        self.btnDelete.clicked.connect(self.deletePreset)
        layout.addWidget(self.btnDelete, row, 6)

        row += 1
        layout.setRowMinimumHeight(row, 16)

        row += 1
        self.cboBackend= QtWidgets.QComboBox()
        for name, backend in self.backends.items():
            name += f" ({backend.type.value})" if backend.type.value else ""
            self.cboBackend.addItem(name, userData=backend)

        self.cboBackend.currentIndexChanged.connect(self._onBackendChanged)
        layout.addWidget(QtWidgets.QLabel("Backend:"), row, 0)
        layout.addWidget(self.cboBackend, row, 1, 1, 5)

        row = self._buildPaths(layout, row+1)
        self.build(layout, row)
        self.setLayout(layout)

        self.fromDict({})
        self._onBackendChanged(self.cboBackend.currentIndex())
        self.reloadPresetList()

    def _buildPaths(self, layout: QtWidgets.QGridLayout, row: int) -> int:
        self.lblPath = QtWidgets.QLabel("Model Path:")
        layout.addWidget(self.lblPath, row, 0)

        self.txtPath = QtWidgets.QLineEdit()
        layout.addWidget(self.txtPath, row, 1, 1, 5)

        self.btnChooseModel = QtWidgets.QPushButton("Choose...")
        self.btnChooseModel.clicked.connect(lambda: self._choosePath(self.txtPath))
        layout.addWidget(self.btnChooseModel, row, 6)

        return row + 1

    def build(self, layout: QtWidgets.QGridLayout, row: int) -> None:
        raise NotImplementedError()


    @property
    def backend(self) -> str:
        return self.cboBackend.currentData().name

    @property
    def backendType(self) -> str:
        return self.cboBackend.currentData().type

    @property
    def backendPathMode(self) -> str:
        return self.cboBackend.currentData().pathMode


    def reloadPresetList(self, selectName: str | None = None) -> None:
        self.cboPreset.clear()

        presets: dict = getattr(Config, self.configAttr)
        for name in sorted(presets.keys()):
            self.cboPreset.addItem(name)

        if selectName:
            index = self.cboPreset.findText(selectName)
        elif self.cboPreset.count() > 0:
            index = 0
        else:
            self.fromDict({})
            index = -1

        self.cboPreset.setCurrentIndex(index)

    @Slot()
    def savePreset(self) -> None:
        if not (name := self.cboPreset.currentText().strip()):
            return

        presets: dict = getattr(Config, self.configAttr)
        newPreset = (name not in presets)
        presets[name] = self.toDict()
        self.reloadPresetList(name)
        self._onPresetNameEdited(name)
        if newPreset:
            ModelSettingsWindow.signals.presetListUpdated.emit(self.configAttr)
        else:
            ModelSettingsWindow.signals.presetUpdated.emit(self.configAttr)

    @Slot()
    def deletePreset(self) -> None:
        name = self.cboPreset.currentText().strip()
        presets: dict = getattr(Config, self.configAttr)
        if presets.pop(name, None) is not None:
            self.reloadPresetList()
            ModelSettingsWindow.signals.presetListUpdated.emit(self.configAttr)

    @Slot(int)
    def loadPreset(self, index: int) -> None:
        presets: dict = getattr(Config, self.configAttr)
        name = self.cboPreset.itemText(index)
        settings = presets.get(name, {})
        self.fromDict(settings)

    @Slot(str)
    def _onPresetNameEdited(self, text: str) -> None:
        presets: dict = getattr(Config, self.configAttr, None)
        if presets and text in presets:
            self.btnSave.setText("Overwrite")
            self.btnDelete.setEnabled(True)
        else:
            self.btnSave.setText("Create")
            self.btnDelete.setEnabled(False)

        self.btnSave.setEnabled(bool(text))

    @Slot(int)
    def _onBackendChanged(self, index: int) -> None:
        pass

    def _choosePath(self, target: QtWidgets.QLineEdit, altTarget: QtWidgets.QLineEdit | None = None, pathModeOverride=None) -> None:
        path = target.text()
        if not path and altTarget:
            path = altTarget.text()

        pathMode = pathModeOverride or self.backendPathMode
        if pathMode == BackendPathModes.FILE:
            path, filter = QtWidgets.QFileDialog.getOpenFileName(self, "Choose model file", path)
        else:
            path = QtWidgets.QFileDialog.getExistingDirectory(self, "Choose model directory", path)

        if path:
            path = os.path.abspath(path)
            target.setText(path)


    def fromDict(self, settings: dict) -> None:
        # Find backend index
        backend = settings.get("backend", "")
        for i in range(self.cboBackend.count()):
            if self.cboBackend.itemData(i).name == backend:
                self.cboBackend.setCurrentIndex(i)
                break

        self.txtPath.setText(settings.get("model_path", ""))

    def toDict(self) -> dict:
        return {
            "backend": self.backend,
            "model_path": self.txtPath.text()
        }


class LLMModelSettings(BaseSettingsWidget):
    def __init__(self, configAttr: str, backends: dict[str, BackendDef]):
        from .inference_settings import InferenceSettingsWidget
        self.inferSettings = InferenceSettingsWidget(backends)

        super().__init__(configAttr, backends)

    @override
    def build(self, layout: QtWidgets.QGridLayout, row: int):
        self.lblChatFormat = QtWidgets.QLabel("Custom Chat Format:")
        self.txtChatFormat = QtWidgets.QLineEdit()
        self.txtChatFormat.setPlaceholderText("Optional override: Chat handler class or jinja file")
        layout.addWidget(self.lblChatFormat, row, 0)
        layout.addWidget(self.txtChatFormat, row, 1, 1, 5)

        self.btnChooseChatFormat = QtWidgets.QPushButton("Choose...")
        self.btnChooseChatFormat.clicked.connect(lambda: self._choosePath(self.txtChatFormat, self.txtPath))
        layout.addWidget(self.btnChooseChatFormat, row, 6)

        row += 1
        tooltipQuant = "Downcasts the weights to a lower precision\nwhich saves VRAM but may decrease accuracy."
        self.lblQuant = QtWidgets.QLabel("Quantization:")
        self.lblQuant.setToolTip(tooltipQuant)
        layout.addWidget(self.lblQuant, row, 0)

        self.cboQuant = QtWidgets.QComboBox()
        self.cboQuant.setToolTip(tooltipQuant)
        self.cboQuant.addItem("None", "none")
        self.cboQuant.addItem("bnb NF4", "nf4")
        self.cboQuant.addItem("bnb INT8", "int8")
        layout.addWidget(self.cboQuant, row, 1)

        tooltipContext = "Size of the context which directly influences VRAM usage.\nMust be large enough to fit prompt + media + output tokens.\n" \
                         "Lower values might be faster. 4096 should fit images at regular training sizes."
        self.lblCtxLen = QtWidgets.QLabel("Context Length:")
        self.lblCtxLen.setToolTip(tooltipContext)
        layout.addWidget(self.lblCtxLen, row, 3)

        self.spinCtxLen = QtWidgets.QSpinBox()
        self.spinCtxLen.setToolTip(tooltipContext)
        self.spinCtxLen.setRange(512, 10_240_000)
        self.spinCtxLen.setSingleStep(512)
        layout.addWidget(self.spinCtxLen, row, 4, 1, 2)

        row += 1
        tooltipGpuLayers = "Percentage of layers loaded to the GPU.\nDecreasing uses less VRAM but is slower."
        self.lblGpuLayers = QtWidgets.QLabel("GPU Layers:")
        self.lblGpuLayers.setToolTip(tooltipGpuLayers)
        layout.addWidget(self.lblGpuLayers, row, 0)

        self.spinGpuLayers = qtlib.PercentageSpinBox()
        self.spinGpuLayers.setToolTip(tooltipGpuLayers)
        layout.addWidget(self.spinGpuLayers, row, 1)

        row += 1
        tooltipMoe = "Only applies to Mixture-of-Experts models.\nIncrease if the model doesn't fit on the GPU.\nLower values are faster."
        self.lblCpuMoeLayers = QtWidgets.QLabel("MoE CPU Layers:")
        self.lblCpuMoeLayers.setToolTip(tooltipMoe)
        layout.addWidget(self.lblCpuMoeLayers, row, 0)

        self.spinCpuMoeLayers = QtWidgets.QSpinBox()
        self.spinCpuMoeLayers.setToolTip(tooltipMoe)
        self.spinCpuMoeLayers.setRange(0, 1024)
        self.spinCpuMoeLayers.setSpecialValueText("0  (All GPU)")
        layout.addWidget(self.spinCpuMoeLayers, row, 1)

        tooltipMTP = "Only applies to models that include weights for multi-token prediction.\nIncrease to 2-4 for potential speedup and watch the logged acceptance rate."
        self.lblDraftTokens = QtWidgets.QLabel("Draft Tokens:")
        self.lblDraftTokens.setToolTip(tooltipMTP)
        layout.addWidget(self.lblDraftTokens, row, 3)

        self.spinDraftTokens = QtWidgets.QSpinBox()
        self.spinDraftTokens.setToolTip(tooltipMTP)
        self.spinDraftTokens.setRange(0, 99)
        self.spinDraftTokens.setSpecialValueText("0  (MTP Disabled)")
        layout.addWidget(self.spinDraftTokens, row, 4, 1, 2)

        row += 1
        tooltipThreads = "Mainly used for CPU inference."
        self.lblThreadCount = QtWidgets.QLabel("Thread Count:")
        self.lblThreadCount.setToolTip(tooltipThreads)
        layout.addWidget(self.lblThreadCount, row, 0)

        self.spinThreadCount = QtWidgets.QSpinBox()
        self.spinThreadCount.setToolTip(tooltipThreads)
        self.spinThreadCount.setRange(1, 128)
        self.spinThreadCount.setSingleStep(1)
        layout.addWidget(self.spinThreadCount, row, 1)

        tooltipBatchSize = "Increasing may speedup input processing but uses more VRAM.\nLlamaCpp's n_batch and n_ubatch are both set to this value."
        self.lblBatchSize = QtWidgets.QLabel("Batch Size:")
        self.lblBatchSize.setToolTip(tooltipBatchSize)
        layout.addWidget(self.lblBatchSize, row, 3)

        self.spinBatchSize = QtWidgets.QSpinBox()
        self.spinBatchSize.setToolTip(tooltipBatchSize)
        self.spinBatchSize.setRange(1, 16384)
        self.spinBatchSize.setSingleStep(64)
        layout.addWidget(self.spinBatchSize, row, 4, 1, 2)

        row += 1
        layout.addWidget(self.inferSettings, row, 0, 1, 7)

    @Slot(int)
    def _onBackendChanged(self, index: int):
        widgets = (
            self.lblChatFormat, self.txtChatFormat, self.btnChooseChatFormat,
            self.lblCtxLen, self.spinCtxLen,
            self.lblBatchSize, self.spinBatchSize,
            self.lblCpuMoeLayers, self.spinCpuMoeLayers,
            self.lblThreadCount, self.spinThreadCount
        )

        enabled = (self.backendType == BackendTypes.LLAMA_CPP)
        for w in widgets:
            w.setEnabled(enabled)

        for w in (self.lblQuant, self.cboQuant):
            w.setEnabled(not enabled)

        mtpEnabled = self.backendSupportsMTP
        for w in (self.lblDraftTokens, self.spinDraftTokens):
            w.setEnabled(mtpEnabled)

        self.inferSettings.updateFields(self.cboBackend.currentData())

    @property
    def backendSupportsMTP(self) -> bool:
        backend: BackendDef = self.cboBackend.currentData()
        return "mtp" in backend.features

    @override
    def fromDict(self, settings: dict) -> None:
        super().fromDict(settings)

        self.txtChatFormat.setText(settings.get("chat_format", ""))

        quantIndex = self.cboQuant.findData(settings.get("quantization", ""))
        self.cboQuant.setCurrentIndex(max(quantIndex, 0))

        self.spinCtxLen.setValue(settings.get("ctx_length", 8192))

        gpuLayers = settings.get("gpu_layers", 100)
        if gpuLayers < 0:
            gpuLayers = 100
        self.spinGpuLayers.setValue(gpuLayers)

        self.spinCpuMoeLayers.setValue(settings.get("moe_cpu_layers", 0))
        self.spinDraftTokens.setValue(settings.get("draft_tokens", 0))
        self.spinThreadCount.setValue(settings.get("num_threads", 11))
        self.spinBatchSize.setValue(settings.get("batch_size", 512))

        sampleSettings = settings.get(Config.INFER_PRESET_SAMPLECFG_KEY, {})
        self.inferSettings.fromDict(sampleSettings)
        self.inferSettings.updateFields(self.cboBackend.currentData())

    @override
    def toDict(self) -> dict:
        # NOTE: When adding new keys, remember to also handle them in RemoteInferenceConfig
        # so the model doesn't reload only because default values are missing from old presets.

        settings = super().toDict()
        settings["gpu_layers"] = self.spinGpuLayers.value()

        if self.backendType == BackendTypes.LLAMA_CPP:
            settings["chat_format"]     = self.txtChatFormat.text()
            settings["ctx_length"]      = self.spinCtxLen.value()
            settings["num_threads"]     = self.spinThreadCount.value()
            settings["batch_size"]      = self.spinBatchSize.value()
            settings["moe_cpu_layers"]  = self.spinCpuMoeLayers.value()
        else:
            settings["quantization"] = self.cboQuant.currentData()

        if self.backendSupportsMTP:
            settings["draft_tokens"] = self.spinDraftTokens.value()

        settings[Config.INFER_PRESET_SAMPLECFG_KEY] = self.inferSettings.toDict()
        return settings



class CaptionModelSettings(LLMModelSettings):
    def __init__(self, configAttr: str, backends: dict[str, BackendDef]):
        super().__init__(configAttr, backends)

    @override
    def _buildPaths(self, layout: QtWidgets.QGridLayout, row: int) -> int:
        row = super()._buildPaths(layout, row)

        self.lblProjectorPath = QtWidgets.QLabel("Projector Path:")
        self.txtProjectorPath = QtWidgets.QLineEdit()
        layout.addWidget(self.lblProjectorPath, row, 0)
        layout.addWidget(self.txtProjectorPath, row, 1, 1, 5)

        self.btnChooseProjector = QtWidgets.QPushButton("Choose...")
        self.btnChooseProjector.clicked.connect(lambda: self._choosePath(self.txtProjectorPath, self.txtPath))
        layout.addWidget(self.btnChooseProjector, row, 6)

        return row + 1

    @override
    def build(self, layout: QtWidgets.QGridLayout, row: int):
        super().build(layout, row)

        row += 2
        tooltipVisLayers = "Percentage of visual encoder layers loaded to the GPU.\nDecreasing uses less VRAM and is slower, though the effect is minor."
        self.lblVisGpuLayers = QtWidgets.QLabel("Vis GPU Layers:")
        self.lblVisGpuLayers.setToolTip(tooltipVisLayers)
        layout.addWidget(self.lblVisGpuLayers, row, 3)

        self.spinVisGpuLayers = qtlib.PercentageSpinBox()
        self.spinVisGpuLayers.setToolTip(tooltipVisLayers)
        layout.addWidget(self.spinVisGpuLayers, row, 4, 1, 2)

        self.lblGpuLayers.setText("LLM GPU Layers:")

    @override
    @Slot(int)
    def _onBackendChanged(self, index: int):
        super()._onBackendChanged(index)

        enabled = (self.backendType == BackendTypes.LLAMA_CPP)
        for w in (self.lblProjectorPath, self.txtProjectorPath, self.btnChooseProjector):
            w.setEnabled(enabled)

        for w in (self.lblVisGpuLayers, self.spinVisGpuLayers):
            w.setEnabled(not enabled)

    @override
    def _choosePath(self, target: QtWidgets.QLineEdit, altTarget: QtWidgets.QLineEdit | None = None, pathModeOverride=None):
        altTarget = self.txtProjectorPath if target == self.txtPath else self.txtPath
        super()._choosePath(target, altTarget, pathModeOverride)


    @override
    def fromDict(self, settings: dict) -> None:
        super().fromDict(settings)
        self.txtProjectorPath.setText(settings.get("proj_path", ""))

        visGpuLayers = settings.get("vis_gpu_layers", 100)
        if visGpuLayers < 0:
            visGpuLayers = 100
        self.spinVisGpuLayers.setValue(visGpuLayers)

    @override
    def toDict(self) -> dict:
        settings = super().toDict()
        if self.backendType == BackendTypes.LLAMA_CPP:
            settings["proj_path"] = self.txtProjectorPath.text()
        else:
            settings["vis_gpu_layers"] = self.spinVisGpuLayers.value()

        return settings



class TagModelSettings(BaseSettingsWidget):
    PRECISION_TOOLTIP = (
        "Precision during inference.\n"
        "- FP16: fast, less VRAM, close to the FP32 reference\n"
        "- BF16: fast, less VRAM, fallback to FP16 if unsupported\n"
        "- Auto: uses the majority type from the file\n"
        "  If FP32: slower, more VRAM, max precision\n"
        "  Models that are stored in 16-bit are kept as they are.\n"
        "CPU inference is always FP32. ONNX precision is fixed."
    )

    def __init__(self, configAttr: str, backends: dict[str, BackendDef]):
        super().__init__(configAttr, backends)

    @override
    def build(self, layout: QtWidgets.QGridLayout, row: int):
        self.lblTagListPath = QtWidgets.QLabel("Tag List Path:")
        self.txtTagListPath = QtWidgets.QLineEdit()
        layout.addWidget(self.lblTagListPath, row, 0)
        layout.addWidget(self.txtTagListPath, row, 1, 1, 5)

        self.btnChooseTagList = QtWidgets.QPushButton("Choose...")
        self.btnChooseTagList.clicked.connect(lambda: self._choosePath(self.txtTagListPath, self.txtPath))
        layout.addWidget(self.btnChooseTagList, row, 6)

        row += 1
        self.txtCaptionPresetPath = QtWidgets.QLineEdit()
        self.txtCaptionPresetPath.setPlaceholderText("Optional: Preset with tag generation overrides")
        layout.addWidget(QtWidgets.QLabel("Caption Preset Path:"), row, 0)
        layout.addWidget(self.txtCaptionPresetPath, row, 1, 1, 5)

        self.btnChooseCaptionPreset = QtWidgets.QPushButton("Choose...")
        self.btnChooseCaptionPreset.clicked.connect(self._chooseCaptionPresetPath)
        layout.addWidget(self.btnChooseCaptionPreset, row, 6)

        row += 1
        lblPrecision = QtWidgets.QLabel("Precision:")
        lblPrecision.setToolTip(self.PRECISION_TOOLTIP)
        layout.addWidget(lblPrecision, row, 0)

        self.cboPrecision = QtWidgets.QComboBox()
        self.cboPrecision.setToolTip(self.PRECISION_TOOLTIP)
        self.cboPrecision.addItem("FP16 (recommended)",     precision.Config.FP16)
        self.cboPrecision.addItem("BF16",                   precision.Config.BF16)
        self.cboPrecision.addItem("Auto (as stored)",       precision.Config.AUTO)
        layout.addWidget(self.cboPrecision, row, 1)

        row += 1
        from .tag_settings import TagSettingsWidget
        self.tagSettings = TagSettingsWidget()
        layout.addWidget(self.tagSettings, row, 0, 1, 7)

        # Defer expansion - category rows in TagSettingsWidget don't exist yet
        QTimer.singleShot(50, lambda: self.tagSettings.expand(animate=False))

    @override
    def _choosePath(self, target: QtWidgets.QLineEdit, altTarget: QtWidgets.QLineEdit | None = None, pathModeOverride=None):
        altTarget = self.txtTagListPath if target == self.txtPath else self.txtPath
        super()._choosePath(target, altTarget, pathModeOverride)

    @Slot()
    def _chooseCaptionPresetPath(self):
        fileFilter = "JSON (*.json)"
        path = self.txtCaptionPresetPath.text() or Config.pathExport
        path, filter = QtWidgets.QFileDialog.getOpenFileName(self, "Load preset", path, fileFilter)

        if path:
            path = os.path.abspath(path)
            self.txtCaptionPresetPath.setText(path)


    @property
    def backendNeedsTagList(self) -> bool:
        """Whether tag names come from a separate CSV file instead of a model folder."""
        backendDef: BackendDef = self.cboBackend.currentData()
        return "csv_tags" in backendDef.features

    @property
    def backendAllowsPrecision(self) -> bool:
        """ORT uses the dtypes baked into the graph"""
        return self.backendType != BackendTypes.ONNX


    @override
    @Slot(int)
    def _onBackendChanged(self, index: int):
        super()._onBackendChanged(index)

        enabled = self.backendNeedsTagList
        for w in (self.lblTagListPath, self.txtTagListPath, self.btnChooseTagList):
            w.setEnabled(enabled)

        self.cboPrecision.setEnabled(self.backendAllowsPrecision)
        self.cboPrecision.setCurrentIndex(0 if self.backendAllowsPrecision else 2)

        # Changing a tagging backend resets the sampling config (in contrast to all other settings tabs which keep them),
        # because each backend has different default values. But don't reset after loading the initial preset.
        if self.tagSettings.rebuildCategories(self.cboBackend.currentData()):
            self.tagSettings.setDefaultValues()


    @override
    def fromDict(self, settings: dict) -> None:
        super().fromDict(settings)
        self.txtTagListPath.setText(settings.get("csv_path", ""))
        self.txtCaptionPresetPath.setText(settings.get("caption_preset_path", ""))

        if self.backendAllowsPrecision:
            precisionIndex = self.cboPrecision.findData(settings.get(precision.Config.KEY, precision.Config.DEFAULT))
            self.cboPrecision.setCurrentIndex(max(precisionIndex, 0))

        sampleSettings = settings.get(Config.INFER_PRESET_SAMPLECFG_KEY, {})
        self.tagSettings.rebuildCategories(self.cboBackend.currentData())
        self.tagSettings.fromDict(sampleSettings)

    @override
    def toDict(self) -> dict:
        # NOTE: When adding new keys, remember to also handle them in TagPresetWidget.getInferenceConfig
        # so the model doesn't reload only because default values are missing from old presets.

        settings = super().toDict()

        if self.backendNeedsTagList:
            settings["csv_path"] = self.txtTagListPath.text()

        settings["caption_preset_path"] = self.txtCaptionPresetPath.text()

        if self.backendAllowsPrecision:  # Don't store auto=32bit for ONNX presets
            settings[precision.Config.KEY] = self.cboPrecision.currentData()

        settings[Config.INFER_PRESET_SAMPLECFG_KEY] = self.tagSettings.toDict()
        return settings



class MaskModelSettings(BaseSettingsWidget):
    def __init__(self, configAttr: str, backends: dict[str, BackendDef]):
        super().__init__(configAttr, backends)
        ModelSettingsWindow.signals.presetListUpdated.connect(self._onPresetListUpdated)
        ModelSettingsWindow.signals.presetUpdated.connect(self._onPresetListUpdated)

    def build(self, layout: QtWidgets.QGridLayout, row: int):
        self.lblCaptionPreset = QtWidgets.QLabel("Caption Preset:")
        self.cboCaptionPreset = qtlib.MenuComboBox()
        layout.addWidget(self.lblCaptionPreset, row, 0)
        layout.addWidget(self.cboCaptionPreset, row, 1, 1, 5)
        self._reloadCaptionPresets()

        row += 1
        self.lblClasses = QtWidgets.QLabel("Classes:")
        self.txtClasses = QtWidgets.QPlainTextEdit()
        self.txtClasses.setPlaceholderText("Comma-separated. If empty, all detected classes are applied.")
        qtlib.setMonospace(self.txtClasses)
        qtlib.setTextEditHeight(self.txtClasses, 3)
        layout.addWidget(self.lblClasses, row, 0)
        layout.addWidget(self.txtClasses, row, 1, 2, 5)


    @Slot(str)
    def _onPresetListUpdated(self, configAttr: str):
        if configAttr == "inferCaptionPresets":
            self._reloadCaptionPresets()

    def _reloadCaptionPresets(self):
        selectedName = self.cboCaptionPreset.currentText()
        self.cboCaptionPreset.clear()

        presetsByBackend: dict[str, list[str]] = defaultdict(list)
        for name, preset in Config.inferCaptionPresets.items():
            backend = preset.get("backend")
            if backend in CAPTION_DETECT_BACKENDS:
                presetsByBackend[backend].append(name)

        for title, backendDef in BackendsCaption.items():
            if backendDef.name not in CAPTION_DETECT_BACKENDS:
                continue

            submenu = self.cboCaptionPreset.addSubmenu(title)
            if presets := presetsByBackend.get(backendDef.name):
                presets.sort()
                for name in presets:
                    self.cboCaptionPreset.addSubmenuItem(submenu, name, "")
            else:
                actEmpty = submenu.addAction("No configured caption presets")
                actEmpty.setEnabled(False)

        self._selectCaptionPreset(selectedName)

    def _selectCaptionPreset(self, selectName: str | None):
        if selectName:
            index = self.cboCaptionPreset.findText(selectName)
        elif self.cboCaptionPreset.count() > 0:
            index = 0
        else:
            index = -1

        self.cboCaptionPreset.setCurrentIndex(index)


    @property
    def isCaptionBackend(self) -> bool:
        return self.backend == "caption-detect"

    @property
    def backendNeedsClasses(self) -> bool:
        backend: BackendDef = self.cboBackend.currentData()
        return "classes" in backend.features


    @override
    @Slot(int)
    def _onBackendChanged(self, index: int):
        super()._onBackendChanged(index)
        enabled = self.backendNeedsClasses
        for widget in (self.lblClasses, self.txtClasses):
            widget.setEnabled(enabled)

        isCaptionBackend = self.isCaptionBackend
        for widget in (self.lblCaptionPreset, self.cboCaptionPreset):
            widget.setEnabled(isCaptionBackend)
        for widget in (self.lblPath, self.txtPath, self.btnChooseModel):
            widget.setEnabled(not isCaptionBackend)


    @override
    def fromDict(self, settings: dict) -> None:
        super().fromDict(settings)

        if self.isCaptionBackend:
            self._selectCaptionPreset(settings.get("caption_preset"))

        if self.backendNeedsClasses:
            classes = ", ".join(settings.get("classes", []))
            self.txtClasses.setPlainText(classes)

    @override
    def toDict(self) -> dict:
        settings = super().toDict()

        if self.isCaptionBackend:
            settings.pop("model_path", None)
            settings["caption_preset"] = self.cboCaptionPreset.currentText()

        if self.backendNeedsClasses:
            classes = (name.strip() for name in self.txtClasses.toPlainText().split(","))
            exist = {""}
            settings["classes"] = [ name for name in classes if not (name in exist or exist.add(name)) ]

        return settings



class ScaleModelSettings(BaseSettingsWidget):
    class LowPassFilter:
        Adaptive = "adaptive"
        Full     = "full"
        Disabled = "disabled"


    KEY_BACKEND        = "backend"
    KEY_INTERP_UP      = "interp_up"
    KEY_INTERP_DOWN    = "interp_down"
    KEY_LPFILTER       = "filter_lowpass"
    KEY_LEVELS         = "levels"
    LEVELKEY_THRESHOLD = "threshold"
    LEVELKEY_MODELPATH = "model_path"

    DEFAULT_BACKEND     = "upscale"
    DEFAULT_INTERP_UP   = "Lanczos"
    DEFAULT_INTERP_DOWN = "Area"
    DEFAULT_LPFILTER    = LowPassFilter.Adaptive


    @classmethod
    def getInterpUp(cls, preset: dict) -> str:
        return preset.get(cls.KEY_INTERP_UP, cls.DEFAULT_INTERP_UP)

    @classmethod
    def getInterpDown(cls, preset: dict) -> str:
        return preset.get(cls.KEY_INTERP_DOWN, cls.DEFAULT_INTERP_DOWN)

    @classmethod
    def getLowPassFilter(cls, preset: dict) -> str:
        val = preset.get(cls.KEY_LPFILTER, cls.DEFAULT_LPFILTER)
        if isinstance(val, bool):
            val = cls.DEFAULT_LPFILTER if val else cls.LowPassFilter.Disabled
        return val


    def __init__(self, configAttr: str, backends: dict[str, BackendDef]):
        super().__init__(configAttr, backends)

    @override
    def build(self, layout: QtWidgets.QGridLayout, row: int):
        layout.setColumnStretch(1, 0)
        layout.setColumnMinimumWidth(3, 12)

        from ui.export_settings import INTERP_MODES
        self.cboInterpDown = QtWidgets.QComboBox()
        self.cboInterpDown.addItems(INTERP_MODES.keys())
        self.cboInterpDown.setCurrentIndex(3) # Default: Area

        layout.addWidget(QtWidgets.QLabel("Downscale:"), row, 0)
        layout.addWidget(QtWidgets.QLabel("Interpolation:"), row, 1)
        layout.addWidget(self.cboInterpDown, row, 2)

        aaTooltip = "Anti-aliasing prevents artifacts when downscaling images to less than half the size."
        lblLpFilter = QtWidgets.QLabel("Anti-Alias:")
        lblLpFilter.setToolTip(aaTooltip)

        self.cboLpFilter = QtWidgets.QComboBox()
        self.cboLpFilter.setToolTip(aaTooltip)
        self.cboLpFilter.addItem("Adaptive Filtering (Sharp)", self.LowPassFilter.Adaptive)
        self.cboLpFilter.addItem("Full Filtering (Smooth)", self.LowPassFilter.Full)
        self.cboLpFilter.addItem("Disabled", self.LowPassFilter.Disabled)

        aaLayout = QtWidgets.QHBoxLayout()
        aaLayout.setSpacing(10)
        aaLayout.addWidget(lblLpFilter)
        aaLayout.addWidget(self.cboLpFilter, 1)
        layout.addLayout(aaLayout, row, 4, 1, 2)

        row += 1
        layout.addWidget(QtWidgets.QLabel("Upscale:"), row, 0)

        self.cboInterpUp = QtWidgets.QComboBox()
        self.cboInterpUp.addItems(INTERP_MODES.keys())
        self.cboInterpUp.setCurrentIndex(4) # Default: Lanczos

        layout.addWidget(QtWidgets.QLabel("Interpolation:"), row, 1)
        layout.addWidget(self.cboInterpUp, row, 2)

        row += 1
        layout.setRowMinimumHeight(row, 12)

        row += 1
        layout.addWidget(QtWidgets.QLabel("Upscale Levels:"), row, 0)
        layout.addWidget(QtWidgets.QLabel("Select model by upscale factor:"), row, 1, 1, 4)

        row += 1
        lblInfo = QtWidgets.QLabel("Will use simple\nupscale interpolation\nuntil the threshold\nof the first level.")
        qtlib.setFontSize(lblInfo, 0.9)
        layout.addWidget(lblInfo, row, 0, 3, 1)

        self.scaleLevels: list[tuple[QtWidgets.QDoubleSpinBox, QtWidgets.QLineEdit]] = list()
        altPathTarget = None
        for i in range(3):
            spinScaleThreshold = QtWidgets.QDoubleSpinBox()
            spinScaleThreshold.setPrefix("> ")
            spinScaleThreshold.setRange(1.0, 1024.0)
            spinScaleThreshold.setSingleStep(0.05)
            spinScaleThreshold.valueChanged.connect(lambda value, index=i: self._onThresholdChanged(value, index))
            layout.addWidget(spinScaleThreshold, row+i, 1)

            txtModelPath = QtWidgets.QLineEdit()
            txtModelPath.setPlaceholderText("Leave empty to disable")
            layout.addWidget(txtModelPath, row+i, 2, 1, 4)

            btnChoosePath = QtWidgets.QPushButton("Choose...")
            btnChoosePath.clicked.connect(lambda checked, textfield=txtModelPath: self._choosePath(textfield, altPathTarget))
            layout.addWidget(btnChoosePath, row+i, 6)

            self.scaleLevels.append((spinScaleThreshold, txtModelPath))
            altPathTarget = self.scaleLevels[0][1]

        self._resetValues()

    @override
    def _buildPaths(self, layout: QtWidgets.QGridLayout, row: int) -> int:
        return row


    def _onThresholdChanged(self, value: float, index: int):
        minVal = self.scaleLevels[index-1][0].value() if index > 0 else 1.0
        if value < minVal:
            self.scaleLevels[index][0].setValue(minVal)

        maxVal = self.scaleLevels[index+1][0].value() if index < len(self.scaleLevels)-1 else 1024
        if value > maxVal:
            self.scaleLevels[index][0].setValue(maxVal)

    def _resetValues(self):
        values = [1.25, 2.0, 4.0]
        for val, level in zip(values, self.scaleLevels):
            with QSignalBlocker(level[0]):
                level[0].setValue(val)
                level[1].setText("")

    @override
    @Slot()
    def deletePreset(self) -> None:
        super().deletePreset()
        presets: dict = getattr(Config, self.configAttr)
        if presets:
            return

        presets["Default"] = {
            self.KEY_BACKEND:       self.DEFAULT_BACKEND,
            self.KEY_INTERP_UP:     self.DEFAULT_INTERP_UP,
            self.KEY_INTERP_DOWN:   self.DEFAULT_INTERP_DOWN,
            self.KEY_LPFILTER:      self.DEFAULT_LPFILTER,
            self.KEY_LEVELS:        []
        }

        self.reloadPresetList()
        ModelSettingsWindow.signals.presetListUpdated.emit(self.configAttr)


    @override
    def fromDict(self, settings: dict) -> None:
        # Ignore backend since there's only one

        self._resetValues()

        interpDownIndex = self.cboInterpDown.findText( self.getInterpDown(settings) )
        self.cboInterpDown.setCurrentIndex(interpDownIndex)

        interpUpIndex = self.cboInterpUp.findText( self.getInterpUp(settings) )
        self.cboInterpUp.setCurrentIndex(interpUpIndex)

        lpFilterIndex = self.cboLpFilter.findData( self.getLowPassFilter(settings) )
        self.cboLpFilter.setCurrentIndex(lpFilterIndex)

        levels: list[dict] = settings.get(self.KEY_LEVELS, [])
        for i, level in zip((0, 1, 2), levels):
            with QSignalBlocker(self.scaleLevels[i][0]):
                self.scaleLevels[i][0].setValue(level.get(self.LEVELKEY_THRESHOLD, 1.0))
            self.scaleLevels[i][1].setText(level.get(self.LEVELKEY_MODELPATH, ""))

    @override
    def toDict(self) -> dict:
        levels = list()
        for spinThreshold, txtModelPath in self.scaleLevels:
            if path := txtModelPath.text():
                levels.append({
                    self.LEVELKEY_THRESHOLD: round(spinThreshold.value(), 2),
                    self.LEVELKEY_MODELPATH: path
                })

        return {
            self.KEY_BACKEND:     self.DEFAULT_BACKEND,
            self.KEY_INTERP_UP:   self.cboInterpUp.currentText(),
            self.KEY_INTERP_DOWN: self.cboInterpDown.currentText(),
            self.KEY_LPFILTER:    self.cboLpFilter.currentData(),
            self.KEY_LEVELS:      levels
        }



class EmbeddingModelSettings(BaseSettingsWidget):
    def __init__(self, configAttr: str, backends: dict[str, BackendDef]):
        super().__init__(configAttr, backends)
        self._loadedProcessing: str = ""

    @override
    def build(self, layout: QtWidgets.QGridLayout, row: int):
        row += 1
        layout.addWidget(QtWidgets.QLabel("Prompt Templates:"), row, 0)

        self.cboPromptTemplate = QtWidgets.QComboBox()
        for name in self._loadPromptTemplates():
            self.cboPromptTemplate.addItem(name)
        layout.addWidget(self.cboPromptTemplate, row, 1, 1, 5)

        row += 1
        layout.setRowMinimumHeight(row, 12)

        row += 1
        self.lblTextModel = QtWidgets.QLabel("Text Model:")
        layout.addWidget(self.lblTextModel, row, 0)

        self.txtTextModel = QtWidgets.QLineEdit()
        layout.addWidget(self.txtTextModel, row, 1, 1, 5)

        self.btnChooseTextModel = QtWidgets.QPushButton("Choose...")
        self.btnChooseTextModel.clicked.connect(lambda: self._choosePath(self.txtTextModel, self.txtVisionModel, BackendPathModes.FILE))
        layout.addWidget(self.btnChooseTextModel, row, 6)

        row += 1
        self.lblVisionModel = QtWidgets.QLabel("Vision Model:")
        layout.addWidget(self.lblVisionModel, row, 0)

        self.txtVisionModel = QtWidgets.QLineEdit()
        layout.addWidget(self.txtVisionModel, row, 1, 1, 5)

        self.btnChooseVisionModel = QtWidgets.QPushButton("Choose...")
        self.btnChooseVisionModel.clicked.connect(lambda: self._choosePath(self.txtVisionModel, self.txtTextModel, BackendPathModes.FILE))
        layout.addWidget(self.btnChooseVisionModel, row, 6)

        row += 1
        layout.setRowMinimumHeight(row, 12)

        row += 1
        self.lblProcessing = QtWidgets.QLabel("Image Processing:")
        layout.addWidget(self.lblProcessing, row, 0)

        self.cboProcessing = QtWidgets.QComboBox()
        for key, method in embed.PROCESSING.items():
            self.cboProcessing.addItem(method.name, key)
        layout.addWidget(self.cboProcessing, row, 1, 1, 5)

        row += 1
        self.lblAggregate = QtWidgets.QLabel("Patch Aggregate:")
        layout.addWidget(self.lblAggregate, row, 0)

        self.cboAggregate = QtWidgets.QComboBox()
        for key, aggregate in embed.AGGREGATE.items():
            self.cboAggregate.addItem(aggregate.name, key)
        layout.addWidget(self.cboAggregate, row, 1, 1, 5)

    def _loadPromptTemplates(self):
        basePath = os.path.abspath(Config.pathEmbeddingTemplates)
        for root, dirs, files in os.walk(basePath):
            root = os.path.normpath(root)
            for path in (os.path.join(root, f) for f in files if f.endswith(".txt")):
                name, ext = os.path.splitext( os.path.relpath(path, basePath) )
                yield name

    @property
    def backendNeedsSeparateModels(self):
        return self.backendType == BackendTypes.ONNX

    @override
    @Slot(int)
    def _onBackendChanged(self, index: int):
        super()._onBackendChanged(index)
        enabled = self.backendNeedsSeparateModels
        self.lblPath.setText("Config Folder:" if enabled else "Model Path:")

        widgets = (
            self.lblTextModel, self.txtTextModel, self.btnChooseTextModel,
            self.lblVisionModel, self.txtVisionModel, self.btnChooseVisionModel,
            self.lblProcessing, self.cboProcessing, self.lblAggregate, self.cboAggregate
        )
        for widget in widgets:
            widget.setEnabled(enabled)

        if enabled:
            processing = self._loadedProcessing or embed.DEFAULT_PROCESSING
            processingIndex = self.cboProcessing.findData(processing)
            self.cboProcessing.setCurrentIndex(max(processingIndex, 0))
        else:
            self.cboProcessing.setCurrentIndex(0)


    @override
    def fromDict(self, settings: dict) -> None:
        super().fromDict(settings)
        sampleCfg: dict = settings.get(Config.INFER_PRESET_SAMPLECFG_KEY, {})

        promptTemplate = sampleCfg.get(embed.CONFIG_KEY_PROMPT_TEMPLATE_FILE, "default")
        promptTemplateIndex = self.cboPromptTemplate.findText(promptTemplate)
        self.cboPromptTemplate.setCurrentIndex(max(promptTemplateIndex, 0))

        if self.backendNeedsSeparateModels:
            self.txtTextModel.setText(settings.get("text_model_path", ""))
            self.txtVisionModel.setText(settings.get("vision_model_path", ""))

            processing = sampleCfg.get(embed.CONFIG_KEY_PROCESSING, embed.DEFAULT_PROCESSING)
            processingIndex = self.cboProcessing.findData(processing)
            self.cboProcessing.setCurrentIndex(max(processingIndex, 0))
            self._loadedProcessing = processing

            aggregate = sampleCfg.get(embed.CONFIG_KEY_AGGREGATE, embed.DEFAULT_AGGREGATE)
            aggregateIndex = self.cboAggregate.findData(aggregate)
            self.cboAggregate.setCurrentIndex(max(aggregateIndex, 0))

        else:
            self.txtTextModel.setText("")
            self.txtVisionModel.setText("")
            self.cboProcessing.setCurrentIndex(0)
            self.cboAggregate.setCurrentIndex(0)
            self._loadedProcessing = ""

    @override
    def toDict(self) -> dict:
        settings = super().toDict()

        sampleCfg = {
            embed.CONFIG_KEY_PROMPT_TEMPLATE_FILE: self.cboPromptTemplate.currentText()
        }

        if self.backendNeedsSeparateModels:
            settings["text_model_path"] = self.txtTextModel.text().strip()
            settings["vision_model_path"] = self.txtVisionModel.text().strip()

            sampleCfg[embed.CONFIG_KEY_PROCESSING] = self.cboProcessing.currentData()
            sampleCfg[embed.CONFIG_KEY_AGGREGATE]  = self.cboAggregate.currentData()

        settings[Config.INFER_PRESET_SAMPLECFG_KEY] = sampleCfg
        return settings
