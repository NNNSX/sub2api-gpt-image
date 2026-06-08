# Codeyizhan Image Prompting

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

中文写法示例：

```text
Image 1 是当前认可效果参考：保留整体视觉语言、颜色、材质质感和画面气质。
Image 2 是结构母版：只用于锁定空间布局、对象位置和路径逻辑，不控制最终风格。
Image 3 是局部对象参考：只参考对象外形，不改变相机角度和背景。
```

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

- For first-pass complex edits, use prepared 1024px reference copies and `quality=medium`.
- Use `quality=high` only after a stable medium pass, or for one selected variant.
- For four complex variants, `1536x864 + quality=medium + concurrency=2` was more stable than high quality.
- Avoid `input_fidelity high` and `reasoning_effort high` by default on this provider; they previously caused gateway failures before image-generation events.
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
