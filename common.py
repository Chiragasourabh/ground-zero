"""Shared loading, styling and map rendering for both pages."""
import base64
import io
import json
import os
from pathlib import Path

import pandas as pd
import numpy as np
import streamlit as st
import streamlit.components.v1 as components
from PIL import Image
from scipy.spatial import cKDTree

from ukc import CAT_RGB, CATEGORIES, NO_DATA_COLOR, BathyGrid, classify, classify_depth, ukc_percent

HERE = Path(__file__).parent
DATA = os.getenv("DATA_DIR", str(HERE / "data"))
SHIPS_CSV = os.getenv("CSV_PATH", f"{DATA}/ship_to_daftvalues.csv")
CONTOURS_JSON = f"{DATA}/contours.json"
WAVES_CSV = f"{DATA}/wave_interpolated.csv"
GRID_NPY, GRID_META = f"{DATA}/bathy_grid.npy", f"{DATA}/bathy_grid.json"

MAX_IMAGE_CELLS = 3_000_000   # UKC colours are thinned above this (the whole map comes out at about 600 m a pixel)
MAX_HOVER_CELLS = 250_000     # per-cell depths for the hover readout are sent only below this
WAVE_REACH_DEG = 0.1          # no wave point this close means no wave data here (as in the wave layer's click readout)

FULLSCREEN_CSS = """
<style>
  [data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"], footer { display:none !important; }
  .block-container, [data-testid="stMainBlockContainer"] { padding:0 !important; max-width:100% !important; }
  section.main [data-testid="stVerticalBlock"], [data-testid="stMain"] [data-testid="stVerticalBlock"] { gap:0 !important; }
  [data-testid="stMain"], section.main { overflow:hidden; }
  iframe { height:100vh !important; width:100% !important; display:block; border:0; }
  /* Logo bigger than st.logo's 32 px cap, and white on the dark theme (it follows the system setting) */
  [data-testid="stSidebarHeader"] [data-testid="stLogo"] { height:3rem; max-width:100%; }
  @media (prefers-color-scheme: dark) { [data-testid="stLogo"] { filter:invert(1); } }
</style>
"""


# ---------- Loading (cached) ----------
@st.cache_data
def load_ships(path):
    """Ships with a position, keeping only those the maps show: near wave data and inside the map area."""
    df = pd.read_csv(path)
    df = df.dropna(subset=["Latitude", "Longitude"]).copy()
    df["id_ano"] = df["id_ano"].astype(str)
    waves = wave_area()
    if waves is not None:
        dist, _ = waves["tree"].query(_on_sphere(df["Longitude"], df["Latitude"]))
        w, s, e, n = waves["box"]
        df = df[(dist <= 2 * np.sin(np.radians(WAVE_REACH_DEG) / 2))  # chord length for that angle
                & df["Longitude"].between(w, e) & df["Latitude"].between(s, n)]
    return df.sort_values("id_ano").reset_index(drop=True)


@st.cache_resource
def load_grid():  # memory-mapped, shared by all sessions
    if os.path.exists(GRID_NPY) and os.path.exists(GRID_META):
        return BathyGrid(GRID_NPY, GRID_META)
    return None


@st.cache_data
def load_contours(path):
    with open(path) as f:
        data = json.load(f)
    zmin, zmax = data["zmin"], data["zmax"]
    feats = []
    for line in data["lines"]:
        t = (line["depth"] - zmin) / ((zmax - zmin) or 1)  # 0 deepest, 1 shallowest
        r, g, b = int(10 + 140 * t), int(40 + 170 * t), int(120 + 135 * t)
        feats.append({"type": "Feature",
                      "geometry": {"type": "LineString", "coordinates": line["path"]},
                      "properties": {"depth": line["depth"], "color": f"#{r:02x}{g:02x}{b:02x}"}})
    return {"type": "FeatureCollection", "features": feats}


@st.cache_data
def load_waves(path):
    """Compact [lat, lon, speed, direction] rows (~250 KB as JSON) for the animated wave arcs."""
    df = pd.read_csv(path, usecols=["latitude", "longitude", "stokes_speed", "stokes_direction"]).dropna()
    df = df[df["stokes_speed"] > 0]
    return [[round(a, 4), round(o, 4), round(s, 4), round(d, 1)] for a, o, s, d in
            zip(df["latitude"], df["longitude"], df["stokes_speed"], df["stokes_direction"])]


