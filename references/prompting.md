# Sub2API GPT Image Prompting

This reference records general prompt patterns for image generation and image
editing. Keep prompts portable: examples may use technical visualization, but
must not depend on one private project, one asset set, or one scene.

## Recommended Structure

```text
Use case:
Input image roles:
Must keep:
Change only:
Composition / spatial relation:
Material / lighting:
Text requirements:
Avoid:
Output:
```

## 中文提示词总原则

复杂图像编辑时，不要只写“增强”“优化”“更明显”。把需求拆成四类：

- 输入图角色：每张图负责什么，不负责什么。
- 必须保持：相机角度、构图、主体、路径、已认可效果。
- 只修改：本次真正要改的元素，越窄越好。
- 禁止项：最容易跑偏的内容要直接写出来。

推荐结构：

```text
画面用途：
参考图角色：
必须保持：
只修改：
构图/空间关系：
材质/光效：
文字要求：
禁止项：
输出规格：
```

避免把约束写成零散句子。模型更容易执行分组清楚、互不冲突的说明。

## Reference Image Roles

Always assign one clear role to each input image:

- edit target
- current accepted effect
- structure lock / layout reference
- geometry sketch / logic only
- object shape reference
- style reference
- color / material reference

Do not let a geometry sketch control style. Do not let an object reference
control camera angle or background.

Before writing the final prompt, inspect each relevant reference image or use a
worker-provided observation summary. Do not infer the reference content from the
file name or from memory. For each image, extract:

- what is visibly present and relevant;
- what the output is allowed to inherit;
- what the output must not inherit;
- which reference wins when two references conflict.

Reference roles should be grounded in observed traits. For example, do not write
"Image 3 controls the UI style" if the intended meaning is more specific, such
as "Image 3 controls only the compact panel hierarchy, thin leader-line
relationship, translucent material, and accent line weight; it must not control
panel placement, object positions, layout, background, or object count."

中文写法示例：

```text
Image 1 是当前认可效果参考：保留整体视觉语言、颜色、材质质感和画面气质。
Image 2 是结构参考图：只用于锁定空间布局、对象位置和路径逻辑，不控制最终风格。
Image 3 是局部对象参考：只参考对象外形，不改变相机角度和背景。
```

中文参考图观察摘要模板：

```text
Image 1:
- 角色：
- 观察到的内容：
- 允许继承：
- 禁止继承：
- 优先级：

Image 2:
- 角色：
- 观察到的内容：
- 允许继承：
- 禁止继承：
- 优先级：
```

复杂编辑时，先写这份摘要，再写正式提示词。正式提示词必须把摘要中的观察转成具体约束，而不是只写“参考 Image 2 风格”。

## Editing Invariants

For edits, repeat invariants:

- Keep camera angle, layout, main objects, perspective, and accepted lines unchanged.
- Change only the specified visual feature.
- Do not redesign the whole image.
- Do not add labels, arrows, HUD panels, extra vehicles, aircraft, people, smoke, fire, or unrelated objects unless requested.

复杂编辑时，把“保持”和“只修改”分开写。不要同时要求“保持原图完全不变”和“重做成高质量大场景”，这会让模型重绘过多。

推荐：

```text
必须保持：相机角度、空间布局、主要对象位置、路径关系、已认可的整体色调。
只修改：把指定网格纹理放大、加深线条，并增强不同区域的边界高亮。
```

不推荐：

```text
整体重新做得更高级，同时保持所有东西一样。
```

## Surgical Local Edits

Use this pattern for small-object insertion, replacement, local repairs, or
count-sensitive edits inside an already accepted image. The prompt should read
like a production edit brief, not an art-keyword list.

Core rule: make the base image the background authority and make the allowed
edit narrow. Lead with what must stay unchanged, then state the small change.

Useful wording:

```text
Edit Image 1 only. Do not generate a new scene.
Image 1 is the only background, layout, lighting, perspective, and context authority.
Preserve all non-target areas from Image 1: background, structures, surfaces,
existing overlays, lighting, shadows, color mood, and surrounding details.
Change only the small target area: add / replace / refine <object>.
The inserted object must match Image 1's perspective, scale, lighting, and depth.
```

Chinese wording:

