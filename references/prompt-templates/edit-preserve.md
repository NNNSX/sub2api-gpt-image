# T-EDIT-PRESERVE

Use for provider edits where an input image is the authority.

```text
Edit Image 1 in place. Image 1 is the pixel, layout, camera, perspective, and background authority.

Change only:
- {must_change}

Preserve exactly:
- {must_preserve}

Reference roles:
- Image 2 controls only {allowed trait}; do not inherit {forbidden trait}.
- Image 3 controls only {allowed trait}; do not inherit {forbidden trait}.

Placement:
- Use visible semantic anchors: {anchor objects/regions}.
- Replace/refine the existing target in place when applicable.
- Keep surrounding occlusion, lighting, scale, and perspective consistent.

Style:
- {style}

Constraints:
- No extra copies, no moved base objects, no changed count, no broad repaint outside the target region.
```

Review: subject movement, base deletion, reference-layout leakage, target count drift, pasted-on look.
