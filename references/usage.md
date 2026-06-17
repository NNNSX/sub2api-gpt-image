# Sub2API GPT Image Usage

## First-Time Configuration

Before the first generation or edit, choose and save non-secret defaults:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py configure --show
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py configure --defaults
```

The saved file is `skills/sub2api-gpt-image/config.json`. It stores only
generation preferences, never API keys.

Recommended defaults:

- `quality=medium`: best current stability/detail balance for this provider.
- `size=1024x1024`: 1:1 square, stable for first drafts, assets, and diagnostics.
- `image_model=gpt-image-2`: default GPT Image model for `/images` generate/edit
  and the Responses `image_generation` tool.
- `responses_model=gpt-5.5`: main model used to drive `/responses` image
  generation/editing.
- `retries=1`: one attempt by default; ask the user before retrying.
- `max_wait=600`: stop a single synchronous edit attempt after 10 minutes.
- `heartbeat=60`: print still-running status every 60 seconds.
- `output_dir=outputs/sub2api-gpt-image`: default workspace folder for generated outputs.

Customize defaults:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py configure \
  --quality medium \
  --size 1024x1024 \
  --image-model gpt-image-2 \
  --responses-model gpt-5.5 \
  --retries 1 \
  --max-wait 600 \
  --output-dir outputs/sub2api-gpt-image
```

Single-command options such as `--quality low` or `--size 2048x1152` override
saved defaults for that run only.

## Default Output Location

If `--out` is omitted, image generation/edit commands automatically write a
timestamped PNG under the current workspace:

```text
outputs/sub2api-gpt-image/
```

Prepared reference copies default to:

```text
outputs/sub2api-gpt-image/prepared-inputs/
```

Batch outputs default to:

```text
outputs/sub2api-gpt-image/batch/
```

Explicit `--out` or `--out-dir` always takes precedence. Change the saved
default directory with:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py configure \
  --output-dir outputs/my-image-project
```

## Pre-Run Confirmation

When `confirm_mode=ask`, real generation/edit commands show the current core
parameters and stop before calling the provider. The user must choose:

- `yes`: use these parameters. Rerun the same command with wrapper option
  `--confirmed`.
- `another`: ask the user which parameters to change, such as `quality=medium`,
  `size=2048x1152`, `max_wait=900`, or a different model. Then rerun with those
  overrides and `--confirmed`.
- `no`: cancel the generation/edit.
- `auto`: save auto mode so Codex decides parameters in future runs:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py configure --confirm-mode auto
```

To restore confirmations:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py configure --confirm-mode ask
```

Example after the user chooses `yes`:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py \
  --confirmed \
  responses-generate --prompt-file prompt.md --out output.png
```

For Responses commands, `--model` and `--image-model` are different controls:
`--model` selects the main Responses model, while `--image-model` is placed
inside the `image_generation` tool. Keep both visible in dry-runs and run logs
when diagnosing output-size, quality, or model-behavior issues.

For real provider calls, provider-valid but non-preferred standard-ratio sizes
are blocked by default. Use wrapper option `--allow-nonpreferred-size` only
after the user explicitly accepts the closest preferred-size recommendation
and still wants that exact non-preferred size, or for a bounded diagnostic.

## Diagnostics

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py doctor
```

This checks, without printing secrets:

- selected Codex provider
- provider `base_url`
- API key presence
- delegated `image_gen.py`
- Python environment and OpenAI SDK

Run a lightweight provider API test without generating an image:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py doctor --test-models
```