```text
只编辑 Image 1，不要生成新场景。
Image 1 是唯一背景、布局、光照、透视和上下文权威。
保持 Image 1 中所有非目标区域不变，包括背景、结构、表面、已有叠加元素、光照、阴影、色调和周围细节。
只修改小目标区域：新增 / 替换 / 修复 <对象>。
新增对象必须匹配 Image 1 的透视、尺度、光照和空间深度。
```

For small distant targets, state the readability tradeoff directly:

```text
The target should remain small and farther in perspective, but still recognizable.
Do not enlarge the target just to make it easier to read.
```

When exact count or identity matters, bind count, grouping, and placement in
the same sentence:

```text
Add exactly one compact group of exactly three <objects> in <semantic region>.
No extra <objects>, no missing <objects>, no second group.
```

Use semantic spatial anchors, not vague directions:

```text
Place the object adjacent to the visible right edge of the tall structure,
slightly behind it in depth, as if entering the corridor around the structure.
```

Avoid vague placement:

```text
Put it on the right.
Move it over there.
```

### Narrow Negatives

Broad negative instructions can make the model remove accepted base content.
This is especially risky when the base image already contains overlays, labels,
UI, highlights, graphic effects, or other elements similar to the thing you do
not want newly added.

Prefer narrow negatives:

```text
Do not add a new label around the inserted object.
Preserve all existing labels and overlays elsewhere in Image 1.
```

Avoid broad negatives:

```text
No labels. No overlays. No UI. No effects.
```

The broad version may cause the model to delete existing labels, overlays, UI,
or effects that should have been preserved.

### When Text-Only Broad Crops Fail

If a broad-crop edit fails twice with the same class of error, stop adding more
text to the same strategy. Switch to a more constrained workflow:

- smaller crop around the allowed edit region;
- mask or visual guide showing the allowed edit area;
- clean local object asset first, then integration;
- deterministic overlay for UI/text after subject placement is accepted.

Repeated failure classes include:

- target does not move to the intended semantic region;
- object count drifts or a second group appears;
- the object becomes too large or too foreground;
- accepted base content is removed, cleaned, or redrawn;
- UI/overlay dominates the intended spatial story.

## Clean-Base Additive Workflow

Use this pattern when the next image should preserve an accepted composition but
the accepted source still contains old objects, labels, panels, or overlays that
would conflict with the new state.

Do not ask the model to remove old content and add the new state in the same
high-complexity pass if the scene is fragile. Split the work:

1. Create a clean base by removing only obsolete target-bound elements.
2. Verify the clean base preserves all accepted background, subjects, overlays,
   text, paths, lighting, and camera relationships.
3. Use the clean base as the edit target for the new state.
4. Add only the new objects or panels needed for the next state.

Recommended reference roles:

```text
Image 1: clean base / edit target / highest-priority pixel, layout, lighting,
camera, background, and existing-overlay authority.
Image 2: previous accepted state / continuity or visual-language reference only;
do not inherit old target positions, old labels, obsolete panels, or old layout.
Image 3: object or component reference only; inherit morphology, count,
material, color accents, or typography as assigned; do not inherit background,
canvas, scale, placement, or camera.
```

Prompt pattern:

```text
Image 1 is the only edit target and final scene authority. Preserve all
non-target content from Image 1.
Image 2 is only a continuity/style reference. Do not restore its obsolete
objects, labels, panels, or old positions.
Image 3 controls only the new object's morphology and exact count. Do not copy
its background, isolated composition, or scale.

Change only:
1. Add <new object/panel> in <semantic region>.
2. Add <new small overlay/text> anchored to <visible subject>, if requested.
```

中文写法：

```text
Image 1 是唯一编辑目标，也是最终画面的背景、布局、相机、光照、已有叠加元素和所有非目标内容的最高优先级权威。
Image 2 只用于延续上一状态的视觉语言或连续性，不继承其中已经过时的目标位置、检测框、状态面板、文字或布局。
Image 3 只用于新增对象的形态、数量和材质，不继承白底、孤立构图、尺度、背景或相机角度。

只修改：
1. 在 <可见语义区域> 新增 <对象>。
2. 如需要，在 <负责主体/可见锚点> 旁新增 <小型面板/文字>。
```

This pattern works best when the prompt also names what each reference must not
control. Many failures come from an otherwise useful reference leaking its old
placement, old UI, white background, or isolated scale into the new image.

### Local Crops As Lessons, Not Always Inputs

Local crops are useful for discovering an anchor, object scale, occlusion edge,
or failure mode. They do not always belong in the provider input list.

