from __future__ import annotations
import json
from enum import Enum


class MutualExclusivity(Enum):
    Disabled  = "disabled"
    KeepLast  = "last"
    KeepFirst = "first"
    Priority  = "priority"


class CaptionPreset:
    version = "1.0"

    def __init__(self):
        self.prefix = ""
        self.suffix = ""
        self.separator = ", "
        self.prefixSeparator = True
        self.suffixSeparator = True

        self.autoApplyRules: bool           = False
        self.removeDuplicates: bool         = True
        self.removeImplications: bool       = False
        self.sortCaptions: bool             = True
        self.sortNonGroupCaptions: bool     = False
        self.whitelistGroups: bool          = False
        self.sidechainConditionals: bool    = False

        self.groups         = list[CaptionPresetGroup]()
        self.wildcards      = dict[str, list[str]]()
        self.conditionals   = list[CaptionPresetConditional]()
        self.searchReplace  = list[tuple[str, str]]()
        self.banned         = list[str]()

    def addGroup(
        self, name: str, color: str, exclusivity: MutualExclusivity, combineTags: bool, captions: list[str], threshold: CaptionPresetGroupThreshold | None
    ) -> CaptionPresetGroup:
        group = CaptionPresetGroup()
        group.name = name
        group.color = color
        group.exclusivity = exclusivity
        group.combineTags = combineTags
        group.captions.extend(captions)

        if threshold is not None:
            group.threshold = threshold

        self.groups.append(group)
        return group

    def toDict(self) -> dict:
        groupData = [g.toDict() for g in self.groups]
        conditionals = [condRule.toDict() for condRule in self.conditionals]
        return {
            "version": CaptionPreset.version,
            "prefix": self.prefix,
            "suffix": self.suffix,
            "separator": self.separator,
            "prefix_separator": self.prefixSeparator,
            "suffix_separator": self.suffixSeparator,
            "auto_apply_rules": self.autoApplyRules,
            "remove_duplicates": self.removeDuplicates,
            "remove_implications": self.removeImplications,
            "sort_captions": self.sortCaptions,
            "sort_nongroup_captions": self.sortNonGroupCaptions,
            "whitelist_groups": self.whitelistGroups,
            "sidechain_conditionals": self.sidechainConditionals,
            "groups": groupData,
            "wildcards": self.wildcards,
            "conditionals": conditionals,
            "search_replace": self.searchReplace,
            "banned": self.banned
        }

    def saveTo(self, path: str):
        data = self.toDict()
        with open(path, 'w') as file:
            json.dump(data, file, indent=4)

    def loadFrom(self, path: str):
        with open(path, 'r') as file:
            data: dict = json.load(file)

        self.prefix                     = data.get("prefix", "")
        self.suffix                     = data.get("suffix", "")
        self.separator                  = data.get("separator", ", ")
        self.prefixSeparator            = bool(data.get("prefix_separator", True))
        self.suffixSeparator            = bool(data.get("suffix_separator", True))
        self.autoApplyRules             = bool(data.get("auto_apply_rules", False))
        self.removeDuplicates           = bool(data.get("remove_duplicates", True))
        self.removeImplications         = bool(data.get("remove_implications", False))
        self.sortCaptions               = bool(data.get("sort_captions", True))
        self.sortNonGroupCaptions       = bool(data.get("sort_nongroup_captions", False))
        self.whitelistGroups            = bool(data.get("whitelist_groups", False))
        self.sidechainConditionals      = bool(data.get("sidechain_conditionals", False))
        self.searchReplace              = data.get("search_replace", [])
        self.banned                     = data.get("banned", [])
        self.wildcards                  = data.get("wildcards", {})

        self.groups.clear()
        for group in data.get("groups") or list[dict]():
            presetGroup = self.addGroup(
                group.get("name", "Group"),
                group.get("color", "#000"),
                self.loadExclusivity(group),
                bool(group.get("combine_tags", False)),
                group.get("captions") or [],
                None,
            )
            presetGroup.threshold.fromDict(group.get("threshold") or {})

        self.conditionals.clear()
        for condData in data.get("conditionals") or list[dict]():
            cond = CaptionPresetConditional()
            cond.fromDict(condData)
            self.conditionals.append(cond)

    @staticmethod
    def loadExclusivity(group: dict) -> MutualExclusivity:
        exclusivity: str = group.get("exclusivity", MutualExclusivity.Disabled.value)

        # Try loading mutual exclusivity in old format
        if group.get("mutually_exclusive", False):
            exclusivity = MutualExclusivity.KeepLast.value

        try:
            return MutualExclusivity(exclusivity)
        except ValueError as ex:
            groupName = group.get("name", "Group")
            print(f"Error while loading captioning rules for group '{groupName}': {ex}")
            return MutualExclusivity.Disabled



