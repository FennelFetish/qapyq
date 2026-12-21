from __future__ import annotations
import copy, math, os, superqt
from typing import Iterable
from typing_extensions import override
from PySide6 import QtWidgets, QtGui
from PySide6.QtCore import Qt, Slot

from config import Config
from caption.caption_preset import CaptionPreset, CaptionPresetGroupThreshold
from infer import precision
from .backend_config import TagBackendDef, TagCategoryDef, TagDefault, BackendsTag, backendDefForName
from .model_settings import ModelSettingsWindow
from .inference_settings import PresetMenu, LABEL_WIDTH


THRESHOLD_MODES = (
    ("Fixed Threshold", "fixed"),
    ("Adaptive Strict", "adapt_strict"),
    ("Adaptive Lax",    "adapt_lax")
)


DEFAULT_INCLUDE = ("", "character")

CFG_INCLUDE_SUFFIXES = {
    "":             "general",
    "character":    "characters",
    "rating":       "ratings"
}


class TagSettingsWidget(superqt.QCollapsible):
    TITLE = "Tag Settings"

    def __init__(self):
        super().__init__(self.TITLE)
        self._backendDef: TagBackendDef | None = None
        self._categories: list[CategoryRow] = []

        self.layout().setContentsMargins(4, 4, 6, 0)

        winColor = QtWidgets.QApplication.palette().color(QtGui.QPalette.ColorRole.Base)
        self.setStyleSheet("QCollapsible{border: 2px groove " + winColor.name() + "; border-radius: 3px}")

        widget = QtWidgets.QWidget()
        widget.setLayout(self._build())
        self.addWidget(widget)

    def _build(self):
        layout = QtWidgets.QGridLayout()
        layout.setContentsMargins(0, 0, 0, 6)
        layout.setSpacing(4)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.setColumnMinimumWidth(1, 40)
        layout.setColumnStretch(3, 1)

        # In Caption/Batch window, show menu next to preset combo box
        # and display categories in 2 columns to save vertical space.
        row = 0
        if any(firstRow := self._buildFirstRow()):
            if firstRow[0]:
                layout.addLayout(firstRow[0], row, 0)
            if firstRow[1]:
                layout.addLayout(firstRow[1], row, 2)

            row += 1

        self._categoriesLeft  = QtWidgets.QVBoxLayout()
        self._categoriesLeft.setSpacing(1)
        layout.addLayout(self._categoriesLeft, row, 0)

        self._categoriesRight = QtWidgets.QVBoxLayout()
        self._categoriesRight.setSpacing(1)
        layout.addLayout(self._categoriesRight, row, 2)

        # In ModelSettingsWindow, show button at the bottom
        if lastRow := self._buildLastRow():
            row += 1
            layout.addLayout(lastRow, row, 0)

        return layout

    def _buildFirstRow(self) -> tuple[QtWidgets.QLayout | None, QtWidgets.QLayout | None]:
        return None, None

    def _buildLastRow(self) -> QtWidgets.QLayout | None:
        btnLoadDefaults = QtWidgets.QPushButton("Reset to Defaults")
        btnLoadDefaults.clicked.connect(self.setDefaultValues)

        layout = QtWidgets.QHBoxLayout()
        layout.addWidget(btnLoadDefaults)
        return layout


    def rebuildCategories(self, backendDef: TagBackendDef | None) -> bool:
        """Must be called before `fromDict` so the rows exist."""
        if self._backendDef is backendDef:
            return False

        self._backendDef = backendDef
        self._clearLayout(self._categoriesLeft)
        self._clearLayout(self._categoriesRight)

        if backendDef is None:
            self._categories = []
        else:
            self._categories = self._buildCategories(backendDef)
            self._categories.sort(key=lambda row: row.category.name)

        return True

    def _clearLayout(self, layout: QtWidgets.QLayout):
        for i in reversed(range(layout.count())):
            item = layout.takeAt(i)
            if widget := item.widget():
                widget.hide()
                widget.deleteLater()
            elif child := item.layout():
                self._clearLayout(child)
                child.deleteLater()

    def _buildCategories(self, backendDef: TagBackendDef) -> list[CategoryRow]:
        rows = []
        required = len(backendDef.categories) < 2
        for cat in backendDef.categories:
            row = CategoryRow(cat, required)
            self._categoriesLeft.addLayout(row)
            rows.append(row)

        return rows

    @property
    def categoryRows(self) -> Iterable[tuple[CategoryRow, str, str]]:
        for row in self._categories:
            cat = row.category
            keyInclude = "include_" + CFG_INCLUDE_SUFFIXES.get(cat.name, cat.name)
            keyPrefix = f"{cat.name}_" if cat.name else ""
            yield row, keyInclude, keyPrefix


    @Slot()
    def setDefaultValues(self):
        self.fromDict({})

    def fromDict(self, settings: dict):
        for row, keyInclude, keyPrefix in self.categoryRows:
            cat = row.category
            row.include = bool(settings.get(keyInclude, cat.name in DEFAULT_INCLUDE))

            if row.hasThreshold:
                row.threshold  = float(settings.get(f"{keyPrefix}threshold", cat.threshold))
                row.threshMode = str(settings.get(f"{keyPrefix}threshold_mode", TagDefault.THRESHOLD_MODE))
                row.onlyMax    = bool(settings.get(f"{keyPrefix}only_max", cat.onlyMax))

    def toDict(self) -> dict:
        settings = {}

        for row, keyInclude, keyPrefix in self.categoryRows:
            settings[keyInclude] = row.include

            if row.hasThreshold:
                settings[f"{keyPrefix}threshold"] = row.threshold
                settings[f"{keyPrefix}threshold_mode"] = row.threshMode

            if row.hasOnlyMax:
                settings[f"{keyPrefix}only_max"] = row.onlyMax

        return settings



