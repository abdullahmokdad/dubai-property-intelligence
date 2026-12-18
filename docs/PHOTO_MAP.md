# Live city imagery and reconstructed 3D buildings

The original analytical atlas remains available independently of the optional live view.

| Mode | Evidence and purpose |
|---|---|
| Live city imagery, OSM models on | Google aerial imagery, plus real OSM footprints and recorded/floor-derived heights rendered with simulated architectural materials by default (or simple solid geometry). Explore the skyline and street geography with DLD markers. |
| Live city imagery, OSM models off | Unmodified live Google imagery. The Dubai locations tested have aerial imagery but lack detailed photogrammetric buildings. |
| Analytical 3D | Original offline MapLibre OSM atlas, with metric-colored matched building outlines and physical heights; works without the token or internet. |

## Interaction

Use Dubai Marina, Downtown, Business Bay, Palm Jumeirah and City overview shortcuts; drag and zoom the map; use the top-down or expand controls. The data overlay can be hidden independently of the OSM model layer. Toggle **Facades: Styled / Simple** to change only model appearance without requesting a new imagery session or changing any real-estate data. Styled is the default. Search verified DLD-linked building names, or select a colored DLD marker to see recorded transactions and provenance. Filters refresh the analytical dataset without restarting the live Cesium session. The color scale represents the selected transaction metric, not physical height.

## Coverage and limitations

- Google imagery is streamed live through Cesium ion and Google Photorealistic 3D Tiles. Its availability and geometric detail vary; imagery may not be current.
- OSM models use only geometry from the previously installed OSM/Geofabrik vector atlas. `photo_models.sqlite` is a derived OSM-only dataset containing 31,911 height-known polygon fragments/parts in 257 tiles. This count is not a unique building count. No Google imagery or geometry is copied to local storage. 
- The optional model layer shows up to 950 nearby pieces with supplied or floor-derived heights. Unknown heights are not invented, and distant models are removed. The base altitude is approximate. Styled façades are shader-generated architectural surfaces, using deterministic height-based style selection, repeated bay/floor patterns and approximate glass highlights. They do not describe real building materials, actual window counts, floor counts, lighting conditions or photographed façades. Switch Facades to Simple for the original neutral solid appearance. Tile boundaries may split polygons. Existing Google 3D structures may overlap the separate overlay; turn the overlay off if necessary.
- Markers (up to 100 near the current view, plus a selected result if needed) are separate matched OSM/DLD locations. Their color shows the selected DLD metric, and their screen placement can overlap buildings. A marker is not verification of an individual unit, address or ownership. The crosswalk, filters, warehouse and historical market analytics are unchanged.
- Credit the imagery provider in the viewer and the separate OSM geometry via displayed attribution. OSM data: [ODbL](https://www.openstreetmap.org/copyright).

## Security, cost and availability

Configure your own Cesium ion token locally in `cesium.local.env` if you want the optional online map. A token already configured in the process environment or root `.env` takes priority. The file is excluded from Git. It is not under the static web root. The API returns a token only for a same-origin loopback request, with no-store headers; CesiumJS necessarily receives it in the local browser to authenticate the streaming service. Do not share the private installer or local credential. Anyone with a copy of that token could use its allowed permissions and quota.

Use a read-only, appropriately scoped token and monitor the Cesium ion dashboard. Access may be restricted by the account plan, quota or provider terms; the local BI app has no paid billing integration and does not change the account plan. This live mode requires internet and WebGL. A denied or unavailable token, failed service or initial tile-load timeout triggers fallback to the independent offline atlas. The user may switch manually at any time. Balance is the initial detail setting; High increases network and GPU demand. No independent guarantee of performance on older laptops or of future provider coverage.

## Procedural facade implementation

The facade renderer preserves the supplied OSM footprint rings, holes, base elevations and top elevations. Five repeatable illustrative palettes use curtain-wall/glazing, warm modern concrete, residential plaster and sandstone-like finishes. Floor/bay spacing, window pattern, gloss and reflection are generated from geometry size and an identifier hash, not measured features. Triangular walls are batched by palette; Cesium shades opaque materials using directional lighting, simulated view-dependent glazing highlights and anti-aliased repeated windows. Roofs retain neutral materials. No image texture or second remote provider is used; the shaders are local. At distance the window pattern deliberately blends to reduce moiré. The original simple extrusions remain a selectable performance option.
