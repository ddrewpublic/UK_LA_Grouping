# Interactive Folium map of UK LAs with 4-color adjacency
# run: python folium_uk_las.py; then open uk_la_map.html
# TODO: add grouping for LAs in same administrative district

# Imports
import json
import geopandas as gpd
import folium
from pathlib import Path
import urllib.request, urllib.parse

import pandas as pd
from geopandas import GeoDataFrame
from numpy import ndarray
from shapely.geometry import GeometryCollection
from random import choice
from typing import Any, List, Final
from logging import Logger

# local imports
from utilities.custom_logger import setup_logger

# local constants
DATA_DIR = Path("_data")
DATA_DIR.mkdir(parents=True, exist_ok=True)
OUT_DIR = Path("_output")
OUT_DIR.mkdir(parents=True, exist_ok=True)
LAD_PATH = DATA_DIR / "lad_bgc.geojson"
# Correct BGC FeatureServer endpoints (confirmed ONS)
LAD_BASE: Final = "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/Local_Authority_Districts_December_2022_UK_BGC_V2/FeatureServer/0/query"
NEW_LINE = "\n"
PALETTE = ["#F4C542", "#88B04B", "#E07A5F", "#6CA0DC", "#800080"]  # last = purple fallback

GROUP_SPECS: List[List[str]] = [
    ["E06000062", "E06000061", "E07000131", "E07000220", "E07000221", "E07000177", "E06000017", "E06000060",
     "E06000042", "E06000055"],
]


def resolve_groups(lad_gdf, group_specs):
    """
    Convert user groups into lists of row indices.
    group_specs: list of groups; each group is a list of items where each item can be:
      - LAD22CD (string), or
      - LAD22NM (string), or
      - row index (int)
    Returns: list[list[int]] of indices.
    """
    by_code = {c: i for i, c in enumerate(lad_gdf.get("LAD22CD", []))}
    by_name = {n: i for i, n in enumerate(lad_gdf.get("LAD22NM", []))}
    groups_idx = []
    for grp in group_specs:
        idxs = []
        for item in grp:
            if isinstance(item, int):
                idxs.append(item)
            elif isinstance(item, str):
                if item in by_code:
                    idxs.append(by_code[item])
                elif item in by_name:
                    idxs.append(by_name[item])
                else:
                    raise ValueError(f"Group item not found: {item}")
            else:
                raise TypeError(f"Unsupported group item type: {type(item)}")
        if len(set(idxs)) > 1:
            groups_idx.append(sorted(set(idxs)))
    return groups_idx


def colour_with_groups(neigh, groups_idx, kempe_fn, num_colors=4, fallback=4, logger: Logger = None):
    """
    Contract grouped nodes into super-nodes, 4-colour the contracted graph with kempe_fn,
    then expand colours back to original nodes.
    - neigh: list[set[int]] adjacency on original nodes
    - groups_idx: list[list[int]] where each inner list is indices to be the same colour
    - kempe_fn: function like kempe_four_colour(neigh, num_colors, fallback, logger)
    """
    n = len(neigh)
    parent = list(range(n))  # parent[i] = representative node id of i

    # assign a representative for each group (first index)
    for grp in groups_idx:
        rep = grp[0]
        for i in grp:
            parent[i] = rep

    # map each unique representative to a compact super-node index
    reps = sorted(set(parent))
    rep_to_super = {rep: k for k, rep in enumerate(reps)}
    super_of = [rep_to_super[parent[i]] for i in range(n)]  # super-node index for each i
    S = len(reps)

    # build super-graph adjacency
    super_neigh = [set() for _ in range(S)]
    for i in range(n):
        si = super_of[i]
        for j in neigh[i]:
            sj = super_of[j]
            if si != sj:
                super_neigh[si].add(sj)
                super_neigh[sj].add(si)

    # 4-colour the contracted graph
    super_color = kempe_fn(super_neigh, num_colors=num_colors, fallback=fallback, logger=None)

    # expand back
    color_id = [super_color[super_of[i]] for i in range(n)]
    return color_id


def find_conflicts(neigh, color_id, ignore_fallback: int = 4):
    conflicts = []
    for i, nbrs in enumerate(neigh):
        for j in nbrs:
            if j > i and color_id[i] == color_id[j] and color_id[i] != ignore_fallback:
                conflicts.append((i, j))
    return conflicts


