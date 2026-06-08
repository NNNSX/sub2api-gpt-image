---
name: codeyizhan-image
description: Generate and edit images through the current Codex MyOpenAI/codeyizhan OpenAI-compatible provider. Supports Responses API streaming image generation, GPT Image text-to-image generation, image editing with one or more reference images, JSONL batch generation, prompt files, masks, quality/size/output-format controls, dry runs, provider diagnostics, model listing, dependency bootstrap, run logs, and project output paths.
---

# Codeyizhan Image

Use this skill when the user wants AI image generation or image editing through the current Codex `MyOpenAI` / codeyizhan OpenAI-compatible provider instead of manual image editing or an unrelated provider.

## Rules

- Do not use an unrelated image provider unless the user explicitly asks for it.
- Do not use local/manual image editing to change image content unless the user explicitly asks for manual editing, compositing, masking, or post-processing.
- Never print, commit, or store real API keys in project files.
- Prefer the current Codex provider from `~/.codex/config.toml`; default provider is usually `MyOpenAI`.
- Prefer the API key already stored in `~/.codex/auth.json` or `OPENAI_API_KEY`; do not create project `.env` key files.
- Use the bundled wrapper script instead of rewriting API callers.
- Save project-bound outputs into the workspace with versioned names.
- For reference images, label each image's role in the prompt.

## Files

- Wrapper script: `scripts/codeyizhan_image.py`
- Saved non-secret defaults: `config.json`
- Chinese overview: `README.md`
- Usage reference: `references/usage.md`
- Prompting reference: `references/prompting.md`
- Example prompt: `assets/example_prompt.txt`

Read `references/usage.md` when command details are needed. Read `references/prompting.md` when preparing complex image prompts or edits.

## Standard Workflow

1. On first use, configure non-secret defaults before generation:
   - Run `python3 skills/codeyizhan-image/scripts/codeyizhan_image.py configure --show` to read option meanings.
   - Run `python3 skills/codeyizhan-image/scripts/codeyizhan_image.py configure --defaults` to save recommended defaults.
   - Recommended defaults are `quality=medium`, `size=1024x1024`, `image_model=gpt-image-2`, `responses_model=gpt-5.5`, `retries=1`, `max_wait=600`.
   - Default workspace output directory is `outputs/codeyizhan-image`; generation/edit commands auto-create timestamped outputs there when `--out` is omitted.
   - Default confirmation mode is `confirm_mode=ask`.
   - The config file never stores API keys.
2. Decide the operation:
   - `responses-generate`: preferred text-to-image path when long provider runtimes need stream keepalive events.
   - `responses-edit`: preferred image-edit path for this provider when `/images/edits` does not appear in backend logs.
   - `responses-edit-batch`: parallel multi-variant image-edit generation using `/responses`.
   - `review-batch`: mechanically score a batch summary by return code, output file, PNG readability, byte size, and aspect ratio.
   - `rerun-failed`: rerun only failed batch variants from a summary JSON.
   - `prepare-edit-inputs`: inspect and create transport-friendly reference copies before complex edits.
   - `generate`: text-to-image.
   - `edit`: modify an existing image or use reference images.
   - `generate-batch`: JSONL batch text-to-image jobs.
   - `doctor`: provider/key/SDK diagnostic.
   - `doctor --test-models`: non-image API reachability test.
   - `models`: list models exposed by the provider.
   - `bootstrap`: create/update a local Python environment.
3. Write or update a prompt file for project work.
4. Run diagnostics if the environment is uncertain:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py doctor
```

5. For text-to-image work on this provider, prefer Responses streaming generation:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py responses-generate \
  --prompt-file <prompt.md> \
  --size 1024x1024 \
  --quality low \
  --out <output.png>
```

6. Generate or edit through the legacy Image API wrapper when you need `/images` features such as image edits:

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py edit \
  --image <input.png> \
  --prompt-file <prompt.md> \
  --size 1536x864 \
  --quality high \
  --output-format png \
  --out <output.png>
