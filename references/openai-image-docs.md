# OpenAI Image Docs Reference

Last checked: 2026-06-17

This file is a local public-reference summary of official OpenAI image-related
documentation. It intentionally does not copy full documentation pages. Treat
the URLs below as the source of truth and refresh this file when changing model,
size, input, fidelity, mask, or output-format rules.

## Official Sources

- Image generation guide:
  https://developers.openai.com/api/docs/guides/image-generation
- Images and vision guide:
  https://developers.openai.com/api/docs/guides/images-vision
- Image generation tool guide:
  https://developers.openai.com/api/docs/guides/tools-image-generation

## Output Size And Quality

For `gpt-image-2`, the image generation guide says the `size` parameter accepts
any resolution that satisfies the documented constraints. Square images are
typically fastest, but the official guidance does not say high-resolution
output is limited to 1:1 square images.

The Responses API `image_generation` tool has its own model selection separate
from the main Responses model. Always send the intended GPT Image model
explicitly through the tool model field when exact size or model behavior
matters. Some API reference pages or provider-compatible schemas may still show
older/narrower size enums or defaults for this tool; treat that as a reason to
test the exact provider path instead of assuming the guide's `gpt-image-2`
capabilities are being used.

Official/common output sizes:

- `1024x1024`
- `1536x1024`
- `1024x1536`
- `2048x2048`
- `2048x1152`
- `3840x2160`
- `2160x3840`
- `auto`

`2048x1152` and `3840x2160` are documented landscape/common sizes. If a
provider returns another dimension after one of these sizes was requested, treat
that as provider, compatibility-layer, request-shape, or image-tool-model
behavior, not as an official 1:1-only high-resolution rule. First verify that
the request sent the intended image tool model and size, then compare the same
size across Responses generate, Responses edit, and the Images endpoint.

Current provider compatibility note: in this environment, tests have shown that
an OpenAI-compatible provider may accept valid `gpt-image-2` size requests and
still return a different PNG size without rejecting the request. Always rely on
postflight dimension checks over provider success status when exact dimensions
matter.

Sub2api-style relay note: source review shows some relay paths record requested
image size separately from the actual image-generation output size. An
OAuth/Responses bridge may pass `size` into the `image_generation` tool while
the upstream channel still returns a fixed product bucket for the aspect ratio.
When this repeats across valid request shapes, report it as a likely upstream
channel or compatibility limit and do not hide it with local upscaling.

Documented size constraints:

- Longest edge must be at most `3840px`.
- Both edges must be multiples of `16px`.
- Long-edge to short-edge ratio must not exceed `3:1`.
- Total pixels must be from `655,360` to `8,294,400`, inclusive.

Quality values:

- `low`
- `medium`
- `high`
- `auto`

Use `low` for drafts and quick iterations. Outputs with more than
`2560x1440` total pixels are described as experimental.

## Output Format And Background

The Image API returns base64 image data. The default output format is PNG, with
JPEG and WebP available where supported by the endpoint/model. JPEG/WebP can use
an output compression parameter.

`size`, `quality`, and `background` support `auto`. The official guide states
that `gpt-image-2` does not currently support transparent backgrounds, so do not
request `background: "transparent"` for that model.

## Input Image Requirements

The images and vision guide lists these input requirements:

- Supported file types: PNG, JPEG/JPG, WebP, and non-animated GIF.
- Request payload limit: up to 512 MB total.
- Individual image input count: up to 1500 per request.
- Other requirements: image should have no watermark/logo, no NSFW content, and
  be clear enough for a human to understand.

The official docs do not require reference/input images to be resized to a
specific fixed resolution for image editing. However, the documented image
processing path for high-detail inputs first constrains images into a
`2048px x 2048px` box, then uses `768px` on the short side for high-detail
processing. Use `2048px` as the default long-edge guard for API transport
copies: preserve original images at or below that size, and downsample only
inputs that exceed it.

## Detail, Fidelity, And Masks

For vision understanding, the `detail` parameter can control image processing
detail where the model/API supports it. The images and vision guide lists
`low`, `high`, `original`, and `auto` as detail levels.

For image editing and reference-image workflows, the image generation guide says
`input_fidelity` controls preservation strength for models where it is allowed.
For `gpt-image-2`, omit `input_fidelity`; the API processes image inputs at high
fidelity automatically and does not allow changing it.

Mask requirements:

- The edit image and mask must have the same format and same dimensions.
- The mask must be less than 50 MB.
- The mask must contain an alpha channel.
- In OpenAI-style image edits, transparent mask pixels indicate the region to
  edit, while opaque pixels preserve the source image.
- For Responses `image_generation` edits, the mask can be supplied through the
  tool as `input_image_mask.image_url`. Keep the masked target as the first
  input image when multiple references are used.

## Practical Skill Policy

- Prefer official/common output sizes before custom dimensions.
- Use `2048x1152` as the normal 16:9 output choice when a wide image is needed.
- Use `3840x2160` only when high resolution is actually needed and slower or
  more experimental generation is acceptable.
- Do not downsample every input image by default. Preserve clean source
  references when they are already within the input long-edge guard.
- Use `2048px` as the default input long-edge guard. Automatically prepare a
  transport copy only when an input exceeds that guard, or when diagnostics,
  provider/gateway instability, latency/cost control, or the user asks for it.
- If a prepared-copy run causes smearing or object drift, retry with fewer,
  cleaner, or higher-quality original references before rewriting the visual
  requirement.
- Use masks for localized edits only when the editable region is clear. Generate
  or refine masks locally before the provider call; dry-run the request to check
  the mask target, dimensions, alpha range, and final `input_image_mask` field.

## Refresh Procedure

When official behavior may have changed:

1. Reopen the three official URLs above.
2. Search for these terms: `gpt-image-2`, `size`, `quality`, `input_fidelity`,
   `mask`, `transparent`, `image input requirements`, `detail`.
3. Update only facts that are directly supported by current official text.
4. Keep this file concise. Prefer paraphrase, source URLs, and actionable
   rules over long copied passages.
