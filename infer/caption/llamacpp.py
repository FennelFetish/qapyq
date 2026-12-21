import os, math, time, struct
from typing import Any, BinaryIO, Callable
from typing_extensions import override
from llama_cpp import Llama, llama_chat_format
from llama_cpp.llama_cpp import llama_flash_attn_type
from llama_cpp.llama_multimodal import MTMDChatHandler, GenericMTMDChatHandler
#from llama_cpp._utils import suppress_stdout_stderr
from host.imagecache import ImageFile
from infer.backend import InferenceBackend
from infer.prompt_struct import Conversation
from infer.devmap import DevMap
from config import Config

# NOTE: Things to verify when upgrading llama-cpp-python:
# - Patching of the chat handler factory with EnableThinkingFormatter still works and is necessary
# - EnableThinkingFormatter.createJinjaChatHandler matches the implementation in Llama.__init__
# - LlamaCppVisionBackend._getImage is compatible with the wrapped MTMDBaseHandler._load_image
# - LlamaCppVisionBackend._createPrefillWrapper still works and is necessary


GPU_LAYERS_AUTO = -1
GPU_LAYERS_ALL  = -2


class GgufHeader:
    # https://github.com/ggerganov/ggml/blob/master/docs/gguf.md
    MAGIC = int.from_bytes(b"GGUF", "little")
    TYPES = {
        0:  ("<B", 1),  # uint8
        1:  ("<b", 1),  # int8
        2:  ("<H", 2),  # uint16
        3:  ("<h", 2),  # int16
        4:  ("<I", 4),  # uint32
        5:  ("<i", 4),  # int32
        6:  ("<f", 4),  # float32
        7:  ("<B", 1),  # bool
        # 8: string UTF-8
        # 9: array
        10: ("<Q", 8),  # uint64
        11: ("<q", 8),  # int64
        12: ("<d", 8),  # float64
    }

    def __init__(self, modelPath: str, *readKeys: str):
        self.readKeys: dict[bytes, str] = {k.encode(): k for k in readKeys}
        self.values: dict[str, Any] = {}

        assert self.readKeys

        try:
            with open(modelPath, "rb", buffering=16384) as file:
                self._parseHeader(file)
        except Exception:
            import traceback
            traceback.print_exc()
            print("Warning: Error while reading GGUF header. Assuming default values.")

    def _parseHeader(self, file: BinaryIO):
        magic, version, tensorCount, metaCount = struct.unpack("<IIQQ", file.read(24))
        if magic != self.MAGIC:
            raise RuntimeError("Not a GGUF file")

        for _ in range(min(metaCount, 1024)):
            metaKey  = self.readStr(file).split(b".")[-1]
            metaType = struct.unpack("<I", file.read(4))[0]

            if keyStr := self.readKeys.pop(metaKey, None):
                self.values[keyStr] = self.readVal(file, metaType)
                if not self.readKeys:
                    return
            else:
                self.skipVal(file, metaType)

    @staticmethod
    def readStr(file: BinaryIO) -> bytes:
        length = struct.unpack("<Q", file.read(8))[0]
        return file.read(length)

    @classmethod
    def readVal(cls, file: BinaryIO, t: int) -> Any:
        if structLen := cls.TYPES.get(t):
            return struct.unpack(structLen[0], file.read(structLen[1]))[0]
        elif t == 8:  # string
            return cls.readStr(file).decode("utf-8", "replace")
        elif t == 9:  # array: ignore
            cls.skipVal(file, t)
            return None
        else:
            raise ValueError(f"Unknown GGUF data type: {t}")

    @classmethod
    def skipVal(cls, file: BinaryIO, t: int):
        if structLen := cls.TYPES.get(t):
            file.seek(structLen[1], 1)
        elif t == 8:  # string
            cls.readStr(file)
        elif t == 9:  # array
            tArr, length = struct.unpack("<IQ", file.read(12))
            if eleLen := cls.TYPES.get(tArr):
                file.seek(length * eleLen[1], 1)
            elif tArr == 8:  # Array of strings
                for _ in range(length): cls.readStr(file)
            elif tArr == 9:  # Arrays can be nested
                for _ in range(length): cls.skipVal(file, tArr)
        else:
            raise ValueError(f"Unknown GGUF data type: {t}")