def kempe_four_colour(neigh, num_colors: int = 4, fallback: int = 4, logger=None):
    """
    4-colouring using Kempe chains (non-recursive).
    - Order nodes by degree (desc).
    - Try to assign a free colour.
    - If blocked, try Kempe (a,b)-chain swaps to free a colour for the node.
    - If still blocked after trying all (a,b), assign fallback (purple index).
    Returns: list[int] colour per node.
    """
    n = len(neigh)
    degree = [len(neigh[i]) for i in range(n)]
    colour = [-1] * n

    order = sorted(range(n), key=lambda i: -degree[i])  # highest degree first

    def used_colours(i):
        return {colour[j] for j in neigh[i] if colour[j] != -1}

    for i in order:
        used = used_colours(i)

        # 1) direct free colour
        free = [c for c in range(num_colors) if c not in used]
        if free:
            colour[i] = free[0]
            continue

        # 2) Kempe chain swaps to free some colour 'a'
        assigned = False
        # try each target colour 'a' (0..num_colors-1)
        for a in range(num_colors):
            # neighbours that currently block 'a'
            block_a = [j for j in neigh[i] if colour[j] == a]
            if not block_a:
                # shouldn't happen because 'a' was in used, but guard anyway
                colour[i] = a
                assigned = True
                break

            # try swapping along an (a,b)-chain containing ONE blocker of 'a'
            j0 = block_a[0]
            for b in range(num_colors):
                if b == a:
                    continue

                # build the (a,b)-component containing j0
                comp = set([j0])
                stack = [j0]
                while stack:
                    u = stack.pop()
                    for v in neigh[u]:
                        if v in comp:
                            continue
                        if colour[v] in (a, b):
                            comp.add(v)
                            stack.append(v)

                # classic Kempe condition: only swap if 'i' is NOT in the (a,b) component
                if i in comp:
                    continue

                # swap a<->b inside the component
                for v in comp:
                    colour[v] = b if colour[v] == a else a

                # re-check if 'a' is now free at i
                if a not in used_colours(i):
                    colour[i] = a
                    assigned = True
                    break
                else:
                    # revert swap if it didn't free 'a'
                    for v in comp:
                        colour[v] = a if colour[v] == b else b

            if assigned:
                break

        if not assigned:
            # 3) fallback colour (purple index)
            if logger:
                logger.warning(f"Kempe could not free a colour for node {i}; using fallback {fallback}")
            colour[i] = fallback

    return colour


def four_colour(neigh, logger, num_colour: int = 4):
    """
    Greedy 4-colour with local neighbour recolouring.
    - Colours highest-degree uncoloured node first, then its neighbours (degree-desc).
    - If node i has no free colour in {0..num_colour-1}, try to recolour one neighbour
      j to a different valid colour to free up a colour for i.
    - If that fails (bounded attempts), assign fallback colour index = num_colour.
    Returns: list[int] of colour ids (0..num_colour or fallback index).
    """
    n = len(neigh)
    degree = [len(neigh[i]) for i in range(n)]
    colour = [-1] * n
    uncol = set(range(n))

    # small guard to avoid endless oscillation when attempting recolours
    MAX_RECOLOUR_TRIES_PER_NODE = 8

    def first_free(node_idx):
        used = {colour[j] for j in neigh[node_idx] if colour[j] != -1}
        for c in range(num_colour):
            if c not in used:
                return c
        return None

    def recolour_one_neighbour(i):
        """
        Try to recolour a neighbour of i to free a colour for i.
        Pick neighbour with highest degree first; keep its colour valid
        wrt all its own neighbours (incl. i).
        Return True if a recolour succeeded; False otherwise.
        """
        target_used = {colour[j] for j in neigh[i] if colour[j] != -1}
        need = set(range(num_colour)) & target_used  # colours currently blocking i
        # sort neighbours by degree desc to try "most constrained" first
        cand = sorted([j for j in neigh[i] if colour[j] != -1],
                      key=lambda j: degree[j], reverse=True)
        for j in cand:
            cj = colour[j]
            # try an alternative colour for j that differs from all its neighbours (except itself)
            nbr_used = {colour[k] for k in neigh[j] if k != i and colour[k] != -1}
            for alt in range(num_colour):
                if alt == cj:
                    continue
                if alt in nbr_used:
                    continue
                # adopt alternative
                colour[j] = alt
                # did we free a colour for i?
                freed = first_free(i)
                if freed is not None:
                    return True
            # restore (keep original if no alt worked)
            colour[j] = cj
        return False

    logger.debug(f"Assigning colours to {n:,} nodes (greedy + neighbour recolour)")
    while uncol:
        # seed with highest-degree uncoloured node
        seed = max(uncol, key=lambda i: degree[i])
        stack = [seed]

        while stack:
            i = stack.pop()
            if i not in uncol:
                continue

            c = first_free(i)
            tries = 0
            while c is None and tries < MAX_RECOLOUR_TRIES_PER_NODE:
                tries += 1
                if not recolour_one_neighbour(i):
                    break
                c = first_free(i)

            if c is None:
                # fallback (purple index)
                c = num_colour
                logger.warning(f"No colour available for node {i}; using fallback index {c}")

            colour[i] = c
            uncol.remove(i)

            # push uncoloured neighbours ordered by degree
            nxt = [j for j in neigh[i] if j in uncol]
            nxt.sort(key=lambda j: degree[j], reverse=True)
            stack.extend(nxt)

    return colour


def build_url(base, out_fields):
    params = {
        "where": "1=1",
        "outFields": ",".join(out_fields),
        "outSR": "4326",
        "f": "geojson",
    }
    return base + "?" + urllib.parse.urlencode(params)


