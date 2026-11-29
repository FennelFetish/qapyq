from __future__ import annotations
import math
from collections import Counter
from PySide6 import QtWidgets, QtGui
from PySide6.QtCore import QSignalBlocker, Qt, Slot, Signal
from lib import colorlib, util, qtlib
from ui.flow_layout import FlowLayout, ReorderWidget, ManualStartReorderWidget, ReorderDragHandle
from infer.backend_config import TagCategoryDef, TagDefault
from infer.tag_settings import CategoryRow
from .caption_tab import CaptionTab
from .caption_preset import CaptionPreset, CaptionPresetGroupThreshold, MutualExclusivity
from .caption_wildcard import WildcardWindow, expandWildcards
from .caption_highlight import MatcherNode


class CaptionGroups(CaptionTab):
    def __init__(self, context):
        super().__init__(context)

        self.wildcards: dict[str, list[str]] = dict()
        self._nextGroupHue = util.rnd01()

        self._build()
        self.addGroup()


    def _build(self):
        layout = QtWidgets.QVBoxLayout()
        layout.setAlignment(Qt.AlignmentFlag.AlignBottom)
        layout.setSpacing(0)
        layout.setContentsMargins(0, 0, 0, 0)

        self.groupLayout = QtWidgets.QVBoxLayout()
        self.groupLayout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.groupLayout.setContentsMargins(0, 0, 0, 0)
        self.groupLayout.setSpacing(0)

        groupReorderWidget = ManualStartReorderWidget()
        groupReorderWidget.setLayout(self.groupLayout)
        groupReorderWidget.orderChanged.connect(self._emitUpdatedApplyRules)
        scrollGroup = qtlib.RowScrollArea(groupReorderWidget, True)
        scrollGroup.setFrameStyle(QtWidgets.QFrame.Shape.NoFrame)
        groupReorderWidget.enableBorderScroll(scrollGroup)

        layout.addWidget(scrollGroup)
        layout.addWidget(self._buildBar())
        self.setLayout(layout)

    def _buildBar(self):
        barLayout = QtWidgets.QHBoxLayout()
        barLayout.setContentsMargins(0, 1, 0, 1)
        barLayout.setSpacing(0)

        barLayout.addWidget(Trash())
        barLayout.addSpacing(12)

        barLayout.addLayout(self._buildBarButtons(), 2)

        self.lblStatus = QtWidgets.QLabel()
        barLayout.addWidget(self.lblStatus, 3, Qt.AlignmentFlag.AlignCenter)

        barLayout.addLayout(self._buildFilter(), 2)

        barLayout.addSpacing(12)
        barLayout.addWidget(Trash())

        frame = QtWidgets.QFrame()
        frame.setFrameStyle(QtWidgets.QFrame.Shape.Panel | QtWidgets.QFrame.Shadow.Sunken)
        frame.setLayout(barLayout)
        return frame

    def _buildBarButtons(self):
        self.utilMenu = GroupUtilMenu(self)
        self.utilMenu.showThresholdsToggled.connect(self._showGenerationThresholds)

        btnUtilMenu = QtWidgets.QPushButton("☰")
        btnUtilMenu.setToolTip("Group Options")
        btnUtilMenu.setFixedSize(36, 24)
        btnUtilMenu.setMenu(self.utilMenu)

        btnAddGroup = QtWidgets.QPushButton("✚ Add Group")
        btnAddGroup.clicked.connect(self.addGroup)

        btnOpenWildcards = QtWidgets.QPushButton("Wildcards...")
        btnOpenWildcards.setMinimumWidth(100)
        btnOpenWildcards.clicked.connect(self._openWildcardWindow)

        layout = QtWidgets.QHBoxLayout()
        layout.addWidget(btnUtilMenu, 0)
        layout.addSpacing(4)
        layout.addWidget(btnAddGroup, 1)
        layout.addSpacing(4)
        layout.addWidget(btnOpenWildcards, 1)
        return layout

    def _buildFilter(self):
        self.filter = qtlib.LayoutFilter(self.groupLayout, self._getFilterTexts)
        self.filter.setStatusLabel("Groups", self.lblStatus)
        self.filter.updated.connect(self.ctx.controlUpdated.emit)
        self.filter.updated.connect(self.updateGalleryFilter)

        self.filterMenu = FilterMenu()
        self.filterMenu.updated.connect(self.filter.update)
        self.filterMenu.updated.connect(self.ctx.controlUpdated.emit)
        self.filterMenu.updated.connect(self.updateGalleryFilter)

        self.btnFilterSettings = QtWidgets.QPushButton("☰")
        self.btnFilterSettings.setToolTip("Filter Settings")
        self.btnFilterSettings.setFixedSize(36, 24)
        self.btnFilterSettings.setMenu(self.filterMenu)

        filterLayout = QtWidgets.QHBoxLayout()
        filterLayout.addWidget(self.btnFilterSettings, 0)
        filterLayout.addSpacing(6)
        filterLayout.addLayout(self.filter)
        return filterLayout


    @Slot()
    def _openWildcardWindow(self):
        win = WildcardWindow(self, self.wildcards)
        if win.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            self.wildcards = win.wildcards
            self.ctx.controlUpdated.emit()

    @Slot(bool)
    def _showGenerationThresholds(self, enabled: bool):
        for group in self.groups:
            group.showThreshold(enabled)

    def _getFilterTexts(self, group: CaptionControlGroup):
        yield group.name

        if not self.filterMenu.filterNamesOnly:
            yield from group.captionsExpandWildcards


    @property
    def groups(self):
        for i in range(self.groupLayout.count()):
            widget = self.groupLayout.itemAt(i).widget()
            if widget and isinstance(widget, CaptionControlGroup):
                yield widget


    def _createGroup(self):
        group = CaptionControlGroup(self, "Group")
        group.showThreshold(self.utilMenu.showThresholds)
        group.color = colorlib.hsvToRgb(self._nextGroupHue, colorlib.GROUP_COLOR_S, colorlib.GROUP_COLOR_V)
        self._nextGroupHue += colorlib.HUE_OFFSET
        return group

    @Slot()
    def addGroup(self):
        group = self._createGroup()
        self.groupLayout.addWidget(group)
        self.filter.updateStatus()
        self.ctx.controlUpdated.emit()
        return group

    def addGroupAt(self, index: int):
        group = self._createGroup()
        self.groupLayout.insertWidget(index, group)
        self.filter.updateStatus()
        self.ctx.controlUpdated.emit()
        return group

    def removeGroup(self, group: CaptionControlGroup):
        if any(group.buttons):
            dialog = QtWidgets.QMessageBox(group)
            dialog.setIcon(QtWidgets.QMessageBox.Icon.Question)
            dialog.setWindowTitle("Confirm group removal")
            dialog.setText(f"Remove group: {group.name}")
            dialog.setStandardButtons(QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No)
            dialog.setDefaultButton(QtWidgets.QMessageBox.StandardButton.No)

            if dialog.exec() != QtWidgets.QMessageBox.StandardButton.Yes:
                return

        self.groupLayout.removeWidget(group)
        group.deleteLater()
        self.filter.updateStatus()
        self._emitUpdatedApplyRules()

    def removeAllGroups(self):
        for i in reversed(range(self.groupLayout.count())):
            item = self.groupLayout.takeAt(i)
            if widget := item.widget():
                widget.deleteLater()

        self.filter.clearFilterText()
        self.filter.updateStatus()
        self.ctx.controlUpdated.emit()


    def updateSelectedState(self, captions: list[str], force: bool):
        captionSet = set(self.ctx.highlight.matchNode.splitAll(captions))
        for group in self.groups:
            group.updateSelectedState(captionSet, force)


    @Slot()
    def _emitUpdatedApplyRules(self):
        self.ctx.controlUpdated.emit()
        self.ctx.needsRulesApplied.emit()


    def saveToPreset(self, preset: CaptionPreset):
        preset.wildcards = dict(self.wildcards)
        for group in self.groups:
            preset.addGroup(group.name, group.color, group.exclusivity, group.combineTags, group.captions, group.getThresholdPreset())

    def loadFromPreset(self, preset: CaptionPreset):
        self.wildcards = dict(preset.wildcards)

        with self.filter.postponeUpdates():
            self.removeAllGroups()
            for group in preset.groups:
                groupWidget: CaptionControlGroup = self.addGroup()
                groupWidget.name = group.name
                groupWidget.color = group.color
                groupWidget.exclusivity = group.exclusivity
                groupWidget.combineTags = group.combineTags
                groupWidget.addAllCaptions(group.captions)
                groupWidget.setThresholdPreset(group.threshold)

            if preset.groups:
                lastGroup = preset.groups[-1]
                self._nextGroupHue = colorlib.getHue(lastGroup.color) + colorlib.HUE_OFFSET
            else:
                self._nextGroupHue = util.rnd01()


    def getGalleryFilterNode(self) -> MatcherNode[bool]:
        filterNode = MatcherNode[bool]()
        for group in filter(lambda g: g.enabled, self.groups):
            for cap in group.captionsExpandWildcards:
                filterNode.add(cap, True)
        return filterNode

    @Slot()
    def updateGalleryFilter(self):
        if gallery := self.ctx.tab.getWindowContent("gallery"):
            from gallery.gallery import Gallery
            gallery: Gallery
            gallery.onCaptionFilterUpdated()


    @Slot()
    def generateColors(self):
        minHueOffset = 0.07
        numGroups = self.groupLayout.count()
        cycles = math.ceil(numGroups * minHueOffset)
        hueOffset = cycles / numGroups

        hue = util.rnd01()
        with QSignalBlocker(self.ctx):
            for group in self.groups:
                group.color = colorlib.hsvToRgb(hue, colorlib.GROUP_COLOR_S, colorlib.GROUP_COLOR_V)
                hue += hueOffset

        self.ctx.controlUpdated.emit()

    @Slot()
    def normalizeColorBrightness(self):
        with QSignalBlocker(self.ctx):
            for group in self.groups:
                hue = colorlib.getHue(group.color)
                group.color = colorlib.hsvToRgb(hue, colorlib.GROUP_COLOR_S, colorlib.GROUP_COLOR_V)

        self.ctx.controlUpdated.emit()



