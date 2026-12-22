class Config:
    version                 = "1.0"
    startTime               = 0
    windowTitle             = "qapyq"
    windowIcon              = "res/qapyq.png"
    singleInstance          = True
    guiScale                = 1.0
    qtStyle                 = "Fusion"
    colorScheme             = ""
    loadColorPalette        = True,
    toolbarPosition         = "top"
    toolToolbarPosition     = "right"
    exifTransform           = False

    autocomplete = {
        "auto_popup": True,
        "popup_size": 7,
        "suggestion_count": 15,
        "exclude_categories": [1, 3]
    }

    # Font
    fontMonospace           = "res/font/DejaVuSansMono.ttf"

    # Paths
    pathConfig              = "./qapyq_config.json"
    pathDefaultCaptionRules = "./user/default-caption-rules.json"
    pathMaskMacros          = "./user/mask-macros/"
    pathEmbeddingTemplates  = "./user/embedding-prompt-templates/"
    pathEmbeddingCache      = "./.cache/embedding/"
    pathVaeConfig           = "./res/vae-conf/"
    pathExport              = "."
    pathDebugLoad           = ""

    exportPresets = {
        "crop":  {
            "path_template": "{{path}}_{{w}}x{{h}}.png",
            "overwrite": False
        },
        "scale":  {
            "path_template": "{{path}}_{{w}}x{{h}}.png",
            "overwrite": False
        },
        "mask":  {
            "path_template": "{{path}}-masklabel.png",
            "overwrite": True
        }
    }

    exportVideoFps          = 24.0

    # Media
    mediaPlaybackEnabled    = True
    mediaPlaybackStarted    = False  # Not persisted
    mediaExcludeTypes       = []
    mediaVolume             = 1.0
    mediaMute               = False
    mediaSeekThumbnailSize  = 300

    # View
    viewZoomFactor          = 1.15
    viewZoomMinimum         = 0.5

    # Slideshow
    slideshowInterval       = 4.0
    slideshowShuffle        = False
    slideshowFade           = True

    # Compare
    compareVaePath          = ""
    compareVaeType          = ""

    # Crop
    cropSizePresets         = ["512x512", "512x768", "768x768", "768x1152", "1024x1024", "1024x1536"]
    cropSizeStep            = 64
    cropWheelStep           = 0.02

    # Mask
    maskSuffix              = "-masklabel"
    maskHistorySize         = 20
    maskRecentRows          = 3
    maskRecentOps           = list[str]()

    # JSON Keys
    keysCaption             = ["caption"]
    keysCaptionDefault      = "caption"
    keysTags                = ["tags"]
    keysTagsDefault         = "tags"

    # Prompts
    promptCaptionPresets    = dict()
    promptCaptionDefault    = {
        "system_prompt":
            "You are an assistant that describes scenes in detailed, vivid but concise English prose. Write simple, clear sentences and avoid ambiguity.\n"
            "No relative clauses. Don't use pronouns to refer to elements: Repeat the object names if needed.\n"
            "No formatting, no bullet points. No fill words, no embellishment, no juxtaposition. Focus on the observable, no interpretations, no speculation.\n"
            "Describe all elements while maintaining a logical flow from main subject to background: Start with the primary focal point, describe its details, then move to secondary elements in order of prominence.\n"
            "The description is intended as caption for AI training.\n",
        "prompts": "Describe the image in detail. Begin your answer directly with the subject without writing 'The subject', without 'The image', etc."
    }

    promptLLMPresets        = dict()
    promptLLMDefault        = {
        "system_prompt":
            "Your task is to summarize image captions. I will provide multiple descriptions of the same image separated by a line with dash. "
            "I will also include a list of booru tags that accurately categorize the image. "
            "Use your full knowledge about booru tags and use them to inform your summary.\n\n"
            \
            "You will summarize my descriptions and condense all provided information into one paragraph. "
            "The resulting description must encompass all the details provided in my original input. "
            "You may rephrase my input, but never invent anything new. Your output will never contain new information.",
        "prompts":
            "{{captions.caption}}\n-\n"
            "{{captions.caption_round2}}\n-\n"
            "{{captions.caption_round3}}\n-\n"
            "{{tags.tags}}"
    }

    sysPromptFallbackTemplate = "# System Instructions:\n{{systemPrompt}}\n\n# Prompt:\n{{prompt}}"

    templateApplyPresets    = dict()
    templateApplyDefault    = { "prompts": "{{captions.caption}} {{tags.tags}}" }

    # Inference
    inferCaptionPresets     = dict()
    inferLLMPresets         = dict()
    inferTagPresets         = dict()
    inferMaskPresets        = dict()
    inferEmbeddingPresets   = dict()

    inferScalePresets       = {
        "Default": {
            "backend":      "upscale",
            "interp_up":    "Lanczos",
            "interp_down":  "Area",
            "levels":       []
        }
    }

    inferSelectedPresets    = dict()
    INFER_PRESET_SAMPLECFG_KEY = "sample_config"

    inferDevices            = [0]
    inferHosts              = {
        "Local": {
            "active": True,
            "priority": 1.0,
            "model_base_path": ""
        }
    }

    # Caption
    captionRulesLoadMode    = "previous"
    captionCountTokens      = False
    captionShowPreview      = False

    captionGenerateMode     = "append"
    captionGenerateContent  = "caption"

    # Gallery
    galleryThumbnailSize    = 200
    galleryThumbnailThreads = 6
    galleryCacheSize        = 5000

    # Window state
    windowStates            = dict()
    windowOpen              = []

    # Misc static
    batchWinLegendWidth     = 130


    @classmethod
    def load(cls, verbose: bool = False) -> bool:
        import json, os, time
        cls.startTime = time.monotonic_ns()

        try:
            with open(cls.pathConfig, 'r') as file:
                data = json.load(file)

            if verbose:
                print(f"Using config from {cls.pathConfig}")

            cls._load(data)
            return True

        except FileNotFoundError:
            if verbose:
                print(f"{cls.pathConfig} not found. Using default config.")
            return True
        except Exception as ex:
            print(f"Error while reading config file from '{os.path.abspath(cls.pathConfig)}':")
            print(f"  {ex}")
            return False

    @classmethod
    def _load(cls, data: dict):
        cls.singleInstance        = bool(data.get("single_instance", cls.singleInstance))
        cls.guiScale              = float(data.get("gui_scale", cls.guiScale))
        cls.qtStyle               = data.get("qt_style", cls.qtStyle)
        cls.colorScheme           = data.get("color_scheme", cls.colorScheme)
        cls.loadColorPalette      = bool(data.get("load_color_palette", cls.loadColorPalette))
        cls.toolbarPosition       = data.get("toolbar_position", cls.toolbarPosition)
        cls.toolToolbarPosition   = data.get("tool_toolbar_position", cls.toolToolbarPosition)
        cls.fontMonospace         = data.get("font_monospace", cls.fontMonospace)
        cls.exifTransform         = bool(data.get("exif_transform", cls.exifTransform))

        cls.autocomplete.update(data.get("autocomplete", {}))

        cls.pathExport            = data.get("path_export", cls.pathExport)
        cls.pathDebugLoad         = data.get("path_debug_load", cls.pathDebugLoad)

        cls.exportPresets         = data.get("export_presets", cls.exportPresets)
        cls.exportVideoFps        = float(data.get("export_video_fps", cls.exportVideoFps))

        cls.mediaPlaybackEnabled  = bool(data.get("media_playback_enabled", cls.mediaPlaybackEnabled))
        cls.mediaExcludeTypes     = data.get("media_exclude_types", cls.mediaExcludeTypes)
        cls.mediaVolume           = float(data.get("media_volume", cls.mediaVolume))
        cls.mediaMute             = bool(data.get("media_mute", cls.mediaMute))
        cls.mediaSeekThumbnailSize = int(data.get("media_seek_thumbnail_size", cls.mediaSeekThumbnailSize))

        cls.viewZoomFactor        = float(data.get("view_zoom_factor", cls.viewZoomFactor))
        cls.viewZoomMinimum       = float(data.get("view_zoom_minimum", cls.viewZoomMinimum))

        cls.slideshowInterval     = float(data.get("slideshow_interval", cls.slideshowInterval))
        cls.slideshowShuffle      = bool(data.get("slideshow_shuffle", cls.slideshowShuffle))
        cls.slideshowFade         = bool(data.get("slideshow_fade", cls.slideshowFade))

        cls.compareVaePath        = data.get("compare_vae_path", cls.compareVaePath)
        cls.compareVaeType        = data.get("compare_vae_type", cls.compareVaeType)

        cls.cropSizePresets       = data.get("crop_size_presets", cls.cropSizePresets)
        cls.cropSizeStep          = int(data.get("crop_size_step", cls.cropSizeStep))
        cls.cropWheelStep         = float(data.get("crop_wheel_step", cls.cropWheelStep))

        cls.maskSuffix            = data.get("mask_suffix", cls.maskSuffix)
        cls.maskHistorySize       = int(data.get("mask_history_size", cls.maskHistorySize))
        cls.maskRecentRows        = int(data.get("mask_recent_rows", cls.maskRecentRows))
        cls.maskRecentOps         = data.get("mask_recent_ops", cls.maskRecentOps)

        cls.keysCaption           = data.get("keys_caption", cls.keysCaption)
        cls.keysCaptionDefault    = data.get("keys_caption_default", cls.keysCaptionDefault)
        cls.keysTags              = data.get("keys_tags", cls.keysTags)
        cls.keysTagsDefault       = data.get("keys_tags_default", cls.keysTagsDefault)

        cls.promptCaptionPresets  = data.get("prompt_caption_presets", cls.promptCaptionPresets)
        cls.promptLLMPresets      = data.get("prompt_llm_presets", cls.promptLLMPresets)
        cls.sysPromptFallbackTemplate = data.get("sys_prompt_fallback_template", cls.sysPromptFallbackTemplate)
        cls.templateApplyPresets  = data.get("template_apply_presets", cls.templateApplyPresets)

        cls.inferCaptionPresets   = data.get("infer_caption_presets", cls.inferCaptionPresets)
        cls.inferLLMPresets       = data.get("infer_llm_presets", cls.inferLLMPresets)
        cls.inferTagPresets       = data.get("infer_tag_presets", cls.inferTagPresets)
        cls.inferMaskPresets      = data.get("infer_mask_presets", cls.inferMaskPresets)
        cls.inferScalePresets     = data.get("infer_scale_presets", cls.inferScalePresets)
        cls.inferEmbeddingPresets = data.get("infer_embedding_presets", cls.inferEmbeddingPresets)

        cls.inferSelectedPresets  = data.get("infer_selected_presets", cls.inferSelectedPresets)
        cls.inferDevices          = data.get("infer_devices", cls.inferDevices)
        cls.inferHosts            = data.get("infer_hosts", cls.inferHosts)

        cls.captionRulesLoadMode  = data.get("caption_rules_load_mode", cls.captionRulesLoadMode)
        cls.captionCountTokens    = bool(data.get("caption_count_tokens", cls.captionCountTokens))
        cls.captionShowPreview    = bool(data.get("caption_show_preview", cls.captionShowPreview))
        cls.captionGenerateMode   = data.get("caption_generate_mode", cls.captionGenerateMode)
        cls.captionGenerateContent= data.get("caption_generate_content", cls.captionGenerateContent)

        cls.galleryThumbnailSize    = int(data.get("gallery_thumbnail_size", cls.galleryThumbnailSize))
        cls.galleryThumbnailThreads = int(data.get("gallery_thumbnail_threads", cls.galleryThumbnailThreads))
        cls.galleryCacheSize        = int(data.get("gallery_cache_size", cls.galleryCacheSize))

        cls.windowStates          = data.get("window_states", cls.windowStates)
        cls.windowOpen            = data.get("window_open", cls.windowOpen)


    @classmethod
    def save(cls):
        import json
        data = dict()
        data["version"]                     = cls.version

        data["single_instance"]             = cls.singleInstance
        data["gui_scale"]                   = cls.guiScale
        data["qt_style"]                    = cls.qtStyle
        data["color_scheme"]                = cls.colorScheme
        data["load_color_palette"]          = cls.loadColorPalette
        data["toolbar_position"]            = cls.toolbarPosition
        data["tool_toolbar_position"]       = cls.toolToolbarPosition
        data["font_monospace"]              = cls.fontMonospace
        data["exif_transform"]              = cls.exifTransform

        data["autocomplete"] = {
            k: cls.autocomplete[k]
            for k in ("auto_popup", "popup_size", "suggestion_count", "exclude_categories")
        }

        data["path_export"]                 = cls.pathExport
        data["path_debug_load"]             = cls.pathDebugLoad

        data["export_presets"]              = cls.exportPresets
        data["export_video_fps"]            = cls.exportVideoFps

        data["media_playback_enabled"]      = cls.mediaPlaybackEnabled
        data["media_exclude_types"]         = cls.mediaExcludeTypes
        data["media_volume"]                = cls.mediaVolume
        data["media_mute"]                  = cls.mediaMute
        data["media_seek_thumbnail_size"]   = cls.mediaSeekThumbnailSize

        data["view_zoom_factor"]            = cls.viewZoomFactor
        data["view_zoom_minimum"]           = cls.viewZoomMinimum

        data["slideshow_interval"]          = cls.slideshowInterval
        data["slideshow_shuffle"]           = cls.slideshowShuffle
        data["slideshow_fade"]              = cls.slideshowFade

        data["compare_vae_path"]            = cls.compareVaePath
        data["compare_vae_type"]            = cls.compareVaeType

        data["crop_size_presets"]           = cls.cropSizePresets
        data["crop_size_step"]              = cls.cropSizeStep
        data["crop_wheel_step"]             = cls.cropWheelStep

        data["mask_suffix"]                 = cls.maskSuffix
        data["mask_history_size"]           = cls.maskHistorySize
        data["mask_recent_rows"]            = cls.maskRecentRows
        data["mask_recent_ops"]             = cls.maskRecentOps

        data["keys_caption"]                = cls.keysCaption
        data["keys_caption_default"]        = cls.keysCaptionDefault
        data["keys_tags"]                   = cls.keysTags
        data["keys_tags_default"]           = cls.keysTagsDefault

        data["prompt_caption_presets"]      = cls.promptCaptionPresets
        data["prompt_llm_presets"]          = cls.promptLLMPresets
        data["sys_prompt_fallback_template"] = cls.sysPromptFallbackTemplate
        data["template_apply_presets"]      = cls.templateApplyPresets

        data["infer_caption_presets"]       = cls.inferCaptionPresets
        data["infer_llm_presets"]           = cls.inferLLMPresets
        data["infer_tag_presets"]           = cls.inferTagPresets
        data["infer_mask_presets"]          = cls.inferMaskPresets
        data["infer_scale_presets"]         = cls.inferScalePresets
        data["infer_embedding_presets"]     = cls.inferEmbeddingPresets

        data["infer_selected_presets"]      = cls.inferSelectedPresets
        data["infer_devices"]               = cls.inferDevices
        data["infer_hosts"]                 = cls.inferHosts

        data["caption_rules_load_mode"]     = cls.captionRulesLoadMode
        data["caption_count_tokens"]        = cls.captionCountTokens
        data["caption_show_preview"]        = cls.captionShowPreview
        data["caption_generate_mode"]       = cls.captionGenerateMode
        data["caption_generate_content"]    = cls.captionGenerateContent

        data["gallery_thumbnail_size"]      = cls.galleryThumbnailSize
        data["gallery_thumbnail_threads"]   = cls.galleryThumbnailThreads
        data["gallery_cache_size"]          = cls.galleryCacheSize

        data["window_states"]               = cls.windowStates
        data["window_open"]                 = cls.windowOpen

        with open(cls.pathConfig, 'w') as file:
            json.dump(data, file, indent=4)