def chatFormatIsFile(chatFormat: str) -> bool:
    return ("/" in chatFormat) or ("\\" in chatFormat)

def readChatTemplateFromFile(path: str) -> str:
    path = os.path.abspath(path)
    print(f"Reading chat template from file: '{path}'")
    with open(path, "rt") as file:
        return file.read()


def getPhysicalCpuCount() -> int:
    try:
        count = len(os.sched_getaffinity(0))
    except Exception:
        count = os.cpu_count() or 0
    return max(4, math.ceil(count / 2))  # Assume minimum 4 physical cores



class LlamaCppBackend(InferenceBackend):
    class TpsStats:
        TPS_PERIOD    = 20
        TPS_EMA_ALPHA = 2 / (TPS_PERIOD + 1)

        def __init__(self):
            self.values: list[float] = []
            self.ema: float = -1.0

        def addTps(self, tps: float) -> float:
            if self.ema > 0:
                self.ema = (tps * self.TPS_EMA_ALPHA) + (self.ema * (1.0 - self.TPS_EMA_ALPHA))
                avg = self.ema
            else:
                self.values.append(tps)
                avg = sum(self.values) / len(self.values)

                if len(self.values) >= self.TPS_PERIOD:
                    self.ema = max(avg, 0.0001)

            return avg


    class MTPStats:
        def __init__(self):
            self.tokensAccepted: int = 0
            self.tokensVerified: int = 0


    def __init__(self, config: dict, chatTemplate: str = "", **kwargs):
        self._supportsSystemPrompt = True
        self._supportsThinking = True
        self._lastVerboseLogs = False

        self._tpsStats = self.TpsStats()
        self._mtpStats = None

        modelPath = config["model_path"]

        if draftTokens := int(config.get("draft_tokens", 0)):
            header = GgufHeader(modelPath, "block_count", "nextn_predict_layers")
            mtpLayers = int(header.values.get("nextn_predict_layers", 0))
            kwargs["speculative"] = self._initSpeculative(draftTokens, mtpLayers)  # Earlier versions don't have the 'speculative' arg: Pass via kwargs
        else:
            header = GgufHeader(modelPath, "block_count")

        deviceId  = DevMap.getDeviceId()
        batchSize = int(config.get("batch_size", 512))
        numLayers = int(header.values.get("block_count", 0))

        flashAttnType = llama_flash_attn_type.LLAMA_FLASH_ATTN_TYPE_ENABLED if DevMap.isFlashAttentionAvailable() \
                   else llama_flash_attn_type.LLAMA_FLASH_ATTN_TYPE_DISABLED

        self.llm = Llama(
            model_path          = modelPath,
            main_gpu            = deviceId,
            n_gpu_layers        = self._getNumGpuLayers(config, numLayers, deviceId),
            n_cpu_moe           = int(config.get("moe_cpu_layers", 0)),
            n_ctx               = int(config.get("ctx_length", 8192)),  # must be large enough to accommodate the image embeddings
            n_batch             = batchSize,
            n_ubatch            = batchSize,
            n_threads           = int(config.get("num_threads", 11)),
            n_threads_batch     = getPhysicalCpuCount(),
            flash_attn_type     = flashAttnType,
            seed                = self.randomSeed(),
            ctx_checkpoints     = 0,  # no branches in conversations, speedup
            verbose             = False,
            **kwargs
        )

        # Only pass 'chatTemplate' for non-multimodal. Chat handler must be ready before calling setConfig() via super().__init__
        # so _supportsThinking reflects the capability of the actual chat handler.
        if chatTemplate:
            self.llm.chat_handler = EnableThinkingFormatter.createJinjaChatHandler(self.llm, chatTemplate)

        super().__init__(config)


    def _initSpeculative(self, draftTokens: int, mtpLayers: int):
        if mtpLayers <= 0:
            print(f"Warning: Speculative decoding requested with {draftTokens} draft tokens but no MTP layers found in the GGUF file")
        else:
            try:
                from llama_cpp.llama_speculative import SpecConfig, SpeculativeType
                print(f"Using speculative decoding with {draftTokens} draft tokens")
                self._mtpStats = self.MTPStats()
                return SpecConfig(spec_type=SpeculativeType.DRAFT_MTP, draft_n_max=draftTokens)

            except ImportError:
                print(f"Warning: Speculative decoding requested with {draftTokens} draft tokens but the installed llama-cpp-python version lacks MTP support. " \
                       "Please run setup.sh/setup.bat to update llama-cpp-python.")

        print(f"Warning: Loading without MTP")
        return None

    @staticmethod
    def _getNumGpuLayers(config: dict, numLayers: int, deviceId: int) -> int:
        if numLayers == 0:
            print("Failed to read number of layers from GGUF file. Fallback to automatic allocation.")
            return GPU_LAYERS_AUTO

        gpuLayersPercent = int(config.get("gpu_layers", 100))
        if gpuLayersPercent < 0:
            gpuLayersPercent = 100

        numGpuLayers = math.ceil((gpuLayersPercent / 100) * numLayers)
        print(f"Total GGUF layers: {numLayers}, GPU: {numGpuLayers} ({gpuLayersPercent}% on device {deviceId}), CPU: {numLayers-numGpuLayers}")
        return numGpuLayers if gpuLayersPercent < 100 else GPU_LAYERS_ALL


    @classmethod
    def createWithFormatOverride(cls, config: dict) -> 'LlamaCppBackend':
        # Patch the library's chat handler closure before instantiating Llama,
        # so every handler created with 'Jinja2ChatFormatter' receives an "enable_thinking" attribute.
        # This is only needed for the non-multimodal path since that doesn't forward kwargs to the formatter.
        EnableThinkingFormatter.patchChatHandlerFactory()

        if chatFormatOverride := config.get("chat_format"):
            if chatFormatIsFile(chatFormatOverride):
                chatTemplate = readChatTemplateFromFile(chatFormatOverride)
                backend = cls(config, chatTemplate)
            else:
                chatFormatOverride = chatFormatOverride.strip()
                print(f"Chat format override: '{chatFormatOverride}'")
                backend = cls(config, chat_format=chatFormatOverride)  # TODO: This takes string names while LlamaCppVisionBackend takes class names
        else:
            backend = cls(config)

        return backend


    @override
    def setConfig(self, config: dict):
        super().setConfig(config)
        self.config["present_penalty"] = self.config.pop("presence_penalty", 0.0)

        chatHandler = (
            self.llm.chat_handler
            or self.llm._chat_handlers.get(self.llm.chat_format)
            or llama_chat_format.get_chat_completion_handler(self.llm.chat_format)
        )

        if self._lastVerboseLogs != self.verboseLogs:
            self.setVerbose(chatHandler)
            self._lastVerboseLogs = self.verboseLogs

        enableThinking = self.config.pop("think", False)
        self.setThinking(chatHandler, enableThinking)

    def setVerbose(self, chatHandler):
        self.llm.set_verbosity(3 if self.verboseLogs else 1) # info / error
        if hasattr(chatHandler, "verbose"):
            chatHandler.verbose = self.verboseLogs

    def setThinking(self, chatHandler, enabled: bool):
        if not self._supportsThinking:
            return

        # Must set both, 'enable_thinking' and 'extra_template_arguments["enable_thinking"]'
        # because some MTMDChatHandler subclasses don't update the dict on __call__().
        thinkSet = False
        if hasattr(chatHandler, "enable_thinking"):
            chatHandler.enable_thinking = enabled
            thinkSet = True

        extraTemplateArgs = getattr(chatHandler, "extra_template_arguments", None)
        if isinstance(extraTemplateArgs, dict):
            extraTemplateArgs["enable_thinking"] = enabled
            thinkSet = True

        if not thinkSet:
            print("Warning: Chat handler has no 'enable_thinking' or 'extra_template_arguments' attribute. Cannot set thinking mode.")
            self._supportsThinking = False


    def caption(self, imgFile: ImageFile, prompts: list[Conversation], systemPrompt: str | None = None) -> dict[str, str]:
        raise NotImplementedError()


    def answer(self, prompts: list[Conversation], systemPrompt: str | None = None) -> dict[str, str]:
        def getUserContent(prompt: str, index: int):
            return prompt.strip()

        return self._tryAnswer(getUserContent, prompts, systemPrompt)


    def _tryAnswer(self, userContentFunc: Callable, prompts: list[Conversation], systemPrompt: str | None) -> dict[str, str]:
        if self._supportsSystemPrompt:
            try:
                return self._answer(userContentFunc, prompts, systemPrompt)
            except ValueError as ex:
                msg = str(ex).lower()
                if "system" in msg and "role" in msg:
                    print("System role not supported. Will merge system prompt into user prompt.")
                    self._supportsSystemPrompt = False
                else:
                    raise

        if systemPrompt:
            prompts = self.mergeSystemPrompt(prompts, systemPrompt)
        return self._answer(userContentFunc, prompts, None)


    def _answer(self, userContentFunc: Callable, prompts: list[Conversation], systemPrompt: str | None) -> dict[str, str]:
        answers: dict[str, str] = {}

        if systemPrompt:
            systemPrompt = systemPrompt.strip()

        for conversation in prompts:
            messages: list[dict] = []
            if systemPrompt:
                messages.append( {"role": "system", "content": systemPrompt} )

            for i, prompt in enumerate(conversation):
                messages.append( {"role": "user", "content": userContentFunc(prompt.prompt, i)} )

                if prompt.prefill:
                    messages.append( {"role": "assistant", "content": prompt.prefill} )

                t = time.monotonic_ns()

                # with suppress_stdout_stderr(disable=True):
                completion = self.llm.create_chat_completion(
                    messages,
                    stop=self.stop,
                    seed=self.randomSeed(),
                    assistant_prefill=bool(prompt.prefill),
                    **self.config
                )

                self._printStats(t, completion["usage"]["completion_tokens"])

                msg = completion["choices"][0]["message"]
                answer: str = msg["content"]

                if prompt.prefill:
                    assert messages[-1]["role"] == "assistant"
                    messages.pop()

                    answer = answer.strip() if prompt.prefill[-1].isspace() else answer.rstrip()
                    answer = prompt.prefill + answer
                else:
                    answer = answer.strip()

                # Store answer in history without reasoning to clear context. This matches the Qwen3VL backend.
                answer = self.stripReasoning(answer)
                messages.append( {"role": msg["role"], "content": answer} )
                answers[prompt.name] = answer

        return answers


    def _printStats(self, startTime: int, numTokens: int):
        t = (time.monotonic_ns() - startTime) / 1_000_000.0
        tps = 1000 * numTokens / t
        avg = self._tpsStats.addTps(tps)

        acceptText = ""
        if (mtpStats := self._mtpStats) is not None:
            stats = self.llm.last_speculative_stats
            mtpStats.tokensAccepted += stats["accepted"]
            mtpStats.tokensVerified += stats["verified"]

            if self.verboseLogs:
                print(f"Sustained generation with speculative decoding: {stats['sustained_tokens_per_second']:.02f} tok/s")

            try:
                acceptRate = 100 * mtpStats.tokensAccepted / mtpStats.tokensVerified
                acceptText = f" @ {acceptRate:.02f}% acceptance"
            except ZeroDivisionError:
                pass

        print(f"Generated {numTokens} tokens in {t:.02f} ms (effective {tps:.02f} tok/s, smooth {avg:.02f} tok/s{acceptText})")



