# Source attribution

- Dubai Land Department — Dubai Real Estate Transactions, Data Dubai catalogue: https://data.dubai/en/l/470061 ; https://dubailand.gov.ae/en/open-data/real-estate-data/ .
- Source files: `transactions_2026-12-16_13-06-22_0001.csv`, `transactions_2026-12-16_13-06-22_0002.csv`. The data was supplied by the project owner via Google Drive. The original merge instruction required matching headers and appending rows once. The source checksums are in `audit.json`.
- Community GeoJSON: https://github.com/martaferreirahuspy/dubai-realestate-gis ; https://raw.githubusercontent.com/martaferreirahuspy/dubai-realestate-gis/main/dubai_communities.geojson . Repository attributes community polygons to Dubai Municipality. 222 source features. Boundaries are not transaction points and may lag current development.
- All analytical values come from the supplied official transaction records. No fabricated example dataset is installed.
- This is independent analysis and does not imply endorsement by DLD, Dubai Municipality or the GIS repository authors. Verify any conditions on redistribution and attribution before public release of data or boundary files.

- 3D map: OpenStreetMap contributors, Geofabrik GCC extract dated 2026-12-16 21:21:18 UTC. Real building outlines, available heights and street geography are stored in offline vector tiles; the DLD transaction crosswalk is separate. See [BUILDING_MAP.md](BUILDING_MAP.md).

**Optional live imagery:** Google Photorealistic 3D Tiles via Cesium ion, streamed at runtime, not stored as project data. The independent reconstruction layer uses the existing OSM/Geofabrik atlas (ODbL); it does not derive any geometry or matches from Google. See PHOTO_MAP.md.
