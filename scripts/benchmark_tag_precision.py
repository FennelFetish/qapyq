#!/usr/bin/env python3
"""Benchmark tag probabilities under FP16/BF16 against an FP32 reference.

Runs the same tag backend in three separate processes (auto/fp16/bf16) and
compares the per-tag sigmoid probabilities of the 16-bit runs against the
FP32 run. Only JoyTag and PixAI Tagger v1.0 are supported.

The parent process orchestrates and reports; the workers load one backend and
stream raw float32 vectors over stdin/stdout. Nothing is written to disk.

Workers capture the probability vector by intercepting
`ThresholdContext.getTags`, the single point where both backends pass their
final aggregated vector to the thresholding stage. This avoids duplicating the
per-backend image/video preprocessing.

Preconditions:
- CUDA device with BF16 support. CPU inference is always FP32, so all three
  workers would resolve to float32 and the benchmark would be meaningless.
- FP32 model checkpoints. `auto` is only an FP32 reference when the checkpoint
  stores FP32 weights (both backends keep 16-bit checkpoints as they are).

Example:
    python scripts/benchmark_tag_precision.py --preset pixai-v1 --src /path/to/images
"""

from __future__ import annotations

import argparse
import math
import os
import struct
import subprocess
import sys
from dataclasses import dataclass
from typing import BinaryIO

import msgpack
import numpy as np


QAPYQ_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if QAPYQ_DIR not in sys.path:
    sys.path.append(QAPYQ_DIR)


# Hardcoded benchmark presets. `sample_config` stays empty so all threshold
# modes are fixed, which is what the tag-set flip metric assumes.
PRESETS: dict[str, dict] = {
    "joytag": {
        "backend": "joytag",
        "model_path": "/mnt/ai/Models/MM-LLM/joytag",
        "sample_config": {},
    },
    "pixai-v1": {
        "backend": "pixai-tag-v1",
        "model_path": "/mnt/ai/Models/MM-LLM/pixai-tagger-v10",
        "sample_config": {},
    },
}

# (worker name, report label). `auto` is the reference run.
RUNS: tuple[tuple[str, str], ...] = (
    ("auto", "FP32"),
    ("fp16", "FP16"),
    ("bf16", "BF16"),
)

MODES: tuple[str, ...] = ("fp16", "bf16")


def sendFrame(stream: BinaryIO, message: dict) -> None:
    """Writes one length-prefixed msgpack frame and flushes it."""
    data = msgpack.packb(message, use_bin_type=True)
    stream.write(struct.pack("!I", len(data)))
    stream.write(data)
    stream.flush()


def recvFrame(stream: BinaryIO) -> dict | None:
    """Reads one frame. Returns None on EOF or a truncated frame."""
    header = stream.read(4)
    if len(header) != 4:
        return None

    (length,) = struct.unpack("!I", header)
    data = stream.read(length)
    if len(data) != length:
        return None

    return msgpack.unpackb(data, raw=False)