class TagPresetWidget(TagSettingsWidget):
    def __init__(self):
        self.preset = QtWidgets.QComboBox()
        self.preset.setMinimumWidth(200)
        self.preset.currentTextChanged.connect(self._onPresetChanged)

        super().__init__()
        self.configAttr="inferTagPresets"

        selectedPreset: str | None = Config.inferSelectedPresets.get(self.configAttr)
        self.reloadPresetList(selectedPreset)

        ModelSettingsWindow.signals.presetListUpdated.connect(self._onPresetListChanged)
        ModelSettingsWindow.signals.presetUpdated.connect(self._onPresetUpdated)

    @override
    def _buildFirstRow(self) -> tuple[QtWidgets.QLayout | None, QtWidgets.QLayout | None]:
        # Left column
        layout = QtWidgets.QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(1)

        lblPreset = QtWidgets.QLabel("<a href='model_settings'>Tag Preset</a>:")
        lblPreset.setMinimumWidth(LABEL_WIDTH)
        lblPreset.linkActivated.connect(self.showModelSettings)
        layout.addWidget(lblPreset)
        layout.addWidget(self.preset, stretch=1)

        self._menu = PresetMenu()
        self._menu.save.connect(self.saveToConfig)
        self._menu.load.connect(self.loadFromConfig)
        self._menu.default.connect(self.setDefaultValues)

        btnMenu = QtWidgets.QPushButton("☰")
        btnMenu.setMenu(self._menu)
        btnMenu.setFixedSize(36, 24)
        layout.addWidget(btnMenu)

        # Right column
        self.cboThresholdSource = QtWidgets.QComboBox()
        self.cboThresholdSource.setMaximumWidth(196)
        self.cboThresholdSource.addItem("Preset",   {"preset"})
        self.cboThresholdSource.addItem("Disabled", set())

        layoutRight = QtWidgets.QHBoxLayout()
        layoutRight.setContentsMargins(0, 0, 0, 0)
        layoutRight.setSpacing(16)

        layoutRight.addWidget(QtWidgets.QLabel("Tag generation overrides from:"))
        layoutRight.addWidget(self.cboThresholdSource, stretch=1)

        return layout, layoutRight

    @override
    def _buildLastRow(self) -> QtWidgets.QLayout | None:
        return None

    @override
    def _buildCategories(self, backendDef: TagBackendDef) -> list[CategoryRow]:
        numRows = len(backendDef.categories)
        required = numRows < 2
        if numRows > 3:
            numRows = math.ceil(numRows / 2)

        rows = []
        for cat in backendDef.categories[:numRows]:
            catRow = CategoryRow(cat, required, expandSize=True)
            self._categoriesLeft.addLayout(catRow)
            rows.append(catRow)

        for cat in backendDef.categories[numRows:]:
            catRow = CategoryRow(cat, required)
            self._categoriesRight.addLayout(catRow)
            rows.append(catRow)

        return rows

    @Slot()
    def showModelSettings(self):
        ModelSettingsWindow.openInstance(self, self.configAttr, self.preset.currentText())


    def getSelectedPresetName(self) -> str:
        return self.preset.currentText()

    def getSelectedPreset(self) -> dict | None:
        presets: dict = getattr(Config, self.configAttr)
        return presets.get(self.preset.currentText())


    def _updateTitle(self, name: str):
        title = self.TITLE
        if name:
            title += f": {name}"
        self.setText(title)

    def _updateCaptionPreset(self):
        preset = self.getSelectedPreset() or {}
        if presetPath := str(preset.get("caption_preset_path", "")):
            tooltip = f"Caption Preset: {presetPath}"
            presetFile = os.path.split(presetPath)[1].removesuffix(".json")
        else:
            tooltip = ""
            presetFile = "none"

        self.cboThresholdSource.setToolTip(tooltip)
        self.cboThresholdSource.setItemText(0, f"Preset ({presetFile})")


    def reloadPresetList(self, selectName: str | None = None):
        self.preset.clear()

        presets: dict = getattr(Config, self.configAttr)
        for name in sorted(presets.keys()):
            self.preset.addItem(name)

        if selectName:
            index = self.preset.findText(selectName)
            self.preset.setCurrentIndex(index)
        elif self.preset.count() > 0:
            self.preset.setCurrentIndex(0)
        else:
            self.preset.setCurrentIndex(-1)
            self.setDefaultValues()

    @Slot(str)
    def _onPresetListChanged(self, attr: str):
        if attr != self.configAttr:
            return

        hasItems = self.preset.count() > 0
        currentName = self.preset.currentText()

        try:
            # If this is the first preset being created (hasItems=False), let `reloadPresetList` load the config and rebuild categories.
            # Suppress update otherwise, so unsaved changes to the values in this widget aren't overridden.
            self.preset.blockSignals(hasItems)
            self.reloadPresetList(currentName)
        finally:
            self.preset.blockSignals(False)

        self._updateTitle(self.preset.currentText())
        self._updateCaptionPreset()

    @Slot(str)
    def _onPresetUpdated(self, attr: str):
        if attr == self.configAttr:
            self._updateCaptionPreset()

    @Slot(str)
    def _onPresetChanged(self, name: str):
        self._updateTitle(name)
        self.loadFromConfig()
        Config.inferSelectedPresets[self.configAttr] = name


    @Slot()
    def loadFromConfig(self):
        preset = self.getSelectedPreset() or {}
        settings: dict = preset.get(Config.INFER_PRESET_SAMPLECFG_KEY) or {}

        backendDef = backendDefForName(BackendsTag, preset.get("backend", ""))
        self.rebuildCategories(backendDef)
        self.fromDict(settings)

    @Slot()
    def saveToConfig(self):
        preset = self.getSelectedPreset()
        if preset is not None:
            preset[Config.INFER_PRESET_SAMPLECFG_KEY] = self.toDict()

    @override
    def fromDict(self, settings: dict):
        super().fromDict(settings)
        self._updateCaptionPreset()
        self.cboThresholdSource.setCurrentIndex(0)


    def getInferenceConfig(self) -> dict:
        """Returns `{'exception': Exception}` on error. Caller must check and re-raise."""

        preset = self.getSelectedPreset() or {}
        preset = copy.deepcopy(preset)

        # Ensure all keys exist so configs from earlier versions compare equal in InferenceProc.setupTag()
        preset.setdefault(precision.Config.KEY, precision.Config.DEFAULT)

        sampleCfg = self.toDict()
        sampleCfg["verbose"] = self._menu.isVerboseLogsEnabled

        try:
            # The backend doesn't need the preset path, so remove it from the config to avoid model reloads via InferenceProc.setupTag().
            # Always call _getTagGroupThresholds() even when the preset path is empty so child classes can populate the group thresholds.
            captionPresetPath = str(preset.pop("caption_preset_path", ""))
            sampleCfg["group_thresholds"] = self._getTagGroupThresholds(captionPresetPath)
        except Exception as ex:
            return {"exception": ex}

        preset[Config.INFER_PRESET_SAMPLECFG_KEY] = sampleCfg
        return preset

    def _getTagGroupThresholds(self, presetPath: str) -> list[dict]:
        if not presetPath:
            return []

        src: set = self.cboThresholdSource.currentData()
        if "preset" not in src:
            return []

        try:
            preset = CaptionPreset()
            preset.loadFrom(presetPath)
        except FileNotFoundError:
            raise FileNotFoundError(f"Caption preset not found: {presetPath!r}") from None

        from caption.caption_wildcard import expandWildcards

        thresholds = []
        for group in preset.groups:
            if not (group.threshold.enabled and group.captions):
                continue

            data = group.threshold.toDict()
            data["tags"] = [
                tag
                for origTag in group.captions
                for tag in expandWildcards(origTag, preset.wildcards)
            ]
            thresholds.append(data)

        return thresholds