class LlamaCppVisionBackend(LlamaCppBackend):
    def __init__(self, config: dict, chatHandlerType: type[MTMDChatHandler] | str | None = None, jinjaFile: str = "", **chatHandlerKwargs):
        chatHandlerArgs: dict[str, Any] = {
            "verbose": False,
        }
        chatHandlerArgs.update(chatHandlerKwargs)

        if chatFormatOverride := config.get("chat_format"):
            if chatFormatIsFile(chatFormatOverride):
                jinjaFile = chatFormatOverride
            else:
                chatHandlerType = chatFormatOverride

        if jinjaFile:
            # The named chat handlers generally don't update '_chat_format_parser_tags' like 'GenericMTMDChatHandler._ensure_chat_template()' does.
            # So when overriding the template of other classes, the custom template must render URLs, not media tags.
            chatHandlerArgs["chat_template_override"] = readChatTemplateFromFile(jinjaFile)

        chatHandler = self._createChatHandler(config, chatHandlerType, chatHandlerArgs)

        # Bypass re-encoding of images
        self._imgBytes: dict[str, bytes] = {}
        chatHandler._load_image = self._getImage

        # Handle assistant prefill
        chatHandler._render_and_replace_media = self._createPrefillWrapper(chatHandler._render_and_replace_media)

        self.sampleFps = 2.0

        super().__init__(config, chat_handler=chatHandler)
        self.stop += ["USER:", "ASSISTANT:"]


    def _createChatHandler(self, config: dict, chatHandlerType: type[MTMDChatHandler] | str | None, args: dict) -> MTMDChatHandler:
        if not chatHandlerType:
            chatHandlerType = GenericMTMDChatHandler
        elif isinstance(chatHandlerType, str):
            chatHandlerType = self.getChatHandlerClass(chatHandlerType)

        args["mmproj_path"] = config["proj_path"]
        if chatHandlerType is GenericMTMDChatHandler:
            args["chat_format"] = None

        print(f"Using chat handler: {chatHandlerType.__name__}")
        return chatHandlerType(**args)

    @staticmethod
    def getChatHandlerClass(name: str) -> type[MTMDChatHandler]:
        import inspect
        classes = {
            clsName.lower(): clsObj
            for clsName, clsObj in inspect.getmembers(llama_chat_format, inspect.isclass)
            if issubclass(clsObj, MTMDChatHandler)
        }

        try:
            return classes[name.strip().lower()]
        except KeyError:
            raise ValueError(f"Unknown chat handler class '{name}'")


    @override
    def setConfig(self, config: dict):
        super().setConfig(config)
        self.sampleFps = self.config.pop("fps", 2.0)


    @override
    def caption(self, imgFile: ImageFile, prompts: list[Conversation], systemPrompt: str | None = None) -> dict[str, str]:
        try:
            self._imgBytes = self._loadMedia(imgFile)
            return self._tryAnswer(self._getUserContent, prompts, systemPrompt)
        except ValueError as ex:
            if imgFile.isVideo() and "media marker mismatch" in str(ex).lower():
                raise ValueError("This model does not support video input (media marker mismatch)")
            raise
        finally:
            self._imgBytes.clear()


    def _loadMedia(self, imgFile: ImageFile) -> dict[str, bytes]:
        # Need unique URLs per file because of caching
        if imgFile.isVideo():
            frameBytes = list(imgFile.getVideoFramesEncodedBytes(self.sampleFps))
            count = len(frameBytes)
            return {
                f"qapyq://[{i}/{count}]{imgFile.file}": buf
                for i, buf in enumerate(frameBytes, 1)
            }
        else:
            return { f"qapyq://{imgFile.file}": imgFile.getEncodedBytes() }

    def _getUserContent(self, prompt: str, index: int) -> str | list[dict[str, str]]:
        if index != 0:
            return prompt.strip()

        content = [{"type": "image_url", "image_url": url} for url in self._imgBytes]
        content.append({"type": "text", "text": prompt.strip()})
        return content


    # MTMDChatHandler method overrides

    def _getImage(self, image_url: str) -> bytes:
        return self._imgBytes[image_url]  # This bypasses llama-cpp-python's internal loading which would encode the image again

    def _createPrefillWrapper(self, origFunc: Callable):
        def renderAndReplaceMedia(messages: list[dict], **kwargs) -> str:
            partialAssistantText = ""

            try:
                if messages[-1].get("role") == "assistant":
                    # pop the last message without mutating the original list
                    messages = messages.copy()
                    lastMessage = messages.pop()
                    partialAssistantText = lastMessage.get("content") or ""
            except IndexError:
                pass

            text: str = origFunc(messages=messages, **kwargs)
            if partialAssistantText:
                text += partialAssistantText
            return text

        return renderAndReplaceMedia