@dataclass
class ModeStats:
    """Accumulated errors for one 16-bit precision mode."""
    n: int = 0
    sumAbs: float = 0.0
    sumSq: float = 0.0
    sumRel: float = 0.0
    maxAbs: float = 0.0
    maxRel: float = 0.0
    sumAbsRelevant: float = 0.0
    sumRelRelevant: float = 0.0
    nRelevant: int = 0
    nonFinite: int = 0
    flips: int = 0

    @property
    def meanAbs(self) -> float:
        return self.sumAbs / self.n if self.n else 0.0

    @property
    def rmse(self) -> float:
        return math.sqrt(self.sumSq / self.n) if self.n else 0.0

    @property
    def meanRel(self) -> float:
        return self.sumRel / self.n if self.n else 0.0

    @property
    def meanAbsRelevant(self) -> float:
        return self.sumAbsRelevant / self.nRelevant if self.nRelevant else 0.0

    @property
    def meanRelRelevant(self) -> float:
        return self.sumRelRelevant / self.nRelevant if self.nRelevant else 0.0

    def add(self, absErr: np.ndarray, relErr: np.ndarray, flipMask: np.ndarray, nonFinite: int, relevantMask: np.ndarray) -> None:
        """Adds one file's error arrays. `absErr` must be finite and sanitized."""
        self.n += int(absErr.size)
        self.sumAbs += float(absErr.sum(dtype=np.float64))
        self.sumSq += float(np.square(absErr, dtype=np.float64).sum(dtype=np.float64))
        self.sumRel += float(relErr.sum(dtype=np.float64))
        self.maxAbs = max(self.maxAbs, float(absErr.max()))
        self.maxRel = max(self.maxRel, float(relErr.max()))
        self.nonFinite += nonFinite
        self.flips += int(np.count_nonzero(flipMask))

        self.sumAbsRelevant += float(absErr[relevantMask].sum(dtype=np.float64))
        self.sumRelRelevant += float(relErr[relevantMask].sum(dtype=np.float64))
        self.nRelevant += int(np.count_nonzero(relevantMask))



class BenchmarkStats:
    """Accumulates errors and tag-set flips across all files.

    All sums are accumulated in float64. Per-tag arrays keep one entry per tag
    so the report can rank the worst offenders without retaining any vectors.
    """

    def __init__(self, numTags: int, relEps: float, relevant: float):
        self.numTags = numTags
        self.relEps = relEps
        self.relevant = relevant

        self.files = 0
        self.pairs = 0
        self.refBelowFloor = 0

        self.tagMaxRef = np.zeros(numTags, dtype=np.float32)
        self.tagSumAbs = {name: np.zeros(numTags, dtype=np.float64) for name in MODES}
        self.tagSumRel = {name: np.zeros(numTags, dtype=np.float64) for name in MODES}
        self.tagFlips = {name: np.zeros(numTags, dtype=np.int64) for name in MODES}

        self.modes = {name: ModeStats() for name in MODES}
        self.fileWins = {name: 0 for name in MODES}
        self.filesWithFlip = {name: 0 for name in MODES}

    def addFile(self, ref: np.ndarray, vectors: dict[str, np.ndarray], categories: list[dict]) -> None:
        """Adds one file's reference vector and the 16-bit vectors."""
        self.files += 1
        self.pairs += int(ref.size)
        self.refBelowFloor += int(np.count_nonzero(ref < self.relEps))
        np.maximum(self.tagMaxRef, ref, out=self.tagMaxRef)

        relevantMask = ref >= self.relevant
        selRef = selectedMask(ref, categories)
        fileMeanAbs: dict[str, float] = {}

        for name in MODES:
            absErr, nonFinite = sanitizedAbsError(vectors[name], ref)
            relErr = absErr / np.maximum(ref, self.relEps)
            flipMask = selRef ^ selectedMask(vectors[name], categories)

            self.modes[name].add(absErr, relErr, flipMask, nonFinite, relevantMask)
            self.tagSumAbs[name] += absErr
            self.tagSumRel[name] += relErr
            self.tagFlips[name] += flipMask

            if flipMask.any():
                self.filesWithFlip[name] += 1

            fileMeanAbs[name] = float(absErr.mean(dtype=np.float64))

        if fileMeanAbs["fp16"] != fileMeanAbs["bf16"]:
            winner = "fp16" if fileMeanAbs["fp16"] < fileMeanAbs["bf16"] else "bf16"
            self.fileWins[winner] += 1


def sanitizedAbsError(vec: np.ndarray, ref: np.ndarray) -> tuple[np.ndarray, int]:
    """Returns |vec - ref| with non-finite entries replaced by zero, plus their count.

    A 16-bit forward pass can overflow to inf, which would otherwise poison the
    accumulators. The count is reported separately.
    """
    finite = np.isfinite(vec)
    nonFinite = int(vec.size - np.count_nonzero(finite))

    absErr = np.abs(vec - ref)
    if nonFinite:
        absErr = np.where(finite, absErr, 0.0)

    return absErr, nonFinite