```

7. If network/DNS fails in a sandboxed environment, rerun the same command with network permission.
8. Inspect the generated image before judging success.
9. If the image misses constraints, revise the prompt and regenerate with one targeted change.

## Capabilities

The wrapper supports two provider paths:

- `responses-generate`: calls `/responses` with the `image_generation` tool and `stream=true`.
- `responses-edit`: calls `/responses` with `input_image` content plus the `image_generation` tool using `action=edit`.
- `generate`, `edit`, `generate-batch`: delegates to the system ImageGen CLI for `/images/*` features.

- First-use `configure` command with option explanations and saved non-secret defaults.
- Single-command overrides always win over saved defaults.
- Default output directory:
  - Saved as `output_dir` in `config.json`.
  - Relative paths resolve inside the current workspace.
  - Explicit `--out` / `--out-dir` always wins.
  - If omitted, `generate`, `edit`, `responses-generate`, and `responses-edit` write timestamped PNGs under `outputs/codeyizhan-image/`; `generate-batch` writes under `outputs/codeyizhan-image/batch/`; prepared inputs write under `outputs/codeyizhan-image/prepared-inputs/`.
- Pre-run parameter confirmation for real image generation/edit:
  - `yes`: rerun the same command with `--confirmed`.
  - `another`: ask the user for changed parameters, then rerun with those overrides and `--confirmed`.
  - `no`: stop.
  - `auto`: run `configure --confirm-mode auto`, then future runs do not ask.
- Responses streaming text-to-image generation with keepalive event logging.
- Batch Responses image editing with `responses-edit-batch --count N --concurrency N`; recommended for complex multi-output edits is `quality=medium`, `--concurrency 2`.
- Batch utilities:
  - `review-batch <summary.json>` writes a `.review.json` next to the summary.
  - `rerun-failed <summary.json>` reruns only failed variants using each failed variant's saved run log.
- `gpt-image-2` Image API generation and editing.
- Multi-image edits via repeated `--image`.
- Optional `--mask` for edit workflows.
- `--size`, `--quality`, `--output-format`, `--output-compression`, `--background`, `--moderation`.
- JSONL batch generation with `--concurrency` and retry controls.
- `--dry-run` request inspection.
- Optional downscaled copies with `--downscale-max-dim`.
- `prepare-edit-inputs` for complex edit preflight: reports source dimensions/pixels and writes non-content-changing reference copies such as max-1024 JPGs for `/responses` edit stability.
- `--log <path>` to save non-secret run metadata for project traceability.
- `--retries <n>` and `--retry-wait <seconds>` for explicit user-approved retry workflows. Default is one attempt.
- `--heartbeat <seconds>` to print progress for long synchronous `/images/*` calls; default is 60 seconds.
- `--max-wait <seconds>` to terminate a single long synchronous attempt after a fixed limit; default is 600 seconds.
- `--env-file <path>` for private runtime-only key/base-url overrides.
- `models --contains image` to inspect provider model exposure.
- `bootstrap --venv .venv-imagegen` to prepare dependencies.
- `responses-generate` does not request `partial_images` by default because that was the most stable long-running text-to-image path observed for this provider.
- `responses-edit` has been verified with one input image, `/responses`, `action=edit`, and no forced `tool_choice`; do not force tool choice by default.
- `responses-edit --input-fidelity high` and `--reasoning-effort high` are experimental on the current provider; they have caused gateway failures before image-generation stream events. Do not use them by default.
- `edit` through `/images/edits` can succeed, but it is a long synchronous call with no keepalive output. Prefer `/responses` for long-running edits when possible.
- For complex project edits, first run `prepare-edit-inputs` and use the prepared copies with `responses-edit`, `quality=medium`, `size=1024x1024`. Move to `high` or wide output only after a stable pass.
- Observed complex batch behavior:
  - `1536x864`, `quality=high`, `count=4`, `concurrency=2` produced 2/4 successful variants.
  - `1536x864`, `quality=medium`, `count=4`, `concurrency=2` produced 4/4 successful variants.
  - For first-pass complex multi-output edits, prefer `quality=medium`, `concurrency=2`; use `high` only for selected follow-up variants or with `concurrency=1`.

## Troubleshooting

- `No OPENAI_API_KEY`: check `~/.codex/auth.json` or export `OPENAI_API_KEY` for the command only.
- `No base_url`: pass `--base-url <url>` or fix `~/.codex/config.toml`.
- `openai SDK not installed`: use a Python environment with `openai` installed, such as `.venv-imagegen`, or install it in a project-local venv.
- Missing saved defaults: run `configure --show`, then `configure --defaults` or set explicit choices. This is intentional so first-time users choose quality, aspect, and wait behavior knowingly.
- If parameter confirmation appears, do not generate until the user chooses. Respect `yes`, `another`, `no`, or `auto` exactly.
- `401`: key is invalid for the selected provider.
- `404` or unsupported endpoint: provider may not support image endpoints or the base URL may need adjustment.
- `524` / Cloudflare timeout: stop and report the failure unless the user explicitly asks to retry. Do not automatically retry image edits by default.
- Default edit waiting policy: one attempt, `--max-wait 600`, `--heartbeat 60`. If it fails or times out, ask the user whether to continue.
- For complex input failures, check dimensions and prepared-copy behavior first. Byte size alone is not a reliable predictor; visual token load from large reference dimensions can fail even after JPG compression.
- If `/images/*` times out but `/responses` stream emits
  `response.image_generation_call.in_progress` / `generating` / `keepalive`, the API key is valid and
  the provider has accepted the job; prefer the Responses streaming path or ask the provider to expose
  async/polling for image edits.
- If a run fails with `APIConnectionError`, `ConnectError`, or `nodename nor servname provided`, the request likely did not reach the provider. In Codex this usually means sandbox network/DNS permission is missing; rerun the same command with network approval before treating it as a model, prompt, or provider failure.
- `models` returns 403: provider may not expose model listing; image generation can still work.
- DNS/network failure: rerun with network permission, check proxy/VPN/provider reachability.
