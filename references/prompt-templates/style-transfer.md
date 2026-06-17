# T-STYLE-TRANSFER

Use when preserving one image's identity/layout while changing visual style.

```text
Transform Image 1 into {target style}.
Image 1 controls identity, composition, pose, object count, spatial layout, and main proportions.

Change:
- Rendering medium: {style}
- Lighting/palette: {lighting_palette}
- Surface treatment: {surface}

Preserve:
- {must_preserve}

Do not inherit:
- Unwanted elements from style references: {forbidden inheritance}

Constraints:
- Do not change the camera angle, subject count, layout, or recognizable identity.
```

Review: style reference changes layout, identity drift, important small details disappear.
