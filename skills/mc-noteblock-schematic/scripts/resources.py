"""Keep the computer usable while the pipeline runs.

Demucs, CREPE (PyTorch) and basic-pitch (TensorFlow) all default to using
every CPU core at normal priority, which can freeze a desktop for minutes.
`limit_resources()` must run BEFORE numpy / torch / tensorflow are imported:

    * caps the math thread pools (OpenMP, MKL, OpenBLAS, TensorFlow, PyTorch)
      at `threads`, by default half the logical cores,
    * lowers this process to below-normal priority (Windows) or nice 10
      (macOS / Linux). Child processes such as the Demucs subprocess inherit
      both the environment and the lower priority.
"""

from __future__ import annotations

import os
import sys

THREAD_VARS = ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS",
               "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS",
               "TF_NUM_INTRAOP_THREADS", "TF_NUM_INTEROP_THREADS")
BELOW_NORMAL_PRIORITY_CLASS = 0x00004000


def default_threads() -> int:
    return max(1, (os.cpu_count() or 2) // 2)


def threads_from_argv(argv: list[str]) -> int:
    """Read --threads N early, before argparse runs (imports come first)."""
    for i, arg in enumerate(argv):
        value = arg.split("=", 1)[1] if arg.startswith("--threads=") else (
            argv[i + 1] if arg == "--threads" and i + 1 < len(argv) else None)
        if value is not None:
            try:
                return max(1, int(value))
            except ValueError:
                break
    return default_threads()


def limit_resources(threads: int) -> None:
    for var in THREAD_VARS:
        os.environ[var] = str(threads)
    os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
    try:
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes
            kernel32 = ctypes.windll.kernel32
            kernel32.GetCurrentProcess.restype = wintypes.HANDLE      # 64-bit pseudo-handle
            kernel32.SetPriorityClass.argtypes = (wintypes.HANDLE, wintypes.DWORD)
            kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), BELOW_NORMAL_PRIORITY_CLASS)
        else:
            os.nice(10)
    except Exception:  # priority is a courtesy; never fail the run over it
        pass


def limit_torch(threads: int) -> None:
    """PyTorch ignores OMP_NUM_THREADS in some builds; set it explicitly."""
    import torch
    torch.set_num_threads(threads)
    try:
        torch.set_num_interop_threads(max(1, threads // 2))
    except RuntimeError:  # can only be set once per process
        pass
