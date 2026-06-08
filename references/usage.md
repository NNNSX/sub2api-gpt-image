# Codeyizhan Image Usage

## First-Time Configuration

Before the first generation or edit, choose and save non-secret defaults:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py configure --show
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py configure --defaults
```

The saved file is `skills/codeyizhan-image/config.json`. It stores only
generation preferences, never API keys.

Recommended defaults:

- `quality=medium`: best current stability/detail balance for this provider.
- `size=1024x1024`: 1:1 square, stable for first drafts and assets.
- `image_model=gpt-image-2`: default `/images` model for generate/edit.
- `responses_model=gpt-5.5`: model used to drive `/responses` image generation.
- `retries=1`: one attempt by default; ask the user before retrying.
- `max_wait=600`: stop a single synchronous edit attempt after 10 minutes.
- `heartbeat=60`: print still-running status every 60 seconds.
- `output_dir=outputs/codeyizhan-image`: default workspace folder for generated outputs.

Customize defaults:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py configure \
  --quality medium \
  --size 1024x1024 \
  --image-model gpt-image-2 \
  --responses-model gpt-5.5 \
  --retries 1 \
  --max-wait 600 \
  --output-dir outputs/codeyizhan-image
```

Single-command options such as `--quality low` or `--size 1536x864` override
saved defaults for that run only.

## Default Output Location

If `--out` is omitted, image generation/edit commands automatically write a
timestamped PNG under the current workspace:

```text
outputs/codeyizhan-image/
```

Prepared reference copies default to:

```text
outputs/codeyizhan-image/prepared-inputs/
```

Batch outputs default to:

```text
outputs/codeyizhan-image/batch/
```

Explicit `--out` or `--out-dir` always takes precedence. Change the saved
default directory with:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py configure \
  --output-dir outputs/my-image-project
```

## Pre-Run Confirmation

By default, real generation/edit commands show the current core parameters and
stop before calling the provider. The user must choose:

- `yes`: use these parameters. Rerun the same command with wrapper option
  `--confirmed`.
- `another`: ask the user which parameters to change, such as `quality=medium`,
  `size=1536x864`, `max_wait=900`, or a different model. Then rerun with those
  overrides and `--confirmed`.
- `no`: cancel the generation/edit.
- `auto`: save auto mode so Codex decides parameters in future runs:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py configure --confirm-mode auto
```

To restore confirmations:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py configure --confirm-mode ask
```

Example after the user chooses `yes`:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py \
  --confirmed \
  responses-generate --prompt-file prompt.md --out output.png
```

## Diagnostics

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py doctor
```

This checks, without printing secrets:

- selected Codex provider
- provider `base_url`
- API key presence
- delegated `image_gen.py`
- Python environment and OpenAI SDK

Run a lightweight provider API test without generating an image:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py doctor --test-models
```

List provider models:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py models
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py models --contains image
```

Some compatible providers block model listing and return HTTP 403 even when
image generation works. Treat a model-listing failure as diagnostic context,
not as proof that generation/editing is broken.

## Network And Sandbox Notes

If a run fails with `APIConnectionError`, `ConnectError`, or
`nodename nor servname provided`, the request likely failed before reaching the
provider. In Codex this is usually sandbox network/DNS restriction, not a model
or prompt problem.

Fix: rerun the same command with network approval/escalation. After the request
reaches the backend, you should see events like:

```text
response.image_generation_call.in_progress
response.image_generation_call.generating
keepalive
```

## Bootstrap

Create or update a local Python environment:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py bootstrap --venv .venv-imagegen
```

## Generate

Preferred for long-running text-to-image jobs on this provider:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py responses-generate \
  --prompt "A realistic city-edge technical visualization" \
  --model gpt-5.5 \
  --size 1024x1024 \
  --quality low
```

Legacy `/images/generations` path:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py generate \
  --prompt "A realistic city-edge technical visualization" \
  --model gpt-image-2 \
  --size 1536x864 \
  --quality high \
  --output-format png \
  --out outputs/example.png
```

## Responses Streaming Generate

Use this path when the synchronous `/images/generations` endpoint is
too slow or hits provider gateway timeouts. It calls `/responses` with the
`image_generation` tool and `stream=true`, so keepalive and image-generation
events can arrive while the backend is still working.

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py responses-generate \
  --prompt "A small blue circle on a plain white background, no text" \
  --model gpt-5.5 \
  --size 1024x1024 \
  --quality low \
  --out outputs/diagnostic-circle.png \
  --force