List provider models:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py models
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py models --contains image
```

Some compatible providers block model listing and return HTTP 403 even when
image generation works. Treat a model-listing failure as diagnostic context,
not as proof that generation/editing is broken.

## Relay Compatibility Triage

OpenAI-compatible relays do not always expose identical image behavior. Before
large or fragile work on a new relay, verify only the needed capabilities:

- `doctor`: confirms selected provider, base URL, key presence, SDK, and local
  wrapper state without exposing secrets.
- `models`: useful when it works, but optional; a disabled model list is not a
  generation failure.
- `responses-generate`: tests `/responses` image generation and stream events.
- `responses-edit`: tests `/responses` image editing, reference upload, masks,
  and output-size postflight.
- `generate` or `edit`: tests the delegated `/images` path when Responses is
  unsupported or unstable.

Suggested minimum test order:

1. `doctor`
2. one `1024x1024` low/medium quality generation on the intended endpoint
3. one single-image edit if editing is needed
4. one mask edit only if masks are needed
5. one multi-image edit only if reference binding is needed

If a relay accepts a request but returns a different size, quality, format, or
stream shape, record the actual behavior and classify it as compatibility drift.
Do not hide this with local resizing or prompt changes unless the user asks for
a separate post-processing output.

If size is repeatedly ignored or mapped to an unexpected bucket, mirror the
requested output settings inside the prompt as an additional steering signal.
This does not replace `--size`; use both. A compact block is enough:

```text
Output parameters:
size: 1024x1024
width: 1024
height: 1024
aspect_ratio: 1:1
quality: high
output_format: png

Compose the image for this exact square canvas. Do not create a wide image.
```

Prompt-level parameters can influence the returned aspect/bucket on some relays,
but they are not an exact pixel contract. Always postflight the actual PNG
dimensions and report mismatches.

Endpoint fallback rules:

- If `/responses` fails before stream events, check sandbox/network/auth/base URL
  first. Then test whether `/images` works.
- If `/responses` streams but never yields a final image, reduce size and
  references, disable reasoning, or try `/images` after telling the user.
- If `/images` rejects a parameter but `/responses` works, stay on Responses and
  avoid Image API-specific assumptions.
- If one feature fails, test features independently before combining them:
  generation, single-image edit, mask, multi-image input, size, quality, and
  output format.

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
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py bootstrap --venv .venv-imagegen
```

## Generate

Preferred for long-running text-to-image jobs on this provider:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py responses-generate \
  --prompt "A realistic city-edge technical visualization" \
  --model gpt-5.5 \
  --size 1024x1024 \
  --quality low
```

Legacy `/images/generations` path:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py generate \
  --prompt "A realistic city-edge technical visualization" \
  --model gpt-image-2 \
  --size 2048x1152 \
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
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py responses-generate \
  --prompt "A small blue circle on a plain white background, no text" \
  --model gpt-5.5 \
  --size 1024x1024 \
  --quality low \
  --out outputs/diagnostic-circle.png \
  --force
```

Behavior to look for:

- `/responses` emitted `response.image_generation_call.in_progress`.
- `/responses` emitted `response.image_generation_call.generating`.
- The stream kept the connection alive with `keepalive` events.
- Final image data arrived in `response.output_item.done` as an
  `image_generation_call.result` base64 payload.

`partial_images` is off by default because it has caused provider-side stream
errors in this environment and can duplicate the final image on some providers.
The wrapper only writes `partial_image` payloads when `--with-partial-images` is
explicitly set. Use it only when you need intermediate preview files.

Save non-secret run metadata:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py \
  --log output.run.json \
  responses-generate --prompt-file prompt.md --out output.png
```

## Edit One Image

Preferred provider path when backend logs should show `/responses`:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py responses-edit \
  --image input.png \
  --prompt-file prompt.md \
  --image-model gpt-image-2 \
  --size 1024x1024 \
  --quality high
```

Minimal `/responses` edit diagnostic:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py \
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

Do not force `tool_choice` for `responses-edit` by default; let the model choose
the image generation tool unless a provider-specific diagnostic proves otherwise.

## Masked Responses Edit

Use a mask when the requested change is local and the edit boundary is clear.
The first `--image` is the mask target. The mask must be an RGBA PNG matching
the actual uploaded target dimensions. Transparent mask pixels are editable;
opaque pixels preserve the source image.

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py responses-edit \
  --image input.png --image-role "Image 1 / edit target / mask target" \
  --mask mask.png \
  --prompt-file prompt.md \
  --size 1024x1024 \
  --quality medium \
  --dry-run
