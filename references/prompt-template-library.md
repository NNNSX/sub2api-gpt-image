# Prompt Template Library

Fast routing index for GPT Image prompt drafting. Use this file only to choose a template ID, then read the matching file under `prompt-templates/`.

Source note: these patterns are adapted and abstracted from common GPT Image 2 prompt structures, including YouMind-OpenLab `awesome-gpt-image-2` (`https://github.com/YouMind-OpenLab/awesome-gpt-image-2`, CC BY 4.0). The templates are derived workflow patterns, not a wholesale copy of the source prompts.

## Route First

| Need | Template | File |
| --- | --- | --- |
| Image edit with strict base preservation | `T-EDIT-PRESERVE` | `prompt-templates/edit-preserve.md` |
| Complex layout or many constraints | `T-STRUCTURED-BLOCK` | `prompt-templates/structured-block.md` |
| UI, HUD, app screen, or overlay | `T-UI-OVERLAY` | `prompt-templates/ui-overlay.md` |
| Dense explanatory visual | `T-INFOGRAPHIC` | `prompt-templates/infographic.md` |
| Product parts or technical callouts | `T-EXPLODED-CALLOUT` | `prompt-templates/exploded-callout.md` |
| Map, route, or spatial overview | `T-MAP-LEGEND` | `prompt-templates/map-legend.md` |
| Multi-panel sequence | `T-STORYBOARD-PANEL` | `prompt-templates/storyboard-panel.md` |
| Same subject across views | `T-CHARACTER-SHEET` | `prompt-templates/character-sheet.md` |
| Product marketing or e-commerce image | `T-PRODUCT-HERO` | `prompt-templates/product-hero.md` |
| Close-up material or texture | `T-MACRO-MATERIAL` | `prompt-templates/macro-material.md` |
| Controlled restyle while preserving identity/layout | `T-STYLE-TRANSFER` | `prompt-templates/style-transfer.md` |
| Simple single-scene image | `T-SIMPLE-CINEMATIC` | `prompt-templates/simple-cinematic.md` |
| Exact visible text or typography | `T-TEXT-TYPOGRAPHY` | `prompt-templates/text-typography.md` |

## Slot Grammar

- `{task}`: generate, edit, restyle, repair, add overlay, remove object, create variant.
- `{canvas}`: aspect ratio, intended resolution, orientation, output-size steering block.
- `{authoritative_base}`: image whose composition/pixels must stay fixed.
- `{reference_roles}`: ordered image roles such as layout, object shape, style, texture, typography.
- `{subject}`: main object/person/scene/asset.
- `{style}`: medium, rendering mode, lighting, palette, camera, material, finish.
- `{layout}`: spatial composition, panel structure, hierarchy, grouping.
- `{counts}`: exact count constraints that matter.
- `{must_preserve}`: base elements that must not move, disappear, repaint, or change identity.
- `{must_change}`: the small set of intended edits.
- `{text_elements}`: exact visible text and where it belongs.
- `{negative_constraints}`: narrow forbidden outcomes; avoid broad negatives that delete valid base content.
- `{review_checks}`: pass/fail checklist for output review.

## Selection Rules

1. Pick one primary template by intent; combine at most one secondary pattern.
2. For image edits, start from `T-EDIT-PRESERVE`; add a second template only for the new content type.
3. For text-heavy or count-heavy work, repeat fragile exact text/counts in both content and constraints.
4. For multi-reference edits, list reference roles before visual style. Role clarity beats prompt length.
5. Dynamic-placeholder snippets are useful for reusable prompt design, but replace every placeholder before provider execution.