class CategoryRow(QtWidgets.QHBoxLayout):
    def __init__(self, category: TagCategoryDef, required: bool = False, expandSize: bool = False):
        super().__init__()
        self.setContentsMargins(0, 0, 0, 0)
        self.setSpacing(4)

        self.category = category
        name = category.name.title() if category.name else "General Tags"

        w = LABEL_WIDTH - 1
        if required:
            self.chkInclude = None
            lblName = QtWidgets.QLabel(name)
            lblName.setMinimumWidth(w)
            self.addWidget(lblName)
        else:
            self.chkInclude = QtWidgets.QCheckBox(name)
            self.chkInclude.setMaximumHeight(22)
            self.chkInclude.setMinimumWidth(w)
            self.chkInclude.setChecked(category.name in DEFAULT_INCLUDE)
            self.addWidget(self.chkInclude)

        lblThreshold = QtWidgets.QLabel("Threshold:")
        self.spinThreshold = QtWidgets.QDoubleSpinBox()
        self.spinThreshold.setMaximumHeight(22)
        self.spinThreshold.setDecimals(3)
        self.spinThreshold.setRange(TagDefault.MIN_THRESHOLD, 1.0)
        self.spinThreshold.setSingleStep(0.01)

        self.cboThresholdMode = QtWidgets.QComboBox()
        self.cboThresholdMode.setMaximumHeight(22)
        for modeName, mode in THRESHOLD_MODES:
            self.cboThresholdMode.addItem(modeName, mode)

        self.chkOnlyMax = QtWidgets.QCheckBox("Only Best Match")
        self.chkOnlyMax.toggled.connect(self._onOnlyMaxToggled)

        if self.hasThreshold:
            self.addWidget(lblThreshold)
            self.addWidget(self.spinThreshold)
            self.addWidget(self.cboThresholdMode)

            if self.hasOnlyMax:
                self.addWidget(self.chkOnlyMax)
                self.chkOnlyMax.setChecked(True)
            elif expandSize:
                # Layout with a hidden checkbox so column width doesn't change when switching presets.
                # Each backend has at least one category with thresholds, so at least one row will have the full width.
                self.addLayout(hidden(self.chkOnlyMax))

        self.addStretch(1)

    @Slot(bool)
    def _onOnlyMaxToggled(self, checked: bool):
        if checked:
            self.cboThresholdMode.setCurrentIndex(0)
            self.cboThresholdMode.setEnabled(False)
        else:
            self.cboThresholdMode.setEnabled(True)


    @property
    def hasThreshold(self) -> bool:
        return self.category.threshold is not None

    @property
    def hasOnlyMax(self) -> bool:
        return self.category.onlyMax


    @property
    def include(self) -> bool:
        return self.chkInclude.isChecked() if self.chkInclude else True

    @include.setter
    def include(self, checked: bool):
        if self.chkInclude:
            self.chkInclude.setChecked(checked)

    @property
    def threshold(self) -> float:
        return self.spinThreshold.value()

    @threshold.setter
    def threshold(self, value: float):
        if self.hasThreshold:
            self.spinThreshold.setValue(value)

    @property
    def threshMode(self) -> str:
        return self.cboThresholdMode.currentData()

    @threshMode.setter
    def threshMode(self, mode: str):
        if self.hasThreshold:
            index = max(self.cboThresholdMode.findData(mode), 0)
            self.cboThresholdMode.setCurrentIndex(index)

    @property
    def onlyMax(self) -> bool:
        return self.chkOnlyMax.isChecked()

    @onlyMax.setter
    def onlyMax(self, checked: bool):
        if self.hasOnlyMax:
            self.chkOnlyMax.setChecked(checked)


    def fromPreset(self, preset: CaptionPresetGroupThreshold):
        self.include    = preset.enabled
        self.threshold  = preset.threshold
        self.threshMode = preset.thresholdMode
        self.onlyMax    = preset.onlyMax

    def toPreset(self, preset: CaptionPresetGroupThreshold):
        preset.enabled          = self.include
        preset.threshold        = self.threshold
        preset.thresholdMode    = self.threshMode
        preset.onlyMax          = self.onlyMax



def hidden(widget: QtWidgets.QWidget):
    layout = QtWidgets.QStackedLayout()
    layout.setContentsMargins(0, 0, 0, 0)
    layout.addWidget(QtWidgets.QWidget())
    layout.addWidget(widget)
    return layout
