# Snapshot of run aca_full_2026-11-01

A small cut of the full run (360 GB) so the notebooks can be opened without the cluster.
It has the same folder layout as a run, so every notebook works on it unchanged.

What it contains: every period of the run (quarterly 2025Q1 to 2026Q3, monthly 2026-01 to
2026-09), but only the chips of one box in Madre de Dios, Peru (lon -71 to -69, lat -14 to
-12): 1,566 tiles, 37,857 followed chips. The per-subregion counts (`bins`, `hist`) and the
AMW history tables are whole. Numbers that sum over chips are therefore the box's numbers,
not the basin's.

## Open the notebooks

```bash
uv sync
export RUN=$PWD/data/snapshot/aca_full_2026-11-01
uv run marimo edit notebooks/1_clouds.py
```

Same for `2_persistence.py`, `3_distance.py`, `4_frequencies.py`, `panel_overview.py`,
`amw_comparison.py`, `amw_history.py`. `marimo run` instead of `edit` opens them read-only.

## Rebuild or cut another box

```bash
python scripts/make_snapshot.py --run cluster_output/aca_full_2026-11-01 \
    --out data/snapshot/aca_full_2026-11-01 --box -71 -14 -69 -12
```