def selectedMask(probs: np.ndarray, categories: list[dict]) -> np.ndarray:
    """Returns the set of tags selected by the configured fixed thresholds.

    Mirrors `ThresholdContext.getGroupTags` for fixed thresholds: `only_max`
    categories select their argmax when it exceeds the threshold, other
    categories select every tag above it. Adaptive thresholds and custom group
    overrides are not represented here (the hardcoded presets use neither).
    """
    selected = np.zeros(probs.size, dtype=bool)

    for cat in categories:
        if not cat["include"]:
            continue

        indexes: np.ndarray = cat["indexes"]
        if not indexes.size:
            continue

        catProbs = probs[indexes]
        threshold = cat["threshold"]

        if cat["only_max"]:
            index = int(catProbs.argmax())
            if catProbs[index] > threshold:
                selected[indexes[index]] = True
        else:
            selected[indexes[catProbs > threshold]] = True

    return selected



def listImages(src: str, extensions: frozenset[str]) -> list[str]:
    """Lists image files below `src` recursively, in a deterministic order."""
    files: list[str] = []

    def fileFilter(path: str) -> bool:
        name, ext = os.path.splitext(path)
        if name.endswith("-masklabel"):
            return False
        return ext.lower() in extensions

    for root, dirs, names in os.walk(os.path.abspath(src), followlinks=True):
        dirs.sort()
        for name in filter(fileFilter, sorted(names)):
            files.append(os.path.join(root, name))

    return files



def runWorker(args: argparse.Namespace) -> int:
    """Loads one backend and serves probability vectors until EOF or `quit`."""
    from config import Config
    from host.imagecache import ImageFile
    from infer import precision
    from infer.backend_config import BackendLoader
    from infer.tag import tag as tagmod

    # stdout carries only protocol frames. Redirect Python-level prints to stderr
    # so backend logs can't corrupt the stream (same approach as main_inference.py).
    out = sys.stdout.buffer
    sys.stdout = sys.stderr
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(line_buffering=True)

    Config.inferDevices = [args.device]

    cfg = dict(PRESETS[args.preset])
    cfg["precision"] = args.worker
    backend = BackendLoader().getBackend(cfg)

    # Both backends call ThresholdContext.getTags exactly once per file with the
    # final aggregated vector, so intercepting it captures the probabilities
    # without duplicating the image/video preprocessing.
    captured: list[bytes] = []
    origGetTags = tagmod.ThresholdContext.getTags

    def capture(categories: object, probs: np.ndarray) -> str:
        """Stores the final probability vector and runs the normal thresholding."""
        captured.append(np.asarray(probs, dtype=np.float32).tobytes())
        return origGetTags(categories, probs)

    tagmod.ThresholdContext.getTags = staticmethod(capture)

    categories = []
    for name, cat in backend.categories.origCategories.items():
        categories.append({
            "name": name,
            "indexes": cat.indexes.tolist(),
            "only_max": bool(cat.onlyMax),
            "threshold": float(cat.mode.threshold),
            "include": bool(cat.include),
            "adaptive": bool(cat.mode.adaptive),
        })

    if any(cat["adaptive"] for cat in categories):
        print("WARNING: adaptive thresholds are approximated by fixed thresholds in the flip metric", file=sys.stderr)
    if cfg.get("sample_config", {}).get("group_thresholds"):
        print("WARNING: custom group thresholds are ignored by the flip metric", file=sys.stderr)

    meta = {
        "tags": [str(tag) for tag in backend.categories.tagNames],
        "tag_categories": [int(index) for index in backend.categories.tagCategories],
        "category_names": list(backend.categories.categories),
        "categories": categories,
        "dtype": str(backend.dtype).removeprefix("torch."),
        "model_dtype": str(precision.getModelMajorityDtype(backend.model)).removeprefix("torch."),
        "autocast": bool(getattr(backend, "autocastEnabled", False)),
    }
    sendFrame(out, meta)

    while True:
        msg = recvFrame(sys.stdin.buffer)
        if msg is None:
            return 0
        if msg.get("cmd") == "quit":
            return 0

        imgPath = msg["img"]
        try:
            captured.clear()
            backend.tag(ImageFile(imgPath))

            if len(captured) != 1:
                raise RuntimeError(f"Expected exactly one probability capture, got {len(captured)}")

            sendFrame(out, {"img": imgPath, "probs": captured[0]})

        except Exception as ex:
            import traceback
            traceback.print_exc()
            sendFrame(out, {"img": imgPath, "error": str(ex), "error_type": type(ex).__name__})
            return 1



