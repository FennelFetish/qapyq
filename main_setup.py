import os, sys, subprocess, traceback
from typing import NamedTuple


OLD_TRANSFORMERS_VERSION = "4.45.2"

PIP_ARGS = [sys.executable, "-m", "pip", "install", "--upgrade", "--upgrade-strategy", "eager"]


class Component:
    def __init__(self, title: str, required: bool, args: list[str]):
        self.title: str      = title
        self.required: bool  = required
        self.args: list[str] = args
        self.prepareArgs: list[str] | None  = None

    def pipPrepare(self) -> bool:
        if self.prepareArgs:
            subprocess.check_call(self.prepareArgs)
            return True
        return False

    def pipInstall(self):
        args = PIP_ARGS + self.args
        subprocess.check_call(args)



class Gui:
    GUI = Component("GUI requirements", True, ["-r", "requirements/requirements-gui.txt"])
    GUI.prepareArgs = [sys.executable, "-m", "pip", "uninstall", "-y", "PySide6"]

    class Repair(Component):
        """Check that the PySide6 package is complete and reinstall its wheels if it's not.

        The "PySide6" distribution is only an alias for the four platform wheels. Up to 6.12.0 it also shipped
        the files shared by all of them (PySide6/__init__.py, _config.py, py.typed and the .pyi stubs);
        since 6.12.1 those files are shipped by PySide6-Essentials/Addons/Pdf/WebEngine only.
        Because the alias depends on the other wheels, pip processes it last: upgrading from 6.12.0 to 6.12.1
        installs the sub-wheels, then uninstalls the old alias, whose RECORD still lists the shared files, deleting them again.
        What remains is a namespace package: the Qt submodules still import, but `from PySide6 import __version__` fails,
        and qtpy (used by superqt) reports the misleading "No Qt bindings could be found".
        """

        def __init__(self):
            args = ["--force-reinstall", "--no-deps", "PySide6-Essentials", "PySide6-Addons", "PySide6-Pdf", "PySide6-WebEngine"]
            super().__init__("PySide verification", False, args)

        def pipInstall(self):
            import importlib.util
            spec = importlib.util.find_spec("PySide6")
            if not spec or not spec.submodule_search_locations:
                raise LookupError("PySide6 not installed")
            if os.path.isfile(os.path.join(spec.submodule_search_locations[0], "__init__.py")):
                print("OK")
                return

            print("Installation is broken. Reinstalling PySide6 ...")
            print()
            super().pipInstall()


class Onnx:
    CUDA12 = Component("ONNX for CUDA 12",          False, ["-r", "requirements/requirements-onnx-cuda12.txt"])
    CUDA13 = Component("ONNX for CUDA 13",          False, ["-r", "requirements/requirements-onnx-cuda13.txt"])
    ROCM   = Component("ONNX for ROCm",             False, ["-r", "requirements/requirements-onnx-rocm.txt"])
    MIGX   = Component("ONNX for ROCm/MIGraphX",    False, ["-r", "requirements/requirements-onnx-migraphx.txt"])
    CPU    = Component("ONNX for CPU",              False, ["-r", "requirements/requirements-onnx-cpu.txt"])

    UNINSTALL_ARGS = [
        sys.executable, "-m", "pip", "uninstall", "-y",
        "onnxruntime", "onnxruntime-gpu", "onnxruntime-rocm", "onnxruntime-migraphx"
    ]


class FlashAttn:
    # BUILD = Component("FlashAttention", False, ["flash_attn", "--no-build-isolation", "--verbose"])
    CUDA126 = Component("FlashAttention", False, ["-r", "requirements/requirements-flashattn-cuda126.txt"])
    CUDA128 = Component("FlashAttention", False, ["-r", "requirements/requirements-flashattn-cuda128.txt"])
    CUDA130 = Component("FlashAttention", False, ["-r", "requirements/requirements-flashattn-cuda130.txt"])


class LlamaCpp:
    CUDA126 = Component("llama.cpp for CUDA 12.6", False, ["-r", "requirements/requirements-llamacpp-cuda126.txt"])
    CUDA128 = Component("llama.cpp for CUDA 12.8", False, ["-r", "requirements/requirements-llamacpp-cuda128.txt"])
    CUDA130 = Component("llama.cpp for CUDA 13.0", False, ["-r", "requirements/requirements-llamacpp-cuda130.txt"])
    CPU     = CUDA126


class ComputePlatform(NamedTuple):
    title: str
    torch: str
    torchIndex: str
    onnx: Component | None = None
    flashAttn: Component | None = None
    llamaCpp: Component | None = None