class CaptionControlGroup(QtWidgets.QWidget):
    TAG_CATEGORY_DEF = TagCategoryDef("generation override", TagDefault.GROUP_THRESHOLD, TagDefault.GROUP_ONLY_MAX)

    def __init__(self, groups: CaptionGroups, name: str):
        super().__init__()
        self.groups = groups
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Fixed)

        self._buildHeaderWidget(name)

        self.buttonLayout = FlowLayout(spacing=1)
        self.buttonWidget = ReorderWidget(giveDrop=True, takeDrop=True)
        self.buttonWidget.setLayout(self.buttonLayout)
        self.buttonWidget.setMinimumHeight(14)
        self.buttonWidget.dataCallback = lambda widget: widget.text
        self.buttonWidget.orderChanged.connect(self.groups._emitUpdatedApplyRules)
        self.buttonWidget.orderChanged.connect(self._updateCombineWords)
        self.buttonWidget.receivedDrop.connect(self._addCaptionDrop)

        self._threshold = CaptionPresetGroupThreshold()
        self._threshCategory: GroupCategoryRow | None = None
        self.thresholdWidget = QtWidgets.QWidget()
        self.thresholdWidget.hide()

        separatorLine = QtWidgets.QFrame()
        separatorLine.setFrameStyle(QtWidgets.QFrame.Shape.HLine | QtWidgets.QFrame.Shadow.Sunken)

        layout = QtWidgets.QGridLayout()
        layout.setContentsMargins(3, 5, 5, 0)
        layout.setSpacing(4)

        layout.addWidget(ReorderDragHandle(self), 0, 0, 3, 1)
        layout.setColumnMinimumWidth(0, 10)
        layout.addWidget(self.headerWidget, 0, 1)
        layout.addWidget(self.thresholdWidget, 1, 1)
        layout.addWidget(self.buttonWidget, 2, 1)

        layout.setRowMinimumHeight(3, 3)
        layout.addWidget(separatorLine, 4, 0, 1, 2)

        self.setLayout(layout)

    def _buildHeaderWidget(self, name):
        self.colorWidget = GroupColor(self)
        self.colorWidget.colorChanged.connect(lambda: self._updateCombineWords())

        self.txtName = QtWidgets.QLineEdit(name)
        self.txtName.setMinimumWidth(160)
        self.txtName.setMaximumWidth(300)
        qtlib.setMonospace(self.txtName, 1.2, bold=True)

        self.cboExclusive = ExclusivityComboBox()
        # Emit signal to update preview, but don't apply rules, as this settings can remove tags.
        self.cboExclusive.currentIndexChanged.connect(lambda: self.groups.ctx.controlUpdated.emit())

        self.chkCombine = QtWidgets.QCheckBox("Combine Tags")
        self.chkCombine.toggled.connect(self._onCombineToggled)

        self.lblCombineWords = QtWidgets.QLabel()
        self.lblCombineWords.setMinimumWidth(10)
        qtlib.setMonospace(self.lblCombineWords, 0.8)

        btnAddCaption = QtWidgets.QPushButton("Add Tag")
        btnAddCaption.clicked.connect(self._addCaptionClick)
        btnAddCaption.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        btnGroupMenu = QtWidgets.QPushButton("☰")
        btnGroupMenu.setFixedWidth(40)
        btnGroupMenu.setMenu(GroupMenu(self))

        self.headerLayout = QtWidgets.QHBoxLayout()
        self.headerLayout.setContentsMargins(0, 0, 0, 0)
        self.headerLayout.addWidget(self.colorWidget)
        self.headerLayout.addWidget(self.txtName)
        self.headerLayout.addSpacing(8)
        self.headerLayout.addWidget(QtWidgets.QLabel("Mutually Exclusive:"))
        self.headerLayout.addWidget(self.cboExclusive)
        self.headerLayout.addWidget(self.chkCombine)
        self.headerLayout.addWidget(self.lblCombineWords)

        self.headerLayout.addStretch()

        self.headerLayout.addWidget(btnAddCaption)
        self.headerLayout.addWidget(btnGroupMenu)
        self.headerWidget = QtWidgets.QWidget()
        self.headerWidget.setContentsMargins(0, 0, 0, 0)
        self.headerWidget.setLayout(self.headerLayout)


    @property
    def index(self) -> int:
        return self.groups.groupLayout.indexOf(self)

    @property
    def enabled(self) -> bool:
        return not self.isHidden()


    def updateSelectedState(self, captions: set[str], force: bool):
        enabledColor, disabledColor = self.colorWidget.color, self.colorWidget.disabledColor
        wildcards = self.groups.wildcards

        for button in self.buttons:
            checked = not captions.isdisjoint( expandWildcards(button.text.strip(), wildcards) )
            color = enabledColor if checked else disabledColor
            button.setChecked(checked, color, force)


    @property
    def buttons(self):
        for i in range(self.buttonLayout.count()):
            widget = self.buttonLayout.itemAt(i).widget()
            if widget and isinstance(widget, GroupButton):
                yield widget


    @property
    def name(self) -> str:
        return self.txtName.text()

    @name.setter
    def name(self, name):
        self.txtName.setText(name)

    @property
    def color(self) -> str:
        return self.colorWidget.color

    @color.setter
    def color(self, color):
        self.colorWidget.color = color

    @property
    def charFormat(self) -> QtGui.QTextCharFormat:
        return self.colorWidget.charFormat


    @property
    def exclusivity(self) -> MutualExclusivity:
        return self.cboExclusive.currentData()

    @exclusivity.setter
    def exclusivity(self, exclusivity: MutualExclusivity):
        index = self.cboExclusive.findData(exclusivity)
        self.cboExclusive.setCurrentIndex(index)


    @property
    def combineTags(self) -> bool:
        return self.chkCombine.isChecked()

    @combineTags.setter
    def combineTags(self, checked: bool):
        self.chkCombine.setChecked(checked)

    @Slot(bool)
    def _onCombineToggled(self, checked: bool):
        self.chkCombine.setText("Combine Tags:" if checked else "Combine Tags")
        self._updateCombineWords()

        # Emit signal to update preview, but don't apply rules, as this settings can remove tags.
        self.groups.ctx.controlUpdated.emit()

    @Slot()
    def _updateCombineWords(self):
        if not self.combineTags:
            self.lblCombineWords.setText("")
            self.lblCombineWords.setStyleSheet("")
            return

        counter = Counter[tuple[str, str, int]]()
        for button in self.buttons:
            words = [word for word in button.text.strip().split(" ") if word]
            for length in range(len(words)):
                suffixWords = words[length:]
                suffix = " ".join(suffixWords)
                counter[(suffix, words[-1], len(suffixWords))] += 1

        sortedSuffixes = sorted((
            ((suffix, lastWord), (count, suffixLen))
            for (suffix, lastWord, suffixLen), count in counter.items()
            if count > 1
        ), key=lambda entry: entry[1], reverse=True)

        combineWords = list[str]()
        usedLastWords = set[str]()
        for (suffix, lastWord), _ in sortedSuffixes:
            if lastWord not in usedLastWords:
                combineWords.append(suffix)
                usedLastWords.add(lastWord)

        self.lblCombineWords.setText(", ".join(combineWords))
        self.lblCombineWords.setStyleSheet(f"color: {self.colorWidget.highlightColor}")


    @property
    def captions(self) -> list[str]:
        return [button.text for button in self.buttons]

    @property
    def captionsExpandWildcards(self) -> list[str]:
        return [
            tag
            for button in self.buttons
            for tag in expandWildcards(button.text, self.groups.wildcards)
        ]

    def addCaption(self, text: str) -> bool:
        # Check if caption already exists in group
        if any(text == button.text for button in self.buttons):
            return False

        self._addCaption(text)
        self._updateCombineWords()
        return True

    def addAllCaptions(self, captions: list[str]):
        existing = {button.text for button in self.buttons}
        for text in captions:
            if text not in existing:
                existing.add(text)
                self._addCaption(text)

        self._updateCombineWords()

    def _addCaption(self, text: str):
        button = GroupButton(text)
        button.button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.buttonClicked.connect(self._onButtonClicked)
        button.textEmpty.connect(self._removeCaption)
        button.textChanged.connect(lambda: self.groups._emitUpdatedApplyRules())
        self.buttonLayout.addWidget(button)
        self.buttonWidget.recursiveInstallEventFilter(button)


    @Slot()
    def _addCaptionClick(self):
        text = self.groups.ctx.text.getSelectedCaption()
        self._addCaptionDrop(text)

    @Slot(str)
    def _addCaptionDrop(self, text: str):
        added = False
        sep = self.groups.ctx.settings.separator
        for tag in text.split(sep.strip()):
            added |= self.addCaption(tag.strip())

        if added:
            self.groups._emitUpdatedApplyRules()

    @Slot(object)
    def _removeCaption(self, button: GroupButton):
        self.buttonLayout.removeWidget(button)
        button.deleteLater()
        self._updateCombineWords()
        self.groups._emitUpdatedApplyRules()


    @Slot(object)
    def _onButtonClicked(self, button: GroupButton):
        wildcardTags = expandWildcards(button.text, self.groups.wildcards)
        if len(wildcardTags) <= 1:
            self._toggleCaption(button, wildcardTags[0])
            return

        # Build and show menu for expanded wildcards
        textField = self.groups.ctx.text
        captions = textField.getCaption().split(textField.separator.strip())
        captions = (cap for c in captions if (cap := c.strip()))
        captions = set(self.groups.ctx.highlight.matchNode.splitAll(captions))

        menu = QtWidgets.QMenu("Expanded Wildcards")
        for tag in wildcardTags:
            checked = tag in captions
            act = menu.addAction(tag)
            act.setCheckable(True)
            act.setChecked(checked)
            act.triggered.connect(lambda checked, button=button, cap=tag: self._toggleCaption(button, cap))

        menu.exec( button.mapToGlobal(button.rect().bottomLeft()) )

    def _toggleCaption(self, button: GroupButton, caption: str):
        # When the button is being unchecked, prepare words for removal from combined tags
        removeWords = None
        if self.combineTags and button.checked:
            words = [word for word in caption.strip().split(" ") if word]
            lastWord = words[-1]
            removeWords = set(words[:-1])

            for otherButton in self.buttons:
                if otherButton is button:
                    continue
                if otherButton.checked and otherButton.text.rstrip().endswith(lastWord):
                    removeWords.difference_update(otherButton.words())

        self.groups.ctx.text.toggleCaption(caption, removeWords)


    def showThreshold(self, show: bool):
        if show and self._threshCategory is None:
            self._threshCategory = GroupCategoryRow(self.TAG_CATEGORY_DEF)
            self._threshCategory.fromPreset(self._threshold)
            self.thresholdWidget.setLayout(self._threshCategory)

        self.thresholdWidget.setVisible(show)

    def setThresholdPreset(self, preset: CaptionPresetGroupThreshold):
        self._threshold.fromDict(preset.toDict())
        if self._threshCategory is not None:
            self._threshCategory.fromPreset(self._threshold)

    def getThresholdPreset(self) -> CaptionPresetGroupThreshold:
        if self._threshCategory is not None:
            self._threshCategory.toPreset(self._threshold)

        preset = CaptionPresetGroupThreshold()
        preset.fromDict(self._threshold.toDict())
        return preset

    @property
    def thresholdEnabled(self) -> bool:
        return self._threshCategory.include if self._threshCategory is not None else self._threshold.enabled


    def resizeEvent(self, event):
        self.buttonLayout.update()  # Weird: Needed for proper resize.



