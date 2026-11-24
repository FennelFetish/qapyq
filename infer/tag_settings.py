from __future__ import annotations
import copy, math, superqt
from typing import Iterable
from typing_extensions import override
from PySide6 import QtWidgets, QtGui
from PySide6.QtCore import Qt, Slot

from config import Config
from .backend_config import TagBackendDef, TagCategoryDef, BackendsTag, backendDefForName
from .model_settings import ModelSettingsWindow
from .inference_settings import PresetMenu, LABEL_WIDTH


THRESHOLD_MODES = (
    ("Fixed Threshold", "fixed"),
    ("Adaptive Strict", "adapt_strict"),
    ("Adaptive Lax", "adapt_lax")
)

DEFAULT_THRESHOLD_MODE = THRESHOLD_MODES[0][1]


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
        if firstRow := self._buildFirstRow():
            layout.addLayout(firstRow, row, 0)
            row += 1

        self._categoriesLeft  = QtWidgets.QVBoxLayout()
        self._categoriesLeft.setSpacing(1)
        layout.addLayout(self._categoriesLeft, row, 0)

        self._categoriesRight = QtWidgets.QVBoxLayout()
        self._categoriesRight.setSpacing(1)
        layout.addLayout(self._categoriesRight, row, 2)

        # In ModelSettingsWindow, show button at the bottom
        if lastWidget := self._buildLastRow():
            row += 1
            layout.addWidget(lastWidget, row, 0)

        return layout

    def _buildFirstRow(self) -> QtWidgets.QLayout | None:
        return None

    def _buildLastRow(self) -> QtWidgets.QWidget | None:
        btnLoadDefaults = QtWidgets.QPushButton("Reset to Defaults")
        btnLoadDefaults.clicked.connect(self.setDefaultValues)
        return btnLoadDefaults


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
                row.threshold = float(settings.get(f"{keyPrefix}threshold", cat.threshold))
                row.threshMode = settings.get(f"{keyPrefix}threshold_mode", DEFAULT_THRESHOLD_MODE)
                row.onlyMax = settings.get(f"{keyPrefix}only_max", cat.onlyMax)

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

        selectedPreset = Config.inferSelectedPresets.get(self.configAttr)
        self.reloadPresetList(selectedPreset)

        ModelSettingsWindow.signals.presetListUpdated.connect(self._onPresetListChanged)

    @override
    def _buildFirstRow(self) -> QtWidgets.QLayout:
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

        return layout

    @override
    def _buildLastRow(self) -> QtWidgets.QWidget | None:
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


    def getSelectedPresetName(self) -> str:
        return self.preset.currentText()

    @Slot()
    def showModelSettings(self):
        ModelSettingsWindow.openInstance(self, self.configAttr, self.preset.currentText())

    def updateTitle(self, name):
        title = self.TITLE
        if name:
            title += f": {name}"
        self.setText(title)


    def reloadPresetList(self, selectName: str = None):
        self.preset.clear()

        presets: dict = getattr(Config, self.configAttr)
        for name in sorted(presets.keys()):
            self.preset.addItem(name)

        if selectName:
            index = self.preset.findText(selectName)
        elif self.preset.count() > 0:
            index = 0
        else:
            self.setDefaultValues()
            index = -1

        self.preset.setCurrentIndex(index)

    @Slot()
    def _onPresetListChanged(self, attr):
        if attr != self.configAttr:
            return

        hasItems = self.preset.count() > 0
        currentName = self.preset.currentText()

        try:
            # If this is the first preset being created (hasItems=False), let `reloadPresetList` load the config and rebuild categories.
            # Suppress update otherwise, so changes to the current values in this widget aren't overridden.
            self.preset.blockSignals(hasItems)
            self.reloadPresetList(currentName)
        finally:
            self.preset.blockSignals(False)

        self.updateTitle(self.preset.currentText())

    @Slot()
    def _onPresetChanged(self, name):
        self.updateTitle(name)
        self.loadFromConfig()
        Config.inferSelectedPresets[self.configAttr] = name


    @Slot()
    def loadFromConfig(self):
        empty: dict    = {}
        presets: dict  = getattr(Config, self.configAttr, empty)
        preset: dict   = presets.get(self.preset.currentText(), empty)
        settings: dict = preset.get(Config.INFER_PRESET_SAMPLECFG_KEY, empty)

        backendDef = backendDefForName(BackendsTag, preset.get("backend", ""))
        self.rebuildCategories(backendDef)
        self.fromDict(settings)

    @Slot()
    def saveToConfig(self):
        presets: dict = getattr(Config, self.configAttr)
        preset: dict | None = presets.get(self.preset.currentText())
        if preset is not None:
            preset[Config.INFER_PRESET_SAMPLECFG_KEY] = self.toDict()


    def getInferenceConfig(self):
        presets: dict = getattr(Config, self.configAttr)
        preset: dict = presets.get(self.preset.currentText(), {})
        preset = copy.deepcopy(preset)
        preset[Config.INFER_PRESET_SAMPLECFG_KEY] = self.toDict()
        return preset



class CategoryRow(QtWidgets.QHBoxLayout):
    def __init__(self, category: TagCategoryDef, required: bool = False, expandSize: bool = False):
        super().__init__()
        self.setSpacing(4)

        self.category = category
        self.required = required
        self.hasThreshold = category.threshold is not None
        self.hasOnlyMax = category.onlyMax

        name = category.name.title() if category.name else "General Tags"

        if required:
            self.chkInclude = None
            lblName = QtWidgets.QLabel(name)
            lblName.setMinimumWidth(LABEL_WIDTH)
            self.addWidget(lblName)
        else:
            self.chkInclude = QtWidgets.QCheckBox(name)
            self.chkInclude.setMaximumHeight(22)
            self.chkInclude.setMinimumWidth(LABEL_WIDTH)
            self.chkInclude.setChecked(category.name in DEFAULT_INCLUDE)
            self.addWidget(self.chkInclude)

        lblThreshold = QtWidgets.QLabel("Threshold:")
        self.spinThreshold = QtWidgets.QDoubleSpinBox()
        self.spinThreshold.setMaximumHeight(22)
        self.spinThreshold.setRange(0.01, 1.0)
        self.spinThreshold.setSingleStep(0.05)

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

    @Slot()
    def _onOnlyMaxToggled(self):
        if self.chkOnlyMax.isChecked():
            self.cboThresholdMode.setCurrentIndex(0)
            self.cboThresholdMode.setEnabled(False)
        else:
            self.cboThresholdMode.setEnabled(True)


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
        self.spinThreshold.setValue(value)

    @property
    def threshMode(self) -> str:
        return self.cboThresholdMode.currentData()

    @threshMode.setter
    def threshMode(self, mode: str):
        index = max(self.cboThresholdMode.findData(mode), 0)
        self.cboThresholdMode.setCurrentIndex(index)

    @property
    def onlyMax(self) -> bool:
        return self.chkOnlyMax.isChecked()

    @onlyMax.setter
    def onlyMax(self, checked: bool):
        self.chkOnlyMax.setChecked(checked)



def hidden(widget: QtWidgets.QWidget):
    layout = QtWidgets.QStackedLayout()
    layout.setContentsMargins(0, 0, 0, 0)
    layout.addWidget(QtWidgets.QWidget())
    layout.addWidget(widget)
    return layout