class CaptionPresetGroupThreshold:
    DEFAULT_THRESHOLD       = 0.02
    DEFAULT_THRESHOLD_MODE  = "fixed"
    DEFAULT_ONLY_MAX        = True

    def __init__(self):
        self.enabled: bool      = False
        self.threshold: float   = self.DEFAULT_THRESHOLD
        self.thresholdMode: str = self.DEFAULT_THRESHOLD_MODE
        self.onlyMax: bool      = self.DEFAULT_ONLY_MAX

    def toDict(self) -> dict:
        data = {}

        if self.enabled:
            data["enabled"] = True
        if self.threshold != self.DEFAULT_THRESHOLD:
            data["threshold"] = self.threshold
        if self.thresholdMode != self.DEFAULT_THRESHOLD_MODE:
            data["threshold_mode"] = self.thresholdMode
        if self.onlyMax != self.DEFAULT_ONLY_MAX:
            data["only_max"] = self.onlyMax

        return data

    def fromDict(self, data: dict):
        self.enabled        = bool(data.get("enabled"))
        self.threshold      = float(data.get("threshold", self.DEFAULT_THRESHOLD))
        self.thresholdMode  = str(data.get("threshold_mode", self.DEFAULT_THRESHOLD_MODE))
        self.onlyMax        = bool(data.get("only_max", self.DEFAULT_ONLY_MAX))


class CaptionPresetGroup:
    def __init__(self):
        self.name: str = "Group"
        self.color: str = "#000"
        self.exclusivity: MutualExclusivity = MutualExclusivity.Disabled
        self.combineTags: bool = False
        self.captions: list[str] = []
        self.threshold: CaptionPresetGroupThreshold = CaptionPresetGroupThreshold()

    def toDict(self) -> dict:
        return {
            "name": self.name,
            "color": self.color,
            "exclusivity": self.exclusivity.value,
            "combine_tags": self.combineTags,
            "threshold": self.threshold.toDict(),
            "captions": list(self.captions),
        }



class CaptionPresetConditional:
    class Condition:
        def __init__(self):
            self.key    = ""
            self.params = dict[str, str]()

        def toDict(self) -> dict:
            return {
                "condition": self.key,
                "params":    self.params
            }

        def fromDict(self, data: dict):
            self.key    = data.get("condition", "")
            self.params = data.get("params", {})


    class Action:
        def __init__(self):
            self.key = ""
            self.params = dict[str, str]()

        def toDict(self) -> dict:
            return {
                "action": self.key,
                "params": self.params
            }

        def fromDict(self, data: dict):
            self.key    = data.get("action", "")
            self.params = data.get("params", {})


    def __init__(self):
        self.expression = ""
        self.conditions = list[self.Condition]()
        self.actions    = list[self.Action]()

    def toDict(self) -> dict:
        return {
            "expression": self.expression,
            "conditions": [cond.toDict() for cond in self.conditions],
            "actions":    [action.toDict() for action in self.actions]
        }

    def fromDict(self, data: dict):
        self.conditions.clear()
        self.actions.clear()

        self.expression = data.get("expression", "")

        for condData in data.get("conditions", []):
            cond = self.Condition()
            cond.fromDict(condData)
            self.conditions.append(cond)

        for actionData in data.get("actions", []):
            action = self.Action()
            action.fromDict(actionData)
            self.actions.append(action)