class GroupButton(qtlib.EditablePushButton):
    buttonClicked = Signal(object)

    def __init__(self, text: str):
        super().__init__(text, self.stylerFunc, extraWidth=3, strip=True)
        self.clicked.connect(self._onClicked)

        self.checked = False
        self.color = ""

    @staticmethod
    def stylerFunc(button: QtWidgets.QWidget, edit: qtlib.AbortableLineEdit | None):
        qtlib.setMonospace(button, 1.05)
        if edit:
            edit.setTextMargins(2, 0, 0, 0)

    def setChecked(self, checked: bool, color: str, force=False):
        self.checked = checked
        if color != self.color or force:
            self.color = color
            self.setStyleSheet(colorlib.bubbleStylePad(color))

    @Slot()
    def _onClicked(self):
        self.buttonClicked.emit(self)


    def words(self) -> list[str]:
        return [word for word in self.text.strip().split(" ") if word]



class GroupColor(QtWidgets.QFrame):
    colorChanged = Signal(str)

    def __init__(self, group: CaptionControlGroup):
        super().__init__()
        self.group = group
        self._color = "#000"
        self._highlightColor = "#000"
        self._disabledColor = colorlib.BUBBLE_BG
        self.charFormat = QtGui.QTextCharFormat()

        self.setToolTip("Choose Color")
        self.setMinimumWidth(30)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self.setFrameShape(QtWidgets.QFrame.Shape.Box)
        self.setFrameShadow(QtWidgets.QFrame.Shadow.Raised)
        self.setLineWidth(1)
        self.setMidLineWidth(0)

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        color = QtWidgets.QColorDialog.getColor(self.color, self, f"Choose Color for '{self.group.name}'")
        if color.isValid():
            self.color = color.name()

    @property
    def color(self) -> str:
        return self._color

    @property
    def highlightColor(self) -> str:
        return self._highlightColor

    @property
    def disabledColor(self) -> str:
        return self._disabledColor

    @color.setter
    def color(self, color: str):
        if not colorlib.isValidColor(color):
            return

        self._color = color
        self._disabledColor = colorlib.mixBubbleColor(color, colorlib.BUBBLE_MIX_S, colorlib.BUBBLE_MIX_V)
        self.setStyleSheet(f".GroupColor{{background-color: {color}}}")

        highlightColor = colorlib.getHighlightColor(color)
        self.charFormat.setForeground(highlightColor)
        self._highlightColor = highlightColor.name()

        self.colorChanged.emit(color)
        self.group.groups.ctx.controlUpdated.emit()