class EnableThinkingFormatter:
    """Adds an `enable_thinking` attribute to the chat handler closure which is then modified in `LlamaCppBackend.setThinking()`.

    When creating the Llama instance without special arguments, the library creates a `llama_chat_format.Jinja2ChatFormatter` for embedded templates.
    Its `to_chat_handler()` method uses `chat_formatter_to_chat_completion_handler()` to create a chat handler closure.
    This handler does not have the `enable_thinking` attribute and does not forward kwargs, hence we patch the factory function and wrap the handler in a proxy.
    """

    ORIG_FACTORY = llama_chat_format.chat_formatter_to_chat_completion_handler

    ATTR_ENABLE_THINKING = "enable_thinking"
    ATTR_QAPYQ_PATCHED   = "__qapyq_patched"

    def __init__(self, formatter: llama_chat_format.Jinja2ChatFormatter):
        self._formatter = formatter
        self.handler: Callable | None = None

    def __call__(self, *args, **kwargs):
        enabled = getattr(self.handler, self.ATTR_ENABLE_THINKING, None)
        if enabled is not None:
            kwargs[self.ATTR_ENABLE_THINKING] = enabled
        return self._formatter(*args, **kwargs)

    @classmethod
    def patchChatHandlerFactory(cls):
        def wrapWithThinking(chatFormatter):
            if not isinstance(chatFormatter, llama_chat_format.Jinja2ChatFormatter):
                return cls.ORIG_FACTORY(chatFormatter)

            proxy = cls(chatFormatter)
            handler = cls.ORIG_FACTORY(proxy)
            proxy.handler = handler
            setattr(handler, cls.ATTR_ENABLE_THINKING, None)
            return handler

        if not getattr(llama_chat_format.chat_formatter_to_chat_completion_handler, cls.ATTR_QAPYQ_PATCHED, False):
            setattr(wrapWithThinking, cls.ATTR_QAPYQ_PATCHED, True)
            llama_chat_format.chat_formatter_to_chat_completion_handler = wrapWithThinking

    @classmethod
    def createJinjaChatHandler(cls, llm: Llama, template: str):
        # From llama.py:979 in Llama.__init__()
        eos_token_id = llm.token_eos()
        bos_token_id = llm.token_bos()
        eot_token_id = llm.token_eot()
        sep_token_id = llm.token_sep()
        nl_token_id = llm.token_nl()
        pad_token_id = llm.token_pad()
        mask_token_id = llm.token_mask()

        def _token_text(token_id: int) -> str:
            return llm._model.token_get_text(token_id) if token_id != -1 else ""

        bos_token = _token_text(bos_token_id)
        eos_token = _token_text(eos_token_id)

        special_tokens_map = {
            name: text
            for name, token_id in {
                "eot_token": eot_token_id,
                "sep_token": sep_token_id,
                "nl_token": nl_token_id,
                "pad_token": pad_token_id,
                "mask_token": mask_token_id,
            }.items()
            if token_id != -1 and (text := _token_text(token_id))
        }

        stop_token_ids = [
            token_id
            for token_id in (eos_token_id, eot_token_id)
            if token_id != -1
        ]

        if not stop_token_ids:
            stop_token_ids = None

        return llama_chat_format.Jinja2ChatFormatter(
            template=template,
            eos_token=eos_token,
            bos_token=bos_token,
            stop_token_ids=stop_token_ids,
            special_tokens_map=special_tokens_map,
        ).to_chat_handler()
