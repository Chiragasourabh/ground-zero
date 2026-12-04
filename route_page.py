"""Page 2: sail planning."""
import pandas as pd
import streamlit as st

from common import (JS_CATEGORIES, box_feature, contour_layer, data_box, depth_grid, load_grid, map_limits,
                    render_map, require_ships, ship_layer, ukc_area, wave_layer)
from routing import BANDS, M_PER_NM, MAX_CELLS, plan_route
from ukc import barrass_squat

CB = 0.8  # block coefficient for squat on this page
WATER_LEVEL = 0.0  # depths as charted: this page has no tide input

# Harbour positions, each moved onto the nearest grid water at least 12 m deep (within about 1 km).
# The route still snaps to the nearest water deep and wide enough for the ship.
PORTS = {
    "Brest": (-4.4860, 48.3710),
    "Roscoff": (-3.9620, 48.7200),
    "Lorient": (-3.3580, 47.7300),
    "Saint-Nazaire": (-2.1980, 47.2660),
    "La Rochelle (La Pallice)": (-1.2280, 46.1580),
    "Bordeaux (Le Verdon)": (-1.0580, 45.5640),
    "Bayonne": (-1.5260, 43.5300),
    "Saint-Malo": (-2.0380, 48.6460),
    "Cherbourg": (-1.6180, 49.6500),
    "Le Havre": (0.0920, 49.4780),
    "Calais": (1.8620, 50.9700),
    "Dunkerque": (2.3520, 51.0600),
}


def picked(name):
    """A point chosen on the map ("Start here" / "Destination here"), passed in the URL as lon,lat."""
    try:
        lon, lat = (float(v) for v in st.query_params.get(name, "").split(","))
        return lon, lat
    except ValueError:
        return None