def download_if_needed(url: str, dest: Path, logger: Logger):
    if dest.exists() and dest.stat().st_size > 0:
        logger.debug(f"[cache] Using {dest}")
        return
    logger.debug(f"[dl] {url} -> {dest}")
    req = urllib.request.Request(url, headers={"User-Agent": "python-urllib"})
    with urllib.request.urlopen(req) as r, open(dest, "wb") as f:
        f.write(r.read())
    logger.debug(f"[ok] Saved {dest} ({dest.stat().st_size / 1024:.1f} KiB)")


def main():
    logger = setup_logger(
        log_file=Path("./_logs/uk_la_maps.log").resolve(),
        level="DEBUG",
        width=300,
    )
    logger.debug(f"Logger setup completed. Logging to {logger}")

    LAD_URL = build_url(LAD_BASE, ["LAD22CD", "LAD22NM"])

    download_if_needed(LAD_URL, LAD_PATH, logger)

    # load to verify
    lad: GeoDataFrame = gpd.read_file(LAD_PATH)  # .to_crs(3857)
    # debugs for file load
    logger.debug(f"{LAD_PATH} contents:\n{lad[['LAD22CD', 'LAD22NM']].head()}\n..."
                 f"[lad: GeoDataFrame] features: {len(lad)}, crs:{lad.crs}\n"
                 f"[lad: GeoDataFrame] geom types: {lad.geom_type.value_counts().to_dict()}\n"
                 f"[lad: GeoDataFrame] invalid: {(~lad.is_valid).sum()}\n"
                 f"[lad: GeoDataFrame] bounds: {lad.total_bounds}")  # (minx, miny, maxx, maxy)

    # ensure 4326 for web maps
    if lad.crs is None or lad.crs.to_epsg() != 4326:
        lad: GeoDataFrame = lad.to_crs(4326)
        logger.debug(f"[lad: GeoDataFrame] converted to 4326 format")

    neighbors: List = [set() for _ in range(len(lad))]
    logger.debug(f"Neighbors set:\n{neighbors[:5]}")

    geoms: pd.Series = lad.geometry.values
    len_geom = len(geoms)
    logger.debug(f"Top 5 of {len_geom,} geometry series:\n{[m_poly for m_poly in geoms][:5]}")
    logger.debug(f"Multipolygon 1:\n{geoms[0]}")

    logger.debug(f"Fetching adjacency links - lopoing through {len_geom:,} nodes.")
    for i, g in enumerate(geoms):
        for j in range(i + 1, len_geom):
            h = geoms[j]
            # quick bbox reject
            if g.bounds[2] < h.bounds[0] or h.bounds[2] < g.bounds[0] \
                    or g.bounds[3] < h.bounds[1] or h.bounds[3] < g.bounds[1]:
                continue
            # must share a boundary segment (not just a point)
            inter = g.boundary.intersection(h.boundary)
            if inter.is_empty:
                continue
            # keep only line intersections (dimension == 1)
            is_line = getattr(inter, "geom_type", "") in ("LineString", "MultiLineString")
            if not is_line and isinstance(inter, GeometryCollection):
                is_line = any(p.geom_type in ("LineString", "MultiLineString") for p in inter.geoms)
            if is_line:
                neighbors[i].add(j)
                neighbors[j].add(i)

    logger.debug(f"[adjacency] links: {sum(len(s) for s in neighbors) // 2}")

    groups_idx = resolve_groups(lad, GROUP_SPECS)

    # color_id = four_colour(neighbors, logger, num_colour=len(PALETTE) - 1)
    # color_id = kempe_four_colour(neighbors, num_colors=4, fallback=4, logger=logger)
    color_id = colour_with_groups(neighbors, groups_idx, kempe_four_colour, num_colors=4, fallback=4, logger=logger)

    logger.debug(f"Colour ID list: {color_id}")

    lad["fillColor"] = [PALETTE[min(c, len(PALETTE) - 1)] for c in color_id]

    logger.debug(f"Colour list created:\n{lad['fillColor']}")

    conflicts = find_conflicts(neighbors, color_id, ignore_fallback=4)
    logger.debug(f"[check] conflicts (non-purple): {len(conflicts):,}, purples: {sum(c == 4 for c in color_id)}")

    m = folium.Map(location=[54.5, -3.2], zoom_start=6, tiles="cartodbpositron", control_scale=True)
    logger.debug(f"Map object created: {m.get_name()}")

    # Fit to LAD bounds
    minx, miny, maxx, maxy = lad.total_bounds
    m.fit_bounds([[miny, minx], [maxy, maxx]])

    folium.GeoJson(
        data=json.loads(lad.to_json()),
        style_function=lambda f: {
            "fillColor": f["properties"]["fillColor"],
            "color": "#333",
            "weight": 0.5,
            "fillOpacity": 0.7,
        },
        tooltip=folium.GeoJsonTooltip(
            fields=[c for c in ["LAD22NM", "LAD22CD"] if c in lad.columns],
            aliases=["Name", "Code"],
        ),
    ).add_to(m)

    folium.LayerControl(collapsed=False).add_to(m)

    f_name = "LA_map_test.html"
    save_path = OUT_DIR / f_name
    m.save(save_path)
    logger.debug(f"Output written to {save_path}")

    return None


if __name__ == "__main__":
    main()