Before adding a crop as an image input, decide whether it will help more than it
hurts:

- Add the crop when it is the authoritative local edit target or when the model
  must preserve local pixels, local texture, or object morphology.
- Do not add the crop when it contains obsolete UI, wrong scale, failed outputs,
  crop-only framing, or old positions that may override the full-frame base.
- Convert the crop lesson into semantic language when the full-frame base should
  remain authoritative.

Example conversion:

```text
From the crop lesson: the relevant obstruction is the visible vertical edge of
the tall structure, and the new object belongs in the adjacent open area with a
small air gap.
In the final full-frame image, find that same visible structure edge in Image 1.
Do not copy the crop's framing, old labels, old target boxes, or object scale.
```

When a crop phrase depends on local framing, translate it into full-frame
language before prompting. For example, "the left edge in the crop" may
correspond to "the left vertical side of the tall structure near the center of
the full frame"; the full-frame semantic anchor should be used in the final
prompt.

## Semantic Anchors Over Coordinates

Image models follow visible, semantic relationships more reliably than raw
pixel coordinates. For placement, replacement, or preservation, prompt from
what is already visible:

```text
Replace the existing small object in place.
Use the visible object cluster in Image 1 as the position and scale authority.
Keep the same relative order, spacing, silhouette area, and surrounding context.
Place the new label above the existing subject, aligned with the subject's center.
```

Avoid making numeric coordinates the main placement instruction:

```text
Put object A at x=1438, y=392.
Move the left target to coordinate [1410, 300].
Draw the new element from point (x1,y1) to (x2,y2).
```

Use numeric coordinates for deterministic local work, not as the main provider
language:

- planning JSON, crop boxes, masks, guide images, QA measurements, or overlays;
- text or numbers that should be visibly drawn in the output;
- local scripts that create a visual guide the model can then follow semantically.

When coordinates exist, translate them into image-language before prompting:

```text
Use the provided guide only to identify the same visible region in Image 1.
In the final image, do not show coordinate markers.
Replace the existing object in that visible region, keeping its original
placement relative to nearby edges and neighboring objects.
```

If several coordinate-heavy attempts fail, remove most numeric anchors and try
a simpler semantic edit: identify the existing mark/object, replace it in place,
preserve count and surrounding context, and use a clean object reference only
for morphology or material.

## UI-Only / Overlay-Only Edits

Use this pattern when the input already contains the correct subject and the
task is only to add boxes, IDs, labels, route lines, sensor graphics, HUD
elements, highlights, or other transparent overlays.

Core rule: prompt the model to edit the input image, not to generate a new
scene. Make the existing subject the source of truth and make the overlay the
only new content.

Useful wording:

```text
Edit Image 1 only. Do not generate a new scene.
Image 1 is the edit target and the only source for the existing subject pixels.
The subject already exists in Image 1 and is already correct.
Do not draw, repaint, duplicate, enhance, recolor, move, replace, or reinterpret the subject.
Add only the requested transparent overlay elements around / near the existing subject.
Overlay lines, glow, ticks, badges, and labels must stay outside the subject pixels unless explicitly requested.
Leave a small clear gap between the overlay and the subject silhouette.
No unrequested extra subjects, extra target-like marks, unnumbered boxes, or duplicate silhouettes.
```

Chinese wording:

```text
只编辑 Image 1，不要生成新场景。
Image 1 是编辑目标，也是现有主体像素的唯一来源。
现有主体已经正确，不要绘制、重绘、复制、增强、变色、移动、替换或重新解释主体。
只添加指定的透明叠加层 / UI 元素。
叠加层的线条、发光、刻度、角标和标签必须位于主体像素外侧，除非用户明确要求覆盖主体。
叠加层和主体轮廓之间保留一小段清晰空隙。
不要新增未要求的主体、疑似目标、未编号框、重复轮廓或额外标记。
```

Avoid wording that encourages the model to treat the subject and overlay as a
single newly drawn object:

```text
Make the target and lock effect into one complete module.
Apply energy focus on the subject.
Tightly wrap the frame onto the subject outline.
Redesign the target with a cooler detection effect.
```

Prefer wording that keeps the overlay separate from the subject:

```text
Draw the frame as a separate transparent UI overlay outside the subject.
Keep the original subject pixels visible and unchanged.
The overlay may align to the subject position, but it must not touch, cover, or repaint the subject.
```