# PyTorch version affects availability of prebuilt flash_attn wheels
PLATFORMS = {
    "1": ComputePlatform("CUDA 12.6",   "torch==2.11.*",    "https://download.pytorch.org/whl/cu126",       Onnx.CUDA12,    FlashAttn.CUDA126,  LlamaCpp.CUDA126),
    "2": ComputePlatform("CUDA 12.8",   "torch==2.11.*",    "https://download.pytorch.org/whl/cu128",       Onnx.CUDA12,    FlashAttn.CUDA128,  LlamaCpp.CUDA128),
    "3": ComputePlatform("CUDA 13.0",   "torch==2.11.*",    "https://download.pytorch.org/whl/cu130",       Onnx.CUDA13,    FlashAttn.CUDA130,  LlamaCpp.CUDA130),
    "4": ComputePlatform("ROCm 6.4",    "torch==2.9.*",     "https://download.pytorch.org/whl/rocm6.4",     Onnx.ROCM),
    "5": ComputePlatform("ROCm 7.2",    "torch==2.11.*",    "https://download.pytorch.org/whl/rocm7.2",     Onnx.MIGX),
    "6": ComputePlatform("CPU",         "torch==2.11.*",    "https://download.pytorch.org/whl/cpu",         Onnx.CPU,       None,               LlamaCpp.CPU),
}



class ComponentOption(NamedTuple):
    title: str
    gui: bool
    backend: bool

COMPONENT_OPTIONS = {
    "1": ComponentOption("all components",  True,  True),
    "2": ComponentOption("only GUI",        True,  False),
    "3": ComponentOption("only backend",    False, True),
}



def buildComponents(choice: ComponentOption, platform: ComputePlatform, oldTransformers: bool, flashAttn: bool) -> list[Component]:
    components = [
        Component("package installer", True, ["pip"]),
        Component("base requirements", True, ["-r", "requirements/requirements.txt"]),
    ]

    if choice.gui:
        components.append(Gui.GUI)
        components.append(Gui.Repair())

    if choice.backend:
        torchArgs = ["--extra-index-url", platform.torchIndex, "-r", "requirements/requirements-pytorch.txt", platform.torch]
        components.append( Component(f"PyTorch for {platform.title}", True, torchArgs) )

        transformersArgs = ["-r", "requirements/requirements-infer.txt", platform.torch]
        if oldTransformers:
            transformersArgs.append(f"transformers=={OLD_TRANSFORMERS_VERSION}")
        components.append( Component("inference backend", True, transformersArgs) )

        if platform.onnx:
            platform.onnx.prepareArgs = Onnx.UNINSTALL_ARGS
            components.append(platform.onnx)

        if platform.llamaCpp:
            components.append(platform.llamaCpp)

        if flashAttn and platform.flashAttn:
            platform.flashAttn.args.append(platform.torch)
            components.append(platform.flashAttn)

            # Triton has the same requirements as FlashAttention (CUDA only, >= Ampere Generation for triton 3.6)
            components.append( Component("triton for Windows", False, ["-r", "requirements/requirements-triton-win.txt"]) )

    return components



def printSep(text: str):
    print(text.strip())
    print()



ASK_COMPONENTS_TEXT = """
qapyq supports automatic captioning, upscaling, masking and semantic sorting using AI models.
The required packages are installed into a virtual environment that needs 8-9 GB of space.

You can also choose to install only the GUI and media processing packages,
which need around 1 GB.

When installing on a headless server for remote inference, you can choose to
install only the backend.

Which components do you want to install?
  [1] All components:    GUI, media processing, AI assistance
  [2] Only GUI:          GUI, media processing
  [3] Only backend:           media processing, AI assistance
"""

def askComponents() -> ComponentOption:
    printSep(ASK_COMPONENTS_TEXT)
    while True:
        choice = input("[1/2/3, default 1] ").strip() or "1"
        if option := COMPONENT_OPTIONS.get(choice):
            printSep(f"Selecting {option.title} for installation.")
            return option

        printSep("Invalid selection. Please enter a number from 1 to 3.")



ASK_PLATFORM_TEXT = """
To run AI models, the installed compute platform must match your hardware and driver.

If you have an nvidia GPU with recent driver, and 'nvidia-smi' shows a CUDA version >= 13.0,
you can install the CUDA 13.0 platform. Otherwise, choose CUDA 12.8/12.6 for older drivers.

Choose ROCm if you have an AMD GPU. Note that qapyq with ROCm is untested.

Select your compute platform:"""

def askPlatform() -> ComputePlatform:
    printSep(LINE)
    print(ASK_PLATFORM_TEXT.lstrip())
    for key, platform in PLATFORMS.items():
        print(f"  [{key}] {platform.title}")
    print()

    count = len(PLATFORMS)
    while True:
        choice = input(f"[1-{count}, default 1] ").strip() or "1"
        if platform := PLATFORMS.get(choice):
            printSep(f"Selecting {platform.title} for installation")
            return platform

        printSep(f"Invalid selection. Please enter a number from 1 to {count}.")



