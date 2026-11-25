# Copyright 2026 NVIDIA CORPORATION & AFFILIATES
# Licensed under the terms of the OpenUSD LICENSE.txt file.
"""Run native consumers without interactive Windows loader/crash dialogs."""
import ctypes
import os
import subprocess


def run(command, **kwargs):
    if os.name == "nt":
        kernel = ctypes.windll.kernel32
        # Child inherits this mode even if dependency loading fails before main.
        previous = kernel.SetErrorMode(0x0001 | 0x0002 | 0x8000)
    try:
        return subprocess.run(
            command, check=True, capture_output=True, text=True, timeout=180, **kwargs
        )
    finally:
        if os.name == "nt":
            kernel.SetErrorMode(previous)