For small subjects, count-sensitive subjects, or repeated subjects, optimize in
this order:

1. Preserve the original count, positions, and silhouettes.
2. Add exactly the requested overlays.
3. Integrate labels or IDs into the overlay structure.
4. Improve visual polish only after the first three constraints are stable.

If an output moves, duplicates, repaints, or blurs the subject, do not keep
making the overlay more elaborate. First reduce the prompt to a conservative
UI-only edit, remove style-heavy words, and use a clean accepted base as the
only image input. If the provider or wrapper records a revised prompt, inspect
it during failure diagnosis because automatic prompt rewriting can change the
effective task framing.

## Output Review Before Iteration

When the user reports a visual problem, do not infer the issue from memory.
Reopen the latest output and the relevant base/reference image(s), compare them,
and then state the specific observed mismatch before changing the prompt.
Also restate the user's intended change in actionable terms and add your own
interpretation of what should change, what should stay fixed, and any ambiguity.

Review base preservation before reviewing the requested overlay or style. If a
base image is the authoritative scene, first check that required existing
objects, groups, regions, paths, labels, overlays, and background structures are
still present. A candidate that looks cleaner because it removed existing base
content is a failure, not an improvement.

Base preservation also means subject fidelity. Do not stop at "the object is
still there." Check whether each important object or group kept its original
position, scale, silhouette, orientation, spacing, ordering, and relationship to
nearby objects. If an object appears moved, enlarged, sharpened, repainted,
rotated, replaced by a similar-looking object, or visually reinterpreted, mark
the preservation check as failed or uncertain.

Use this review order:

1. User intent and latest correction.
2. Base-image preservation.
3. Reference-role obedience.
4. Requested new content.
5. Global side effects.
6. Aesthetic ranking.

For multi-candidate reviews, list concrete failures before positives. Separate
direct observations from inferences and unchecked items. Do not treat uncertain
object counts, weak identity binding, missing regions, or possible occlusion as
passes.

中文执行规则：

- 用户指出图片问题时，先重新查看当前输出和相关基础图/参考图。
- 先向用户复述实际看到的问题，例如“左侧新增了参考图没有的蓝色弧线”“右侧生成了独立外凸曲面”。
- 再复述用户目的，并补充自己的可执行理解：本轮改什么、保持什么、哪里可能有歧义。
- 再决定下一轮提示词如何收窄修改范围。
- 不要把用户反馈抽象成泛泛的“边界太硬”“不够明显”，除非图片对比确实支持这个判断。
- 如果某张图是权威底图，先检查底图中应保留的主体组、区域组、线条/路径、标签、覆盖层、背景结构和空间关系是否还在，再检查新增内容是否好看。
- 底图保留不是只看“还在不在”。还要检查主体的位置、数量、轮廓、尺度、朝向、清晰度、相对间距、上下左右关系和连接关系是否保持。对象存在但明显漂移、变形、放大、重绘或被相似对象替换，也应判定为保真失败。
- 如果参考图只应该控制风格、组件或材质，却改变了布局、数量、位置、底图内容或场景结构，应判定为参考污染。
- 候选图更简洁不代表更好；如果简洁来自删除底图内容、弱化关键区域、遮挡主体或丢失信息，应判定为失败。

## Technical Visualization Example

This is a general example for overlays such as fields of view, coverage zones,
network grids, route lines, boundaries, heat maps, or sensor ranges.

### Coverage / View Field

If an overlay represents a field of view or coverage area, describe whether it
is one shared surface, several zones on one surface, or independent objects.

Useful wording:

```text
The overlay is one shared translucent surface, not several separate bubbles.
Different colors are responsibility zones on the same surface.
Zone boundaries are thin highlighted glow lines that follow the surface perspective.
The material is subtle holographic light, not thick glass, smoke, or a game shield.
```

### Geometric Anchors / Centers

When an object is the center, origin, sensor, transmitter, or sphere center,
distinguish that anchor from the visible overlay boundary. A common failure is
that the model places the source object on the edge of the visible surface because the
prompt says the surface "starts from" or "rises from" the object.

Use wording like:

```text
The source object is an internal geometric anchor / sphere center projection,
not a point on the visible surface boundary.
The visible curved surface is offset away from that anchor, as a sector of an
imaginary sphere centered on the source object.
Do not draw the source object on the visible surface rim, outer edge, or boundary line.
Do not make the visible arc pass through the source object.
```

