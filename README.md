# UK Local Authority Map Visualizer

A Python tool for rendering **UK Local Authority District (LAD)** boundaries, using ONS boundary data.
It uses a Kempe-chain algorithm to apply **4-colour map colouring** (using a Kempe-chain algorithm), and **Folium** for visualizing results interactively or as static images.

---

## 🗺️ Example Output

![UK LA Map Example](./_output/LA_map_test.png)


## Supports:
- ONS Local Authority boundary files (`.geojson`).
- Grouping of multiple LAs (treating them as one "super-node").
- Optional conflict detection and recolouring.
- Export to HTML (`folium`).

---

## 🧩 Features
- Built / Tested / Run in Python 3.10  
- Downloads and caches LAD boundary GeoJSON (BGC variant).
- Builds topological adjacency between polygons (edge-sharing only).
- Colours every LAD such that **no two adjacent areas share the same colour**.
- Supports **grouping** of multiple LADs to be coloured together.
- Fallback **purple** colour if an area cannot be resolved (should be 0).
- Interactive **Folium** HTML export and optional static PNG.

---

## ⚙️ Requirements

- Install dependencies:
```bash
pip install geopandas shapely folium matplotlib rich numpy
```

## ▶️ Usage


1. Grouping (Optional)
   - Specify grouped LADs (by LAD22CD code):
   - TODO: add grouping by LA name.
   ```python
   GROUP_SPEC_1 = [
           ["E06000062", "E06000061", "E07000131","E07000220", "E07000221"],  # Example group 1
           ["...", "...", "..."]  # Example group 2
       ]
   ```
   - see `./_data/LA_reference.csv` for all available Codes / LA names
   <br><br>

2. Run the script
   ```bash
   python uk_la_maps.py
   ```
   This will:
   - Load or download LAD boundaries.
   - Build adjacency.
   - Perform Kempe 4-colour assignment.
   - Apply optional grouping.
   - Generate:
     - _output/LA_map_test.html - interactive map
   <br>

## 🧠 Algorithm Overview

Uses a Kempe-chain 4-colour algorithm:
1. Sorts nodes by degree (most-connected first).
1. Assigns colours avoiding adjacent duplicates.
1. If blocked, performs Kempe (a,b)-chain swaps to free valid colours.
1. Uses fallback purple only if a valid colouring cannot be achieved (rare).



## 🧾 License
MIT License - free to use, modify, and share.