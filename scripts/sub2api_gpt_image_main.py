#!/usr/bin/env python3
"""Run GPT Image workflows through the current Codex sub2api GPT Image provider.

This wrapper resolves:
- OPENAI_API_KEY from env or ~/.codex/auth.json
- OPENAI_BASE_URL from --base-url, env, or ~/.codex/config.toml provider config

It delegates /images generate/edit/generate-batch to the system imagegen CLI and
also supports /responses streaming image generation for providers that keep long
jobs alive with stream events.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import base64
import hashlib
import math
import mimetypes
import concurrent.futures
from datetime import datetime, timezone
from typing import Any, Iterable
import urllib.error
import urllib.request


COMMANDS = {
    "generate",
    "edit",
    "generate-batch",
    "responses-generate",
    "responses-edit",
    "responses-edit-batch",
    "responses-recover",
    "review-batch",
    "rerun-failed",
    "prepare-edit-inputs",
    "create-mask",
    "configure",
    "doctor",
    "models",
    "bootstrap",
}
DEFAULT_PROVIDER = "MyOpenAI"
SYSTEM_IMAGEGEN = Path.home() / ".codex/skills/.system/imagegen/scripts/image_gen.py"
SKILL_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.json"
DEFAULT_SKILL_CONFIG: dict[str, Any] = {
    "version": 1,
    "image_model": "gpt-image-2",
    "responses_model": "gpt-5.5",
    "size": "1024x1024",
    "quality": "medium",
    "heartbeat": 60,
    "max_wait": 600,
    "retries": 1,
    "retry_wait": 300,
    "request_partial_images": False,
    "input_max_dim": 2048,
    "confirm_mode": "ask",
    "output_dir": "outputs/sub2api-gpt-image",
}


def _usage() -> str:
    return """Usage:
  sub2api_gpt_image.py doctor [--provider NAME] [--base-url URL] [--python PYTHON]
  sub2api_gpt_image.py models [--contains TEXT]
  sub2api_gpt_image.py bootstrap [--venv PATH]
  sub2api_gpt_image.py configure [--show|--defaults|options...]
  sub2api_gpt_image.py [wrapper options] generate <image_gen.py args...>
  sub2api_gpt_image.py [wrapper options] edit <image_gen.py args...>
  sub2api_gpt_image.py [wrapper options] generate-batch <image_gen.py args...>
  sub2api_gpt_image.py [wrapper options] responses-generate [options]
  sub2api_gpt_image.py [wrapper options] responses-edit [options]
  sub2api_gpt_image.py [wrapper options] responses-edit-batch [options]
  sub2api_gpt_image.py [wrapper options] responses-recover --response-id ID --out PATH
  sub2api_gpt_image.py review-batch SUMMARY.json [--json]
  sub2api_gpt_image.py [wrapper options] rerun-failed SUMMARY.json [--concurrency N] [--quality low|medium|high]
  sub2api_gpt_image.py prepare-edit-inputs [options]
  sub2api_gpt_image.py create-mask [options]

Wrapper options before the command:
  --provider NAME       Codex provider section to read. Default: config model_provider or MyOpenAI
  --base-url URL        Override OPENAI_BASE_URL for this run
  --auth-file PATH      Default: ~/.codex/auth.json
  --config PATH         Default: ~/.codex/config.toml
  --env-file PATH       Optional private env file to read before auth resolution
  --python PATH         Python interpreter for image_gen.py
  --script PATH         Override delegated image_gen.py path
  --log PATH            Save non-secret run metadata JSON after generate/edit/batch
  --retries N           Retry generate/edit/batch command on non-zero exit. Default: config
  --retry-wait SEC      Seconds to wait between retries. Default: config
  --heartbeat SEC       Print still-running status for long sync calls. Default: config, 0 disables
  --max-wait SEC        Kill one attempt after this many seconds. Default: config
  --confirmed           Confirm current generation/edit parameters for this run
  --allow-nonpreferred-size
                       Allow a provider-valid but non-preferred standard-ratio size
  --show-resolved       Print resolved non-secret settings before running

All arguments after generate/edit/generate-batch are passed through unchanged.

responses-generate options:
  --prompt TEXT              Prompt text
  --prompt-file PATH         Read prompt from file
  --model MODEL              Responses model. Default: config
  --image-model MODEL        Image generation tool model. Default: config image_model
  --no-image-model           Omit image_generation tool model for provider compatibility tests
  --size WIDTHxHEIGHT        Image size. Default: config
  --quality low|medium|high  Image quality. Default: config
  --out PATH                 Final output image path. Default: config output_dir timestamped PNG
  --partial-prefix PATH      Prefix for partial image outputs
  --partial-images N         Request N partial images
  --stream-debug-log PATH    Save non-secret stream event image-result summary JSONL
  --with-partial-images      Request partial_images events
  --no-partial-images        Do not request partial_images; default/recommended for this provider
  --no-tool-choice           Do not force image_generation tool_choice
  --timeout SEC              SDK request timeout. Default: 600
  --force                    Overwrite existing outputs
  --dry-run                  Print non-secret request preview only

responses-edit options:
  --image PATH               Input/edit reference image. Repeat for multiple images
  --image-role TEXT          Role label for the previous --image. Repeat to bind image identities
  --mask PATH                RGBA PNG mask for the first --image; transparent pixels are editable
  --prompt TEXT              Edit prompt text
  --prompt-file PATH         Read edit prompt from file
  --model MODEL              Responses model. Default: config
  --image-model MODEL        Image generation tool model. Default: config image_model
  --no-image-model           Omit image_generation tool model for provider compatibility tests
  --size WIDTHxHEIGHT        Image size. Default: config
  --quality low|medium|high  Image quality. Default: config
  --out PATH                 Final output image path. Default: config output_dir timestamped PNG
  --partial-prefix PATH      Prefix for partial image outputs
  --partial-images N         Request partial image events
  --stream-debug-log PATH    Save non-secret stream event image-result summary JSONL
  --input-fidelity low|high  Input image fidelity for Responses image editing
  --input-max-dim PX         Max input image long edge before auto-resize. Default: config, 2048
  --reasoning-effort VALUE   Responses model reasoning effort, e.g. medium or high
  --with-partial-images      Request partial_images events
  --force-tool-choice        Force image_generation tool_choice
  --no-tool-choice           Do not force image_generation tool_choice
  --timeout SEC              SDK request timeout. Default: config max_wait
  --force                    Overwrite existing outputs
  --dry-run                  Print non-secret request preview only

responses-edit-batch options:
  Same core options as responses-edit, except --out is replaced by:
  --count N                  Number of variants to generate. Default: 4
  --concurrency N            Parallel jobs. Default: 2
  --out-dir PATH             Output directory. Default: config output_dir/responses-edit-batch
  --variant-note TEXT        Extra variant note; repeat to customize variants
  --log-dir PATH             Per-variant logs. Default: out-dir/logs
  --dry-run                  Print non-secret batch preview only

responses-recover options:
  --response-id ID           Responses API response id, usually resp_...
  --out PATH                 Final output image path
  --timeout SEC              SDK request timeout. Default: config max_wait
  --poll-seconds SEC         Poll duration if response is still running. Default: 180
  --poll-interval SEC        Seconds between retrieve attempts. Default: 10
  --force                    Overwrite existing output

prepare-edit-inputs options:
  --image PATH               Input/reference image to inspect. Repeat for multiple images
  --out-dir PATH             Directory for prepared reference copies. Default: config output_dir/prepared-inputs
  --max-dim PX               Resize copy so longest edge is at most this. Default: 1024
  --format jpg|png|webp      Output copy format. Default: jpg
  --jpeg-quality N           JPEG/WebP quality for prepared copies. Default: 82
  --force                    Overwrite prepared copies
  --json                     Print machine-readable JSON only

create-mask options:
  --image PATH               Source image whose dimensions the mask must match
  --out PATH                 Output RGBA PNG mask path
  --shape rect|ellipse|polygon
  --box X1,Y1,X2,Y2          Required for rect/ellipse
  --points X,Y;X,Y;X,Y       Required for polygon
  --feather PX               Blur mask edge. Default: 0
  --expand PX                Expand editable region before feathering. Default: 0
  --contract PX              Contract editable region before feathering. Default: 0
  --invert                   Invert editable/preserved region
  --force                    Overwrite existing mask
  --json                     Print machine-readable JSON only

configure options:
  --show                     Show saved config and option meanings
  --defaults                 Save recommended defaults: medium quality, 1024x1024 square
  --image-model MODEL        Default /images model. Recommended: gpt-image-2
  --responses-model MODEL    Default /responses model. Recommended: gpt-5.5
  --size WIDTHxHEIGHT        Default image size/aspect. Recommended: 1024x1024
  --quality low|medium|high  Default image quality. Recommended: medium
  --heartbeat SEC            Default sync-call heartbeat. Recommended: 60
  --max-wait SEC             Default max wait per attempt. Recommended: 600
  --retries N                Default attempts. Recommended: 1
  --retry-wait SEC           Default wait between explicit retries. Recommended: 300
  --input-max-dim PX         Default Responses edit input long-edge guard. Recommended: 2048
  --confirm-mode ask|auto    ask = show parameters before each real run; auto = let Codex decide
  --output-dir PATH          Default workspace output directory. Default: outputs/sub2api-gpt-image
"""


def _split_wrapper_args(argv: list[str]) -> tuple[dict[str, str | bool], str, list[str]]:
    skill_config = _load_skill_config()
    opts: dict[str, str | bool] = {
        "auth_file": str(Path.home() / ".codex/auth.json"),
        "config": str(Path.home() / ".codex/config.toml"),
        "script": str(SYSTEM_IMAGEGEN),
        "retries": str(skill_config["retries"]),
        "retry_wait": str(skill_config["retry_wait"]),
        "heartbeat": str(skill_config["heartbeat"]),
        "max_wait": str(skill_config["max_wait"]),
        "show_resolved": False,
        "confirmed": False,
        "allow_nonpreferred_size": False,
    }
    idx = 0
    while idx < len(argv):
        item = argv[idx]
        if item in COMMANDS:
            return opts, item, argv[idx + 1 :]
        if item == "--show-resolved":
            opts["show_resolved"] = True
            idx += 1
            continue
        if item == "--confirmed":
            opts["confirmed"] = True
            idx += 1
            continue
        if item == "--allow-nonpreferred-size":
            opts["allow_nonpreferred_size"] = True
            idx += 1
            continue
        if item in {
            "--provider",
            "--base-url",
            "--auth-file",
            "--config",
            "--env-file",
            "--python",
            "--script",
            "--log",
            "--retries",
            "--retry-wait",
            "--heartbeat",
            "--max-wait",
        }:
            if idx + 1 >= len(argv):
                raise SystemExit(f"Missing value for {item}\n\n{_usage()}")
            key = item[2:].replace("-", "_")
            opts[key] = argv[idx + 1]
            idx += 2
            continue
        if item in {"-h", "--help", "help"}:
            print(_usage())
            raise SystemExit(0)
        raise SystemExit(f"Unknown wrapper option before command: {item}\n\n{_usage()}")
    raise SystemExit(f"Missing command.\n\n{_usage()}")


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""


def _load_skill_config() -> dict[str, Any]:
    config = dict(DEFAULT_SKILL_CONFIG)
    try:
        data = json.loads(SKILL_CONFIG_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return config
    if not isinstance(data, dict):
        return config
    for key in config:
        if key in data:
            config[key] = data[key]
    return config


def _has_saved_skill_config() -> bool:
    return SKILL_CONFIG_PATH.exists()


def _require_skill_config(command: str) -> None:
    if _has_saved_skill_config():
        return
    if command not in {"generate", "edit", "generate-batch", "responses-generate", "responses-edit", "responses-edit-batch", "responses-recover", "rerun-failed"}:
        return
    raise SystemExit(
        "sub2api-gpt-image has no saved default-parameter config yet.\n"
        "Run `python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py configure --show` "
        "to read option meanings, then run `configure --defaults` or set choices such as:\n"
        "  configure --quality medium --size 1024x1024 --retries 1 --max-wait 600\n"
        "No API keys are stored in this config."
    )


def _save_skill_config(config: dict[str, Any]) -> None:
    SKILL_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    SKILL_CONFIG_PATH.write_text(
        json.dumps(config, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _config_explanations() -> str:
    return """Option meanings:
  quality:
    high   Best detail and instruction following; slower and more expensive.
    medium Balanced speed/detail and provider stability. Recommended default.
    low    Fastest/cheapest for diagnostics and rough exploration.
  size:
    1024x1024  1:1 square, stable and suitable for first drafts or assets.
    1536x1024  3:2 scene, more vertical room than 16:9.
    2048x1152  16:9 wide scene; preferred common wide output.
    3840x2160  16:9 high-resolution output; slower and more experimental.
  image_model:
    gpt-image-2 is the current default for /images generate/edit.
  responses_model:
    gpt-5.5 is used to drive /responses image_generation streaming on this provider.
  heartbeat:
    Prints still-running status for long synchronous /images calls.
  max_wait:
    Maximum seconds for one /images attempt before stopping and asking the user.
  retries:
    Default should be 1. Only increase when the user explicitly wants automatic retry.
  input_max_dim:
    Maximum input-image long edge before Responses edit auto-resizes a transport copy. Use 2048 by default.
  confirm_mode:
    ask  Show core parameters before each real generation/edit and wait for user choice.
    auto Let Codex choose parameters in future runs without asking.
  output_dir:
    Relative paths are resolved inside the current workspace. Used when --out or --out-dir is omitted.