```

The dry-run output should show:

- `tools[0].input_image_mask.image_url`
- `mask_preflight.action`: `original`, `converted`, or `resized`
- `mask_preflight.target_width` and `target_height` matching the first uploaded
  input image
- `alpha_min` below `255`, proving there is an editable transparent area

For simple planning regions, create an API-compliant mask locally:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py create-mask \
  --image input.png \
  --shape rect \
  --box 120,180,520,460 \
  --feather 8 \
  --expand 6 \
  --out mask.png \
  --force
```

Other supported shapes:

```bash
--shape ellipse --box X1,Y1,X2,Y2
--shape polygon --points "X,Y;X,Y;X,Y"
```

Use `create-mask` for deterministic region masks or to convert a confirmed
planning artifact into the required alpha semantics. If a desired mask depends
on object understanding, first create or inspect a visual planning artifact in
the appropriate isolated workflow, then convert/refine it locally before the
provider call.

## Bind Multiple Input Image Identities

`responses-edit` sends images to the Responses API as ordered `input_image`
content items. The API does not provide a hidden per-image role field to the
model, so the wrapper injects a text identity manifest before the edit prompt.
Use `--image-role` immediately after each `--image` when more than one input is
used:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py responses-edit \
  --image base.png --image-role "Image 1 / edit target / layout source" \
  --image object.png --image-role "Image 2 / object shape reference only" \
  --image style.png --image-role "Image 3 / style reference only" \
  --prompt-file prompt.md
```

The wrapper prepends text like:

```text
Input image identity binding:
- Image 1: Image 1 / edit target / layout source; source path: base.png
- Image 2: Image 2 / object shape reference only; source path: object.png
```

This is a prompt-level binding, not guaranteed API metadata. For fragile tasks,
keep reference count low, make roles mutually exclusive, and repeat in the
prompt what each image controls and what it must not control. Use `--dry-run` to
inspect `image_identity_manifest` before a real provider call.

Optional complexity controls:

- Omit `--input-fidelity` for `gpt-image-2` unless official docs or provider
  behavior changes.
- Use `--reasoning-effort medium` only for complex edits that justify extra
  planning and timeout risk.
- Do not use `--reasoning-effort high` unless the user explicitly asks for it
  and accepts provider/gateway risk.

For complex edits, first reduce reference count, shorten prompts, choose a
smaller official output size, and use `quality low` or `medium`; raise quality
only after a successful low-cost pass. Downscale input copies only when
transport/provider load is the likely issue or the pass is diagnostic.

## Edit Multiple Variants

Use `responses-edit-batch` when you want several alternatives from the same
reference images and prompt. It launches multiple `/responses` edit jobs with
independent output paths and logs.

Batch edits inherit the same `--image-role` bindings as single `responses-edit`
runs. Check the batch dry-run `image_identity_manifest` when multiple reference
images are used.

For ordinary edits, `--concurrency 3` or `4` can be reasonable. For complex
16:9 high-quality edits, start with `--concurrency 2` to reduce provider
queueing and gateway failures.

Practical default for complex multi-output edits:

```bash
--size 2048x1152 --quality medium --count 4 --concurrency 2
```

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py responses-edit-batch \
  --image outputs/sub2api-gpt-image/prepared-inputs/current_q82.jpg \
  --image outputs/sub2api-gpt-image/prepared-inputs/layout_q82.jpg \
  --prompt-file outputs/sub2api-gpt-image/prompts/complex_prompt.md \
  --size 2048x1152 \
  --quality medium \
  --count 4 \
  --concurrency 2
```

Optional per-variant hints:

```bash
--variant-note "prioritize preserving the original layout" \
--variant-note "prioritize stronger separation between the edited elements"
```

Outputs default to:

