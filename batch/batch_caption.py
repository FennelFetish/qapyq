from typing import Callable
from PySide6 import QtWidgets
from PySide6.QtCore import Qt, Slot
from config import Config
from infer.inference_proc import InferenceProcess
from infer.inference_settings import InferencePresetWidget, RemoteInferenceConfig
from infer.tag_settings import TagPresetWidget
from infer.prompt import PromptWidget
from infer.prompt_struct import Conversation, PromptUtil
from lib import colorlib, qtlib
from lib.captionfile import CaptionFile, FileTypeSelector
from lib.template_parser import TemplateVariableParser
from lib.cascade import CascadeUpdate
from ui.tab import ImgTab
from .batch_task import BatchInferenceTask, BatchTaskHandler
from .batch_log import BatchLog


CAPTION_OVERWRITE_MODE_ALL     = "all"
CAPTION_OVERWRITE_MODE_MISSING = "missing"


class BatchCaption(QtWidgets.QWidget):
    def __init__(self, tab: ImgTab, logWidget: BatchLog, bars):
        super().__init__()
        self.tab = tab
        self.logWidget = logWidget
        self.taskHandler = BatchTaskHandler("Caption", bars, tab.filelist, self.getConfirmOps, self.createTask)

        self.inferSettings = InferencePresetWidget()
        self.tagSettings = TagPresetWidget()

        self.captionGroup = self._buildCaptionSettings()
        self.tagGroup = self._buildTagSettings()

        layout = QtWidgets.QVBoxLayout()
        layout.addWidget(self.captionGroup)
        layout.addWidget(self.tagGroup)
        layout.addLayout(self.taskHandler.startButtonLayout)
        self.setLayout(layout)


    def _buildCaptionSettings(self):
        layout = QtWidgets.QGridLayout()
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.setColumnMinimumWidth(0, Config.batchWinLegendWidth)
        layout.setColumnStretch(4, 1)

        row = 0
        self.promptWidget = PromptWidget("promptCaptionPresets", "promptCaptionDefault", self.tab.templateAutoCompleteSources)
        qtlib.setTextEditHeight(self.promptWidget.txtSystemPrompt, 5, "min")
        qtlib.setTextEditHeight(self.promptWidget.txtPrompts, 5, "min")
        qtlib.setTextEditHeight(self.promptWidget.txtPreview, 5, "min")
        self.promptWidget.txtPrompts.textChanged.connect(self._updatePreview)
        self.promptWidget.refreshPreviewClicked.connect(self.refreshPreview)
        layout.addWidget(self.promptWidget, row, 0, 1, 5)
        layout.setRowStretch(row, 1)

        row += 1
        self.chkStripAround = QtWidgets.QCheckBox("Surrounding whitespace")
        self.chkStripAround.setChecked(True)
        self.chkStripAround.checkStateChanged.connect(self._updateParser)

        self.chkStripMulti = QtWidgets.QCheckBox("Repeating whitespace")
        self.chkStripMulti.setChecked(False)
        self.chkStripMulti.checkStateChanged.connect(self._updateParser)

        layout.addWidget(QtWidgets.QLabel("Strip:"), row, 0)
        layout.addWidget(self.chkStripAround, row, 1)
        layout.addWidget(self.chkStripMulti, row, 2)

        row += 1
        self.destCaption = FileTypeSelector()
        self.destCaption.setFixedType(FileTypeSelector.TYPE_CAPTIONS)
        layout.addWidget(QtWidgets.QLabel("Default storage key:"), row, 0)
        layout.addLayout(self.destCaption, row, 1)

        self.cboOverwriteMode = QtWidgets.QComboBox()
        self.cboOverwriteMode.addItem("Overwrite all keys", CAPTION_OVERWRITE_MODE_ALL)
        self.cboOverwriteMode.addItem("Only write missing keys", CAPTION_OVERWRITE_MODE_MISSING)
        layout.addWidget(self.cboOverwriteMode, row, 2)

        self.chkStorePrompts = QtWidgets.QCheckBox("Store Prompts")
        layout.addWidget(self.chkStorePrompts, row, 3)

        self.chkCascadeCaption = QtWidgets.QCheckBox("Cascade Updates")
        self.chkCascadeCaption.setChecked(True)
        layout.addWidget(self.chkCascadeCaption, row, 4)

        row += 1
        self.spinRounds = QtWidgets.QSpinBox()
        self.spinRounds.setRange(1, 100)
        self.spinRounds.setValue(1)
        layout.addWidget(QtWidgets.QLabel("Rounds:"), row, 0)
        layout.addWidget(self.spinRounds, row, 1)

        row += 1
        layout.addWidget(self.inferSettings, row, 0, 1, 5)

        groupBox = QtWidgets.QGroupBox("Generate Captions")
        groupBox.setCheckable(True)
        groupBox.setLayout(layout)
        groupBox.toggled.connect(self._updatePreview)
        return groupBox


    def _buildTagSettings(self):
        layout = QtWidgets.QGridLayout()
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.setColumnMinimumWidth(0, Config.batchWinLegendWidth)
        layout.setColumnStretch(3, 1)

        row = 0
        self.destTag = FileTypeSelector()
        self.destTag.setFixedType(FileTypeSelector.TYPE_TAGS)
        layout.addWidget(QtWidgets.QLabel("Storage key:"), row, 0)
        layout.addLayout(self.destTag, row, 1)

        self.chkTagSkipExisting = QtWidgets.QCheckBox("Skip file if key exists")
        layout.addWidget(self.chkTagSkipExisting, row, 2)

        self.chkCascadeTag = QtWidgets.QCheckBox("Cascade Updates")
        self.chkCascadeTag.setChecked(True)
        layout.addWidget(self.chkCascadeTag, row, 3)

        row += 1
        layout.addWidget(self.tagSettings, row, 0, 1, 4)

        groupBox = QtWidgets.QGroupBox("Generate Tags")
        groupBox.setCheckable(True)
        groupBox.setLayout(layout)
        return groupBox


    def onFileChanged(self, currentFile):
        self.promptWidget.parser.setup(currentFile)
        self._updateParser()

    @Slot()
    def refreshPreview(self):
        self.onFileChanged(self.tab.filelist.getCurrentFile())

    @Slot()
    def _updateParser(self):
        self.promptWidget.parser.stripAround = self.chkStripAround.isChecked()
        self.promptWidget.parser.stripMultiWhitespace = self.chkStripMulti.isChecked()
        self._updatePreview()

    @Slot()
    def _updatePreview(self):
        disabled = not self.captionGroup.isChecked()
        self.promptWidget.updatePreview(disabledColors=disabled)


    def getConfirmOps(self) -> tuple[list[str], bool]:
        ops = []

        targetName = self.destCaption.name.strip()
        if self.captionGroup.isChecked():
            ops.append(f"Use '{self.inferSettings.getSelectedPresetName()}' to generate new Captions")

            captionKey = f"captions.{targetName}"
            captionText = f"Write the Captions to .json files [{captionKey}]"
            if self.cboOverwriteMode.currentData() == CAPTION_OVERWRITE_MODE_MISSING:
                captionText += " if the key doesn't exist"
            else:
                captionText = colorlib.htmlRed(captionText + " and overwrite the content!")
            ops.append(captionText)

            if self.chkStorePrompts.isChecked():
                ops.append(f"Store the prompt in [prompts.{targetName}]")

            if self.spinRounds.value() > 1:
                ops.append(f"Do {self.spinRounds.value()} rounds of captioning")

            if self.chkCascadeCaption.isChecked():
                ops.append(colorlib.htmlRed("Cascade and update all content that depends on written caption keys!"))

        if self.tagGroup.isChecked():
            ops.append(f"Use '{self.tagSettings.getSelectedPresetName()}' to generate new Tags")

            tagKey = f"tags.{self.destTag.name.strip()}"
            tagText = f"Write the Tags to .json files [{tagKey}]"
            if self.chkTagSkipExisting.isChecked():
                tagText += " if the key doesn't exist"
            else:
                tagText = colorlib.htmlRed(tagText + " and overwrite the content!")
            ops.append(tagText)

            if self.chkCascadeTag.isChecked():
                ops.append(colorlib.htmlRed(f"Cascade and update all content that depends on [{tagKey}]!"))

        return ops, True


    def createTask(self, files: list[str]) -> BatchInferenceTask:
        log = self.logWidget.addEntry("Caption", BatchLog.GROUP_CAPTION)
        task = BatchCaptionTask(log, files)

        if self.captionGroup.isChecked():
            storeName = self.destCaption.name.strip()
            rounds = self.spinRounds.value()
            task.prompts = self.promptWidget.getParsedPrompts(storeName, rounds)

            task.systemPrompt    = self.promptWidget.systemPrompt.strip()
            task.configs         = self.inferSettings.getRemoteInferenceConfig()
            task.overwriteMode   = self.cboOverwriteMode.currentData()
            task.storePrompts    = self.chkStorePrompts.isChecked()
            task.cascadeCaption  = self.chkCascadeCaption.isChecked()
            task.stripAround     = self.chkStripAround.isChecked()
            task.stripMulti      = self.chkStripMulti.isChecked()

        if self.tagGroup.isChecked():
            task.tagConfig       = self.tagSettings.getInferenceConfig()
            task.tagName         = self.destTag.name.strip()
            task.tagSkipExisting = self.chkTagSkipExisting.isChecked()
            task.cascadeTag      = self.chkCascadeTag.isChecked()

        return task