ASK_TRANSFORMERS_TEXT = """
Some visual models need a recent version of the transformers library,
while other models are no longer compatible with those versions.

Model compatibility with transformers version:
                4.45.2 (old)    4.57 (new)
Florence 2      OK              -
InternVL 2      OK              -
InternVL 2.5    OK              -
InternVL 3      OK              OK
InternVL 3.5    -               OK
JoyCaption      OK              OK
Molmo           OK              -
Ovis 1.6        OK              -
Ovis 2          OK              -
Ovis 2.5        -               OK
Qwen2-VL        OK              OK
Qwen2.5-VL      -               OK
Qwen3-VL        -               OK

Do you want to install the OLD version of transformers?
(Compatibility with GGUF models is not affected by this choice.)
"""

def askOldTransformers() -> bool:
    printSep(LINE)
    print(ASK_TRANSFORMERS_TEXT.lstrip())
    while True:
        choice = input("[y/n, default n] ").strip().lower() or "n"
        if choice == "y":
            printSep(f"Selecting transformers version {OLD_TRANSFORMERS_VERSION} for installation.")
            return True
        if choice == "n":
            printSep("Selecting the most recent transformers version for installation.")
            return False

        printSep("Invalid selection. Please enter 'y' for the old version or 'n' for the newest version.")



ASK_FLASHATTN_TEXT = """
FlashAttention can improve inference speed on CUDA platforms.
It's optional for most models but recommended.

Does your hardware support FlashAttention 2? (nvidia 30xx GPU, Ampere generation or later)
On Windows, choosing 'y' will also enable the installation of triton-windows 3.6.
"""

def askFlashAttention() -> bool:
    printSep(LINE)
    print(ASK_FLASHATTN_TEXT.lstrip())
    while True:
        choice = input("[y/n, default n] ").strip().lower() or "n"
        if choice == "y":
            printSep("Selecting FlashAttention for installation.")
            return True
        if choice == "n":
            printSep("Not installing FlashAttention.")
            return False

        printSep("Invalid selection. Please enter 'y' for yes or 'n' for no.")



LINE = "---------------------------------------------------------------------------------------------"

def mainSetup() -> int:
    platform = ComputePlatform("No backend", "", "")
    oldTransformers = False
    flashAttn = False

    choice = askComponents()
    if choice.backend:
        platform = askPlatform()
        if platform.flashAttn:
            flashAttn = askFlashAttention()

        oldTransformers = askOldTransformers()

    components = buildComponents(choice, platform, oldTransformers, flashAttn)

    print(LINE)

    failed = list[Component]()
    numSteps = len(components)
    for i, comp in enumerate(components, 1):
        print()
        print(f"({i}/{numSteps}) Installing {comp.title}")

        try:
            if comp.pipPrepare():
                print()

            comp.pipInstall()
        except KeyboardInterrupt:
            raise
        except:
            print()
            printSep(traceback.format_exc())
            print(f"Setup of {comp.title} failed")

            failed.append(comp)
            if comp.required:
                return i

    if failed:
        print()
        printSep(LINE)
        print("WARNING: The following components failed to install:")
        for failedComp in failed:
            print(f"  - {failedComp.title}")
        print("Some features might be unavailable.")
        print("If you are upgrading, try deleting the .venv folder and run this setup again.")

    return 0



VENV_FAIL_TEXT = """
Setup failed: Virtual environment not active

Please run
  'setup.sh'  on Linux/MacOS or
  'setup.bat' on Windows
These scripts will create and activate the virtual environment.
"""

def checkVenv() -> bool:
    if os.environ.get('VIRTUAL_ENV') or os.environ.get('CONDA_DEFAULT_ENV'):
        return True
    if hasattr(sys, 'base_prefix') and sys.base_prefix != sys.prefix:
        return True

    print(VENV_FAIL_TEXT.strip())
    return False



HEADER = """
┏┓┏┓┏┓┓┏┏┓  =====================================--------------------------------------------
┗┫┗┻┣┛┗┫┗┫  https://github.com/FennelFetish/qapyq
 ┗  ┛  ┛ ┗  =====================================--------------------------------------------
"""

LICENSE = f"""
{LINE}
  qapyq is free software: you can redistribute it and/or modify it under the terms of the
  GNU Affero General Public License as published by the Free Software Foundation,
  either version 3 of the License, or (at your option) any later version.

  qapyq is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY;
  without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
  See the GNU Affero General Public License for more details.

  You should have received a copy of the GNU Affero General Public License along with qapyq.
  If not, see <https://www.gnu.org/licenses/>.
{LINE}
"""

if __name__ == "__main__":
    printSep(HEADER)

    if not checkVenv():
        sys.exit(254)

    try:
        if errorStep := mainSetup():
            sys.exit(errorStep)
        else:
            print(LICENSE)
            print("Setup finished")

    except (KeyboardInterrupt, EOFError):
        print()
        print("Setup aborted")
        sys.exit(255)