```text
outputs/sub2api-gpt-image/responses-edit-batch/
outputs/sub2api-gpt-image/responses-edit-batch/logs/
```

Dry-run preview:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py responses-edit-batch \
  --image input.png \
  --prompt-file prompt.md \
  --count 4 \
  --concurrency 2 \
  --dry-run
```

Review a batch summary mechanically:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py review-batch \
  outputs/sub2api-gpt-image/responses-edit-batch/logs/<summary>.json
```

This writes `<summary>.review.json` and scores only mechanical properties:
return code, file presence, PNG readability, file size, and aspect ratio. It
does not replace manual content review for the requested visual constraints.

Rerun only failed variants:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py rerun-failed \
  outputs/sub2api-gpt-image/responses-edit-batch/logs/<summary>.json \
  --concurrency 1
```

Optionally lower failed variants to medium:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py rerun-failed \
  outputs/sub2api-gpt-image/responses-edit-batch/logs/<summary>.json \
  --quality medium \
  --concurrency 1
```

## Responses Edit Input Size Guard

`responses-edit` and `responses-edit-batch` inspect each input image before
upload. The default long-edge guard is `2048px`, matching the official
high-detail input processing box. Images at or below the guard are sent from the
original file unchanged. Images above the guard are resized into transport
copies under:

```text
outputs/sub2api-gpt-image/prepared-inputs/auto/
```

Override the guard for one run:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py responses-edit \
  --image input.png \
  --prompt-file prompt.md \
  --input-max-dim 2048 \
  --size 2048x1152 \
  --quality medium
```

Dry runs include `input_preflight`, showing whether each input will be sent as
`original` or `resized`.

When `--mask` is used, the wrapper prepares the mask after input preflight so
the mask matches the actual first image sent to the provider. If the first input
is auto-resized for transport, the mask is resized with nearest-neighbor alpha
sampling and written under `prepared-inputs/auto/`.

## Prepare Edit Inputs

Use `prepare-edit-inputs` when you want explicit prepared copies before a run,
or when diagnostics/provider instability/cost control requires smaller inputs.
Normal `responses-edit` already applies the default input-size guard
automatically, so this command is no longer required just to satisfy the
standard input limit.

This command does not change image content. It creates transport-friendly
reference copies for API input and records dimensions, pixels, and byte size:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py prepare-edit-inputs \
  --image current-effect.png \
  --image layout-reference.png \
  --out-dir outputs/sub2api-gpt-image/prepared-inputs \
  --max-dim 1024 \
  --format jpg \
  --jpeg-quality 82 \
  --force
```

Diagnostic edit pass after preparation:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py responses-edit \
  --image outputs/sub2api-gpt-image/prepared-inputs/current-effect_q82.jpg \
  --image outputs/sub2api-gpt-image/prepared-inputs/layout-reference_q82.jpg \
  --prompt-file prompt.md \
  --size 1024x1024 \
  --quality medium
```

Only move to `quality=high`, wide output, or `--reasoning-effort medium` after
a stable medium pass or explicit user approval. Smaller prepared JPG references
can help transport stability, but they are not fidelity sources. If the output
looks smeared or small objects drift, retry with fewer original clean
references or higher-quality crops instead of assuming the prompt is wrong.

## Output Size Mismatch

The wrapper writes decoded provider bytes directly and then checks the actual
PNG dimensions. If the provider returns a different size than requested, the
command exits with an output-size mismatch even when image data exists.

If repeated valid `gpt-image-2` size requests return a smaller same-aspect
image, treat it as likely provider/channel behavior, especially on sub2api-style
relays where requested input size and actual output size can be logged
separately. Tell the user the requested size was sent but the upstream returned
a smaller bucket. Do not locally upscale and present it as native output unless
the user explicitly asks for a post-processing artifact.

When the provider appears to ignore or rewrite API dimensions, include the same
size intent in the prompt. Use both natural language and a compact API-style
block for the desired canvas. This can help steer aspect ratio or hidden bucket
selection, but still classify any non-matching file dimensions as output-size
mismatch.

Legacy `/images/edits` path:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py edit \
  --image input.png \
  --prompt-file prompt.md \
  --model gpt-image-2 \
  --size 2048x1152 \
  --quality high \
  --output-format png \
  --out output.png \
  --log output.run.json
```