def runParent(args: argparse.Namespace) -> int:
    """Spawns the three workers, compares their vectors and prints the report."""
    from lib import imagerw
    from tqdm import tqdm

    files = listImages(args.src, imagerw.READ_EXTENSIONS)
    if args.limit is not None:
        files = files[:max(args.limit, 0)]

    if not files:
        print(f"No images found in {args.src!r}", file=sys.stderr)
        return 1

    print(f"Benchmarking {len(files)} files with preset {args.preset!r}")

    workers: dict[str, subprocess.Popen] = {}
    try:
        for runName, _ in RUNS:
            cmd = [
                sys.executable, "-u", os.path.abspath(__file__),
                "--worker", runName,
                "--preset", args.preset,
                "--device", args.device,
            ]
            workers[runName] = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE)

        metas: dict[str, dict] = {}
        for runName, proc in workers.items():
            meta = recvFrame(proc.stdout)
            if meta is None:
                print(f"ERROR: {runName} worker exited before sending metadata", file=sys.stderr)
                return 1
            metas[runName] = meta

        if error := validateMetas(metas):
            print(f"ERROR: {error}", file=sys.stderr)
            return 1

        numTags = len(metas["auto"]["tags"])
        categories = metas["auto"]["categories"]
        for cat in categories:
            cat["indexes"] = np.asarray(cat["indexes"], dtype=np.intp)

        stats = BenchmarkStats(numTags, args.relEps, args.relevant)
        pbar = tqdm(files, unit="file", desc=args.preset, file=sys.stdout)

        try:
            for path in pbar:
                for proc in workers.values():
                    sendFrame(proc.stdin, {"img": path})

                replies: dict[str, dict] = {}
                for runName, proc in workers.items():
                    reply = recvFrame(proc.stdout)
                    if reply is None:
                        raise RuntimeError(f"{runName} worker exited unexpectedly")
                    if "error" in reply:
                        raise RuntimeError(f"{runName} worker failed on {path!r}: {reply['error']} ({reply.get('error_type')})")
                    replies[runName] = reply

                ref = np.frombuffer(replies["auto"]["probs"], dtype=np.float32)
                if ref.size != numTags:
                    raise RuntimeError(f"Reference vector has {ref.size} values, expected {numTags}")

                vectors = {
                    name: np.frombuffer(replies[name]["probs"], dtype=np.float32)
                    for name in MODES
                }
                stats.addFile(ref, vectors, categories)

        finally:
            pbar.close()

        printReport(args, metas, stats)
        return 0

    except Exception as ex:
        print(f"ERROR: {ex}", file=sys.stderr)
        return 1

    finally:
        shutdownWorkers(workers)


def validateMetas(metas: dict[str, dict]) -> str | None:
    """Returns an error message if the workers can't produce a valid comparison."""
    refTags = metas["auto"]["tags"]
    if not refTags:
        return "Reference worker returned an empty tag list"

    for name in MODES:
        if metas[name]["tags"] != refTags:
            return f"{name} worker returned a different tag list"

    expected = {"auto": "float32", "fp16": "float16", "bf16": "bfloat16"}
    for name, dtype in expected.items():
        actual = metas[name]["dtype"]
        if actual != dtype:
            return f"{name} worker resolved to {actual}, expected {dtype} (CUDA/BF16 support required)"

    return None