class GroupMenu(QtWidgets.QMenu):
    def __init__(self, group: CaptionControlGroup):
        super().__init__()
        self.group = group
        self._build()

    def _build(self):
        groups = self.group.groups

        actFocus = self.addAction("Append Tags to Focus")
        actFocus.triggered.connect(self._addToFocus)

        self.addSeparator()

        actNewGroupAbove = self.addAction("Create Group Above")
        actNewGroupAbove.triggered.connect(lambda: groups.addGroupAt(self.group.index))

        actRemoveGroup = self.addAction("Remove Group")
        actRemoveGroup.triggered.connect(lambda: groups.removeGroup(self.group))

    @Slot()
    def _addToFocus(self):
        focusTab = self.group.groups.ctx.focus
        focusTab.appendFocusTags(self.group.captionsExpandWildcards)


class GroupUtilMenu(QtWidgets.QMenu):
    showThresholdsToggled = Signal(bool)

    def __init__(self, groups: CaptionGroups):
        super().__init__()
        self.groups = groups

        self._actShowThresholds = self.addAction("Show Tag Generation Overrides")
        self._actShowThresholds.setCheckable(True)
        self._actShowThresholds.toggled.connect(self.showThresholdsToggled.emit)

        self.addSeparator()

        actGenGroupColors = self.addAction("Generate Group Colors")
        actGenGroupColors.triggered.connect(groups.generateColors)

        actNormGroupColors = self.addAction("Reset Group Color Brightness")
        actNormGroupColors.triggered.connect(groups.normalizeColorBrightness)

    @property
    def showThresholds(self) -> bool:
        return self._actShowThresholds.isChecked()