Default edit policy: one attempt, a 10 minute max wait, and heartbeat status
every 60 seconds. If the attempt fails or times out, stop and let the user
decide whether to continue.

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py \
  --heartbeat 60 \
  --max-wait 600 \
  --log output.run.json \
  edit --image input.png --prompt-file prompt.md \
  --model gpt-image-2 --size 1024x1024 --quality low \
  --output-format png --out output.png
```

Only retry when the user explicitly asks to continue after a failure:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py \
  --heartbeat 60 \
  --max-wait 600 \
  --retries 2 \
  --retry-wait 300 \
  --log retry.run.json \
  edit --image input.png --prompt-file prompt.md \
  --model gpt-image-2 --size 1024x1024 --quality low \
  --output-format png --out output.png
```

Minimal `/images/edits` diagnostic shape:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py \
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

`/images/edits` is a long synchronous call and may show no output while waiting.

After a timeout or provider failure, inspect the run log and ask the user before
running another attempt. Do not automatically retry edits by default:

```bash
sed -n '1,220p' output.run.json
```

## Edit With Multiple Reference Images

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py edit \
  --image current-effect.png \
  --image layout-reference.png \
  --image geometry-sketch.png \
  --prompt-file prompt.md \
  --size 2048x1152 \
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
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py generate-batch \
  --input prompts.jsonl \
  --out-dir output/batch \
  --concurrency 3
```

## Dry Run

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py edit \
  --image input.png \
  --prompt-file prompt.md \
  --out output.png \
  --dry-run
```

Responses streaming dry run:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py responses-generate \
  --prompt "A small blue circle" \
  --out outputs/example.png \
  --dry-run
```

## Reasoning Effort

Use `--reasoning-effort medium` only for complex `responses-edit` runs that
need extra planning, such as strict layout preservation, multi-reference
edits, object-count constraints, dense overlays, or difficult instruction
following.

Example:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py \
  --confirmed \
  --log outputs/reasoning-edit.run.json \
  --max-wait 900 \
  responses-edit \
  --image input.png \
  --prompt-file prompt.md \
  --size 2048x1152 \
  --quality medium \
  --reasoning-effort medium \
  --out outputs/reasoning-edit.png
```

Do not enable reasoning effort by default for routine edits. Avoid combining
`--reasoning-effort medium` with very large square outputs, many references,
high quality, or already unstable requests unless the user approves the extra
latency and timeout risk.

## Failure Classification

Classify failures before changing prompts:

- `pre-provider`: DNS, connection, auth, base URL, sandbox, SDK, or
  confirmation problem. Fix execution first.
- `provider-accepted`: stream events or request IDs show the backend accepted
  the job. Treat later timeout/no-output as provider/runtime behavior first.
- `hard-timeout`: wrapper return code `124`. Inspect the `.events.log`, then
  reduce size/reference count, disable reasoning, or increase `--max-wait`
  only with user approval.
- `provider-rejected`: unsupported parameter or explicit 4xx/5xx provider
  response. Check `references/openai-image-docs.md` before changing model,
  size, quality, input fidelity, mask, or endpoint.
- `completed-but-wrong`: inspect the output and references before revising;
  make one targeted prompt or reference change.

## Provider Overrides

The wrapper normally reads `~/.codex/config.toml` and `~/.codex/auth.json`.

Override provider:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py --provider MyOpenAI doctor
```

Override base URL for one command:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py \
  --base-url https://your-sub2api.example \
  edit --image input.png --prompt-file prompt.md --out output.png
```

Use a private env file for one command:

```bash
python3 skills/sub2api-gpt-image/scripts/sub2api_gpt_image.py \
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