class BatchCaptionTask(BatchInferenceTask):
    def __init__(self, log, files):
        super().__init__("caption", log, files)
        self.prompts: list[Conversation]        = None
        self.systemPrompt: str                  = None
        self.configs: RemoteInferenceConfig     = None
        self.overwriteMode: str                 = CAPTION_OVERWRITE_MODE_ALL
        self.storePrompts: bool                 = False
        self.stripAround: bool                  = True
        self.stripMulti: bool                   = False

        self.tagConfig: dict                    = None
        self.tagName: str                       = None
        self.tagSkipExisting: bool              = False

        self.doCaption: bool                    = False
        self.doTag: bool                        = False
        self.varParser: TemplateVariableParser  = None
        self.writeKeys: set[str]                = None

        self.cascadeCaption: bool               = False
        self.cascadeTag: bool                   = False

        self.cascade = CascadeUpdate()
        self.cascade.enableCache()


    def runPrepare(self, proc: InferenceProcess):
        self.doCaption = self.prompts is not None
        self.doTag = self.tagConfig is not None

        models = []

        if self.doCaption:
            models.append("caption")

            self.writeKeys = set(info.name for info in PromptUtil.filter(self.prompts, lambda info: not info.hidden))

            self.varParser = TemplateVariableParser()
            self.varParser.stripAround = self.stripAround
            self.varParser.stripMultiWhitespace = self.stripMulti

        if self.doTag:
            if not self.tagName:
                raise ValueError("Empty storage key for tags")
            if exception := self.tagConfig.get("exception"):
                raise exception

            models.append("tag")

        modelsText = " and ".join(models)
        self.signals.progressMessage.emit(f"Loading {modelsText} model ...")

        if self.doCaption:
            proc.setupCaption(self.configs.getHostConfig(proc.procCfg.hostName))
        if self.doTag:
            proc.setupTag(self.tagConfig)


    def runCheckFile(self, imgFile: str, proc: InferenceProcess) -> Callable | None:
        captionFile = CaptionFile(imgFile)
        if captionFile.jsonExists() and not captionFile.loadFromJson():
            self.log(f"WARNING: Failed to load captions from {captionFile.jsonPath}")
            return None

        if self.checkCaption(captionFile):
            doCaption = True
            prompts = PromptUtil.parsePrompts(self.varParser, imgFile, captionFile, self.prompts)
        else:
            doCaption = False
            prompts = None

        doTag = self.checkTag(captionFile)

        if not (doCaption or doTag):
            return None

        def queue():
            if doCaption:
                proc.caption(imgFile, prompts, self.systemPrompt)
            if doTag:
                proc.tag(imgFile)
        return queue

    def checkCaption(self, captionFile: CaptionFile) -> set:
        if not self.doCaption:
            return set()

        writeKeys = set(self.writeKeys)
        if self.overwriteMode == CAPTION_OVERWRITE_MODE_MISSING:
            writeKeys.difference_update(captionFile.captions.keys())
        return writeKeys

    def checkTag(self, captionFile: CaptionFile) -> bool:
        return self.doTag and not (self.tagSkipExisting and captionFile.getTags(self.tagName))


    def runProcessFile(self, imgFile: str, results: list) -> str | None:
        if not results:
            return None

        captionFile = CaptionFile(imgFile)
        if captionFile.jsonExists() and not captionFile.loadFromJson():
            self.log(f"WARNING: Failed to load captions from {captionFile.jsonPath}")
            return None

        changed = False
        it = iter(results)
        if writeKeys := self.checkCaption(captionFile):
            answers = next(it, {}).get("captions")
            changed |= self.storeCaptions(imgFile, captionFile, writeKeys, answers)
        if self.checkTag(captionFile):
            tags = next(it, {}).get("tags")
            changed |= self.storeTags(imgFile, captionFile, tags)

        if changed:
            captionFile.saveToJson()
            return captionFile.jsonPath
        return None


    def storeCaptions(self, imgFile: str, captionFile: CaptionFile, writeKeys: set, answers: dict[str, str]) -> bool:
        if not answers:
            self.log(f"WARNING: No captions returned for {imgFile}, skipping")
            return False

        prompts = PromptUtil.parsePrompts(self.varParser, imgFile, captionFile, self.prompts)

        changed = False
        for name, caption in answers.items():
            if not caption:
                self.log(f"WARNING: Generated caption '{name}' is empty for {imgFile}, skipping key")
                continue
            if name not in writeKeys:
                continue

            captionFile.addCaption(name, caption)
            changed = True

            if self.cascadeCaption:
                self.cascade.saveCascade(imgFile, captionFile, FileTypeSelector.TYPE_CAPTIONS, name)

            if self.storePrompts:
                if info := PromptUtil.firstMatch(prompts, lambda info: info.name == name):
                    captionFile.addPrompt(name, info.promptWithPrefill)

        return changed

    def storeTags(self, imgFile: str, captionFile: CaptionFile, tags) -> bool:
        if not tags:
            self.log(f"WARNING: No tags returned for {imgFile}, skipping")
            return False

        captionFile.addTags(self.tagName, tags)

        if self.cascadeTag:
            self.cascade.saveCascade(imgFile, captionFile, FileTypeSelector.TYPE_TAGS, self.tagName)

        return True