class FilterMenu(QtWidgets.QMenu):
    updated = Signal()

    def __init__(self):
        super().__init__()

        self.actNamesOnly = self.addAction("Filter Group Names Only")
        self.actNamesOnly.setCheckable(True)
        self.actNamesOnly.triggered.connect(self.updated.emit)

        self.actFilterHighlight = self.addAction("Filter Highlighting")
        self.actFilterHighlight.setCheckable(True)
        self.actFilterHighlight.setChecked(True)
        self.actFilterHighlight.triggered.connect(self.updated.emit)

    @property
    def filterNamesOnly(self) -> bool:
        return self.actNamesOnly.isChecked()

    @property
    def filterHighlight(self) -> bool:
        return self.actFilterHighlight.isChecked()



class Trash(QtWidgets.QLabel):
    PALETTE_ORIG: QtGui.QPalette = None
    PALETTE_HOVER: QtGui.QPalette = None
    ICON = None

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setToolTip("Drag tags here to delete them")

        self.setBackgroundRole(QtGui.QPalette.ColorRole.Button)
        self.setAutoFillBackground(True)
        self.setFrameStyle(QtWidgets.QFrame.Shape.StyledPanel)

        if Trash.ICON is None:
            color = self.palette().color(QtGui.QPalette.ColorRole.Text)
            Trash.ICON = qtlib.loadSvg(18, 18, "res/trash.svg", color)
            self._initPalettes()

        self.setPixmap(Trash.ICON)

        self._setHover(False)
        self.setMinimumWidth(40)

    def _initPalettes(self):
        Trash.PALETTE_ORIG = self.palette()

        Trash.PALETTE_HOVER = self.palette()
        Trash.PALETTE_HOVER.setColor(QtGui.QPalette.ColorRole.Button, colorlib.RED_BUTTON)

    def _setHover(self, hover: bool):
        palette = self.PALETTE_HOVER if hover else self.PALETTE_ORIG
        self.setPalette(palette)


    def dragEnterEvent(self, event: QtGui.QDragEnterEvent):
        if event.mimeData().hasText():
            self._setHover(True)
            event.accept()

    def dragLeaveEvent(self, event: QtGui.QDragLeaveEvent):
        self._setHover(False)
        event.accept()

    def dragMoveEvent(self, event: QtGui.QDragMoveEvent):
        event.accept()

    def dropEvent(self, event: QtGui.QDropEvent):
        self._setHover(False)
        event.setDropAction(Qt.DropAction.MoveAction)
        event.accept()