Avoid wording like:

```text
The visible surface starts from the source object.
The arc rises from the transmitter.
The boundary begins at the source object.
```

For partial curved overlays, prefer "cropped sector of an imaginary sphere centered on
the source" over "quarter sphere starting from the source".

### When Text Alone Misses Geometry

For fragile spatial semantics, do not keep adding text to the same edit prompt
after two misses. Switch to a staged reference workflow:

1. Inspect the latest output and write the specific failure in plain language.
2. Create a simple geometry/layout reference that contains only spatial logic,
   not final style.
3. Use two input images: accepted style/effect image + geometry reference.
4. In the prompt, assign roles explicitly:
   - style image controls camera, lighting, objects, and visual finish.
   - geometry reference controls only anchor points, relative arcs, crop, and
     boundary logic.
5. If the output still follows the wrong prior image, reduce the style image's
   overlay authority and tell the model to replace the overlay geometry rather
   than preserve it.

Useful wording:

```text
Image 1 is the accepted visual style and scene reference.
Image 2 is a flat geometry reference only. It controls the overlay geometry,
center point, visible surface crop, and forbidden boundary placement. Do not
inherit its flat graphic style, labels, colors, or line thickness.
When Image 1 and Image 2 conflict about overlay geometry, Image 2 wins.
```

For partial coverage effects, a global logic sketch can work better than a
close crop: draw the full invisible sphere/center relationship first, then ask
for only the visible cropped sector in the final scene.

### Grid Texture

Grid patterns often become too dense, stick to the background, or cover the
subject. Specify scale, perspective, and occlusion:

```text
Make the grid larger, sparser, deeper, and easier to read.
The grid follows the curved or planar surface perspective.
Near grid lines are clearer; far grid lines fade softly.
Keep line weight restrained and do not cover key objects.
```

### Ground / Route Lines

Route or boundary lines often disappear or turn into floating UI decoration.
Describe them as physical scene elements:

```text
The boundary line must be continuous, clear, and attached to the ground/path.
Keep the original route logic.
Do not let it float, become a UI bar, or split into multiple unrelated rings.
```

### Color Separation

When colors are not distinct enough, avoid vague phrases like “make it more
obvious”. Specify color ownership and edge treatment:

```text
Use clearly separated cyan, amber, and green zones.
Add narrow luminous boundary lines between zones.
The boundaries follow the same perspective as the surface.
The colors belong to one shared overlay, not separate objects.
```

## API / Provider Prompt Notes

- For first-pass complex edits, use `quality=medium` and an official/common output size. Use smaller prepared reference copies only for diagnostics or when large inputs appear to cause transport/provider instability.
- Use `quality=high` only after a stable medium pass, or for one selected variant.
- For four complex variants, use moderate concurrency such as `concurrency=2`; prefer official/common output sizes over custom dimensions unless the workflow already validated the custom size.
- Omit `input_fidelity` for `gpt-image-2`; avoid `--reasoning-effort high` by default unless a current diagnostic and explicit user approval support it.
- Keep `partial_images` off unless explicitly needed; the final image result is more important than partial previews.
- If `/responses` emits `image_generation_call.in_progress`, `generating`, or `keepalive`, the request reached the provider. If it fails before that with DNS/connect errors, treat it as network/sandbox first.

## Generic Edit Template

```text
Use case:
High-quality technical visualization edit.

Input image roles:
Image 1 is the edit target and accepted base.
Image 2 is a structure/layout reference only.

Must keep:
Keep camera angle, layout, main objects, perspective, route logic, accepted color mood, and overall visual style.

Change only:
Improve the specified overlay or texture. Make it clearer and more legible without redesigning the scene.

Composition / spatial relation:
The overlay must follow the scene perspective and attach to the intended surface or path.

Material / lighting:
Use subtle translucent holographic light integrated into the scene. Keep key objects readable.

Text requirements:
No text, numbers, labels, arrows, coordinates, HUD panels, watermarks, or garbled characters unless explicitly requested.

Avoid:
Do not redraw the whole image. Do not move key objects. Do not add unrelated objects, aircraft, people, smoke, fire, explosions, or UI panels.

Output:
Use the requested aspect ratio and quality. Preserve the intended scene type and visual style.
```