def wave_layer(show):
    if show and os.path.exists(WAVES_CSV):
        return load_waves(WAVES_CSV)
    return None


def _on_sphere(lon, lat):
    """Unit vectors, so distances in a KD-tree follow the angle between points."""
    lon, lat = np.radians(np.asarray(lon, dtype=float)), np.radians(np.asarray(lat, dtype=float))
    return np.c_[np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)]


@st.cache_resource
def wave_area():
    """Where there is wave data: a KD-tree of the wave points, and the lon/lat box of the points that also have
    depth data under them (the few off the depth grid, such as those in the Mediterranean, would stretch the
    map over areas with no UKC colours). None without the file."""
    if not os.path.exists(WAVES_CSV):
        return None
    pts = np.asarray(load_waves(WAVES_CSV))  # lat, lon, speed, direction
    lat, lon = pts[:, 0], pts[:, 1]
    grid = load_grid()
    on_grid = ~np.isnan(grid.sample(lon, lat)) if grid is not None else np.ones(len(pts), dtype=bool)
    lon_in, lat_in = (lon[on_grid], lat[on_grid]) if on_grid.any() else (lon, lat)
    return {"tree": cKDTree(_on_sphere(lon, lat)),
            "box": (float(lon_in.min()), float(lat_in.min()), float(lon_in.max()), float(lat_in.max()))}


def data_box(grid, ships):
    """The area the maps show, as (w, s, e, n): where there are both waves and depths, else the depth grid,
    else the ships."""
    waves = wave_area()
    if waves is not None:
        return waves["box"]
    if grid is not None:
        return grid.bounds()
    return (ships["Longitude"].min(), ships["Latitude"].min(), ships["Longitude"].max(), ships["Latitude"].max())


# Categories for the browser; infinite ends become large numbers for JSON
JS_CATEGORIES = [{**c, "lo": max(c["lo"], -1e9), "hi": min(c["hi"], 1e9)} for c in CATEGORIES]