def shutdownWorkers(workers: dict[str, subprocess.Popen]) -> None:
    """Sends quit to all workers and reaps them, escalating to terminate/kill."""
    for proc in workers.values():
        try:
            if proc.poll() is None and proc.stdin:
                sendFrame(proc.stdin, {"cmd": "quit"})
        except (BrokenPipeError, OSError, ValueError):
            pass

        if proc.stdin:
            try:
                proc.stdin.close()
            except OSError:
                pass

    for proc in workers.values():
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()

        if proc.stdout:
            proc.stdout.close()



def printReport(args: argparse.Namespace, metas: dict[str, dict], stats: BenchmarkStats) -> None:
    """Prints the accumulated error table, the worst tags and a verdict."""
    fp16 = stats.modes["fp16"]
    bf16 = stats.modes["bf16"]
    width = 36

    def fmtE(value: float) -> str:
        return f"{value:.3e}"

    def fmtI(value: int) -> str:
        return f"{value:d}"

    print()
    print("=== Tag probability precision benchmark ===")
    print(f"Preset:   {args.preset}")
    print(f"Backend:  {PRESETS[args.preset]['backend']}")
    print(f"Model:    {PRESETS[args.preset]['model_path']}")
    print(f"Device:   cuda:{args.device}")
    print(f"Files:    {stats.files}")
    print(f"Tags:     {stats.numTags}")
    print(f"Pairs:    {stats.pairs}")

    print()
    print("Precision resolution:")
    for name, label in RUNS:
        meta = metas[name]
        suffix = ", autocast" if meta.get("autocast") else ""
        print(f"  {label:6} {meta['dtype']:10} weights {meta['model_dtype']}{suffix}")

    print()
    print(f"{'Error vs FP32 reference':{width}}{'FP16':>16}{'BF16':>16}")
    rows = [
        ("Mean absolute error", fmtE(fp16.meanAbs), fmtE(bf16.meanAbs)),
        ("Max absolute error", fmtE(fp16.maxAbs), fmtE(bf16.maxAbs)),
        ("RMSE", fmtE(fp16.rmse), fmtE(bf16.rmse)),
        ("Mean relative error", fmtE(fp16.meanRel), fmtE(bf16.meanRel)),
        ("Max relative error", fmtE(fp16.maxRel), fmtE(bf16.maxRel)),
        (f"Mean abs err (p32 >= {args.relevant:g})", fmtE(fp16.meanAbsRelevant), fmtE(bf16.meanAbsRelevant)),
        (f"Mean rel err (p32 >= {args.relevant:g})", fmtE(fp16.meanRelRelevant), fmtE(bf16.meanRelRelevant)),
        ("Non-finite values", fmtI(fp16.nonFinite), fmtI(bf16.nonFinite)),
        ("Tag-set flips (total)", fmtI(fp16.flips), fmtI(bf16.flips)),
        ("Files with >=1 flip", fmtI(stats.filesWithFlip["fp16"]), fmtI(stats.filesWithFlip["bf16"])),
        ("Files where closer to FP32", fmtI(stats.fileWins["fp16"]), fmtI(stats.fileWins["bf16"])),
    ]
    for label, valueFp16, valueBf16 in rows:
        print(f"{label:{width}}{valueFp16:>16}{valueBf16:>16}")

    print()
    print(f"Reference probabilities below the relative-error floor ({args.relEps:g}): {stats.refBelowFloor}")

    printWorstTags(args, metas, stats)
    printVerdict(fp16, bf16)


