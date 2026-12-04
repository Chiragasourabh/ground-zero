<p align="center">
  <img src="assets/logo.png" alt="groundzero" width="360">
</p>

<p align="center"><b>Grounding-risk and under-keel clearance tools for ships, on real seabed data.</b><br>
Built for the Ocean Hackathon. Prototype, not for navigation.</p>

---

GroundZero answers one question for a ship: **how much water is under the keel, here, at this draft, speed and water level?** The answer, under-keel clearance (UKC), is computed from SHOM HOMONIM bathymetry of the French Atlantic and Channel coasts. It is shown three ways:

| Page | What it does |
| --- | --- |
| **UKC what-if** | Pick a ship, change its draft, water level and speed, and see the UKC of every cell around it on the map. |
| **Sail planning** | Finds a short, safe route for the ship's draft and beam, marks the stretches that need care, then lets you sail it yourself. |
| **Port view** | A Cork Harbour simulator: steer a vessel with the keyboard and watch the clearance under it change live. |

For the demo only Sail planning is shown, at the app's root URL. UKC what-if and Port view are hidden in [`app.py`](app.py); uncomment their lines to bring them back.

## UKC what-if

- Choose any of the ~1,000 ships inside the wave data (see [Data](#data)). Draft is pre-filled from the ship's record and can be edited.
- Set the water level (tide or surge) and optionally add squat at a chosen speed, block coefficient and waterway type.
- The map colours every bathymetry cell by UKC category, for a radius around the ship or the whole map. Hover the sea for its water depth, UKC and wave drift; hover a ship for its UKC and the wave drift where it lies.
- The sidebar shows UKC at the ship's position, the maximum draft for a target UKC, and the water level that target needs.
- Every other ship is coloured by its own UKC at its recorded draft.

## Sail planning

Choose a start and destination (ship position, one of 12 French ports, another ship, or a click on the map). By default the voyage runs from the selected ship's position to Brest. Depths are as charted, with no tide, and squat at the chosen speed is always added to the draft. Above the page title, the ship is drawn to scale as seen from ahead, with its beam, draft and squat. The planner:

1. Cuts the depth grid to a corridor around the voyage.
2. Marks a cell sailable when UKC is at least the minimum (10, 20 or 50%) **and** there is enough clear water either side: `beam × width factor / 2 + side margin`.
3. Weights each cell by depth risk and closeness to shallows. A preference slider trades distance for safety.
4. Runs Dijkstra on the 8-connected grid, then straightens the path into legs that stay in sailable water.
5. Scores confidence along the track from UKC margin and clearance, and splits it into *Confident*, *Status* and *Caution* stretches.

If land or shallows block the corridor, the search widens automatically (15, 30, 60 km and so on). Waypoints with courses and leg lengths can be downloaded as CSV.

The map is the UKC what-if map with the voyage on top: the same layer list (UKC colours, bathymetry contours, analysis area, ships, wave drift) and the same legend. UKC colours cover the whole map at the ship's draft plus squat, in full detail inside the search corridor, which is the analysis area. Every ship is coloured by its own UKC. Hover the sea for depth, UKC and wave drift, or a ship, a route stretch or a waypoint for its details. The route summary and the Sail it panel can be dragged anywhere on the map by their top bar, or minimised to it; both stay put when the page reruns. The moon button left of the zoom buttons switches the map to night mode: dark panels and tooltips, a darkened base map, and light lines where they were navy, with the UKC, contour and ship colours unchanged. The browser remembers the choice; until one is made, the map follows the app's light or dark theme.

### Sail it

The planned time assumes full speed all the way. In shallow water, squat grows with speed squared and eats into the clearance, so a careful ship slows down. The **Sail it** panel shows the gap:

- **Plan says / Water says.** *Plan says* is distance over speed. *Water says* sails the same route but slows wherever UKC would drop below 50%, never below 5 kn steerage.
- **Simulate the route.** Plays the planned route back on the map with both times. The map flies in close to the ship and follows it; zoom out to see more, or press <kbd>V</kbd> to stop following.
- **Sail.** Take the helm with <kbd>W</kbd><kbd>A</kbd><kbd>S</kbd><kbd>D</kbd> or the arrow keys and sail the route yourself without going aground.
- **Plot my route.** Click your own waypoints, set a speed per leg, and race it against the water. The race zooms in and follows your ship the same way, with the water's pace as a hollow dot.

## Port view

A standalone HTML/JS simulator of Cork Harbour, served inside the app as a Streamlit component.

- Steer with <kbd>W</kbd><kbd>A</kbd><kbd>S</kbd><kbd>D</kbd> or the arrows, <kbd>Space</kbd> to stop, <kbd>V</kbd> to switch between port and bridge view, <kbd>R</kbd> to reset.
- Vessel presets, a draft slider and a 48-hour tide slider.
- A keel view of the next 2 km of track, and an advisory with UKC now, squat, the worst point ahead, the maximum safe speed and the next safe tide window.
- The seabed and tide here are **synthetic** stand-ins (see [Limitations](#limitations)).

## How UKC is calculated

```
h      = water level − seabed elevation          (water depth, m)
T_eff  = draft + squat                           (effective draft, m)
squat  = Cb × V² / 100   (open water)            (Barrass, m; V in knots)
       = Cb × V² / 50    (confined channel)
UKC %  = (h − T_eff) / T_eff × 100
```

| Category | UKC |
| --- | --- |
| Critical | below 10% |
| Very shallow water | 10 to 20% |
| Shallow water | 20 to 50% |
| Medium deep water | 50 to 200% |
| Deep water | above 200% |

The maths lives in [`ukc.py`](ukc.py) (Python pages) and [`port_view/ukc.js`](port_view/ukc.js) (Port view).

## Data

| File | Source | In git |
| --- | --- | --- |
| `data/ship_to_daftvalues.csv` | 1,219 anonymised ships: position, AIS navigation status, draft | yes |
| `data/contours.json` | Depth contours every 5 m, built by `preprocess_bathy.py` | yes |
| `data/bathy_grid.npy` + `.json` | 0.002° (~200 m) depth grid, float16, built by `preprocess_bathy.py` | yes (57 MB) |
| `data/wave_interpolated.csv` | Wave drift (Stokes speed and direction) on a ~0.04° grid, for the animated wave layer | yes |
| `data/bathymetry.csv` | Raw XYZ export of HOMONIM (~1.3 GB) | **no** |
| `MNT_FACADE_ATLANTIQUE_HOMONIM_NM/` | SHOM HOMONIM 100 m DTM, Atlantic façade, referenced to mean sea level | **no** |

The grid covers roughly 6° W to 5.8° E and 43.3° N to 52.9° N, from Bayonne to Dunkerque. The HOMONIM DTM is published by SHOM ([data.shom.fr](https://data.shom.fr)).

The maps show only where there are both wave data and depths (6° W to 4.67° E, 43.33° N to 52.83° N): they can't be panned past it, or zoomed out far enough to show anything outside it. Ships outside that area, or with no wave point within 0.1° (about 11 km), are left out. That drops the ones west of 6° W, a few in Spanish ports just south of 43.33° N, and those berthed in ports and rivers the wave data doesn't reach, such as Dunkerque, Ostend, Saint-Nazaire, and up the Gironde and the Seine. 1,006 of the 1,219 ships remain.

## Running it

The depth grid and contours are in git, so a fresh clone can go straight to step 2.

### 1. Rebuild the depth grid (optional)

Only needed to change the grid resolution or contours. Download the HOMONIM Atlantic DTM into `MNT_FACADE_ATLANTIQUE_HOMONIM_NM/`, then:

```bash
pip install rasterio pyproj numpy pandas   # extract_bathy.py only

# Raster to XYZ CSV (longitude, latitude, depth)
python extract_bathy.py xyz \
  MNT_FACADE_ATLANTIQUE_HOMONIM_NM/DONNEES/MNT_ATL100m_HOMONIM_WGS84_NM_ZNEG.asc \
  -o data/bathymetry.csv

# CSV to grid + contours (streams the CSV, so it never loads 1.3 GB at once)
docker compose run --rm --build preprocess
```

Without Docker, the last step is `python preprocess_bathy.py`. Grid cell size, contour step and smoothing are set by environment variables in [`docker-compose.yml`](docker-compose.yml).

`extract_bathy.py` also has `info` (describe a raster) and `points` (sample depths at your own coordinates) modes; run it with `-h` for details.

### 2. Start the app

With Docker:

```bash
docker compose up --build
```

Without Docker (Python 3.11):

```bash
pip install -r requirements.txt
streamlit run app.py
```

Open http://localhost:8501. Data is read from the `data/` folder next to the code; set `DATA_DIR` to read it from somewhere else.

### Streamlit Community Cloud

At [share.streamlit.io](https://share.streamlit.io), create an app from this repo with main file `app.py`, and under Advanced settings choose Python 3.11 (`numpy==1.26.4` has no wheels for 3.13 and later).

## Project layout

```
app.py                 Streamlit entry point and page navigation
common.py              Shared loading, caching, styling and map rendering
ukc.py                 UKC maths, categories, squat, memory-mapped depth grid
ukc_page.py            Page: UKC what-if
route_page.py          Page: sail planning
routing.py             Route finder (corridor, navigability, Dijkstra, confidence)
port_page.py           Page: port view (wraps port_view/)
map_template.html      Leaflet map both pages share: layers, legend, hover readout, movable panels, night mode, layer switcher
route_layer.html       Sail planning on top of that map: route, start/destination picking, Sail it game
wave_layer.html        Animated wave drift layer and its hover readout
port_view/             Cork Harbour simulator (plain HTML/JS)
extract_bathy.py       Raster (.asc/.bag/.grd) to XYZ CSV
preprocess_bathy.py    XYZ CSV to depth grid and contours
```

## Limitations

- **No tide in Sail planning.** It uses charted depths; UKC what-if has a manual water level. There is no live or predicted tide yet.
- **Datum.** HOMONIM depths are relative to mean sea level, so the water-level input is height above mean sea level, not chart datum.
- **Port view uses a synthetic seabed and tide** for Cork Harbour. The other pages use real French Atlantic data.
- **Port view divides UKC by the static draft**; the other pages divide by draft plus squat. Results differ slightly at speed.
- **Thresholds are placeholders** (50% slow-down, 5 kn steerage, category bands) pending review by a marine engineer.
- **Grid resolution** is about 200 m, so narrow channels and harbour approaches are not resolved.
- **Squat** is Barrass simplified. Heel, waves, trim and survey age are ignored.