def ship_figure(draft, beam, squat):
    """The ship seen from ahead, to scale: beam across, draft below the waterline, squat dashed under the keel.
    One scale for every ship, so a bigger ship draws bigger; only very large ones are shrunk to fit."""
    s = min(3.0, 140 / beam, 60 / (draft + squat))   # px per metre; leaves room for the labels on the left
    hw, d, q = beam * s / 2, draft * s, squat * s
    cx, wl = 185, 72                                  # centre line and waterline
    fb = min(max(0.45 * d, 7), 22)                    # freeboard is not in the data: drawn in proportion to the draft
    deck, keel = wl - fb, wl + d
    r = min(hw, d + fb) * 0.3                         # round bilge
    bw, bh = hw * 0.55, min(max(0.7 * fb, 8), 15)     # bridge: half width, height
    ly = max((wl + keel) / 2 + 4, wl + 14)            # draft label, centred on the draft but kept below the waterline
    top, xl, h = deck - bh - 12, cx - hw - 12, max(keel + q, ly + 14) + 18   # room under the squat label too
    ink, grey, sky, sea, rule = "#0D2B45", "#5B7385", "#F3F7F9", "#DCE8EE", "#C9D6DF"
    card = f'x="0.5" y="0.5" width="299" height="{h - 1:.1f}" rx="7.5"'   # its own light card: reads on a light or dark sidebar
    ends = lambda x0, y0, x1, y1: (  # dimension line with open arrowheads at both ends
        f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}"/>'
        + (f'<path d="M{x0 + 4:.1f},{y0 - 3:.1f} L{x0:.1f},{y0:.1f} L{x0 + 4:.1f},{y0 + 3:.1f} '
           f'M{x1 - 4:.1f},{y1 - 3:.1f} L{x1:.1f},{y1:.1f} L{x1 - 4:.1f},{y1 + 3:.1f}"/>' if y0 == y1 else
           f'<path d="M{x0 - 3:.1f},{y0 + 4:.1f} L{x0:.1f},{y0:.1f} L{x0 + 3:.1f},{y0 + 4:.1f} '
           f'M{x1 - 3:.1f},{y1 - 4:.1f} L{x1:.1f},{y1:.1f} L{x1 + 3:.1f},{y1 - 4:.1f}"/>' if d > 9 else ""))
    hull = (f"M{cx - hw:.1f},{deck:.1f} H{cx + hw:.1f} V{keel - r:.1f} Q{cx + hw:.1f},{keel:.1f} {cx + hw - r:.1f},{keel:.1f} "
            f"H{cx - hw + r:.1f} Q{cx - hw:.1f},{keel:.1f} {cx - hw:.1f},{keel - r:.1f} Z")
    parts = [
        f'<rect {card} fill="{sky}"/>',
        f'<path d="M0.5,{wl} H299.5 V{h - 8:.1f} A7.5,7.5 0 0 1 292,{h - 0.5:.1f} H8 A7.5,7.5 0 0 1 0.5,{h - 8:.1f} Z" fill="{sea}"/>',
        f'<path d="{hull}" fill="{ink}"/>',
        f'<rect x="{cx - bw:.1f}" y="{deck - bh:.1f}" width="{2 * bw:.1f}" height="{bh:.1f}" fill="{sky}" stroke="{ink}" stroke-width="1.5"/>',
        f'<rect x="{cx - bw + 3:.1f}" y="{deck - bh + 3:.1f}" width="{max(2 * bw - 6, 1):.1f}" height="2.5" fill="{ink}" opacity=".7"/>',
        f'<line x1="0.5" y1="{wl}" x2="299.5" y2="{wl}" stroke="#2E6F95" stroke-width="1.5"/>',
        f'<path d="M{cx - hw + r:.1f},{keel + q:.1f} H{cx + hw - r:.1f}" stroke="{ink}" stroke-dasharray="3 3"/>' if q >= 1 else "",
        f'<g stroke="{grey}" stroke-width="1" fill="none">',
        f'<line x1="{cx - hw:.1f}" y1="{deck - 2:.1f}" x2="{cx - hw:.1f}" y2="{top - 4:.1f}"/>',
        f'<line x1="{cx + hw:.1f}" y1="{deck - 2:.1f}" x2="{cx + hw:.1f}" y2="{top - 4:.1f}"/>',
        ends(cx - hw, top, cx + hw, top), ends(xl, wl, xl, keel), "</g>",
        f'<text x="{cx}" y="{top - 6:.1f}" text-anchor="middle" font-size="12" font-weight="600" fill="{ink}">Beam {beam:.1f} m</text>',
        f'<text x="{xl - 6:.1f}" y="{ly:.1f}" text-anchor="end" font-size="12" font-weight="600" fill="{ink}">Draft {draft:.1f} m</text>',
        f'<text x="{xl - 6:.1f}" y="{ly + 14:.1f}" text-anchor="end" font-size="11" fill="{grey}">+ squat {squat:.2f} m</text>'
        if squat > 0 else "",
        f'<text x="290" y="{h - 6:.1f}" text-anchor="end" font-size="10" fill="{grey}">seen from ahead, to scale</text>',
        f'<rect {card} fill="none" stroke="{rule}"/>',
    ]
    return (f'<div><svg viewBox="0 0 300 {h:.1f}" width="100%" role="img" '
            f'aria-label="Ship seen from ahead: beam {beam:.1f} m, draft {draft:.1f} m">{"".join(parts)}</svg></div>')


picked_src, picked_dst, picked_ship = picked("start"), picked("dest"), st.query_params.get("ship")

ships = require_ships()
grid = load_grid()
sb = st.sidebar

ship_view = sb.empty()  # the ship drawn to scale, above the title; filled once draft and beam are known
sb.title("Sail planning")
sb.caption("Finds a short, safe route for the ship's draft and width, and marks where to take care.")

if grid is None:
    sb.warning("No bathymetry grid found. Run `docker compose run --rm --build preprocess`, then rebuild.")
    st.stop()

# ---------- Ship ----------
status_by_id = dict(zip(ships["id_ano"], ships["Statut_de_navigation"].astype(str)))
ids = ships["id_ano"].tolist()
ship_id = sb.selectbox("Ship", ids, index=ids.index(picked_ship) if picked_ship in ids else 0,
                       format_func=lambda i: f"{i} ({status_by_id.get(i, '')})", key="route_ship")
ship = ships.loc[ships["id_ano"] == ship_id].iloc[0]
recorded = float(ship["Tirant_d_eau"]) if pd.notna(ship["Tirant_d_eau"]) else 0.0