class ExclusivityComboBox(qtlib.NonScrollComboBox):
    def __init__(self):
        super().__init__()

        self.addItem("Disabled", MutualExclusivity.Disabled)
        self.addItem("Keep Last", MutualExclusivity.KeepLast)
        self.addItem("Keep First", MutualExclusivity.KeepFirst)
        self.addItem("Priority", MutualExclusivity.Priority)

        self._origFont = self.font()
        self._boldFont = QtGui.QFont(self._origFont)
        self._boldFont.setBold(True)

        self.currentIndexChanged.connect(self._onModeChanged)

    @Slot(int)
    def _onModeChanged(self, index: int):
        enabled = self.itemData(index) != MutualExclusivity.Disabled
        self.setFont(self._boldFont if enabled else self._origFont)



class GroupCategoryRow(CategoryRow):
    def __init__(self, category: TagCategoryDef):
        super().__init__(category)
        self.chkInclude.toggled.connect(self._onIncludeToggled)

        self.spinThreshold.wheelEvent    = self._disableWheelEvent
        self.cboThresholdMode.wheelEvent = self._disableWheelEvent

    @Slot(bool)
    def _onIncludeToggled(self, checked: bool):
        stylesheet = f"color: {colorlib.GREEN}" if checked else ""
        self.chkInclude.setStyleSheet(stylesheet)

    @staticmethod
    def _disableWheelEvent(event: QtGui.QWheelEvent):
        event.ignore()