```

Known-good behavior to look for:

- `/responses` emitted `response.image_generation_call.in_progress`.
- `/responses` emitted `response.image_generation_call.generating`.
- The stream kept the connection alive with `keepalive` events.
- Final image data arrived in `response.output_item.done` as an
  `image_generation_call.result` base64 payload.

Observed stability behavior:

- `responses-generate`, `1024x1024`, `quality=low` completed through
  `/responses` streaming in about 93 seconds.
- Output was a valid 1024x1024 PNG written under
  `outputs/codeyizhan-image/`.
- A non-secret run log can be written with `--log <path>`.

`partial_images` is off by default because it has caused provider-side stream
errors in this environment. Use `--with-partial-images` only when you explicitly
need partial image files.

Save non-secret run metadata:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py \
  --log output.run.json \
  responses-generate --prompt-file prompt.md --out output.png
```

## Edit One Image

Preferred provider path when backend logs should show `/responses`:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py responses-edit \
  --image input.png \
  --prompt-file prompt.md \
  --size 1024x1024 \
  --quality high
```

Known-good `/responses` edit diagnostic from 2026-06-08:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py \
  --confirmed \
  --log outputs/responses-edit.run.json \
  responses-edit \
  --image input.png \
  --prompt "Edit this image minimally: keep the white background and blue circle, add a small red square in the lower right corner. No text." \
  --size 1024x1024 \
  --quality low \
  --out outputs/responses-edit.png \
  --force
```

This completed successfully in about 83 seconds. Do not force `tool_choice` for
`responses-edit` by default; the provider succeeded when tool choice was left to
the model.

Observed stability behavior:

- `responses-edit`, one 1024x1024 PNG input, `quality=low` completed through
  `/responses` streaming in about 74 seconds.
- The stream emitted image-generation progress, keepalive events, a partial
  image event, and `response.completed`.
- Output was a valid 1024x1024 PNG written under
  `outputs/codeyizhan-image/`.
- A non-secret run log can be written with `--log <path>`.

Experimental options:

```bash
--input-fidelity high
--reasoning-effort high
```

These mimic parts of richer Responses workflows, but on the current provider
they have caused gateway failures before image-generation stream events. Keep
them off by default. For complex project edits, first
reduce input image size, shorten prompts, and use `quality low` or `medium`;
raise quality only after a successful low-cost pass.

## Edit Multiple Variants

Use `responses-edit-batch` when you want several alternatives from the same
reference images and prompt. It launches multiple `/responses` edit jobs with
independent output paths and logs.

For ordinary edits, `--concurrency 3` or `4` can be reasonable. For complex
16:9 high-quality edits, start with `--concurrency 2` to reduce provider
queueing and gateway failures.

Observed complex batch behavior:

- `1536x864`, `quality=high`, `count=4`, `concurrency=2`: 2/4 successful.
- `1536x864`, `quality=medium`, `count=4`, `concurrency=2`: 4/4 successful.

Practical default for complex multi-output edits:

```bash
--size 1536x864 --quality medium --count 4 --concurrency 2
```

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py responses-edit-batch \
  --image outputs/codeyizhan-image/prepared-inputs/current_max1024_q82.jpg \
  --image outputs/codeyizhan-image/prepared-inputs/layout_max1024_q82.jpg \
  --prompt-file outputs/codeyizhan-image/prompts/complex_prompt.md \
  --size 1536x864 \
  --quality medium \
  --count 4 \
  --concurrency 2
```

Optional per-variant hints:

```bash
--variant-note "prioritize clearer ground warning line" \
--variant-note "prioritize stronger sector boundary glow"
```

Outputs default to:

```text
outputs/codeyizhan-image/responses-edit-batch/
outputs/codeyizhan-image/responses-edit-batch/logs/
```

Dry-run preview:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py responses-edit-batch \
  --image input.png \
  --prompt-file prompt.md \
  --count 4 \
  --concurrency 2 \
  --dry-run
```

Review a batch summary mechanically:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py review-batch \
  outputs/codeyizhan-image/responses-edit-batch/logs/<summary>.json
```

This writes `<summary>.review.json` and scores only mechanical properties:
return code, file presence, PNG readability, file size, and aspect ratio. It
does not replace manual content review for the requested visual constraints.

Rerun only failed variants:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py rerun-failed \
  outputs/codeyizhan-image/responses-edit-batch/logs/<summary>.json \
  --concurrency 1
```

Optionally lower failed variants to medium:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py rerun-failed \
  outputs/codeyizhan-image/responses-edit-batch/logs/<summary>.json \
  --quality medium \
  --concurrency 1