c1, c2 = sb.columns(2)
draft = c1.number_input("Draft T (m)", 0.1, 30.0, max(0.1, recorded), 0.1, key=f"rdraft_{ship_id}",
                        help=f"Pre-filled from the ship data ({recorded:.2f} m).")
beam = c2.number_input("Beam (m)", 2.0, 80.0, 25.0, 1.0, key=f"beam_{ship_id}",
                       help="Ship width. Not in the ship file, so enter it here.")
speed = sb.number_input("Speed (knots)", 1.0, 30.0, 10.0, 0.5, key="rspeed",
                        help="Squat at this speed is always added to the draft.")
squat = barrass_squat(CB, speed, False)
teff = draft + squat
ship_view.markdown(ship_figure(draft, beam, squat), unsafe_allow_html=True)

# ---------- Start and destination ----------
sb.subheader("Voyage")
src_mode = sb.radio("Start", ["Ship position", "Port", "Coordinates"], index=2 if picked_src else 0,
                    horizontal=True, key="src_mode")
if src_mode == "Ship position":
    src = (float(ship["Longitude"]), float(ship["Latitude"]))
elif src_mode == "Port":
    src = PORTS[sb.selectbox("Start port", list(PORTS), key="sport")]
else:
    slon, slat = picked_src or (float(ship["Longitude"]), float(ship["Latitude"]))
    a, b = sb.columns(2)
    src = (b.number_input("Start lon", value=slon, format="%.4f", key="slon"),
           a.number_input("Start lat", value=slat, format="%.4f", key="slat"))

dst_mode = sb.radio("Destination", ["Another ship", "Port", "Coordinates"], index=2 if picked_dst else 1,
                    horizontal=True, key="dst_mode")
others = [i for i in ids if i != ship_id]
if dst_mode == "Another ship" and others:
    far = ships.loc[ships["id_ano"] != ship_id].assign(
        d=lambda d: (d["Longitude"] - src[0]) ** 2 + (d["Latitude"] - src[1]) ** 2)["d"].idxmax()
    default = others.index(ships.loc[far, "id_ano"])
    dst_id = sb.selectbox("Destination ship", others, index=default, key=f"dst_{ship_id}")
    d = ships.loc[ships["id_ano"] == dst_id].iloc[0]
    dst = (float(d["Longitude"]), float(d["Latitude"]))
    dst_label = f"Ship {dst_id}"
elif dst_mode == "Port":
    dst_label = sb.selectbox("Destination port", list(PORTS), key="dport")
    dst = PORTS[dst_label]
else:
    w, s, e, n = grid.bounds()
    dlon, dlat = picked_dst or (round((w + e) / 2, 4), round((s + n) / 2, 4))
    a, b = sb.columns(2)
    dst = (b.number_input("Dest lon", value=dlon, format="%.4f", key="dlon"),
           a.number_input("Dest lat", value=dlat, format="%.4f", key="dlat"))
    dst_label = "Destination"
sb.caption("Tip: click the map and choose Start here or Destination here.")

with sb.expander("Safety rules"):
    min_ukc = st.select_slider("Minimum UKC", options=[10, 20, 50], value=20,
                               format_func=lambda v: f"{v}%", key="rminukc",
                               help="Water with less clearance than this is avoided.")
    width_factor = st.slider("Clear width needed (x beam)", 1.0, 8.0, 3.0, 0.5, key="rwf")
    side_margin = st.number_input("Extra side margin (m)", 0, 1000, 50, 10, key="rmargin")
    preference = st.slider("Route preference", 0.0, 5.0, 1.5, 0.5, key="rpref",
                           help="0 = shortest possible. Higher = goes further to stay in deeper water.")
    st.caption("0 is shortest, 5 is safest.")
    pad_km = st.slider("Search corridor around the voyage (km)", 2, 60, 15, key="rpad")

results = sb.container()

# Same layers as UKC what-if
sb.subheader("Layers")
show_ukc = sb.checkbox("UKC colours", value=True, key="rukc")
opacity = sb.slider("UKC opacity", 0.1, 1.0, 0.65, 0.05, disabled=not show_ukc, key="rukcop")
show_contours = sb.checkbox("Bathymetry contours", value=True, key="rcont")
show_waves = sb.checkbox("Wave drift (animated)", value=True, key="rwaves")
show_ships = sb.checkbox("All ships (coloured by their own UKC)", value=True, key="rships")


