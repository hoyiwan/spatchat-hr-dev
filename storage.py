# storage.py
import os
import shutil
import json
import zipfile
import pandas as pd
from shapely.geometry import mapping

# ---- Global analysis state (shared across modules) ----
mcp_results = {}

kde_results = {}

# AKDE: {animal_id: {percent: {"contour": shapely (Multi)Polygon or None,
#                              "area": float,
#                              "geotiff": str (path),
#                              "geojson": str (optional path),
#                              "meta": dict}}}
akde_results = {}

# LoCoH result dict
locoh_results = None

# dBBMM: {animal_id: {"geotiff": str, "isopleths": [{percent, area_sq_km, geometry}]}}
dbbmm_results = {}

# requested sets
requested_percents = set()
requested_kde_percents = set()
requested_akde_percents = set()
requested_dbbmm_percents = set()

cached_df = None
cached_headers = []
last_detection_summary = ""


def get_cached_df():
    return cached_df


def set_cached_df(df):
    global cached_df
    cached_df = df


def get_cached_headers():
    return cached_headers


def set_cached_headers(headers):
    global cached_headers
    cached_headers = list(headers or [])


def set_detection_summary(text: str):
    global last_detection_summary
    last_detection_summary = text or ""


def get_detection_summary() -> str:
    return last_detection_summary


def get_locoh_results():
    return locoh_results


def set_locoh_results(res: dict | None):
    global locoh_results
    locoh_results = res


def get_dbbmm_results():
    return dbbmm_results


def set_dbbmm_results(res: dict | None):
    dbbmm_results.clear()
    if isinstance(res, dict):
        dbbmm_results.update(res)


def get_akde_results():
    return akde_results


def set_akde_results(res: dict | None):
    akde_results.clear()
    if isinstance(res, dict):
        akde_results.update(res)


def clear_all_results():
    mcp_results.clear()
    kde_results.clear()
    akde_results.clear()
    dbbmm_results.clear()
    requested_percents.clear()
    requested_kde_percents.clear()
    requested_akde_percents.clear()
    requested_dbbmm_percents.clear()

    global locoh_results
    locoh_results = None

    if os.path.exists("outputs"):
        shutil.rmtree("outputs")
    os.makedirs("outputs", exist_ok=True)


def _write_mcp_assets(rows_accum: list[tuple], outdir: str):
    features = []
    for animal, percents in mcp_results.items():
        for percent, v in percents.items():
            area = float(v.get("area", 0.0))
            rows_accum.append((animal, f"MCP-{percent}", area))
            poly = v.get("polygon")
            if poly is not None:
                features.append({
                    "type": "Feature",
                    "properties": {"animal_id": str(animal), "percent": int(percent), "area_km2": area},
                    "geometry": mapping(poly)
                })

    if features:
        with open(os.path.join(outdir, "mcps_all.geojson"), "w") as f:
            json.dump({"type": "FeatureCollection", "features": features}, f)


def _write_kde_assets(rows_accum: list[tuple], outdir: str):
    index = {"animals": {}}
    any_kde = False
    features_all = []
    to_delete_paths = set()
    outdir_abs = os.path.abspath(outdir)

    for animal, percents in kde_results.items():
        index["animals"][animal] = {}
        for percent, v in percents.items():
            any_kde = True
            area = float(v.get("area", 0.0))
            rows_accum.append((animal, f"KDE-{percent}", area))
            index["animals"][animal][str(percent)] = {
                "area_km2": area,
                "geotiff": v.get("geotiff"),
                "geojson": v.get("geojson"),
            }

            feat_list = []
            gj_path = v.get("geojson")
            if gj_path and os.path.exists(gj_path):
                try:
                    with open(gj_path, "r") as f:
                        gj = json.load(f)
                    if isinstance(gj, dict) and gj.get("type") == "FeatureCollection":
                        feat_list = gj.get("features", []) or []
                    elif isinstance(gj, dict) and gj.get("type") == "Feature":
                        feat_list = [gj]
                    gj_abs = os.path.abspath(gj_path)
                    if gj_abs.startswith(outdir_abs + os.sep):
                        to_delete_paths.add(gj_abs)
                except Exception:
                    feat_list = []

            if not feat_list:
                contour = v.get("contour")
                if contour is not None:
                    try:
                        feat_list = [{"type": "Feature", "properties": {}, "geometry": mapping(contour)}]
                    except Exception:
                        feat_list = []

            for feat in feat_list:
                if not isinstance(feat, dict):
                    continue
                props = feat.setdefault("properties", {})
                props["animal_id"] = str(animal)
                props["percent"] = int(percent)
                props["area_km2"] = area
                features_all.append(feat)

    if any_kde:
        with open(os.path.join(outdir, "kde_index.json"), "w") as f:
            json.dump(index, f, indent=2)

    if features_all:
        with open(os.path.join(outdir, "kdes_all.geojson"), "w") as f:
            json.dump({"type": "FeatureCollection", "features": features_all}, f)
        for p in sorted(to_delete_paths):
            try:
                os.remove(p)
            except OSError:
                pass