"""


def _print_skill_config(config: dict[str, Any]) -> None:
    print("sub2api-gpt-image config")
    print(f"path: {SKILL_CONFIG_PATH}")
    print(json.dumps(config, ensure_ascii=False, indent=2))
    print()
    print(_config_explanations())


def _configure(rest: list[str]) -> int:
    config = _load_skill_config()
    if not rest:
        print("No saved choices were changed.")
        print("Run `configure --show` to inspect current values, or `configure --defaults` to save recommended defaults.")
        print()
        print(_config_explanations())
        return 0

    idx = 0
    changed = False
    value_options = {
        "--image-model": "image_model",
        "--responses-model": "responses_model",
        "--size": "size",
        "--quality": "quality",
        "--heartbeat": "heartbeat",
        "--max-wait": "max_wait",
        "--retries": "retries",
        "--retry-wait": "retry_wait",
        "--input-max-dim": "input_max_dim",
        "--confirm-mode": "confirm_mode",
        "--output-dir": "output_dir",
    }
    int_keys = {"heartbeat", "max_wait", "retries", "retry_wait", "input_max_dim"}

    while idx < len(rest):
        item = rest[idx]
        if item == "--show":
            _print_skill_config(config)
            return 0
        if item == "--defaults":
            config = dict(DEFAULT_SKILL_CONFIG)
            changed = True
            idx += 1
            continue
        if item in value_options:
            if idx + 1 >= len(rest):
                raise SystemExit(f"Missing value for {item}\n\n{_usage()}")
            key = value_options[item]
            value: Any = rest[idx + 1]
            if key in int_keys:
                value = int(value)
            if key == "quality" and value not in {"low", "medium", "high"}:
                raise SystemExit("quality must be low, medium, or high.")
            if key == "input_max_dim" and value < 256:
                raise SystemExit("input-max-dim must be at least 256.")
            if key == "confirm_mode" and value not in {"ask", "auto"}:
                raise SystemExit("confirm-mode must be ask or auto.")
            config[key] = value
            changed = True
            idx += 2
            continue
        raise SystemExit(f"Unknown configure option: {item}\n\n{_usage()}")

    if changed:
        _save_skill_config(config)
        print(f"Saved config to {SKILL_CONFIG_PATH}")
    _print_skill_config(config)
    return 0


def _parse_size(size: str) -> tuple[int, int]:
    match = re.fullmatch(r"(\d+)x(\d+)", size.strip())
    if not match:
        raise SystemExit(f"Invalid size {size!r}; expected WIDTHxHEIGHT.")
    return int(match.group(1)), int(match.group(2))


def _validate_size(size: str) -> None:
    width, height = _parse_size(size)
    if width <= 0 or height <= 0:
        raise SystemExit("size dimensions must be positive.")
    pixels = width * height
    if pixels < 655_360:
        raise SystemExit(f"size {size} is too small for gpt-image-2-style image output; use at least 655,360 pixels.")
    if pixels > 8_294_400:
        raise SystemExit(f"size {size} is too large; maximum total pixels is 8,294,400.")
    if max(width, height) > 3840:
        raise SystemExit(f"size {size} is too large; longest side must be at most 3840px.")
    if width % 16 or height % 16:
        raise SystemExit(f"size {size} is not aligned; both sides should be multiples of 16.")
    if max(width, height) / min(width, height) > 3:
        raise SystemExit(f"size {size} is too wide/tall; aspect ratio must not exceed 3:1.")


PREFERRED_STANDARD_SIZES: dict[tuple[int, int], tuple[str, ...]] = {
    (1, 1): ("1024x1024", "2048x2048"),
    (3, 2): ("1536x1024",),
    (2, 3): ("1024x1536",),
    (16, 9): ("2048x1152", "3840x2160"),
    (9, 16): ("2160x3840",),
}


def _reduced_ratio(width: int, height: int) -> tuple[int, int]:
    divisor = math.gcd(width, height)
    return width // divisor, height // divisor


def _preferred_size_warning(size: str) -> str | None:
    width, height = _parse_size(size)
    preferred = PREFERRED_STANDARD_SIZES.get(_reduced_ratio(width, height))
    if not preferred or size in preferred:
        return None
    return (
        f"size {size} is provider-valid but not a preferred standard output size for this aspect ratio. "
        f"Prefer one of: {', '.join(preferred)}. "
        "If this non-preferred size is deliberate, rerun with wrapper option --allow-nonpreferred-size."
    )


def _enforce_preferred_size(command: str, args: list[str], opts: dict[str, str | bool]) -> None:
    if command not in {"generate", "edit", "generate-batch", "responses-generate", "responses-edit", "responses-edit-batch"}:
        return
    if _is_dry_run(command, args):
        return
    size = _arg_value(args, "--size")
    if not size:
        return
    warning = _preferred_size_warning(size)
    if not warning:
        return
    if opts.get("allow_nonpreferred_size"):
        print(f"Non-preferred output size allowed explicitly: {warning}", file=sys.stderr)
        return
    raise SystemExit(warning)


def _validate_quality(quality: str) -> None:
    if quality not in {"low", "medium", "high"}:
        raise SystemExit("quality must be low, medium, or high.")


def _workspace_output_dir(*, subdir: str | None = None) -> Path:
    config = _load_skill_config()
    raw_dir = Path(str(config.get("output_dir") or DEFAULT_SKILL_CONFIG["output_dir"])).expanduser()
    base = raw_dir if raw_dir.is_absolute() else Path.cwd() / raw_dir
    return base / subdir if subdir else base


def _prepared_input_auto_dir() -> Path:
    return _workspace_output_dir(subdir="prepared-inputs/auto")


def _slugify(value: str, *, fallback: str, max_len: int = 48) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", value.strip()).strip("-._")
    return (slug[:max_len].strip("-._") or fallback).lower()


def _unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    for idx in range(2, 1000):
        candidate = path.with_name(f"{path.stem}-{idx}{path.suffix}")
        if not candidate.exists():
            return candidate
    raise SystemExit(f"Could not find available output name near {path}")


def _default_output_path(command: str, *, prompt: str | None = None, suffix: str = ".png", create_dir: bool = True) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    stem_hint = _slugify(prompt or command, fallback=command)
    out_dir = _workspace_output_dir()
    if create_dir:
        out_dir.mkdir(parents=True, exist_ok=True)
    return _unique_path(out_dir / f"{stamp}_{command}_{stem_hint}{suffix}")


def _load_env_file(path: Path | None) -> None:
    if not path:
        return
    if not path.exists():
        raise SystemExit(f"Env file not found: {path}")
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _toml_string(text: str, key: str) -> str | None:
    match = re.search(rf"(?m)^\s*{re.escape(key)}\s*=\s*\"([^\"]+)\"", text)
    return match.group(1) if match else None


def _provider_block(text: str, provider: str) -> str:
    header = f'[model_providers.{provider}]'
    start = text.find(header)
    if start < 0:
        return ""
    rest = text[start + len(header) :]
    next_section = re.search(r"(?m)^\s*\[", rest)
    return rest[: next_section.start()] if next_section else rest


def _resolve_base_url(config_path: Path, provider_arg: str | None, override: str | None) -> tuple[str | None, str]:
    if override:
        return override, provider_arg or "override"
    if os.getenv("OPENAI_BASE_URL"):
        return os.getenv("OPENAI_BASE_URL"), provider_arg or "env"

    text = _read_text(config_path)
    provider = provider_arg or _toml_string(text, "model_provider") or DEFAULT_PROVIDER
    block = _provider_block(text, provider)
    base_url = _toml_string(block, "base_url")
    return base_url, provider


def _resolve_api_key(auth_file: Path) -> str | None:
    if os.getenv("OPENAI_API_KEY"):
        return os.getenv("OPENAI_API_KEY")
    try:
        data = json.loads(auth_file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except json.JSONDecodeError:
        return None
    value = data.get("OPENAI_API_KEY")
    return value if isinstance(value, str) and value.strip() else None


def _python_candidates(explicit: str | None) -> Iterable[Path]:
    if explicit:
        yield Path(explicit)
    cwd_venv = Path.cwd() / ".venv-imagegen/bin/python"
    if cwd_venv.exists():
        yield cwd_venv
    yield Path(sys.executable)
    yield Path("python3")


def _has_openai(python: Path) -> bool:
    try:
        subprocess.run(
            [str(python), "-c", "import openai"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
        )
        return True
    except Exception:
        return False


def _resolve_python(explicit: str | None) -> Path:
    for candidate in _python_candidates(explicit):
        if _has_openai(candidate):
            return candidate
    return Path(explicit) if explicit else Path(sys.executable)


def _extract_output_args(args: list[str]) -> dict[str, str | list[str]]:
    outputs: dict[str, str | list[str]] = {}
    idx = 0
    while idx < len(args):
        item = args[idx]
        if item in {"--out", "--out-dir", "--input", "--prompt-file", "--partial-prefix"} and idx + 1 < len(args):
            outputs[item[2:].replace("-", "_")] = args[idx + 1]
            idx += 2
            continue
        if item == "--image" and idx + 1 < len(args):
            images = outputs.setdefault("image", [])
            if isinstance(images, list):
                images.append(args[idx + 1])
            idx += 2
            continue
        idx += 1
    return outputs


def _read_json_file(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SystemExit(f"JSON file not found: {path}")
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid JSON {path}: {exc}")
    if not isinstance(data, dict):
        raise SystemExit(f"Expected JSON object in {path}")
    return data


def _png_size(path: Path) -> tuple[int, int] | None:
    try:
        with path.open("rb") as fh:
            header = fh.read(24)
    except FileNotFoundError:
        return None
    if len(header) < 24 or header[:8] != b"\x89PNG\r\n\x1a\n" or header[12:16] != b"IHDR":
        return None
    return int.from_bytes(header[16:20], "big"), int.from_bytes(header[20:24], "big")


def _png_size_from_bytes(data: bytes) -> tuple[int, int] | None:
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        return None
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def _image_header_info(path: Path) -> dict[str, Any]:
    info: dict[str, Any] = {
        "path": str(path),
        "exists": path.exists(),
    }
    if not path.exists():
        return info
    info["bytes"] = path.stat().st_size
    mime, _ = mimetypes.guess_type(str(path))
    if mime:
        info["mime"] = mime
    png_size = _png_size(path)
    if png_size:
        info["format"] = "png"
        info["width"] = png_size[0]
        info["height"] = png_size[1]
        info["readable"] = True
        return info
    try:
        from PIL import Image

        with Image.open(path) as im:
            info["format"] = im.format.lower() if im.format else None
            info["width"] = im.size[0]
            info["height"] = im.size[1]
            info["mode"] = im.mode
            info["readable"] = True
    except Exception as exc:
        info["readable"] = False
        info["read_error"] = f"{exc.__class__.__name__}: {exc}"
    return info


def _image_size_with_pillow(path: Path) -> tuple[int, int, str | None, str | None]:
    try:
        from PIL import Image
    except ImportError:
        raise SystemExit(
            "Pillow is required to inspect input image dimensions for Responses edit. Run:\n"
            "  python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py bootstrap --venv .venv-imagegen"
        )
    try:
        with Image.open(path) as im:
            return im.size[0], im.size[1], im.format, im.mode
    except Exception as exc:
        raise SystemExit(f"Could not inspect input image {path}: {exc.__class__.__name__}: {exc}")


def _prepare_input_image_for_responses(path: Path, *, max_dim: int) -> tuple[Path, dict[str, Any]]:
    if not path.exists():
        raise SystemExit(f"Image file not found: {path}")
    if max_dim < 256:
        raise SystemExit("input-max-dim must be at least 256.")

    width, height, fmt, mode = _image_size_with_pillow(path)
    info: dict[str, Any] = {
        "source": str(path),
        "source_width": width,
        "source_height": height,
        "source_format": fmt,
        "source_mode": mode,
        "max_dim": max_dim,
        "action": "original",
        "used": str(path),
    }
    if max(width, height) <= max_dim:
        return path, info

    try:
        from PIL import Image
    except ImportError:
        raise SystemExit(
            "Pillow is required to resize oversized input images. Run:\n"
            "  python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py bootstrap --venv .venv-imagegen"
        )

    out_dir = _prepared_input_auto_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(str(path.resolve()).encode("utf-8")).hexdigest()[:10]
    suffix = path.suffix.lower()
    if suffix not in {".png", ".jpg", ".jpeg", ".webp"}:
        suffix = ".png"
    out = out_dir / f"{path.stem}_max{max_dim}_auto_{digest}{suffix}"

    if not out.exists() or out.stat().st_mtime < path.stat().st_mtime:
        with Image.open(path) as im:
            work = im.copy()
            work.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
            save_kwargs: dict[str, Any] = {}
            if suffix in {".jpg", ".jpeg"}:
                if work.mode not in {"RGB", "L"}:
                    background = Image.new("RGB", work.size, (255, 255, 255))
                    if "A" in work.getbands():
                        background.paste(work, mask=work.getchannel("A"))
                    else:
                        background.paste(work)
                    work = background
                else:
                    work = work.convert("RGB")
                save_kwargs.update({"format": "JPEG", "quality": 95, "optimize": True})
            elif suffix == ".webp":
                if work.mode not in {"RGB", "RGBA"}:
                    work = work.convert("RGBA")
                save_kwargs.update({"format": "WEBP", "quality": 95, "method": 6})
            else:
                if work.mode == "P":
                    work = work.convert("RGBA")
                save_kwargs.update({"format": "PNG", "optimize": True})
            work.save(out, **save_kwargs)

    prepared = _image_header_info(out)
    info.update(
        {
            "action": "resized",
            "used": str(out),
            "prepared_width": prepared.get("width"),
            "prepared_height": prepared.get("height"),
            "prepared_bytes": prepared.get("bytes"),
        }
    )
    return out, info


def _prepare_mask_for_responses(mask_path: Path, target_path: Path, *, force: bool = False) -> tuple[Path, dict[str, Any]]:
    if not mask_path.exists():
        raise SystemExit(f"Mask file not found: {mask_path}")
    if not target_path.exists():
        raise SystemExit(f"Mask target image file not found: {target_path}")

    try:
        from PIL import Image
    except ImportError:
        raise SystemExit(
            "Pillow is required to inspect and prepare mask images. Run:\n"
            "  python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py bootstrap --venv .venv-imagegen"
        )

    target_width, target_height, _, _ = _image_size_with_pillow(target_path)
    with Image.open(mask_path) as mask_im:
        source_format = mask_im.format
        source_mode = mask_im.mode
        source_size = mask_im.size
        work = mask_im.convert("RGBA")
        action = "original"
        if work.size != (target_width, target_height):
            # Masks must match the actual uploaded edit target dimensions.
            alpha = work.getchannel("A")
            alpha = alpha.resize((target_width, target_height), Image.Resampling.NEAREST)
            work = Image.new("RGBA", (target_width, target_height), (255, 255, 255, 255))
            work.putalpha(alpha)
            action = "resized"
        elif source_format != "PNG" or source_mode != "RGBA":
            action = "converted"

        alpha = work.getchannel("A")
        alpha_min, alpha_max = alpha.getextrema()
        if alpha_min == 255 and alpha_max == 255:
            raise SystemExit("Mask has no transparent editable area; alpha channel is fully opaque.")

        if action == "original":
            return mask_path, {
                "source": str(mask_path),
                "source_width": source_size[0],
                "source_height": source_size[1],
                "source_format": source_format,
                "source_mode": source_mode,
                "target": str(target_path),
                "target_width": target_width,
                "target_height": target_height,
                "alpha_min": alpha_min,
                "alpha_max": alpha_max,
                "action": action,
                "used": str(mask_path),
            }

        out_dir = _prepared_input_auto_dir()
        out_dir.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256((str(mask_path.resolve()) + str(target_path.resolve())).encode("utf-8")).hexdigest()[:10]
        out = out_dir / f"{mask_path.stem}_mask_{target_width}x{target_height}_{digest}.png"
        if force or not out.exists() or out.stat().st_mtime < mask_path.stat().st_mtime:
            work.save(out, format="PNG", optimize=True)
        return out, {
            "source": str(mask_path),
            "source_width": source_size[0],
            "source_height": source_size[1],
            "source_format": source_format,
            "source_mode": source_mode,
            "target": str(target_path),
            "target_width": target_width,
            "target_height": target_height,
            "alpha_min": alpha_min,
            "alpha_max": alpha_max,
            "action": action,
            "used": str(out),
            "prepared_bytes": out.stat().st_size,
        }


def _default_image_role(index: int) -> str:
    return "edit target" if index == 1 else "reference image"


def _image_identity_manifest(images: list[str], roles: list[str]) -> list[dict[str, Any]]:
    manifest: list[dict[str, Any]] = []
    for idx, image in enumerate(images, start=1):
        role = roles[idx - 1] if idx - 1 < len(roles) and roles[idx - 1] else _default_image_role(idx)
        manifest.append(
            {
                "index": idx,
                "label": f"Image {idx}",
                "role": role,
                "path": image,
            }
        )
    return manifest


def _identity_binding_text(manifest: list[dict[str, Any]], prompt: str) -> str:
    if not manifest:
        return prompt
    lines = [
        "Input image identity binding:",
        "The images are attached below in exactly this order. Treat these identities as fixed.",
    ]
    for item in manifest:
        lines.append(f"- {item['label']}: {item['role']}; source path: {item['path']}")
    lines.extend(
        [
            "When the prompt refers to Image 1, Image 2, or later images, use the numbered identity above.",
            "Do not infer roles from filenames, visual similarity, or later prompt wording if it conflicts with this binding.",
            "",
            "User edit prompt:",
            prompt,
        ]
    )
    return "\n".join(lines)


def _execution_category(return_code: int, args: list[str]) -> str:
    out_value = _arg_value(args, "--out")
    out_path = Path(out_value).expanduser() if out_value else None
    out_exists = bool(out_path and out_path.exists())
    if return_code == 124:
        return "hard-timeout"
    if return_code == 12 and out_exists:
        return "completed-output-size-mismatch"
    if return_code == 13 and out_exists:
        return "completed-unreadable-output"
    if return_code == 0 and out_exists:
        return "completed-output"
    if return_code == 0:
        return "completed-no-output"
    if return_code == 2:
        return "completed-no-output"
    if return_code == 10:
        return "pre-provider-failed"
    if out_exists:
        return "provider-accepted-then-failed"
    return "failed-no-output"


def _run_diagnostics(args: list[str], return_code: int) -> dict[str, Any]:
    paths = _extract_output_args(args)
    image_paths = paths.get("image")
    if isinstance(image_paths, str):
        image_paths = [image_paths]
    input_images = [
        _image_header_info(Path(path).expanduser())
        for path in (image_paths if isinstance(image_paths, list) else [])
    ]

    output_info: dict[str, Any] | None = None
    out_value = _arg_value(args, "--out")
    if out_value:
        output_info = _image_header_info(Path(out_value).expanduser())

    return {
        "execution_category": _execution_category(return_code, args),
        "input_images": input_images,
        "output": output_info,
    }


def _review_batch(rest: list[str]) -> int:
    if not rest:
        raise SystemExit("review-batch requires SUMMARY.json")
    summary_path = Path(rest[0]).expanduser()
    json_only = False
    idx = 1
    while idx < len(rest):
        if rest[idx] == "--json":
            json_only = True
            idx += 1
            continue
        raise SystemExit(f"Unknown review-batch option: {rest[idx]}\n\n{_usage()}")

    summary = _read_json_file(summary_path)
    results = summary.get("results")
    if not isinstance(results, list):
        raise SystemExit(f"Summary has no results list: {summary_path}")

    reviewed: list[dict[str, Any]] = []
    for item in results:
        if not isinstance(item, dict):
            continue
        out = Path(str(item.get("out", ""))).expanduser()
        exists = out.exists()
        size = _png_size(out) if exists else None
        bytes_size = out.stat().st_size if exists else 0
        score = 0
        checks: dict[str, Any] = {
            "success_return_code": item.get("return_code") == 0,
            "file_exists": exists,
            "png_readable": size is not None,
            "nontrivial_size": bytes_size > 100_000,
            "expected_16x9": bool(size and abs((size[0] / size[1]) - (16 / 9)) < 0.02),
        }
        score += 40 if checks["success_return_code"] else 0
        score += 20 if checks["file_exists"] else 0
        score += 15 if checks["png_readable"] else 0
        score += 15 if checks["nontrivial_size"] else 0
        score += 10 if checks["expected_16x9"] else 0
        reviewed.append(
            {
                "index": item.get("index"),
                "score": score,
                "status": "ok" if score >= 80 else "needs_review" if score >= 50 else "failed",
                "out": str(out),
                "log": item.get("log"),
                "return_code": item.get("return_code"),
                "elapsed_seconds": item.get("elapsed_seconds"),
                "size": {"width": size[0], "height": size[1]} if size else None,
                "bytes": bytes_size,
                "checks": checks,
            }
        )

    payload = {
        "summary": str(summary_path),
        "count": len(reviewed),
        "ok": sum(1 for item in reviewed if item["status"] == "ok"),
        "failed": sum(1 for item in reviewed if item["status"] == "failed"),
        "items": reviewed,
        "note": "This is a mechanical review only; inspect image content manually for task-specific visual constraints.",
    }
    review_path = summary_path.with_suffix(".review.json")
    review_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    if json_only:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"Wrote review {review_path}")
        for item in reviewed:
            size_text = f"{item['size']['width']}x{item['size']['height']}" if item["size"] else "no-image"
            print(f"variant {item['index']}: score={item['score']} status={item['status']} size={size_text} {item['out']}")
    return 0 if payload["failed"] == 0 else 1


def _parse_rerun_failed_args(rest: list[str]) -> dict[str, Any]:
    if not rest:
        raise SystemExit("rerun-failed requires SUMMARY.json")
    args: dict[str, Any] = {
        "summary": rest[0],
        "concurrency": 1,
        "quality": None,
        "out_dir": None,
        "dry_run": False,
    }
    idx = 1
    while idx < len(rest):
        item = rest[idx]
        if item in {"--concurrency", "--quality", "--out-dir"}:
            if idx + 1 >= len(rest):
                raise SystemExit(f"Missing value for {item}\n\n{_usage()}")
            if item == "--concurrency":
                args["concurrency"] = int(rest[idx + 1])
            elif item == "--quality":
                _validate_quality(rest[idx + 1])
                args["quality"] = rest[idx + 1]
            else:
                args["out_dir"] = rest[idx + 1]
            idx += 2
            continue
        if item == "--dry-run":
            args["dry_run"] = True
            idx += 1
            continue
        raise SystemExit(f"Unknown rerun-failed option: {item}\n\n{_usage()}")
    if args["concurrency"] < 1:
        raise SystemExit("concurrency must be at least 1.")
    return args


def _event_to_dict(event: Any) -> dict[str, Any]:
    if hasattr(event, "model_dump"):
        return event.model_dump()
    if hasattr(event, "to_dict"):
        return event.to_dict()
    raw = getattr(event, "__dict__", {})
    return dict(raw) if isinstance(raw, dict) else {}


def _decode_write_b64(path: Path, image_b64: str, *, force: bool) -> None:
    if path.exists() and not force:
        raise SystemExit(f"Output already exists: {path} (use --force)")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(base64.b64decode(image_b64))
    info = _image_header_info(path)
    if info.get("readable"):
        print(f"Wrote {path} ({info.get('bytes')} bytes, {info.get('width')}x{info.get('height')})")
    else:
        print(f"Wrote {path} ({info.get('bytes')} bytes, unreadable image)", file=sys.stderr)


def _postflight_output_size(path: Path, expected_size: str | None) -> int:
    if not expected_size:
        return 0
    expected_width, expected_height = _parse_size(expected_size)
    info = _image_header_info(path)
    if not info.get("readable"):
        print(f"output_unreadable path={path}", file=sys.stderr)
        return 13
    actual_width = info.get("width")
    actual_height = info.get("height")
    if actual_width == expected_width and actual_height == expected_height:
        return 0
    print(
        "output_size_mismatch "
        f"expected={expected_width}x{expected_height} "
        f"actual={actual_width}x{actual_height} "
        f"path={path}",
        file=sys.stderr,
    )
    return 12


def _partial_output_path(out_path: str, idx: Any) -> Path:
    base = Path(out_path)
    safe_idx = re.sub(r"[^A-Za-z0-9_.-]+", "-", str(idx or "1")).strip("-") or "1"
    return base.with_name(f"{base.stem}.partial-{safe_idx}{base.suffix or '.png'}")


def _response_id_from_event(data: dict[str, Any]) -> str | None:
    response = data.get("response")
    if isinstance(response, dict) and isinstance(response.get("id"), str):
        return response["id"]
    if isinstance(data.get("id"), str) and str(data.get("id", "")).startswith("resp_"):
        return str(data["id"])
    return None


def _elapsed_event(started: float, event_type: str) -> str:
    return f"event +{time.time() - started:.1f}s {event_type}"


def _extract_image_generation_result(payload: Any) -> str | None:
    if hasattr(payload, "model_dump"):
        payload = payload.model_dump()
    elif hasattr(payload, "to_dict"):
        payload = payload.to_dict()

    if isinstance(payload, dict):
        if payload.get("type") == "image_generation_call":
            result = payload.get("result")
            if isinstance(result, str) and result:
                return result
        for value in payload.values():
            found = _extract_image_generation_result(value)
            if found:
                return found
    elif isinstance(payload, list):
        for item in payload:
            found = _extract_image_generation_result(item)
            if found:
                return found
    return None


def _b64_png_dimensions(image_b64: str) -> dict[str, Any]:
    try:
        raw = base64.b64decode(image_b64, validate=False)
    except Exception as exc:
        return {"bytes": None, "width": None, "height": None, "decode_error": str(exc)}
    info = _png_size_from_bytes(raw)
    return {
        "bytes": len(raw),
        "width": info[0] if info else None,
        "height": info[1] if info else None,
        "decode_error": None if info else "not_png_or_unreadable_header",
    }


def _image_generation_summaries(payload: Any, *, path: str = "$") -> list[dict[str, Any]]:
    if hasattr(payload, "model_dump"):
        payload = payload.model_dump()
    elif hasattr(payload, "to_dict"):
        payload = payload.to_dict()

    summaries: list[dict[str, Any]] = []
    if isinstance(payload, dict):
        payload_type = payload.get("type")
        if payload_type == "image_generation_call":
            result = payload.get("result")
            summary: dict[str, Any] = {
                "path": path,
                "type": payload_type,
                "keys": sorted(str(key) for key in payload.keys()),
                "has_result": isinstance(result, str) and bool(result),
                "result_b64_chars": len(result) if isinstance(result, str) else 0,
            }
            if isinstance(result, str) and result:
                summary["result_image"] = _b64_png_dimensions(result)
            summaries.append(summary)
        for key, value in payload.items():
            summaries.extend(_image_generation_summaries(value, path=f"{path}.{key}"))
    elif isinstance(payload, list):
        for idx, item in enumerate(payload):
            summaries.extend(_image_generation_summaries(item, path=f"{path}[{idx}]"))
    return summaries


def _append_stream_debug_event(
    path: str | None,
    *,
    started: float,
    event_type: str,
    event_index: int,
    data: dict[str, Any],
) -> None:
    if not path:
        return

    partial_b64 = data.get("partial_image_b64")
    partial_summary = None
    if isinstance(partial_b64, str) and partial_b64:
        partial_summary = {
            "partial_image_index": data.get("partial_image_index"),
            "partial_b64_chars": len(partial_b64),
            "partial_image": _b64_png_dimensions(partial_b64),
        }

    record = {
        "elapsed_seconds": round(time.time() - started, 3),
        "event_index": event_index,
        "event_type": event_type,
        "keys": sorted(str(key) for key in data.keys()),
        "response_id": _response_id_from_event(data),
        "partial": partial_summary,
        "image_generation_calls": _image_generation_summaries(data),
    }
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def _retrieve_final_image_b64(
    client: Any,
    response_id: str | None,
    *,
    timeout: float,
    poll_seconds: float = 120,
    poll_interval: float = 10,
) -> str | None:
    if not response_id:
        return None

    deadline = time.time() + max(0, poll_seconds)
    attempt = 0
    while True:
        attempt += 1
        try:
            response = client.responses.retrieve(response_id, timeout=timeout)
        except Exception as exc:
            print(
                f"recover retrieve failed attempt={attempt} response_id={response_id}: "
                f"{exc.__class__.__name__}: {exc}",
                file=sys.stderr,
            )
            return None

        response_data = _event_to_dict(response)
        status = response_data.get("status")
        print(
            f"recover retrieve attempt={attempt} response_id={response_id} status={status}",
            file=sys.stderr,
        )
        final_b64 = _extract_image_generation_result(response_data)
        if final_b64:
            return final_b64

        if status in {"failed", "cancelled", "incomplete"}:
            return None
        if time.time() >= deadline:
            return None
        time.sleep(poll_interval)


def _is_network_connection_error(exc: BaseException) -> bool:
    text = f"{exc.__class__.__name__}: {exc}"
    network_markers = [
        "APIConnectionError",
        "ConnectError",
        "nodename nor servname provided",
        "Name or service not known",
        "Temporary failure in name resolution",
        "Connection error",
        "Network is unreachable",
    ]
    return any(marker in text for marker in network_markers)


def _print_network_hint(exc: BaseException) -> None:
    if not _is_network_connection_error(exc):
        return
    print(
        "network_hint=Connection failed before image generation reached the provider. "
        "In Codex this is often sandbox network/DNS restriction; rerun the same command "
        "with network approval/escalation before treating it as a model or prompt failure.",
        file=sys.stderr,
    )


def _run_subprocess_with_heartbeat(
    argv: list[str],
    *,
    env: dict[str, str],
    heartbeat: int,
    max_wait: float | None,
    transcript_path: Path | None = None,
) -> int:
    transcript_fh = None
    if transcript_path:
        transcript_path.parent.mkdir(parents=True, exist_ok=True)
        transcript_fh = transcript_path.open("w", encoding="utf-8")
        print(f"Writing child output log {transcript_path}", file=sys.stderr)
    proc = subprocess.Popen(
        argv,
        env=env,
        stdout=transcript_fh if transcript_fh else None,
        stderr=subprocess.STDOUT if transcript_fh else None,
        text=True if transcript_fh else None,
    )
    started = time.time()
    next_heartbeat = started + heartbeat if heartbeat > 0 else None

    try:
        while True:
            return_code = proc.poll()
            if return_code is not None:
                return return_code

            now = time.time()
            elapsed = now - started
            if max_wait is not None and elapsed >= max_wait:
                print(
                    f"Command exceeded --max-wait {max_wait:.0f}s; terminating attempt.",
                    file=sys.stderr,
                )
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                    return 124
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                    return 124

            if next_heartbeat is not None and now >= next_heartbeat:
                print(f"Still running after {elapsed:.0f}s.", file=sys.stderr)
                while next_heartbeat <= now:
                    next_heartbeat += heartbeat

            time.sleep(1)
    finally:
        if transcript_fh:
            transcript_fh.close()


def _read_prompt_arg(prompt: str | None, prompt_file: str | None) -> str:
    if prompt and prompt_file:
        raise SystemExit("Use --prompt or --prompt-file, not both.")
    if prompt_file:
        path = Path(prompt_file)
        if not path.exists():
            raise SystemExit(f"Prompt file not found: {path}")
        text = path.read_text(encoding="utf-8").strip()
        if not text:
            raise SystemExit(f"Prompt file is empty: {path}")
        return text
    if prompt and prompt.strip():
        return prompt.strip()
    raise SystemExit("Missing prompt. Use --prompt or --prompt-file.")


def _parse_responses_generate_args(rest: list[str]) -> dict[str, Any]:
    skill_config = _load_skill_config()
    args: dict[str, Any] = {
        "prompt": None,
        "prompt_file": None,
        "model": skill_config["responses_model"],
        "image_model": skill_config["image_model"],
        "send_image_model": True,
        "size": skill_config["size"],
        "quality": skill_config["quality"],
        "out": None,
        "partial_prefix": None,
        "partial_images": 2,
        "stream_debug_log": None,
        "request_partial_images": False,
        "tool_choice": True,
        "timeout": float(skill_config["max_wait"]),
        "force": False,
        "dry_run": False,
    }

    idx = 0
    value_options = {
        "--prompt": "prompt",
        "--prompt-file": "prompt_file",
        "--model": "model",
        "--image-model": "image_model",
        "--size": "size",
        "--quality": "quality",
        "--out": "out",
        "--partial-prefix": "partial_prefix",
        "--partial-images": "partial_images",
        "--stream-debug-log": "stream_debug_log",
        "--timeout": "timeout",
    }
    while idx < len(rest):
        item = rest[idx]
        if item in value_options:
            if idx + 1 >= len(rest):
                raise SystemExit(f"Missing value for {item}\n\n{_usage()}")
            key = value_options[item]
            value: Any = rest[idx + 1]
            if key == "partial_images":
                value = int(value)
            elif key == "timeout":
                value = float(value)
            args[key] = value
            idx += 2
            continue
        if item == "--with-partial-images":
            args["request_partial_images"] = True
            idx += 1
            continue
        if item == "--no-image-model":
            args["send_image_model"] = False
            idx += 1
            continue
        if item == "--no-partial-images":
            args["request_partial_images"] = False
            idx += 1
            continue
        if item == "--force-tool-choice":
            args["tool_choice"] = True
            idx += 1
            continue
        if item == "--no-tool-choice":
            args["tool_choice"] = False
            idx += 1
            continue
        if item == "--force":
            args["force"] = True
            idx += 1
            continue
        if item == "--dry-run":
            args["dry_run"] = True
            idx += 1
            continue
        raise SystemExit(f"Unknown responses-generate option: {item}\n\n{_usage()}")

    _validate_size(str(args["size"]))
    _validate_quality(str(args["quality"]))
    return args


def _parse_responses_edit_args(rest: list[str]) -> dict[str, Any]:
    skill_config = _load_skill_config()
    args: dict[str, Any] = {
        "images": [],
        "image_roles": [],
        "mask": None,
        "prompt": None,
        "prompt_file": None,
        "model": skill_config["responses_model"],
        "image_model": skill_config["image_model"],
        "send_image_model": True,
        "size": skill_config["size"],
        "quality": skill_config["quality"],
        "out": None,
        "partial_prefix": None,
        "partial_images": 2,
        "stream_debug_log": None,
        "input_fidelity": None,
        "input_max_dim": int(skill_config.get("input_max_dim", 2048)),
        "reasoning_effort": None,
        "request_partial_images": False,
        "tool_choice": False,
        "timeout": float(skill_config["max_wait"]),
        "force": False,
        "dry_run": False,
    }

    idx = 0
    value_options = {
        "--prompt": "prompt",
        "--prompt-file": "prompt_file",
        "--mask": "mask",
        "--model": "model",
        "--image-model": "image_model",
        "--size": "size",
        "--quality": "quality",
        "--out": "out",
        "--partial-prefix": "partial_prefix",
        "--partial-images": "partial_images",
        "--stream-debug-log": "stream_debug_log",
        "--input-fidelity": "input_fidelity",
        "--input-max-dim": "input_max_dim",
        "--reasoning-effort": "reasoning_effort",
        "--timeout": "timeout",
    }
    while idx < len(rest):
        item = rest[idx]
        if item == "--image":
            if idx + 1 >= len(rest):
                raise SystemExit("Missing value for --image")
            args["images"].append(rest[idx + 1])
            idx += 2
            continue
        if item == "--image-role":
            if idx + 1 >= len(rest):
                raise SystemExit("Missing value for --image-role")
            if not args["images"]:
                raise SystemExit("--image-role must follow the --image it labels.")
            while len(args["image_roles"]) < len(args["images"]) - 1:
                args["image_roles"].append("")
            if len(args["image_roles"]) >= len(args["images"]):
                raise SystemExit("--image-role was provided more than once for the current --image.")
            args["image_roles"].append(rest[idx + 1])
            idx += 2
            continue
        if item in value_options:
            if idx + 1 >= len(rest):
                raise SystemExit(f"Missing value for {item}\n\n{_usage()}")
            key = value_options[item]
            value: Any = rest[idx + 1]
            if key == "partial_images":
                value = int(value)
            elif key == "input_max_dim":
                value = int(value)
            elif key == "timeout":
                value = float(value)
            elif key == "input_fidelity" and value not in {"low", "high"}:
                raise SystemExit("input-fidelity must be low or high.")
            args[key] = value
            idx += 2
            continue
        if item == "--with-partial-images":
            args["request_partial_images"] = True
            idx += 1
            continue
        if item == "--no-image-model":
            args["send_image_model"] = False
            idx += 1
            continue
        if item == "--no-tool-choice":
            args["tool_choice"] = False
            idx += 1
            continue
        if item == "--force":
            args["force"] = True
            idx += 1
            continue
        if item == "--dry-run":
            args["dry_run"] = True
            idx += 1
            continue
        raise SystemExit(f"Unknown responses-edit option: {item}\n\n{_usage()}")

    if not args["images"]:
        raise SystemExit("responses-edit requires at least one --image.")
    if args["mask"] and len(args["images"]) < 1:
        raise SystemExit("--mask requires at least one --image target.")
    while len(args["image_roles"]) < len(args["images"]):
        args["image_roles"].append("")
    if int(args["input_max_dim"]) < 256:
        raise SystemExit("input-max-dim must be at least 256.")
    _validate_size(str(args["size"]))
    _validate_quality(str(args["quality"]))
    return args


def _parse_responses_edit_batch_args(rest: list[str]) -> dict[str, Any]:
    filtered: list[str] = []
    batch: dict[str, Any] = {
        "count": 4,
        "concurrency": 2,
        "out_dir": None,
        "log_dir": None,
        "variant_notes": [],
        "dry_run": False,
    }
    idx = 0
    while idx < len(rest):
        item = rest[idx]
        if item in {"--count", "--concurrency", "--out-dir", "--log-dir", "--variant-note"}:
            if idx + 1 >= len(rest):
                raise SystemExit(f"Missing value for {item}\n\n{_usage()}")
            value = rest[idx + 1]
            if item == "--count":
                batch["count"] = int(value)
            elif item == "--concurrency":
                batch["concurrency"] = int(value)
            elif item == "--out-dir":
                batch["out_dir"] = value
            elif item == "--log-dir":
                batch["log_dir"] = value
            else:
                batch["variant_notes"].append(value)
            idx += 2
            continue
        if item == "--out":
            raise SystemExit("responses-edit-batch does not accept --out; use --out-dir.")
        filtered.append(item)
        idx += 1

    edit_args = _parse_responses_edit_args(filtered)
    if edit_args["out"]:
        raise SystemExit("responses-edit-batch does not accept --out; use --out-dir.")
    if batch["count"] < 1:
        raise SystemExit("count must be at least 1.")
    if batch["concurrency"] < 1:
        raise SystemExit("concurrency must be at least 1.")
    batch["concurrency"] = min(int(batch["concurrency"]), int(batch["count"]))
    batch["edit_args"] = edit_args
    batch["base_rest"] = filtered
    batch["dry_run"] = bool(edit_args["dry_run"])
    return batch


def _parse_responses_recover_args(rest: list[str]) -> dict[str, Any]:
    skill_config = _load_skill_config()
    args: dict[str, Any] = {
        "response_id": None,
        "out": None,
        "timeout": float(skill_config["max_wait"]),
        "poll_seconds": 180.0,
        "poll_interval": 10.0,
        "force": False,
    }
    idx = 0
    value_options = {
        "--response-id": "response_id",
        "--out": "out",
        "--timeout": "timeout",
        "--poll-seconds": "poll_seconds",
        "--poll-interval": "poll_interval",
    }
    while idx < len(rest):
        item = rest[idx]
        if item in value_options:
            if idx + 1 >= len(rest):
                raise SystemExit(f"Missing value for {item}\n\n{_usage()}")
            key = value_options[item]
            value: Any = rest[idx + 1]
            if key in {"timeout", "poll_seconds", "poll_interval"}:
                value = float(value)
            args[key] = value
            idx += 2
            continue
        if item == "--force":
            args["force"] = True
            idx += 1
            continue
        raise SystemExit(f"Unknown responses-recover option: {item}\n\n{_usage()}")

    if not args["response_id"]:
        raise SystemExit("responses-recover requires --response-id.")
    if not args["out"]:
        raise SystemExit("responses-recover requires --out.")
    return args


def _image_data_url(path: Path) -> str:
    if not path.exists():
        raise SystemExit(f"Image file not found: {path}")
    mime, _ = mimetypes.guess_type(str(path))
    if not mime or not mime.startswith("image/"):
        suffix = path.suffix.lower()
        mime = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".webp": "image/webp",
        }.get(suffix, "image/png")
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def _parse_prepare_edit_inputs_args(rest: list[str]) -> dict[str, Any]:
    args: dict[str, Any] = {
        "images": [],
        "out_dir": None,
        "max_dim": 1024,
        "format": "jpg",
        "jpeg_quality": 82,
        "force": False,
        "json": False,
    }
    idx = 0
    while idx < len(rest):
        item = rest[idx]
        if item == "--image":
            if idx + 1 >= len(rest):
                raise SystemExit("Missing value for --image")
            args["images"].append(rest[idx + 1])
            idx += 2
            continue
        if item in {"--out-dir", "--max-dim", "--format", "--jpeg-quality"}:
            if idx + 1 >= len(rest):
                raise SystemExit(f"Missing value for {item}\n\n{_usage()}")
            key = item[2:].replace("-", "_")
            value: Any = rest[idx + 1]
            if key in {"max_dim", "jpeg_quality"}:
                value = int(value)
            args[key] = value
            idx += 2
            continue
        if item == "--force":
            args["force"] = True
            idx += 1
            continue
        if item == "--json":
            args["json"] = True
            idx += 1
            continue
        raise SystemExit(f"Unknown prepare-edit-inputs option: {item}\n\n{_usage()}")

    if not args["images"]:
        raise SystemExit("prepare-edit-inputs requires at least one --image.")
    if args["format"] not in {"jpg", "png", "webp"}:
        raise SystemExit("format must be jpg, png, or webp.")
    if args["max_dim"] < 256:
        raise SystemExit("max-dim must be at least 256.")
    if not 1 <= args["jpeg_quality"] <= 100:
        raise SystemExit("jpeg-quality must be between 1 and 100.")
    return args


def _parse_xy_pair(text: str) -> tuple[int, int]:
    parts = [part.strip() for part in text.split(",")]
    if len(parts) != 2:
        raise SystemExit(f"Expected X,Y pair, got: {text}")
    try:
        return int(round(float(parts[0]))), int(round(float(parts[1])))
    except ValueError:
        raise SystemExit(f"Invalid coordinate pair: {text}")


def _parse_box(text: str) -> tuple[int, int, int, int]:
    parts = [part.strip() for part in text.split(",")]
    if len(parts) != 4:
        raise SystemExit(f"Expected X1,Y1,X2,Y2 box, got: {text}")
    try:
        values = [int(round(float(part))) for part in parts]
    except ValueError:
        raise SystemExit(f"Invalid box coordinates: {text}")
    x1, y1, x2, y2 = values
    if x2 <= x1 or y2 <= y1:
        raise SystemExit("Mask box requires X2 > X1 and Y2 > Y1.")
    return x1, y1, x2, y2


def _parse_points(text: str) -> list[tuple[int, int]]:
    points = [_parse_xy_pair(part) for part in text.split(";") if part.strip()]
    if len(points) < 3:
        raise SystemExit("Polygon mask requires at least three points.")
    return points


def _parse_create_mask_args(rest: list[str]) -> dict[str, Any]:
    args: dict[str, Any] = {
        "image": None,
        "out": None,
        "shape": "rect",
        "box": None,
        "points": None,
        "feather": 0,
        "expand": 0,
        "contract": 0,
        "invert": False,
        "force": False,
        "json": False,
    }
    idx = 0
    value_options = {
        "--image": "image",
        "--out": "out",
        "--shape": "shape",
        "--box": "box",
        "--points": "points",
        "--feather": "feather",
        "--expand": "expand",
        "--contract": "contract",
    }
    while idx < len(rest):
        item = rest[idx]
        if item in value_options:
            if idx + 1 >= len(rest):
                raise SystemExit(f"Missing value for {item}\n\n{_usage()}")
            key = value_options[item]
            value: Any = rest[idx + 1]
            if key in {"feather", "expand", "contract"}:
                value = int(round(float(value)))
                if value < 0:
                    raise SystemExit(f"{item} must be >= 0.")
            args[key] = value
            idx += 2
            continue
        if item == "--invert":
            args["invert"] = True
            idx += 1
            continue
        if item == "--force":
            args["force"] = True
            idx += 1
            continue
        if item == "--json":
            args["json"] = True
            idx += 1
            continue
        raise SystemExit(f"Unknown create-mask option: {item}\n\n{_usage()}")

    if not args["image"]:
        raise SystemExit("create-mask requires --image.")
    if not args["out"]:
        raise SystemExit("create-mask requires --out.")
    if args["shape"] not in {"rect", "ellipse", "polygon"}:
        raise SystemExit("shape must be rect, ellipse, or polygon.")
    if args["shape"] in {"rect", "ellipse"} and not args["box"]:
        raise SystemExit(f"{args['shape']} mask requires --box X1,Y1,X2,Y2.")
    if args["shape"] == "polygon" and not args["points"]:
        raise SystemExit("polygon mask requires --points 'X,Y;X,Y;X,Y'.")
    if args["expand"] and args["contract"]:
        raise SystemExit("Use --expand or --contract, not both.")
    return args


def _create_mask(rest: list[str]) -> int:
    args = _parse_create_mask_args(rest)
    image_path = Path(str(args["image"])).expanduser()
    out_path = Path(str(args["out"])).expanduser()
    if not image_path.exists():
        raise SystemExit(f"Image file not found: {image_path}")
    if out_path.exists() and not args["force"]:
        raise SystemExit(f"Output already exists: {out_path} (use --force)")

    try:
        from PIL import Image, ImageDraw, ImageFilter, ImageChops
    except ImportError:
        raise SystemExit(
            "Pillow is required for create-mask. Run:\n"
            "  python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py bootstrap --venv .venv-imagegen"
        )

    width, height, fmt, mode = _image_size_with_pillow(image_path)
    edit_alpha = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(edit_alpha)
    if args["shape"] == "polygon":
        points = _parse_points(str(args["points"]))
        draw.polygon(points, fill=255)
    else:
        box = _parse_box(str(args["box"]))
        if args["shape"] == "ellipse":
            draw.ellipse(box, fill=255)
        else:
            draw.rectangle(box, fill=255)

    if args["expand"]:
        edit_alpha = edit_alpha.filter(ImageFilter.MaxFilter(int(args["expand"]) * 2 + 1))
    if args["contract"]:
        edit_alpha = edit_alpha.filter(ImageFilter.MinFilter(int(args["contract"]) * 2 + 1))
    if args["feather"]:
        edit_alpha = edit_alpha.filter(ImageFilter.GaussianBlur(radius=int(args["feather"])))
    if args["invert"]:
        edit_alpha = ImageChops.invert(edit_alpha)

    # OpenAI-style masks edit transparent pixels and preserve opaque pixels.
    preserve_alpha = ImageChops.invert(edit_alpha)
    mask_rgba = Image.new("RGBA", (width, height), (255, 255, 255, 255))
    mask_rgba.putalpha(preserve_alpha)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    mask_rgba.save(out_path, format="PNG", optimize=True)

    alpha_min, alpha_max = preserve_alpha.getextrema()
    payload = {
        "mask": str(out_path),
        "source": str(image_path),
        "source_width": width,
        "source_height": height,
        "source_format": fmt,
        "source_mode": mode,
        "shape": args["shape"],
        "box": args["box"],
        "points": args["points"],
        "feather": args["feather"],
        "expand": args["expand"],
        "contract": args["contract"],
        "invert": args["invert"],
        "alpha_semantics": "transparent pixels are editable; opaque pixels are preserved",
        "alpha_min": alpha_min,
        "alpha_max": alpha_max,
        "bytes": out_path.stat().st_size,
    }
    if args["json"]:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"Wrote mask {out_path} ({width}x{height}, {out_path.stat().st_size} bytes)")
        print("alpha_semantics=transparent pixels are editable; opaque pixels are preserved")
    return 0


def _prepared_suffix(fmt: str) -> str:
    return ".jpg" if fmt == "jpg" else f".{fmt}"


def _prepare_edit_inputs(rest: list[str]) -> int:
    args = _parse_prepare_edit_inputs_args(rest)
    try:
        from PIL import Image
    except ImportError:
        raise SystemExit(
            "Pillow is required for prepare-edit-inputs. Run:\n"
            "  python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py bootstrap --venv .venv-imagegen"
        )

    if args["out_dir"]:
        out_dir = Path(str(args["out_dir"])).expanduser()
    else:
        out_dir = _workspace_output_dir(subdir="prepared-inputs")
    out_dir.mkdir(parents=True, exist_ok=True)
    prepared: list[dict[str, Any]] = []
    fmt = str(args["format"])
    max_dim = int(args["max_dim"])
    suffix = _prepared_suffix(fmt)

    for raw_path in args["images"]:
        src = Path(str(raw_path)).expanduser()
        if not src.exists():
            raise SystemExit(f"Image file not found: {src}")
        with Image.open(src) as im:
            original_mode = im.mode
            original_size = im.size
            original_pixels = im.size[0] * im.size[1]
            work = im.copy()
            work.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
            if fmt == "jpg":
                if work.mode not in {"RGB", "L"}:
                    background = Image.new("RGB", work.size, (255, 255, 255))
                    if "A" in work.getbands():
                        background.paste(work, mask=work.getchannel("A"))
                    else:
                        background.paste(work)
                    work = background
                else:
                    work = work.convert("RGB")
            elif fmt == "png" and work.mode == "P":
                work = work.convert("RGBA")
            elif fmt == "webp" and work.mode not in {"RGB", "RGBA"}:
                work = work.convert("RGBA")

            stem = src.stem
            out = out_dir / f"{stem}_max{max_dim}_q{args['jpeg_quality']}{suffix}"
            if out.exists() and not args["force"]:
                raise SystemExit(f"Prepared output already exists: {out} (use --force)")
            save_kwargs: dict[str, Any] = {}
            if fmt == "jpg":
                save_kwargs.update({"format": "JPEG", "quality": int(args["jpeg_quality"]), "optimize": True})
            elif fmt == "png":
                save_kwargs.update({"format": "PNG", "optimize": True})
            else:
                save_kwargs.update({"format": "WEBP", "quality": int(args["jpeg_quality"]), "method": 6})
            work.save(out, **save_kwargs)

        prepared.append(
            {
                "source": str(src),
                "prepared": str(out),
                "source_format": src.suffix.lower().lstrip("."),
                "source_mode": original_mode,
                "source_size": {"width": original_size[0], "height": original_size[1]},
                "source_pixels": original_pixels,
                "prepared_size": {"width": work.size[0], "height": work.size[1]},
                "prepared_bytes": out.stat().st_size,
                "format": fmt,
                "max_dim": max_dim,
                "jpeg_quality": int(args["jpeg_quality"]),
            }
        )

    recommendation = {
        "preferred_command": "responses-edit",
        "prepared_copy_policy": "Use prepared copies only for diagnostics, transport/provider instability, latency/cost control, or explicit user requests.",
        "notes": [
            "Prepared copies are optional transport/reference copies; they do not edit image content.",
            "For fidelity-sensitive edits, prefer original clean references unless large inputs are the likely failure cause.",
            "Choose output size and quality separately from input preparation.",
        ],
    }
    payload = {"prepared": prepared, "recommendation": recommendation}
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def _has_option(args: list[str], option: str) -> bool:
    return option in args


def _apply_image_defaults(command: str, args: list[str]) -> list[str]:
    if command not in {"generate", "edit"}:
        return args
    config = _load_skill_config()
    patched = list(args)
    if not _has_option(patched, "--model"):
        patched.extend(["--model", str(config["image_model"])])
    if not _has_option(patched, "--size"):
        patched.extend(["--size", str(config["size"])])
    if not _has_option(patched, "--quality"):
        patched.extend(["--quality", str(config["quality"])])
    return patched


def _apply_output_defaults(command: str, args: list[str]) -> list[str]:
    patched = list(args)
    if command in {"generate", "edit"} and "--out" not in patched:
        prompt = _arg_value(patched, "--prompt") or _arg_value(patched, "--prompt-file") or command
        patched.extend(["--out", str(_default_output_path(command, prompt=prompt, create_dir="--dry-run" not in patched))])
    elif command == "generate-batch" and "--out-dir" not in patched:
        out_dir = _workspace_output_dir(subdir="batch")
        out_dir.mkdir(parents=True, exist_ok=True)
        patched.extend(["--out-dir", str(out_dir)])
    return patched


def _arg_value(args: list[str], option: str) -> str | None:
    try:
        idx = args.index(option)
    except ValueError:
        return None
    if idx + 1 >= len(args):
        return None
    return args[idx + 1]


def _is_dry_run(command: str, args: list[str]) -> bool:
    return "--dry-run" in args


def _confirmation_payload(command: str, args: list[str], opts: dict[str, str | bool]) -> dict[str, Any]:
    size = _arg_value(args, "--size")
    payload: dict[str, Any] = {
        "command": command,
        "quality": _arg_value(args, "--quality"),
        "size": size,
        "model": _arg_value(args, "--model"),
        "image_model": _arg_value(args, "--image-model"),
        "output": _arg_value(args, "--out") or _arg_value(args, "--out-dir"),
        "prompt": _arg_value(args, "--prompt"),
        "prompt_file": _arg_value(args, "--prompt-file"),
        "mask": _arg_value(args, "--mask"),
        "input_fidelity": _arg_value(args, "--input-fidelity"),
        "input_max_dim": _arg_value(args, "--input-max-dim"),
        "reasoning_effort": _arg_value(args, "--reasoning-effort"),
        "heartbeat": opts.get("heartbeat"),
        "max_wait": opts.get("max_wait"),
        "retries": opts.get("retries"),
        "retry_wait": opts.get("retry_wait"),
        "allow_nonpreferred_size": opts.get("allow_nonpreferred_size"),
    }
    if size:
        size_warning = _preferred_size_warning(size)
        if size_warning:
            payload["size_warning"] = size_warning
    images: list[str] = []
    image_roles: list[str] = []
    idx = 0
    while idx < len(args):
        if args[idx] == "--image" and idx + 1 < len(args):
            images.append(args[idx + 1])
            idx += 2
            continue
        if args[idx] == "--image-role" and idx + 1 < len(args):
            while len(image_roles) < len(images) - 1:
                image_roles.append("")
            if len(image_roles) < len(images):
                image_roles.append(args[idx + 1])
            idx += 2
            continue
        idx += 1
    if images:
        payload["images"] = images
        while len(image_roles) < len(images):
            image_roles.append("")
        payload["image_identity_manifest"] = _image_identity_manifest(images, image_roles)
    return {k: v for k, v in payload.items() if v is not None and v is not False}


def _postflight_delegated_output_size(command: str, args: list[str], return_code: int) -> int:
    if return_code != 0 or command not in {"generate", "edit"}:
        return return_code
    out_value = _arg_value(args, "--out")
    size_value = _arg_value(args, "--size")
    if not out_value or not size_value:
        return return_code
    return _postflight_output_size(Path(out_value), size_value)


def _require_run_confirmation(command: str, args: list[str], opts: dict[str, str | bool]) -> None:
    if command not in {"generate", "edit", "responses-generate", "responses-edit", "responses-edit-batch", "responses-recover", "rerun-failed"}:
        return
    if _is_dry_run(command, args):
        return
    if command == "rerun-failed":
        try:
            rerun_args = _parse_rerun_failed_args(args)
        except SystemExit:
            rerun_args = None
        if rerun_args and rerun_args.get("dry_run"):
            return
    if opts.get("confirmed"):
        return
    config = _load_skill_config()
    if config.get("confirm_mode") == "auto":
        return

    payload = _confirmation_payload(command, args, opts)
    message = {
        "current_parameters": payload,
        "choices": {
            "yes": "Use these parameters. Rerun the same command with --confirmed.",
            "another": "Tell Codex which parameters to change, for example quality=medium, size=2048x1152, max_wait=900.",
            "no": "Cancel this generation/edit.",
            "auto": "Save confirm_mode=auto so future runs do not ask; Codex will choose parameters.",
        },
    }
    print(json.dumps(message, ensure_ascii=False, indent=2))
    raise SystemExit(
        "Parameter confirmation required before real image generation/edit. "
        "Reply yes, another, no, or auto."
    )


def _write_run_log(
    *,
    log_path: Path,
    provider: str,
    base_url: str,
    command: str,
    args: list[str],
    return_code: int,
    attempts: int,
    elapsed_seconds: float,
    allow_nonpreferred_size: bool = False,
    extra: dict[str, Any] | None = None,
) -> None:
    if _is_devnull_path(log_path):
        return
    payload = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "provider": provider,
        "base_url": base_url,
        "command": command,
        "args": args,
        "allow_nonpreferred_size": allow_nonpreferred_size,
        "paths": _extract_output_args(args),
        "return_code": return_code,
        "attempts": attempts,
        "elapsed_seconds": round(elapsed_seconds, 3),
        "diagnostics": _run_diagnostics(args, return_code),
    }
    if extra:
        payload.update(extra)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote run log {log_path}", file=sys.stderr)


def _is_devnull_path(path: Path) -> bool:
    return str(path.expanduser()) == os.devnull


def _openai_client(python: Path, base_url: str, api_key: str, snippet: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["OPENAI_BASE_URL"] = base_url
    env["OPENAI_API_KEY"] = api_key
    return subprocess.run(
        [str(python), "-c", snippet],
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def _models_url(base_url: str) -> str:
    return base_url.rstrip("/") + "/models"


def _http_get_models(base_url: str, api_key: str) -> tuple[int, str]:
    req = urllib.request.Request(
        _models_url(base_url),
        headers={"Authorization": f"Bearer {api_key}"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")
    except urllib.error.URLError as exc:
        return 0, f"{exc.__class__.__name__}: {exc}"


def _extract_model_ids(body: str) -> list[str]:
    try:
        parsed = json.loads(body)
    except json.JSONDecodeError:
        return [body.strip()] if body.strip() else []
    if isinstance(parsed, dict):
        data = parsed.get("data")
        if isinstance(data, list):
            ids = []
            for item in data:
                if isinstance(item, dict) and isinstance(item.get("id"), str):
                    ids.append(item["id"])
                elif isinstance(item, str):
                    ids.append(item)
            return ids
        for key in ("models", "model"):
            value = parsed.get(key)
            if isinstance(value, list):
                return [str(item.get("id", item)) if isinstance(item, dict) else str(item) for item in value]
            if isinstance(value, str):
                return [value]
        return [json.dumps(parsed, ensure_ascii=False)]
    if isinstance(parsed, list):
        return [str(item.get("id", item)) if isinstance(item, dict) else str(item) for item in parsed]
    if isinstance(parsed, str):
        return [parsed]
    return [str(parsed)]


def _models(opts: dict[str, str | bool], rest: list[str]) -> int:
    contains = None
    idx = 0
    while idx < len(rest):
        if rest[idx] == "--contains" and idx + 1 < len(rest):
            contains = rest[idx + 1].lower()
            idx += 2
            continue
        raise SystemExit(f"Unknown models option: {rest[idx]}\n\n{_usage()}")

    config = Path(str(opts["config"])).expanduser()
    auth_file = Path(str(opts["auth_file"])).expanduser()
    provider_opt = str(opts["provider"]) if "provider" in opts else None
    base_override = str(opts["base_url"]) if "base_url" in opts else None
    base_url, _provider = _resolve_base_url(config, provider_opt, base_override)
    api_key = _resolve_api_key(auth_file)
    python = _resolve_python(str(opts["python"]) if "python" in opts else None)
    if not base_url or not api_key:
        raise SystemExit("Missing base_url or API key; run doctor first.")

    status, body = _http_get_models(base_url, api_key)
    if status == 0:
        print("models endpoint failed before reaching provider.", file=sys.stderr)
        print(body, file=sys.stderr)
        print(
            "network_hint=This is usually Codex sandbox network/DNS restriction; rerun with network approval.",
            file=sys.stderr,
        )
        return 1
    if status < 200 or status >= 300:
        print(f"models endpoint failed: HTTP {status}", file=sys.stderr)
        print(body, file=sys.stderr)
        return 1
    lines = _extract_model_ids(body)
    if contains:
        lines = [line for line in lines if contains in line.lower()]
    for line in lines:
        print(line)
    return 0


def _bootstrap(opts: dict[str, str | bool], rest: list[str]) -> int:
    venv_path = Path(".venv-imagegen")
    idx = 0
    while idx < len(rest):
        if rest[idx] == "--venv" and idx + 1 < len(rest):
            venv_path = Path(rest[idx + 1])
            idx += 2
            continue
        raise SystemExit(f"Unknown bootstrap option: {rest[idx]}\n\n{_usage()}")

    if not venv_path.exists():
        print(f"Creating venv {venv_path}")
        subprocess.check_call([sys.executable, "-m", "venv", str(venv_path)])
    python = venv_path / "bin/python"
    print(f"Installing/updating packages in {python}")
    return subprocess.call([str(python), "-m", "pip", "install", "-U", "openai", "pyyaml", "pillow"])


def _doctor(opts: dict[str, str | bool], rest: list[str]) -> int:
    test_models = False
    idx = 0
    while idx < len(rest):
        if rest[idx] == "--test-models":
            test_models = True
            idx += 1
            continue
        raise SystemExit(f"Unknown doctor option: {rest[idx]}\n\n{_usage()}")

    config = Path(str(opts["config"])).expanduser()
    auth_file = Path(str(opts["auth_file"])).expanduser()
    provider_opt = str(opts["provider"]) if "provider" in opts else None
    base_override = str(opts["base_url"]) if "base_url" in opts else None
    base_url, provider = _resolve_base_url(config, provider_opt, base_override)
    api_key = _resolve_api_key(auth_file)
    script = Path(str(opts["script"])).expanduser()
    python = _resolve_python(str(opts["python"]) if "python" in opts else None)

    print("sub2api-gpt-image doctor")
    print(f"provider: {provider}")
    print(f"config: {config} ({'found' if config.exists() else 'missing'})")
    print(f"base_url: {base_url or 'missing'}")
    print(f"auth_file: {auth_file} ({'found' if auth_file.exists() else 'missing'})")
    print(f"OPENAI_API_KEY: {'set/resolved' if api_key else 'missing'}")
    print(f"script: {script} ({'found' if script.exists() else 'missing'})")
    print(f"python: {python}")
    print(f"openai SDK: {'available' if _has_openai(python) else 'missing'}")
    ok = bool(base_url and api_key and script.exists() and _has_openai(python))
    if test_models and ok:
        print("models endpoint test: running")
        status, body = _http_get_models(str(base_url), str(api_key))
        if status == 0:
            print("models endpoint test: failed before reaching provider")
            print(body, file=sys.stderr)
            print(
                "network_hint=This is usually Codex sandbox network/DNS restriction; rerun with network approval.",
                file=sys.stderr,
            )
            ok = False
        elif 200 <= status < 300:
            model_count = len(_extract_model_ids(body))
            print(f"models endpoint test: ok (HTTP {status}, {model_count} entries)")
        else:
            print(f"models endpoint test: failed (HTTP {status})")
            sys.stderr.write(body)
            ok = False
    return 0 if ok else 1


def _responses_generate(
    *,
    provider: str,
    base_url: str,
    api_key: str,
    rest: list[str],
) -> int:
    args = _parse_responses_generate_args(rest)
    prompt = _read_prompt_arg(args["prompt"], args["prompt_file"])
    if not args["out"] and not args["dry_run"]:
        args["out"] = str(_default_output_path("responses-generate", prompt=prompt))

    image_tool: dict[str, Any] = {
        "type": "image_generation",
        "size": args["size"],
        "quality": args["quality"],
    }
    if args["send_image_model"]:
        image_tool["model"] = args["image_model"]
    if args["request_partial_images"]:
        image_tool["partial_images"] = args["partial_images"]

    request: dict[str, Any] = {
        "model": args["model"],
        "input": prompt,
        "stream": True,
        "tools": [image_tool],
    }
    if args["tool_choice"]:
        request["tool_choice"] = {"type": "image_generation"}

    if args["dry_run"]:
        preview_out = args["out"] or str(
            _default_output_path("responses-generate", prompt=prompt, create_dir=False)
        )
        preview = dict(request)
        preview["input"] = prompt
        preview["outputs"] = {
            "out": preview_out,
            "partial_prefix": args["partial_prefix"],
        }
        print(json.dumps(preview, ensure_ascii=False, indent=2))
        return 0

    try:
        from openai import OpenAI
    except ImportError:
        raise SystemExit("openai SDK not installed in the active Python environment.")

    print(f"provider={provider}", file=sys.stderr)
    print(f"base_url={base_url}", file=sys.stderr)
    print(f"model={args['model']}", file=sys.stderr)
    print(
        f"image_model={args['image_model'] if args['send_image_model'] else '<omitted>'}",
        file=sys.stderr,
    )
    print("endpoint=/responses stream=true tool=image_generation", file=sys.stderr)

    client = OpenAI(api_key=api_key, base_url=base_url, timeout=float(args["timeout"]))
    started = time.time()
    final_b64: str | None = None
    response_id: str | None = None
    event_counts: dict[str, int] = {}

    try:
        stream = client.responses.create(**request)
        for event in stream:
            event_type = getattr(event, "type", "unknown")
            event_counts[event_type] = event_counts.get(event_type, 0) + 1
            print(_elapsed_event(started, event_type), file=sys.stderr)

            data = _event_to_dict(event)
            _append_stream_debug_event(
                str(args["stream_debug_log"]) if args["stream_debug_log"] else None,
                started=started,
                event_type=event_type,
                event_index=event_counts[event_type],
                data=data,
            )
            event_response_id = _response_id_from_event(data)
            if event_response_id and event_response_id != response_id:
                response_id = event_response_id
                print(f"response_id={response_id}", file=sys.stderr)
            partial_b64 = data.get("partial_image_b64")
            if isinstance(partial_b64, str) and partial_b64:
                idx = data.get("partial_image_index", event_counts[event_type])
                partial_path = (
                    Path(f"{args['partial_prefix']}-{idx}.png")
                    if args["partial_prefix"]
                    else _partial_output_path(str(args["out"]), idx)
                )
                print(f"partial_image_seen index={idx} path={partial_path}", file=sys.stderr)
                _decode_write_b64(partial_path, partial_b64, force=bool(args["force"]))
            elif "partial_image" in event_type:
                print(
                    "partial_image_event_without_b64 keys="
                    + ",".join(sorted(str(key) for key in data.keys())),
                    file=sys.stderr,
                )

            if event_type == "response.output_item.done":
                item = data.get("item")
                if isinstance(item, dict) and item.get("type") == "image_generation_call":
                    result = item.get("result")
                    if isinstance(result, str) and result:
                        final_b64 = result
    except Exception as exc:
        print(f"stream failed: {exc.__class__.__name__}: {exc}", file=sys.stderr)
        _print_network_hint(exc)
        request_id = getattr(exc, "request_id", None)
        if request_id:
            print(f"request_id={request_id}", file=sys.stderr)
        print("event_counts=" + json.dumps(event_counts, ensure_ascii=False), file=sys.stderr)
        recovered_b64 = _retrieve_final_image_b64(
            client,
            response_id,
            timeout=float(args["timeout"]),
        )
        if recovered_b64:
            print("recover succeeded after stream failure", file=sys.stderr)
            out_path = Path(str(args["out"]))
            _decode_write_b64(out_path, recovered_b64, force=bool(args["force"]))
            return _postflight_output_size(out_path, str(args["size"]))
        if response_id:
            print(f"recover unavailable response_id={response_id}", file=sys.stderr)
        return 10 if _is_network_connection_error(exc) and not event_counts else 1

    elapsed = time.time() - started
    print(f"stream completed in {elapsed:.1f}s", file=sys.stderr)
    print("event_counts=" + json.dumps(event_counts, ensure_ascii=False), file=sys.stderr)

    if not final_b64:
        recovered_b64 = _retrieve_final_image_b64(
            client,
            response_id,
            timeout=float(args["timeout"]),
            poll_seconds=0,
        )
        if recovered_b64:
            print("recover succeeded after stream completed without final result", file=sys.stderr)
            final_b64 = recovered_b64
        else:
            print("No final image result found in streamed events.", file=sys.stderr)
            if response_id:
                print(f"recover unavailable response_id={response_id}", file=sys.stderr)
            return 2

    out_path = Path(str(args["out"]))
    _decode_write_b64(out_path, final_b64, force=bool(args["force"]))
    return _postflight_output_size(out_path, str(args["size"]))


def _responses_edit(
    *,
    provider: str,
    base_url: str,
    api_key: str,
    rest: list[str],
) -> int:
    args = _parse_responses_edit_args(rest)
    user_prompt = _read_prompt_arg(args["prompt"], args["prompt_file"])
    identity_manifest = _image_identity_manifest(
        [str(image) for image in args["images"]],
        [str(role) for role in args["image_roles"]],
    )
    prompt = _identity_binding_text(identity_manifest, user_prompt)
    if not args["out"] and not args["dry_run"]:
        args["out"] = str(_default_output_path("responses-edit", prompt=prompt))

    image_tool: dict[str, Any] = {
        "type": "image_generation",
        "action": "edit",
        "size": args["size"],
        "quality": args["quality"],
    }
    if args["send_image_model"]:
        image_tool["model"] = args["image_model"]
    if args["input_fidelity"]:
        image_tool["input_fidelity"] = args["input_fidelity"]
    if args["request_partial_images"]:
        image_tool["partial_images"] = args["partial_images"]

    input_preflight: list[dict[str, Any]] = []
    input_paths: list[Path] = []
    for raw_path in args["images"]:
        prepared_path, info = _prepare_input_image_for_responses(
            Path(raw_path).expanduser(),
            max_dim=int(args["input_max_dim"]),
        )
        input_paths.append(prepared_path)
        info["identity"] = identity_manifest[len(input_preflight)]
        input_preflight.append(info)

    mask_preflight: dict[str, Any] | None = None
    if args["mask"]:
        mask_path, mask_preflight = _prepare_mask_for_responses(
            Path(str(args["mask"])).expanduser(),
            input_paths[0],
            force=bool(args["force"]),
        )
        image_tool["input_image_mask"] = {"image_url": _image_data_url(mask_path)}

    content: list[dict[str, Any]] = [{"type": "input_text", "text": prompt}]
    for path in input_paths:
        content.append({"type": "input_image", "image_url": _image_data_url(path)})

    request: dict[str, Any] = {
        "model": args["model"],
        "input": [{"role": "user", "content": content}],
        "stream": True,
        "tools": [image_tool],
    }
    if args["reasoning_effort"]:
        request["reasoning"] = {"effort": args["reasoning_effort"]}
    if args["tool_choice"]:
        request["tool_choice"] = {"type": "image_generation"}

    if args["dry_run"]:
        preview_out = args["out"] or str(
            _default_output_path("responses-edit", prompt=prompt, create_dir=False)
        )
        preview = dict(request)
        preview["input"] = [
            {
                "role": "user",
                "content": [
                    {"type": "input_text", "text": prompt},
                    *[
                        {"type": "input_image", "image_url": f"<data-url:{path.name}>"}
                        for path in input_paths
                    ],
                ],
            }
        ]
        preview["input_preflight"] = input_preflight
        if mask_preflight:
            preview["mask_preflight"] = mask_preflight
            preview["tools"] = [
                {
                    **preview["tools"][0],
                    "input_image_mask": {
                        "image_url": f"<data-url:{Path(str(mask_preflight['used'])).name}>"
                    },
                }
            ]
        preview["image_identity_manifest"] = identity_manifest
        preview["outputs"] = {
            "out": preview_out,
            "partial_prefix": args["partial_prefix"],
        }
        print(json.dumps(preview, ensure_ascii=False, indent=2))
        return 0

    try:
        from openai import OpenAI
    except ImportError:
        raise SystemExit("openai SDK not installed in the active Python environment.")

    print(f"provider={provider}", file=sys.stderr)
    print(f"base_url={base_url}", file=sys.stderr)
    print(f"model={args['model']}", file=sys.stderr)
    print(
        f"image_model={args['image_model'] if args['send_image_model'] else '<omitted>'}",
        file=sys.stderr,
    )
    print(f"endpoint=/responses stream=true tool=image_generation action=edit images={len(args['images'])}", file=sys.stderr)
    for info in input_preflight:
        if info.get("action") == "resized":
            print(
                f"input resized: {info.get('source')} "
                f"{info.get('source_width')}x{info.get('source_height')} -> "
                f"{info.get('prepared_width')}x{info.get('prepared_height')} {info.get('used')}",
                file=sys.stderr,
            )
        else:
            print(
                f"input original: {info.get('source')} "
                f"{info.get('source_width')}x{info.get('source_height')}",
                file=sys.stderr,
            )
    if mask_preflight:
        print(
            f"mask {mask_preflight.get('action')}: {mask_preflight.get('source')} "
            f"-> {mask_preflight.get('used')} "
            f"target={mask_preflight.get('target_width')}x{mask_preflight.get('target_height')} "
            f"alpha={mask_preflight.get('alpha_min')}..{mask_preflight.get('alpha_max')}",
            file=sys.stderr,
        )

    client = OpenAI(api_key=api_key, base_url=base_url, timeout=float(args["timeout"]))
    started = time.time()
    final_b64: str | None = None
    response_id: str | None = None
    event_counts: dict[str, int] = {}

    try:
        stream = client.responses.create(**request)
        for event in stream:
            event_type = getattr(event, "type", "unknown")
            event_counts[event_type] = event_counts.get(event_type, 0) + 1
            print(_elapsed_event(started, event_type), file=sys.stderr)

            data = _event_to_dict(event)
            _append_stream_debug_event(
                str(args["stream_debug_log"]) if args["stream_debug_log"] else None,
                started=started,
                event_type=event_type,
                event_index=event_counts[event_type],
                data=data,
            )
            event_response_id = _response_id_from_event(data)
            if event_response_id and event_response_id != response_id:
                response_id = event_response_id
                print(f"response_id={response_id}", file=sys.stderr)
            partial_b64 = data.get("partial_image_b64")
            if isinstance(partial_b64, str) and partial_b64:
                idx = data.get("partial_image_index", event_counts[event_type])
                partial_path = (
                    Path(f"{args['partial_prefix']}-{idx}.png")
                    if args["partial_prefix"]
                    else _partial_output_path(str(args["out"]), idx)
                )
                print(f"partial_image_seen index={idx} path={partial_path}", file=sys.stderr)
                _decode_write_b64(partial_path, partial_b64, force=bool(args["force"]))
            elif "partial_image" in event_type:
                print(
                    "partial_image_event_without_b64 keys="
                    + ",".join(sorted(str(key) for key in data.keys())),
                    file=sys.stderr,
                )

            if event_type == "response.output_item.done":
                item = data.get("item")
                if isinstance(item, dict) and item.get("type") == "image_generation_call":
                    result = item.get("result")
                    if isinstance(result, str) and result:
                        final_b64 = result
    except Exception as exc:
        print(f"stream failed: {exc.__class__.__name__}: {exc}", file=sys.stderr)
        _print_network_hint(exc)
        request_id = getattr(exc, "request_id", None)
        if request_id:
            print(f"request_id={request_id}", file=sys.stderr)
        print("event_counts=" + json.dumps(event_counts, ensure_ascii=False), file=sys.stderr)
        recovered_b64 = _retrieve_final_image_b64(
            client,
            response_id,
            timeout=float(args["timeout"]),
        )
        if recovered_b64:
            print("recover succeeded after stream failure", file=sys.stderr)
            out_path = Path(str(args["out"]))
            _decode_write_b64(out_path, recovered_b64, force=bool(args["force"]))
            return _postflight_output_size(out_path, str(args["size"]))
        if response_id:
            print(f"recover unavailable response_id={response_id}", file=sys.stderr)
        return 10 if _is_network_connection_error(exc) and not event_counts else 1

    elapsed = time.time() - started
    print(f"stream completed in {elapsed:.1f}s", file=sys.stderr)
    print("event_counts=" + json.dumps(event_counts, ensure_ascii=False), file=sys.stderr)

    if not final_b64:
        recovered_b64 = _retrieve_final_image_b64(
            client,
            response_id,
            timeout=float(args["timeout"]),
            poll_seconds=0,
        )
        if recovered_b64:
            print("recover succeeded after stream completed without final result", file=sys.stderr)
            final_b64 = recovered_b64
        else:
            print("No final image result found in streamed events.", file=sys.stderr)
            if response_id:
                print(f"recover unavailable response_id={response_id}", file=sys.stderr)
            return 2

    out_path = Path(str(args["out"]))
    _decode_write_b64(out_path, final_b64, force=bool(args["force"]))
    return _postflight_output_size(out_path, str(args["size"]))


def _responses_recover(
    *,
    provider: str,
    base_url: str,
    api_key: str,
    rest: list[str],
) -> int:
    args = _parse_responses_recover_args(rest)
    try:
        from openai import OpenAI
    except ImportError:
        raise SystemExit("openai SDK not installed in the active Python environment.")

    print(f"provider={provider}", file=sys.stderr)
    print(f"base_url={base_url}", file=sys.stderr)
    print(f"endpoint=/responses retrieve response_id={args['response_id']}", file=sys.stderr)

    client = OpenAI(api_key=api_key, base_url=base_url, timeout=float(args["timeout"]))
    final_b64 = _retrieve_final_image_b64(
        client,
        str(args["response_id"]),
        timeout=float(args["timeout"]),
        poll_seconds=float(args["poll_seconds"]),
        poll_interval=float(args["poll_interval"]),
    )
    if not final_b64:
        print(f"No final image result found for response_id={args['response_id']}", file=sys.stderr)
        return 2
    _decode_write_b64(Path(str(args["out"])), final_b64, force=bool(args["force"]))
    return 0


def _variant_notes(count: int, explicit_notes: list[str]) -> list[str]:
    defaults = [
        "Variant 1: prioritize preserving the original layout and camera.",
        "Variant 2: prioritize making the requested edit clearer and more legible.",
        "Variant 3: prioritize preserving key object shapes and counts.",
        "Variant 4: prioritize balanced visual quality with restrained changes.",
    ]
    notes: list[str] = []
    for idx in range(count):
        if idx < len(explicit_notes):
            notes.append(explicit_notes[idx])
        elif idx < len(defaults):
            notes.append(defaults[idx])
        else:
            notes.append(f"Variant {idx + 1}: create a distinct but constraint-preserving composition.")
    return notes


def _replace_prompt_with_text(rest: list[str], prompt: str) -> list[str]:
    patched: list[str] = []
    idx = 0
    while idx < len(rest):
        item = rest[idx]
        if item in {"--prompt", "--prompt-file"}:
            idx += 2
            continue
        patched.append(item)
        idx += 1
    patched.extend(["--prompt", prompt])
    return patched


def _responses_edit_batch(
    *,
    opts: dict[str, str | bool],
    provider: str,
    base_url: str,
    api_key: str,
    rest: list[str],
) -> int:
    batch = _parse_responses_edit_batch_args(rest)
    edit_args = batch["edit_args"]
    base_prompt = _read_prompt_arg(edit_args["prompt"], edit_args["prompt_file"])
    count = int(batch["count"])
    concurrency = int(batch["concurrency"])
    notes = _variant_notes(count, [str(note) for note in batch["variant_notes"]])

    out_dir = (
        Path(str(batch["out_dir"])).expanduser()
        if batch["out_dir"]
        else _workspace_output_dir(subdir="responses-edit-batch")
    )
    log_dir = Path(str(batch["log_dir"])).expanduser() if batch["log_dir"] else out_dir / "logs"
    if not edit_args["dry_run"]:
        out_dir.mkdir(parents=True, exist_ok=True)
        log_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[dict[str, Any]] = []
    for idx, note in enumerate(notes, start=1):
        prompt = f"{base_prompt}\n\n批量变体要求：\n{note}"
        stem = _slugify(note, fallback=f"variant-{idx}", max_len=36)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        out_path = _unique_path(out_dir / f"{stamp}_responses-edit-batch_v{idx:02d}_{stem}.png")
        log_path = log_dir / f"{out_path.stem}.run.json"
        job_rest = _replace_prompt_with_text(list(batch["base_rest"]), prompt)
        job_rest.extend(["--out", str(out_path)])
        jobs.append(
            {
                "index": idx,
                "note": note,
                "out": str(out_path),
                "log": str(log_path),
                "rest": job_rest,
            }
        )

    if edit_args["dry_run"]:
        identity_manifest = _image_identity_manifest(
            [str(path) for path in edit_args["images"]],
            [str(role) for role in edit_args["image_roles"]],
        )
        input_preflight = [
            {
                **_prepare_input_image_for_responses(
                    Path(str(path)).expanduser(),
                    max_dim=int(edit_args["input_max_dim"]),
                )[1],
                "identity": identity_manifest[idx],
            }
            for idx, path in enumerate(edit_args["images"])
        ]
        preview = {
            "command": "responses-edit-batch",
            "count": count,
            "concurrency": concurrency,
            "out_dir": str(out_dir),
            "log_dir": str(log_dir),
            "image_identity_manifest": identity_manifest,
            "input_preflight": input_preflight,
            "jobs": [
                {
                    "index": job["index"],
                    "note": job["note"],
                    "out": job["out"],
                    "log": job["log"],
                }
                for job in jobs
            ],
        }
        print(json.dumps(preview, ensure_ascii=False, indent=2))
        return 0

    def run_job(job: dict[str, Any]) -> dict[str, Any]:
        started = time.time()
        argv = [
            sys.executable,
            str(Path(__file__)),
            "--confirmed",
            "--provider",
            provider,
            "--base-url",
            base_url,
            "--log",
            job["log"],
            "responses-edit",
            *job["rest"],
        ]
        env = os.environ.copy()
        env["OPENAI_API_KEY"] = api_key
        env["OPENAI_BASE_URL"] = base_url
        print(f"batch job {job['index']}/{count} started -> {job['out']}", file=sys.stderr)
        proc = subprocess.run(argv, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if proc.stdout:
            print(proc.stdout, end="")
        if proc.stderr:
            print(proc.stderr, end="", file=sys.stderr)
        return {
            "index": job["index"],
            "note": job["note"],
            "out": job["out"],
            "log": job["log"],
            "return_code": proc.returncode,
            "elapsed_seconds": round(time.time() - started, 3),
        }

    results: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as executor:
        futures = [executor.submit(run_job, job) for job in jobs]
        for future in concurrent.futures.as_completed(futures):
            results.append(future.result())

    results.sort(key=lambda item: int(item["index"]))
    summary_path = log_dir / f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}_responses-edit-batch.summary.json"
    summary = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "provider": provider,
        "base_url": base_url,
        "command": "responses-edit-batch",
        "count": count,
        "concurrency": concurrency,
        "out_dir": str(out_dir),
        "results": results,
    }
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote batch summary {summary_path}")
    for result in results:
        status = "ok" if result["return_code"] == 0 else f"failed:{result['return_code']}"
        print(f"variant {result['index']}: {status} {result['out']}")
    return 0 if all(result["return_code"] == 0 for result in results) else 1


def _remove_option(args: list[str], option: str) -> list[str]:
    patched: list[str] = []
    idx = 0
    while idx < len(args):
        if args[idx] == option:
            idx += 2
            continue
        patched.append(args[idx])
        idx += 1
    return patched


def _set_option(args: list[str], option: str, value: str) -> list[str]:
    patched = _remove_option(args, option)
    patched.extend([option, value])
    return patched


def _replace_prompt_quality(args: list[str], quality: str) -> list[str]:
    patched = list(args)
    for idx, item in enumerate(patched):
        if item == "--prompt" and idx + 1 < len(patched):
            text = patched[idx + 1]
            text = re.sub(r"quality\s+(low|medium|high)", f"quality {quality}", text, flags=re.IGNORECASE)
            text = re.sub(r"高质量模式", f"{quality} 模式", text)
            text = re.sub(r"中等质量模式", f"{quality} 模式", text)
            patched[idx + 1] = text
            break
    return patched


def _rerun_failed(
    *,
    provider: str,
    base_url: str,
    api_key: str,
    rest: list[str],
) -> int:
    args = _parse_rerun_failed_args(rest)
    summary_path = Path(str(args["summary"])).expanduser()
    summary = _read_json_file(summary_path)
    results = summary.get("results")
    if not isinstance(results, list):
        raise SystemExit(f"Summary has no results list: {summary_path}")
    failed = [item for item in results if isinstance(item, dict) and item.get("return_code") != 0]
    if not failed:
        print("No failed variants found.")
        return 0

    base_out_dir = (
        Path(str(args["out_dir"])).expanduser()
        if args["out_dir"]
        else Path(str(summary.get("out_dir") or summary_path.parent.parent)).expanduser() / "rerun-failed"
    )
    log_dir = base_out_dir / "logs"
    if not args["dry_run"]:
        base_out_dir.mkdir(parents=True, exist_ok=True)
        log_dir.mkdir(parents=True, exist_ok=True)

    jobs: list[dict[str, Any]] = []
    for item in failed:
        log_path = Path(str(item.get("log", ""))).expanduser()
        run_log = _read_json_file(log_path)
        original_args = run_log.get("args")
        if not isinstance(original_args, list):
            raise SystemExit(f"Run log has no args list: {log_path}")
        job_args = [str(value) for value in original_args]
        if args["quality"]:
            job_args = _set_option(job_args, "--quality", str(args["quality"]))
            job_args = _replace_prompt_quality(job_args, str(args["quality"]))
        old_out = Path(str(item.get("out", f"variant-{item.get('index', 'x')}.png"))).expanduser()
        out_path = _unique_path(base_out_dir / f"{old_out.stem}_rerun.png")
        new_log_path = log_dir / f"{out_path.stem}.run.json"
        job_args = _set_option(job_args, "--out", str(out_path))
        jobs.append(
            {
                "index": item.get("index"),
                "source_log": str(log_path),
                "out": str(out_path),
                "log": str(new_log_path),
                "args": job_args,
            }
        )

    if args["dry_run"]:
        print(json.dumps({"command": "rerun-failed", "jobs": jobs}, ensure_ascii=False, indent=2))
        return 0

    def run_job(job: dict[str, Any]) -> dict[str, Any]:
        started = time.time()
        argv = [
            sys.executable,
            str(Path(__file__)),
            "--confirmed",
            "--provider",
            provider,
            "--base-url",
            base_url,
            "--log",
            job["log"],
            "responses-edit",
            *job["args"],
        ]
        env = os.environ.copy()
        env["OPENAI_API_KEY"] = api_key
        env["OPENAI_BASE_URL"] = base_url
        print(f"rerun failed variant {job['index']} -> {job['out']}", file=sys.stderr)
        proc = subprocess.run(argv, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if proc.stdout:
            print(proc.stdout, end="")
        if proc.stderr:
            print(proc.stderr, end="", file=sys.stderr)
        return {
            "index": job["index"],
            "source_log": job["source_log"],
            "out": job["out"],
            "log": job["log"],
            "return_code": proc.returncode,
            "elapsed_seconds": round(time.time() - started, 3),
        }

    rerun_results: list[dict[str, Any]] = []
    concurrency = min(int(args["concurrency"]), len(jobs))
    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as executor:
        futures = [executor.submit(run_job, job) for job in jobs]
        for future in concurrent.futures.as_completed(futures):
            rerun_results.append(future.result())
    rerun_results.sort(key=lambda item: int(item["index"] or 0))

    rerun_summary_path = log_dir / f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}_rerun-failed.summary.json"
    rerun_summary = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source_summary": str(summary_path),
        "provider": provider,
        "base_url": base_url,
        "command": "rerun-failed",
        "concurrency": concurrency,
        "results": rerun_results,
    }
    rerun_summary_path.write_text(json.dumps(rerun_summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote rerun summary {rerun_summary_path}")
    for result in rerun_results:
        status = "ok" if result["return_code"] == 0 else f"failed:{result['return_code']}"
        print(f"variant {result['index']}: {status} {result['out']}")
    return 0 if all(result["return_code"] == 0 for result in rerun_results) else 1


def main(argv: list[str]) -> int:
    opts, command, rest = _split_wrapper_args(argv)
    _load_env_file(Path(str(opts["env_file"])).expanduser() if "env_file" in opts else None)
    if command == "configure":
        return _configure(rest)
    if command == "doctor":
        return _doctor(opts, rest)
    if command == "models":
        return _models(opts, rest)
    if command == "bootstrap":
        return _bootstrap(opts, rest)
    if command == "prepare-edit-inputs":
        return _prepare_edit_inputs(rest)
    if command == "create-mask":
        return _create_mask(rest)
    if command == "review-batch":
        return _review_batch(rest)
    _require_skill_config(command)

    config = Path(str(opts["config"])).expanduser()
    auth_file = Path(str(opts["auth_file"])).expanduser()
    provider_opt = str(opts["provider"]) if "provider" in opts else None
    base_override = str(opts["base_url"]) if "base_url" in opts else None
    base_url, provider = _resolve_base_url(config, provider_opt, base_override)
    api_key = _resolve_api_key(auth_file)
    script = Path(str(opts["script"])).expanduser()
    python = _resolve_python(str(opts["python"]) if "python" in opts else None)

    if not base_url:
        raise SystemExit("No OPENAI_BASE_URL resolved. Pass --base-url or configure ~/.codex/config.toml.")
    if not api_key:
        raise SystemExit("No OPENAI_API_KEY resolved. Export OPENAI_API_KEY or configure ~/.codex/auth.json.")
    if command in {"responses-generate", "responses-edit", "responses-edit-batch", "responses-recover", "rerun-failed"}:
        if (
            command in {"responses-generate", "responses-edit"}
            and os.environ.get("SUB2API_GPT_IMAGE_RESPONSES_INLINE") != "1"
        ):
            responses_args_preview = (
                _parse_responses_generate_args(rest)
                if command == "responses-generate"
                else _parse_responses_edit_args(rest)
            )
            run_rest = list(rest)
            if "--out" not in run_rest and "--dry-run" not in run_rest:
                prompt_preview = _read_prompt_arg(
                    responses_args_preview.get("prompt"),
                    responses_args_preview.get("prompt_file"),
                )
                run_rest.extend(["--out", str(_default_output_path(command, prompt=prompt_preview))])
            preview_rest = list(run_rest)
            if "--model" not in preview_rest:
                preview_rest.extend(["--model", str(responses_args_preview["model"])])
            if "--image-model" not in preview_rest and "--no-image-model" not in preview_rest:
                preview_rest.extend(["--image-model", str(responses_args_preview["image_model"])])
            if "--size" not in preview_rest:
                preview_rest.extend(["--size", str(responses_args_preview["size"])])
            if "--quality" not in preview_rest:
                preview_rest.extend(["--quality", str(responses_args_preview["quality"])])
            _require_run_confirmation(command, preview_rest, opts)
            _enforce_preferred_size(command, preview_rest, opts)

            env = os.environ.copy()
            env["OPENAI_API_KEY"] = api_key
            env["OPENAI_BASE_URL"] = base_url
            env["SUB2API_GPT_IMAGE_RESPONSES_INLINE"] = "1"

            child_argv = [str(python), str(Path(__file__))]
            for opt_name in ("provider", "base_url", "auth_file", "config", "env_file", "python", "script"):
                if opt_name in opts:
                    child_argv.extend([f"--{opt_name.replace('_', '-')}", str(opts[opt_name])])
            if opts.get("show_resolved"):
                child_argv.append("--show-resolved")
            child_argv.append("--confirmed")
            if opts.get("allow_nonpreferred_size"):
                child_argv.append("--allow-nonpreferred-size")
            if "log" not in opts:
                child_argv.extend(["--log", os.devnull])
            child_argv.extend([command, *run_rest])

            started = time.time()
            max_wait = float(str(opts["max_wait"])) if "max_wait" in opts else None
            heartbeat = max(0, int(str(opts.get("heartbeat", "60"))))
            retries = max(1, int(str(opts.get("retries", "1"))))
            retry_wait = max(0, int(str(opts.get("retry_wait", "120"))))
            attempts = 0
            return_code = 1
            transcript_path = (
                Path(str(opts["log"])).expanduser().with_suffix(".events.log")
                if "log" in opts and not _is_devnull_path(Path(str(opts["log"])))
                else None
            )
            for attempt in range(1, retries + 1):
                attempts = attempt
                if retries > 1:
                    print(f"Attempt {attempt}/{retries}", file=sys.stderr)
                return_code = _run_subprocess_with_heartbeat(
                    child_argv,
                    env=env,
                    heartbeat=heartbeat,
                    max_wait=max_wait,
                    transcript_path=transcript_path,
                )
                if return_code == 0 or attempt == retries:
                    break
                print(f"Command failed with exit code {return_code}; retrying in {retry_wait}s.", file=sys.stderr)
                time.sleep(retry_wait)
            if "log" in opts:
                _write_run_log(
                    log_path=Path(str(opts["log"])).expanduser(),
                    provider=provider,
                    base_url=base_url,
                    command=command,
                    args=run_rest,
                    return_code=return_code,
                    attempts=attempts,
                    elapsed_seconds=time.time() - started,
                    allow_nonpreferred_size=bool(opts.get("allow_nonpreferred_size")),
                    extra={"events_log": str(transcript_path)} if transcript_path else None,
                )
            return return_code

        if not _has_openai(Path(sys.executable)) and _has_openai(python):
            env = os.environ.copy()
            env["OPENAI_API_KEY"] = api_key
            env["OPENAI_BASE_URL"] = base_url
            return subprocess.call([str(python), str(Path(__file__)), *sys.argv[1:]], env=env)

        if command == "responses-recover":
            _require_run_confirmation(command, rest, opts)
            started = time.time()
            return_code = _responses_recover(
                provider=provider,
                base_url=base_url,
                api_key=api_key,
                rest=rest,
            )
            if "log" in opts:
                _write_run_log(
                    log_path=Path(str(opts["log"])).expanduser(),
                    provider=provider,
                    base_url=base_url,
                    command=command,
                    args=rest,
                    return_code=return_code,
                    attempts=1,
                    elapsed_seconds=time.time() - started,
                    allow_nonpreferred_size=bool(opts.get("allow_nonpreferred_size")),
                )
            return return_code

        if command == "rerun-failed":
            rerun_preview = _parse_rerun_failed_args(rest)
            _require_run_confirmation(command, rest, opts)
            started = time.time()
            return_code = _rerun_failed(
                provider=provider,
                base_url=base_url,
                api_key=api_key,
                rest=rest,
            )
            if "log" in opts:
                _write_run_log(
                    log_path=Path(str(opts["log"])).expanduser(),
                    provider=provider,
                    base_url=base_url,
                    command=command,
                    args=rest,
                    return_code=return_code,
                    attempts=1,
                    elapsed_seconds=time.time() - started,
                    allow_nonpreferred_size=bool(opts.get("allow_nonpreferred_size")),
                )
            return return_code

        if command == "responses-edit-batch":
            batch_preview = _parse_responses_edit_batch_args(rest)
            edit_preview = batch_preview["edit_args"]
            preview_rest = list(batch_preview["base_rest"])
            if "--model" not in preview_rest:
                preview_rest.extend(["--model", str(edit_preview["model"])])
            if "--image-model" not in preview_rest and "--no-image-model" not in preview_rest:
                preview_rest.extend(["--image-model", str(edit_preview["image_model"])])
            if "--size" not in preview_rest:
                preview_rest.extend(["--size", str(edit_preview["size"])])
            if "--quality" not in preview_rest:
                preview_rest.extend(["--quality", str(edit_preview["quality"])])
            preview_rest.extend(["--out-dir", str(batch_preview["out_dir"] or _workspace_output_dir(subdir="responses-edit-batch"))])
            _require_run_confirmation(command, preview_rest, opts)
            _enforce_preferred_size(command, preview_rest, opts)
            started = time.time()
            return_code = _responses_edit_batch(
                opts=opts,
                provider=provider,
                base_url=base_url,
                api_key=api_key,
                rest=rest,
            )
            if "log" in opts:
                _write_run_log(
                    log_path=Path(str(opts["log"])).expanduser(),
                    provider=provider,
                    base_url=base_url,
                    command=command,
                    args=rest,
                    return_code=return_code,
                    attempts=1,
                    elapsed_seconds=time.time() - started,
                    allow_nonpreferred_size=bool(opts.get("allow_nonpreferred_size")),
                )
            return return_code

        responses_args_preview = (
            _parse_responses_generate_args(rest)
            if command == "responses-generate"
            else _parse_responses_edit_args(rest)
        )
        run_rest = list(rest)
        if "--out" not in run_rest and "--dry-run" not in run_rest:
            prompt_preview = _read_prompt_arg(
                responses_args_preview.get("prompt"),
                responses_args_preview.get("prompt_file"),
            )
            run_rest.extend(["--out", str(_default_output_path(command, prompt=prompt_preview))])
        preview_rest = list(run_rest)
        if "--model" not in preview_rest:
            preview_rest.extend(["--model", str(responses_args_preview["model"])])
        if "--image-model" not in preview_rest and "--no-image-model" not in preview_rest:
            preview_rest.extend(["--image-model", str(responses_args_preview["image_model"])])
        if "--size" not in preview_rest:
            preview_rest.extend(["--size", str(responses_args_preview["size"])])
        if "--quality" not in preview_rest:
            preview_rest.extend(["--quality", str(responses_args_preview["quality"])])
        _require_run_confirmation(command, preview_rest, opts)
        _enforce_preferred_size(command, preview_rest, opts)

        started = time.time()
        retries = max(1, int(str(opts.get("retries", "1"))))
        retry_wait = max(0, int(str(opts.get("retry_wait", "120"))))
        attempts = 0
        return_code = 1
        for attempt in range(1, retries + 1):
            attempts = attempt
            if retries > 1:
                print(f"Attempt {attempt}/{retries}", file=sys.stderr)
            if command == "responses-generate":
                return_code = _responses_generate(
                    provider=provider,
                    base_url=base_url,
                    api_key=api_key,
                    rest=run_rest,
                )
            else:
                return_code = _responses_edit(
                    provider=provider,
                    base_url=base_url,
                    api_key=api_key,
                    rest=run_rest,
                )
            if return_code == 0 or attempt == retries:
                break
            print(f"Command failed with exit code {return_code}; retrying in {retry_wait}s.", file=sys.stderr)
            time.sleep(retry_wait)
        if "log" in opts:
            _write_run_log(
                log_path=Path(str(opts["log"])).expanduser(),
                provider=provider,
                base_url=base_url,
                command=command,
                args=run_rest,
                return_code=return_code,
                attempts=attempts,
                elapsed_seconds=time.time() - started,
                allow_nonpreferred_size=bool(opts.get("allow_nonpreferred_size")),
            )
        return return_code

    if not script.exists():
        raise SystemExit(f"Delegated image_gen.py not found: {script}")

    env = os.environ.copy()
    env["OPENAI_API_KEY"] = api_key
    env["OPENAI_BASE_URL"] = base_url
    rest = _apply_image_defaults(command, rest)
    rest = _apply_output_defaults(command, rest)
    _require_run_confirmation(command, rest, opts)
    _enforce_preferred_size(command, rest, opts)

    if opts.get("show_resolved"):
        print(f"provider={provider}", file=sys.stderr)
        print(f"OPENAI_BASE_URL={base_url}", file=sys.stderr)
        print(f"python={python}", file=sys.stderr)
        print(f"script={script}", file=sys.stderr)

    retries = max(1, int(str(opts.get("retries", "1"))))
    retry_wait = max(0, int(str(opts.get("retry_wait", "120"))))
    heartbeat = max(0, int(str(opts.get("heartbeat", "60"))))
    max_wait = float(str(opts["max_wait"])) if "max_wait" in opts else None
    attempts = 0
    return_code = 1
    started = time.time()
    for attempt in range(1, retries + 1):
        attempts = attempt
        if retries > 1:
            print(f"Attempt {attempt}/{retries}", file=sys.stderr)
        return_code = _run_subprocess_with_heartbeat(
            [str(python), str(script), command, *rest],
            env=env,
            heartbeat=heartbeat,
            max_wait=max_wait,
        )
        return_code = _postflight_delegated_output_size(command, rest, return_code)
        if return_code == 0 or attempt == retries:
            break
        print(f"Command failed with exit code {return_code}; retrying in {retry_wait}s.", file=sys.stderr)
        time.sleep(retry_wait)
    if "log" in opts:
        _write_run_log(
            log_path=Path(str(opts["log"])).expanduser(),
            provider=provider,
            base_url=base_url,
            command=command,
            args=rest,
            return_code=return_code,
            attempts=attempts,
            elapsed_seconds=time.time() - started,
            allow_nonpreferred_size=bool(opts.get("allow_nonpreferred_size")),
        )
    return return_code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
