# 3D building atlas — data lineage and limits

## Geometry
- Source: [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), [Geofabrik GCC States extract](https://download.geofabrik.de/asia/gcc-states.html). Extract timestamp 2026-12-16T21:21:18Z.
- Geographic coverage: urban Dubai and adjacent mapped context, bbox 54.90–55.72° E / 24.73–25.46° N. Not the entire Emirate of Dubai (Hatta is outside this extract).
- 367,336 actual building footprints, 1,471 mapped building parts, 91,577 selected road ways, 1,075 water polygons, 521 coastline ways and 10,228 green areas. These are source features, not verified cadastral addresses or a count of eligible DLD properties.
- OSM explicit heights and floor-based estimates (3.1 metres per mapped floor) form the 3D geometry. Unknown heights are displayed flat. The highest mapped part is reported where appropriate; a mapped building height is not independently surveyed. Transaction metrics change color, not physical height.
- Coastlines are polygonized from the OSM coastline ways using left/right land/water voting. All geometry is offline in `city_tiles.sqlite`, indexed and encoded as gzipped vector tiles. MapLibre GL JS is bundled locally under its supplied license. No map API token, geocoding service or network is required.

## DLD linkage
The original two DLD CSV files contain English/Arabic community, building and project names, project numbers, transaction IDs and transaction attributes. They do not provide individual parcel/unit coordinates or a common OSM building ID. Building-name and community keys are derived from those records and joined by the transaction ID to the original BI warehouse.

Matching accepts unique exact normalized names within the mapped DLD community, carefully controlled spelling variations (leading article, Tower suffix, Roman unit numeral), or an exact named OSM point uniquely contained within a building and the community. Overlapping way/relation duplicates are deduplicated; unresolved names, ambiguous choices and incompatible locations remain unmatched. This is a reproducible geographic crosswalk, **not an official cadastral linkage**.

Across all dates and transaction classes in the supplied data snapshot:
- 1,318,613 transaction records with a usable building name, 5,123 distinct name/community keys.
- 808 accepted OSM building matches and 327,429 linked transactions. 283,749 exact building-name/community matches, 40,688 conservative name-variant matches and 2,992 unique named-point matches.
- 17.9% of all supplied records and 24.8% of named records were linked; other records remain in the original BI, but are not placed on an invented building.
- No claim is made that missing buildings have no sales. The dashboard recalculates coverage and metrics under the selected transaction and date filters.
- Counts are transaction records, not distinct apartments, properties, residents or owners.

## Reproduction
Recreate the original DLD analytical warehouse as documented in the main README. Extract the two raw CSV files, rebuild the location keys using `python -m scripts.build_building_keys first.csv second.csv`, then extract urban geometry from the Geofabrik PBF with `scripts/extract_osm_city.py` and `scripts/extract_osm_parts.py`. Run `python -m scripts.build_city_map path/to/extract` from the project root; use a fresh `city_tiles.sqlite` when rebuilding the context. These optional offline build scripts require duckdb, osmium, shapely, numpy and mapbox-vector-tile; the prebuilt Windows runtime does not need those extra processing tools. An updated OSM snapshot will not necessarily reproduce the same counts.

OSM-derived geometry is provided under the Open Database License (ODbL); attribution is shown in the app. Before public redistribution, check the ODbL obligations (including offering the derived database and attribution) and the DLD data and community-boundary terms separately. The two original sources are not modified. This project does not imply official endorsement.