# ---------- Plan (cached: same inputs give an instant answer) ----------
@st.cache_data(show_spinner="Planning route...", max_entries=32)
def cached_plan(_grid, grid_key, src, dst, water_level, teff, beam, width_factor, side_margin,
                min_ukc, preference, pad_km):
    return plan_route(_grid, src, dst, water_level=water_level, teff=teff, beam=beam,
                      width_factor=width_factor, side_margin=side_margin, min_ukc=min_ukc,
                      preference=preference, pad_km=pad_km)


# r = cached_plan(grid, grid.bounds(), src, dst, WATER_LEVEL, round(teff, 3), beam, width_factor,
#                 side_margin, min_ukc, preference, pad_km)

# Widen the corridor automatically when land or shallows block every route inside it
gw, gs, ge, gn = grid.bounds()
used_pad = pad_km
while True:
    r = cached_plan(grid, grid.bounds(), src, dst, WATER_LEVEL, round(teff, 3), beam, width_factor,
                    side_margin, min_ukc, preference, used_pad)
    w, s, e, n = r["box"]
    covers_all = w <= gw and s <= gs and e >= ge and n >= gn
    if "error" not in r or "outside the bathymetry" in r["error"] or covers_all:
        break
    used_pad *= 2  # 15 -> 30 -> 60 -> 120 km ... until a route is found or the whole map is used

if used_pad != pad_km:
    sb.info(f"The direct corridor was blocked, so the search was widened to {used_pad} km.")

# ---------- Sidebar results ----------
with results:
    st.subheader("Route")
    if "error" in r:
        st.error(r["error"])
        st.caption("Try a lower minimum UKC, a smaller width factor, or a wider search corridor.")
    else:
        m1, m2 = st.columns(2)
        m1.metric("Distance", f"{r['length_nm']:.1f} nm",
                  delta=f"+{(r['length_nm'] / max(r['straight_nm'], 1e-6) - 1) * 100:.0f}% vs straight",
                  delta_color="off")
        hours = r["length_nm"] / speed
        m2.metric("Time at speed", f"{int(hours)} h {int(round((hours % 1) * 60)):02d} min")
        m3, m4 = st.columns(2)
        m3.metric("Confidence", f"{r['conf_mean']:.0f}%", delta=f"lowest {r['conf_min']:.0f}%",
                  delta_color="off")
        m4.metric("Lowest UKC", f"{r['min_ukc']:.0f}%", delta=f"min depth {r['min_h']:.1f} m",
                  delta_color="off")
        st.caption(f"Draft {draft:.2f} m + squat {squat:.2f} m at {speed:.1f} kn = {teff:.2f} m.")
        st.caption(f"Needs {r['clear_need']:.0f} m clear water each side of the track. "
                   f"Grid cells are about {r['cell_m']:.0f} m, so narrower channels can't be resolved.")
        for snap in r["snaps"]:
            if snap["moved_m"] > r["cell_m"]:
                where = "starts" if snap["name"] == "start" else "ends"
                msg = (f"The {snap['name']} is in water too shallow or narrow for this ship. The safe route "
                       f"{where} at the nearest sailable point, {snap['moved_m'] / M_PER_NM:.2f} nm away "
                       f"(red dashed line on the map). That stretch is not covered by the route.")
                (st.error if snap["moved_m"] > 1000 else st.warning)(msg)

        zones = sorted(r["zones"], key=lambda z: (-z["band"], z["conf"]))
        if zones:
            with st.expander(f"Take care: {len(zones)} stretch{'es' if len(zones) > 1 else ''}", expanded=True):
                for z in zones:
                    b = BANDS[z["band"]]
                    lon, lat = z["coords"][0]
                    st.markdown(
                        f"<div style='border-left:5px solid {b['color']};padding:2px 8px;margin:6px 0'>"
                        f"<b>{b['name']}</b>, {z['length_m'] / M_PER_NM:.2f} nm from {lat:.4f}, {lon:.4f}<br>"
                        f"<span style='font-size:0.85em'>Lowest UKC {z['min_ukc']:.0f}%, "
                        f"nearest shallows {z['min_clear']:.0f} m, confidence {z['conf']:.0f}%</span></div>",
                        unsafe_allow_html=True)
        else:
            st.success("No caution stretches on this route.")

        legs = pd.DataFrame(r["legs"])
        with st.expander(f"Waypoints ({len(legs) + 1})"):
            wp = pd.DataFrame([{"WP": i, "Lat": lat, "Lon": lon} for i, (lon, lat) in enumerate(r["waypoints"])])
            wp["Course to next (°)"] = list(legs["course_deg"].round(0)) + [None]
            wp["Leg (nm)"] = list(legs["dist_nm"].round(2)) + [None]
            st.dataframe(wp.round({"Lat": 5, "Lon": 5}), hide_index=True, use_container_width=True)
            st.download_button("Download waypoints (CSV)", wp.to_csv(index=False),
                               file_name=f"route_{ship_id}.csv", mime="text/csv")
    st.divider()