def printWorstTags(args: argparse.Namespace, metas: dict[str, dict], stats: BenchmarkStats) -> None:
    """Prints the top tags by mean absolute error, filtered to relevant tags."""
    files = max(stats.files, 1)
    meanAbs = {name: stats.tagSumAbs[name] / files for name in MODES}
    totalFlips = stats.tagFlips["fp16"] + stats.tagFlips["bf16"]

    candidates = np.flatnonzero(stats.tagMaxRef >= args.relevant)
    if not candidates.size:
        return

    worst = np.maximum(meanAbs["fp16"], meanAbs["bf16"])
    order = candidates[np.argsort(-worst[candidates], kind="stable")][:args.top]

    tags = metas["auto"]["tags"]
    tagCategories = metas["auto"]["tag_categories"]
    categoryNames = metas["auto"]["category_names"]

    print()
    print(f"Worst tags by mean absolute error (max p32 >= {args.relevant:g}, top {args.top}):")
    print(f"  {'TAG':40} {'CATEGORY':12} {'MAX p32':>9} {'FP16 ABS':>10} {'BF16 ABS':>10} {'FLIPS':>6}")

    for index in order:
        categoryIndex = tagCategories[index] if index < len(tagCategories) else -1
        categoryName = categoryNames[categoryIndex] if 0 <= categoryIndex < len(categoryNames) else "?"
        print(
            f"  {tags[index][:40]:40} {categoryName[:12]:12}"
            f" {float(stats.tagMaxRef[index]):9.3f}"
            f" {float(meanAbs['fp16'][index]):10.3e}"
            f" {float(meanAbs['bf16'][index]):10.3e}"
            f" {int(totalFlips[index]):6d}"
        )


def printVerdict(fp16: ModeStats, bf16: ModeStats) -> None:
    """Prints which 16-bit mode is closer to FP32 on the reported metrics."""
    metrics = [
        ("mean absolute error", fp16.meanAbs, bf16.meanAbs),
        ("mean relative error", fp16.meanRel, bf16.meanRel),
        ("mean abs err (relevant)", fp16.meanAbsRelevant, bf16.meanAbsRelevant),
    ]

    print()
    winners: dict[str, str] = {}
    for label, valueFp16, valueBf16 in metrics:
        if valueFp16 == valueBf16:
            print(f"{label}: identical")
            continue

        winner = "FP16" if valueFp16 < valueBf16 else "BF16"
        lower = min(valueFp16, valueBf16)
        ratio = f"{max(valueFp16, valueBf16) / lower:.2f}x" if lower > 0 else "infinitely"
        winners[label] = winner
        print(f"{label}: {winner} is {ratio} closer to FP32")

    primary = winners.get("mean absolute error")
    if primary is None:
        print("Verdict: both modes are identical to FP32 on the reported metrics")
    elif all(winner == primary for winner in winners.values()):
        print(f"Verdict: {primary} is closer to FP32 on all reported metrics")
    else:
        print(f"Verdict: {primary} is closer on mean absolute error, but the metrics disagree; see the table")



def parseArgs() -> argparse.Namespace:
    """Parses parent options and the hidden worker mode."""
    parser = argparse.ArgumentParser(description="Benchmark FP16/BF16 tag probabilities against an FP32 reference")
    parser.add_argument("--preset", choices=sorted(PRESETS), required=True, help="Hardcoded model preset")
    parser.add_argument("--src", help="Folder to scan for images (recursive)")
    parser.add_argument("--device", default="0", help="CUDA device index")
    parser.add_argument("--limit", type=int, default=None, help="Process at most N files")
    parser.add_argument("--rel-eps", dest="relEps", metavar="EPS", type=float, default=1e-6, help="Floor for the relative-error denominator")
    parser.add_argument("--relevant", type=float, default=0.01, help="Reference probability at which a tag counts as relevant")
    parser.add_argument("--top", type=int, default=50, help="Number of worst tags to print")
    parser.add_argument("--worker", choices=[name for name, _ in RUNS], default=None, help=argparse.SUPPRESS)
    return parser.parse_args()


def main() -> int:
    """Runs the worker or the parent, depending on the hidden `--worker` flag."""
    args = parseArgs()

    if args.worker:
        return runWorker(args)

    if not args.src:
        print("ERROR: --src is required", file=sys.stderr)
        return 1

    return runParent(args)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nAborted", file=sys.stderr)
        sys.exit(130)