```

## Prepare Complex Edit Inputs

The official fallback workflow is strict about input handling: inspect local
files, normalize arguments, avoid hidden one-off callers, and keep prepared
assets separate from final project outputs. Use `prepare-edit-inputs` before
complex reference edits when large images or high quality are failing.

This command does not change image content. It creates transport-friendly
reference copies for API input and records dimensions, pixels, and byte size:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py prepare-edit-inputs \
  --image current-effect.png \
  --image layout-reference.png \
  --out-dir outputs/codeyizhan-image/prepared-inputs \
  --max-dim 1024 \
  --format jpg \
  --jpeg-quality 82 \
  --force
```

Recommended first complex-edit pass after preparation:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py responses-edit \
  --image outputs/codeyizhan-image/prepared-inputs/current-effect_max1024_q82.jpg \
  --image outputs/codeyizhan-image/prepared-inputs/layout-reference_max1024_q82.jpg \
  --prompt-file prompt.md \
  --size 1024x1024 \
  --quality medium
```

Only move to `quality=high`, `1536x864`, `input_fidelity`, or
`reasoning_effort` after a stable medium pass. In prior tests, prepared 1024px
JPG references with medium quality worked, while original-size references and
high-quality complex edits were unstable on this provider.

Legacy `/images/edits` path:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py edit \
  --image input.png \
  --prompt-file prompt.md \
  --model gpt-image-2 \
  --size 1536x864 \
  --quality high \
  --output-format png \
  --out output.png \
  --log output.run.json
```

Default edit policy: one attempt, a 10 minute max wait, and heartbeat status
every 60 seconds. If the attempt fails or times out, stop and let the user
decide whether to continue.

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py \
  --heartbeat 60 \
  --max-wait 600 \
  --log output.run.json \
  edit --image input.png --prompt-file prompt.md \
  --model gpt-image-2 --size 1024x1024 --quality low \
  --output-format png --out output.png
```

Only retry when the user explicitly asks to continue after a failure:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py \
  --heartbeat 60 \
  --max-wait 600 \
  --retries 2 \
  --retry-wait 300 \
  --log retry.run.json \
  edit --image input.png --prompt-file prompt.md \
  --model gpt-image-2 --size 1024x1024 --quality low \
  --output-format png --out output.png
```

Known-good edit diagnostic shape:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py \
  --heartbeat 60 \
  --max-wait 600 \
  --log outputs/images-edit.run.json \
  edit \
  --image input.png \
  --prompt "Edit this image minimally: keep the white background and blue circle, add a small red square in the lower right corner. No text." \
  --model gpt-image-2 \
  --size 1024x1024 \
  --quality low \
  --output-format png \
  --out outputs/images-edit.png \
  --force
```

This completed successfully in about 239 seconds. `/images/edits` is a long
synchronous call and may show no output while waiting.

After a timeout or provider failure, inspect the run log and ask the user before
running another attempt. Do not automatically retry edits by default:

```bash
sed -n '1,220p' output.run.json
```

## Edit With Multiple Reference Images

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py edit \
  --image current-effect.png \
  --image layout-reference.png \
  --image geometry-sketch.png \
  --prompt-file prompt.md \
  --size 1536x864 \
  --quality high \
  --out output.png
```

In the prompt, label each input image by role.

## Batch Generate

Create JSONL:

```jsonl
{"prompt":"Frame 1 prompt","size":"1024x1024","quality":"medium","out":"frame_01.png"}
{"prompt":"Frame 2 prompt","size":"1024x1024","quality":"medium","out":"frame_02.png"}
```

Run:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py generate-batch \
  --input prompts.jsonl \
  --out-dir output/batch \
  --concurrency 3
```

## Dry Run

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py edit \
  --image input.png \
  --prompt-file prompt.md \
  --out output.png \
  --dry-run
```

Responses streaming dry run:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py responses-generate \
  --prompt "A small blue circle" \
  --out outputs/example.png \
  --dry-run
```

## Provider Overrides

The wrapper normally reads `~/.codex/config.toml` and `~/.codex/auth.json`.

Override provider:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py --provider MyOpenAI doctor
```

Override base URL for one command:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py \
  --base-url https://api.codeyizhan.com \
  edit --image input.png --prompt-file prompt.md --out output.png
```

Use a private env file for one command:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py \
  --env-file /path/to/private.env \
  doctor
```

## Dependency Notes

The delegated ImageGen CLI needs Python package `openai`. Prefer a project-local venv:

```bash
python3 -m venv .venv-imagegen
.venv-imagegen/bin/python -m pip install openai
```

The wrapper auto-selects `.venv-imagegen/bin/python` when it exists and has `openai` installed.