def _write_akde_assets(rows_accum: list[tuple], outdir: str):
    index = {"animals": {}}
    any_akde = False
    features_all = []
    to_delete_paths = set()
    outdir_abs = os.path.abspath(outdir)

    for animal, percents in akde_results.items():
        index["animals"][animal] = {}
        for percent, v in percents.items():
            any_akde = True
            area = float(v.get("area", 0.0))
            rows_accum.append((animal, f"AKDE-{percent}", area))
            index["animals"][animal][str(percent)] = {
                "area_km2": area,
                "geotiff": v.get("geotiff"),
                "geojson": v.get("geojson"),
                "meta": v.get("meta"),
            }

            feat_list = []
            gj_path = v.get("geojson")
            if gj_path and os.path.exists(gj_path):
                try:
                    with open(gj_path, "r") as f:
                        gj = json.load(f)
                    if isinstance(gj, dict) and gj.get("type") == "FeatureCollection":
                        feat_list = gj.get("features", []) or []
                    elif isinstance(gj, dict) and gj.get("type") == "Feature":
                        feat_list = [gj]
                    else:
                        feat_list = [{"type": "Feature", "properties": {}, "geometry": gj}]
                    gj_abs = os.path.abspath(gj_path)
                    if gj_abs.startswith(outdir_abs + os.sep):
                        to_delete_paths.add(gj_abs)
                except Exception:
                    feat_list = []

            if not feat_list:
                contour = v.get("contour")
                if contour is not None:
                    try:
                        feat_list = [{"type": "Feature", "properties": {}, "geometry": mapping(contour)}]
                    except Exception:
                        feat_list = []

            for feat in feat_list:
                if not isinstance(feat, dict):
                    continue
                props = feat.setdefault("properties", {})
                props["animal_id"] = str(animal)
                props["percent"] = int(percent)
                props["area_km2"] = area
                features_all.append(feat)

    if any_akde:
        with open(os.path.join(outdir, "akde_index.json"), "w") as f:
            json.dump(index, f, indent=2)

    if features_all:
        with open(os.path.join(outdir, "akdes_all.geojson"), "w") as f:
            json.dump({"type": "FeatureCollection", "features": features_all}, f)
        for p in sorted(to_delete_paths):
            try:
                os.remove(p)
            except OSError:
                pass


def _write_locoh_assets(rows_accum: list[tuple], outdir: str):
    if not locoh_results or not isinstance(locoh_results, dict):
        return

    with open(os.path.join(outdir, "locoh_results.json"), "w") as f:
        json.dump(locoh_results, f)

    animals = (locoh_results.get("animals") or {})
    envelope_features = []
    facets_features = []

    for animal_id, data in animals.items():
        for item in data.get("isopleths", []):
            iso = int(item.get("isopleth"))
            area = float(item.get("area_sq_km", 0.0))
            rows_accum.append((animal_id, f"LoCoH-{iso}", area))
            gj = item.get("geometry")
            if gj:
                envelope_features.append({
                    "type": "Feature",
                    "properties": {"animal_id": str(animal_id), "isopleth": iso, "area_km2": area},
                    "geometry": gj,
                })

        for fct in (data.get("facets") or []):
            facets_features.append({
                "type": "Feature",
                "properties": {
                    "animal_id": str(animal_id),
                    "cum_percent": int(fct.get("cum_percent", 0)),
                    "area_km2": float(fct.get("area_sq_km", 0.0)),
                },
                "geometry": fct.get("geometry"),
            })

    if envelope_features:
        with open(os.path.join(outdir, "locoh_envelopes_all.geojson"), "w") as f:
            json.dump({"type": "FeatureCollection", "features": envelope_features}, f)

    if facets_features:
        with open(os.path.join(outdir, "locoh_facets_all.geojson"), "w") as f:
            json.dump({"type": "FeatureCollection", "features": facets_features}, f)


def _write_dbbmm_assets(rows_accum: list[tuple], outdir: str):
    index = {"animals": {}}
    any_bb = False
    features_all = []

    for animal, data in dbbmm_results.items():
        any_bb = True
        if isinstance(data, dict):
            geotiff = data.get("geotiff")
            iso_list = data.get("isopleths", []) or []
        else:
            geotiff = getattr(data, "geotiff", None)
            iso_list = getattr(data, "isopleths", []) or []

        index["animals"][animal] = {"geotiff": geotiff, "isopleths": []}
        for item in iso_list:
            p = int(item.get("percent"))
            area = float(item.get("area_sq_km", 0.0))
            index["animals"][animal]["isopleths"].append({"percent": p, "area_km2": area})
            rows_accum.append((animal, f"dBBMM-{p}", area))
            gj = item.get("geometry")
            if gj:
                features_all.append({
                    "type": "Feature",
                    "properties": {"animal_id": str(animal), "percent": p, "area_km2": area},
                    "geometry": gj,
                })

    if any_bb:
        with open(os.path.join(outdir, "dbbmm_index.json"), "w") as f:
            json.dump(index, f, indent=2)

    if features_all:
        with open(os.path.join(outdir, "dbbmms_all.geojson"), "w") as f:
            json.dump({"type": "FeatureCollection", "features": features_all}, f)


def save_all_mcps_zip():
    os.makedirs("outputs", exist_ok=True)
    rows: list[tuple] = []
    outdir = "outputs"

    _write_mcp_assets(rows, outdir)
    _write_kde_assets(rows, outdir)
    _write_akde_assets(rows, outdir)
    _write_locoh_assets(rows, outdir)
    _write_dbbmm_assets(rows, outdir)

    if rows:
        df = pd.DataFrame(rows, columns=["animal_id", "type", "area_km2"])
        df.sort_values(["animal_id", "type"], inplace=True)
        df.to_csv(os.path.join(outdir, "home_range_areas.csv"), index=False)

    archive = os.path.join(outdir, "spatchat_results.zip")
    if os.path.exists(archive):
        os.remove(archive)
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zipf:
        for root, _, files in os.walk(outdir):
            for file in files:
                if file.endswith(".zip"):
                    continue
                full_path = os.path.join(root, file)
                rel_path = os.path.relpath(full_path, outdir)
                zipf.write(full_path, arcname=rel_path)

    print("ZIP written:", archive)
    return archive