def png_data_url(rgba):
    buf = io.BytesIO()
    Image.fromarray(rgba, "RGBA").save(buf, format="PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def cat_name(i):
    return CATEGORIES[i]["name"] if i >= 0 else "No bathymetry here"


def cat_color(i):
    return CATEGORIES[i]["color"] if i >= 0 else NO_DATA_COLOR


def require_ships():
    if not os.path.exists(SHIPS_CSV):
        st.error(f"Ship file not found at {SHIPS_CSV}. Put ship_to_daftvalues.csv in the data folder and rebuild.")
        st.stop()
    return load_ships(SHIPS_CSV)


def contour_layer(show):
    if show and os.path.exists(CONTOURS_JSON):
        return load_contours(CONTOURS_JSON)
    return None


def map_limits(grid, ships):
    """Hard pan and zoom limit, [[w, s], [e, n]]: the data area, so the map never shows where there is no data.
    load_ships keeps only the ships inside it."""
    w, s, e, n = data_box(grid, ships)
    return [[w, s], [e, n]]


def box_feature(box):
    w, s, e, n = box
    return {"type": "Feature", "properties": {}, "geometry": {
        "type": "Polygon", "coordinates": [[[w, s], [e, s], [e, n], [w, n], [w, s]]]}}


# ---------- Map layers shared by both pages ----------
def depth_grid(win, h):
    """Water depth per cell for the browser (hover readout, Sail it game): decimetres as little-endian
    int16 in base64, -32768 where there is no data."""
    dm = np.where(np.isnan(h), -32768, np.round(np.clip(h, -3000, 3000) * 10)).astype("<i2")
    return {"w": win["w"], "s": win["s"], "cell": win["cell"], "nx": int(h.shape[1]), "ny": int(h.shape[0]),
            "depth_dm": base64.b64encode(dm.tobytes()).decode()}


@st.cache_data(max_entries=16, show_spinner="Colouring the map by UKC...")
def ukc_area(_grid, grid_key, box, water_level, teff):
    """UKC inside a lon/lat box at effective draft teff: the colour overlay, the share of water in each
    category, the lowest UKC, and depth per cell for the hover readout (small boxes only).
    None when the box misses the grid. grid_key stands in for the grid in the cache key."""
    win = _grid.window(*box, max_cells=MAX_IMAGE_CELLS)
    if win is None:
        return None
    h = water_level - win["z"]
    cat = classify_depth(h, teff)
    wet = cat >= 0
    rgba = np.zeros(cat.shape + (4,), dtype=np.uint8)
    rgba[wet, :3] = CAT_RGB[cat[wet]]
    rgba[wet, 3] = 255
    counts = np.bincount(cat[wet], minlength=len(CATEGORIES))  # wet cells in each category
    return {"image": {"url": png_data_url(to_web_mercator(np.flipud(rgba), win["s"], win["n"])),  # row 0 = north
                      "bounds": [[win["s"], win["w"]], [win["n"], win["e"]]]},
            "stride": win["stride"],
            "stats": {c["name"]: float(n) / counts.sum() * 100 for c, n in zip(CATEGORIES, counts)} if wet.any() else None,
            "min_ukc": float(ukc_percent(h[wet].min(), teff)) if wet.any() else None,
            "hover": depth_grid(win, h) if h.size <= MAX_HOVER_CELLS else None}


def ship_layer(ships, grid, water_level, selected, selected_draft, everyone=True):
    """Ships as GeoJSON points coloured by their UKC at their own recorded draft. The selected ship uses
    the draft set in the sidebar and is drawn last, on top; with everyone=False it is the only one."""
    lon, lat = ships["Longitude"].to_numpy(dtype=float), ships["Latitude"].to_numpy(dtype=float)
    hs = water_level - grid.sample(lon, lat) if grid is not None else np.full(len(ships), np.nan)
    sel = (ships["id_ano"] == selected).to_numpy()
    drafts = np.where(sel, selected_draft, pd.to_numeric(ships["Tirant_d_eau"], errors="coerce").to_numpy())
    with np.errstate(invalid="ignore", divide="ignore"):
        uk = np.where((hs > 0) & (drafts > 0), ukc_percent(hs, drafts), np.nan)
    cats = classify(uk)
    nan_none = lambda v, d: None if np.isnan(v) else round(float(v), d)
    feats = []
    for i, r in enumerate(ships.itertuples(index=False)):
        if not (everyone or sel[i]):
            continue
        feats.append({"type": "Feature",
                      "geometry": {"type": "Point", "coordinates": [float(lon[i]), float(lat[i])]},
                      "properties": {"id": r.id_ano, "statut": str(r.Statut_de_navigation),
                                     "draft": nan_none(drafts[i], 2), "h": nan_none(hs[i], 2),
                                     "ukc": nan_none(uk[i], 1), "category": cat_name(int(cats[i])),
                                     "color": cat_color(int(cats[i])), "selected": bool(sel[i])}})
    feats.sort(key=lambda f: f["properties"]["selected"])  # selected ship drawn last, on top
    return {"type": "FeatureCollection", "features": feats}


def render_map(payload, page_layer=None, height=900):
    """The map both pages share (map_template.html), with the wave layer and, if given, a page's own
    layers (an HTML file of styles, elements and script that runs on top of the shared map)."""
    html = (HERE / "map_template.html").read_text()
    html = html.replace("__WAVE_LAYER__", (HERE / "wave_layer.html").read_text())
    html = html.replace("__PAGE_LAYER__", (HERE / page_layer).read_text() if page_layer else "")
    html = html.replace("__DATA__", json.dumps(payload, separators=(",", ":")).replace("</", "<\\/"))
    components.html(html, height=height)


# Port view: the Cork Harbour sim in port_view/ (plain HTML/JS). A declared component makes Streamlit
# serve the folder with proper content types, so its ES modules and image load without a second server.
# Declared here because Streamlit only allows it in an importable module, not in a page script.
port_view = components.declare_component("port_view", path=str(HERE / "port_view"))


def to_web_mercator(rgba, south, north):
    """Leaflet stretches image overlays evenly in Web Mercator, but the grid rows are even in
    latitude. Resample the rows (image row 0 = north) so the overlay lines up with the map."""
    ny = rgba.shape[0]
    merc = lambda lat: np.log(np.tan(np.pi / 4 + np.radians(lat) / 2))
    y_top, y_bottom = merc(north), merc(south)
    y = y_top + (np.arange(ny) + 0.5) * (y_bottom - y_top) / ny        # centre of each output row
    lat = np.degrees(2 * np.arctan(np.exp(y)) - np.pi / 2)
    src = np.floor((north - lat) / (north - south) * ny).astype(int).clip(0, ny - 1)
    return rgba[src]
