# T-MAP-LEGEND

Use for spatial diagrams, route maps, regional plans, illustrated maps, and zone overviews.

```text
Create an illustrated map of {place/system}.
Canvas: {canvas}
Map style: {style}

Base geography/layout:
- {roads/paths/regions/water/buildings/zones}

Marked items:
- Exactly {item_count} markers.
- Marker groups: {groups}
- Labels: {labels}

Legend:
- Position: {legend_position}
- Items: {legend_items}

Constraints:
- Keep paths and zones readable.
- Do not add unlisted markers.
- Keep marker symbols consistent with the legend.
```

Review: legend mismatch, marker count drift, changed spatial relationships, blocked route readability.
