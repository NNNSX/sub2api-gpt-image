#!/usr/bin/env python3
"""Entrypoint for the sub2api GPT Image wrapper."""

from pathlib import Path
import runpy


runpy.run_path(str(Path(__file__).with_name("sub2api_gpt_image_main.py")), run_name="__main__")
