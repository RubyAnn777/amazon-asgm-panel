"""Cut a small, shareable snapshot of a run that the notebooks can open.

The snapshot keeps the folder layout of a run (analysis/, amw_comparison/, panel/, plan/),
so a notebook opened with RUN=<snapshot> works as on the full run. Only the chips of a
small box are kept (default: Madre de Dios, Peru, lon -71..-69, lat -14..-12):

    analysis/static, analysis/<freq>/period=*/   tiles, hits, sample, _follow -> box only;
                                                  bins, hist (per-subregion counts) -> whole
    amw_comparison/                               chips_* -> box only, the rest whole
                                                  (the 183 MB QGIS geojson is left out)
    panel/<freq>/<layer>/period=*/                rows of the box's followed + sampled chips
    plan/                                         the same chips, tiles.csv of the box

    python scripts/make_snapshot.py --run cluster_output/aca_full_2026-11-01 \
        --out data/snapshot/aca_full_2026-11-01
"""

import argparse
import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.dataset as ds
import pyarrow.parquet as pq


def write(table, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(table, pd.DataFrame):
        table = pa.Table.from_pandas(table, preserve_index=False)
    pq.write_table(table, path, compression="zstd")


def keep_rows(src: Path, dest: Path, column: str, values: np.ndarray, by_tile=False):
    t = pq.read_table(src)
    key = t[column]
    if by_tile and column == "chip_id":
        key = pc.divide(key, pa.scalar(1000, key.type))     # chip_id // 1000 is the tile
    write(t.filter(pc.is_in(key, pa.array(values))), dest)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--box", nargs=4, type=float, default=[-71, -14, -69, -12],
                    metavar=("MINLON", "MINLAT", "MAXLON", "MAXLAT"))
    a = ap.parse_args()
    run, out = a.run, a.out
    x0, y0, x1, y1 = a.box
    if out.exists():
        shutil.rmtree(out)

    # --- the box: tiles and followed chips
    A, B = run / "analysis", out / "analysis"
    tiles = pd.read_parquet(A / "static" / "tiles.parquet")
    tiles = tiles[tiles.lon.between(x0, x1) & tiles.lat.between(y0, y1)]
    TILES = tiles["tile"].to_numpy()
    write(tiles, B / "static" / "tiles.parquet")
    followed = pd.read_parquet(A / "static" / "followed.parquet")
    followed = followed[followed["tile"].isin(TILES)]
    write(followed, B / "static" / "followed.parquet")
    for name in ("known", "amw"):
        keep_rows(A / "static" / f"{name}.parquet", B / "static" / f"{name}.parquet",
                  "chip_id", TILES, by_tile=True)
    # static/chips.parquet (739 MB) is read by no notebook: left out.

    sampled = set()
    for d in sorted(A.glob("*/period=*")):
        rel = d.relative_to(A)
        for f in d.glob("*.parquet"):
            if f.stem in ("bins", "hist"):
                write(pq.read_table(f), B / rel / f.name)
            elif f.stem == "tiles":
                keep_rows(f, B / rel / f.name, "tile", TILES)
            else:                                           # hits, sample, _follow
                keep_rows(f, B / rel / f.name, "chip_id", TILES, by_tile=True)
                if f.stem == "sample":
                    sampled |= set(pq.read_table(B / rel / f.name, columns=["chip_id"])["chip_id"].to_pylist())
    log = json.loads((A / "_build.json").read_text())
    log["snapshot"] = {"from": str(run), "box": a.box, "tiles": int(len(TILES))}
    (B / "_build.json").write_text(json.dumps(log, indent=1))

    # --- amw_comparison
    C, D = run / "amw_comparison", out / "amw_comparison"
    D.mkdir(parents=True)
    for f in C.iterdir():
        if f.name.startswith("chips_"):
            keep_rows(f, D / f.name, "tile", TILES)
        elif f.suffix == ".geojson":
            continue
        elif f.is_dir():
            shutil.copytree(f, D / f.name)
        else:
            shutil.copy2(f, D / f.name)

    # --- panel and plan: the box's followed and sampled chips only
    CHIPS = np.array(sorted(set(followed["chip_id"]) | sampled), dtype=np.int64)
    ids = pa.array(CHIPS)
    for rec in sorted((run / "panel").glob("*/*/period=*/_record.json")):
        rel = rec.parent.relative_to(run)
        keep = ds.dataset(rec.parent / "data.parquet").to_table(filter=pc.field("chip_id").isin(ids))
        write(keep, out / rel / "data.parquet")       # in the panel's order, as the original
        shutil.copy2(rec, out / rel / "_record.json")
    plan = ds.dataset(run / "plan" / "chips.parquet").to_table(filter=pc.field("chip_id").isin(ids))
    write(plan, out / "plan" / "chips.parquet")
    pt = pd.read_csv(run / "plan" / "tiles.csv")
    pt[pt["tile_key"].isin(tiles["tile_key"])].to_csv(out / "plan" / "tiles.csv", index=False)

    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    big = max((p for p in out.rglob("*") if p.is_file()), key=lambda p: p.stat().st_size)
    print(f"{len(TILES)} tiles, {len(followed)} followed chips, {len(CHIPS)} panel chips")
    print(f"{out}: {size / 1e6:.0f} MB, largest file {big.relative_to(out)} {big.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