# ---------- Map payload: the UKC what-if map, coloured over the whole map, plus the voyage ----------
box = r["box"]
payload = {"maxBounds": map_limits(grid, ships), "fitBounds": [[box[0], box[1]], [box[2], box[3]]],
           "viewKey": f"route|{ship_id}|{src}|{dst}|{pad_km}",
           "categories": JS_CATEGORIES, "teff": teff, "opacity": opacity, "showUkc": show_ukc,
           "image": None, "detail": None, "stride": 1, "stats": None, "hover": None, "aoi": box_feature(box),
           "contours": contour_layer(show_contours), "waves": wave_layer(show_waves),
           "ships": ship_layer(ships, grid, WATER_LEVEL, ship_id, teff, everyone=show_ships),
           # Sail planning's own layers (route_layer.html)
           "shipId": ship_id, "src": src, "dst": dst, "dstLabel": dst_label, "bands": BANDS,
           "error": r.get("error"), "route": None, "game": None}

if show_ukc:  # risk colours at this ship's draft plus squat: the whole map, sharper over the corridor
    whole = ukc_area(grid, grid.bounds(), data_box(grid, ships), WATER_LEVEL, round(teff, 3))
    near = ukc_area(grid, grid.bounds(), box, WATER_LEVEL, round(teff, 3))  # the analysis area, as in UKC what-if
    payload["image"] = whole["image"] if whole else None
    if near:
        payload.update(stats=near["stats"], stride=near["stride"],
                       detail=near["image"] if whole and near["stride"] < whole["stride"] else None)

# Water depth in the corridor, on the cells the route search used: the hover readout and the Sail it game
win = grid.window(*box, max_cells=MAX_CELLS)
if win is not None:
    payload["hover"] = depth_grid(win, WATER_LEVEL - win["z"])

if "error" not in r:
    payload["route"] = {
        "segments": [{"coords": s["coords"], "band": s["band"], "conf": s["conf"],
                      "min_ukc": s["min_ukc"], "min_clear": s["min_clear"], "length_nm": s["length_m"] / M_PER_NM}
                     for s in r["segments"]],
        "waypoints": [{"lon": lon, "lat": lat,
                       "course": r["legs"][i]["course_deg"] if i < len(r["legs"]) else None,
                       "leg_nm": r["legs"][i]["dist_nm"] if i < len(r["legs"]) else None}
                      for i, (lon, lat) in enumerate(r["waypoints"])],
        "connectors": [{"from": list((src, dst)[i]), "to": list(sn["lonlat"]), "moved_m": sn["moved_m"], "name": sn["name"]}
                       for i, sn in enumerate(r["snaps"]) if sn["moved_m"] > r["cell_m"]],
        "length_nm": r["length_nm"], "conf": r["conf_mean"], "conf_min": r["conf_min"],
        "min_ukc": r["min_ukc"], "hours": r["length_nm"] / speed, "speed": speed, "ship": ship_id, "teff": teff,
    }
    payload["game"] = {"draft": draft, "cb": CB, "speed": speed}

render_map(payload, "route_layer.html")
