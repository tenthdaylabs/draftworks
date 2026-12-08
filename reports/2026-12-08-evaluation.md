# Draftworks evaluation, 2026-12-08

Run with `python scripts/evaluate.py --renders`. Seed 2026.

Machine: Linux x86_64, Python 3.13.18, 2 CPUs. Blender 5.2.5 LTS, run as the bpy Python module.

Builds without renders make the model, measure it against the spec and export a GLB. Times are wall-clock per build, including starting Blender.

## Starting points

| Starting point | Result | Seconds | Rule warnings |
|---|---|---|---|
| house_g1 | pass | 1.0 | 0 |
| house_gable | pass | 0.8 | 0 |
| house_30x40 | pass | 0.9 | 0 |
| apartment_g3 | pass | 1.1 | 0 |
| flyover | pass | 0.9 | 0 |
| truss_river | pass | 1.0 | 0 |
| cable_stayed | pass | 1.0 | 0 |

## Random variants

Random size fields, kept when the rules found no errors, then built through the engine.

| Kind | Built | Passed all checks | Random draws | Stopped by the rules | Median s | Max s |
|---|---|---|---|---|---|---|
| building | 24 | 24 | 31 | 7 | 1.02 | 1.24 |
| bridge_girder | 8 | 8 | 8 | 0 | 0.83 | 1.04 |
| bridge_truss | 8 | 8 | 8 | 0 | 0.87 | 0.99 |
| bridge_cable_stayed | 8 | 8 | 8 | 0 | 0.9 | 1.01 |

Why the rules stopped random draws: setback_rear 5, setback_left 3, setback_right 3.

## Bad inputs

36 deliberately bad specs. Stopped by the rules: 36. Refused by the engine: 36.

| Input | Stopped | Error codes |
|---|---|---|
| not an object | yes | spec |
| no kind | yes | kind |
| unknown kind | yes | kind |
| no storeys | yes | storeys |
| footprint of two points | yes | footprint |
| self-crossing footprint | yes | footprint |
| storey height as text | yes | storey_height |
| negative storey height | yes | storey_height |
| storeys overlap | yes | storey_order |
| slab thicker than storey | yes | opening_height |
| duplicate wall id | yes | wall_id, wall_loop |
| wall on missing storey | yes | wall_loop, wall_storey |
| exterior walls out of order | yes | wall_loop |
| opening on missing wall | yes | opening_wall |
| opening past wall end | yes | opening_fit |
| opening taller than wall | yes | opening_height |
| overlapping openings | yes | opening_overlap |
| unknown fill type | yes | structure |
| unknown room usage | yes | structure |
| stair outside footprint | yes | stair_fit |
| gable on L footprint | yes | gable |
| house of 4 by 4 m | yes | opening_overlap |
| building over plot | yes | setback_left, setback_right |
| setbacks fill the plot | yes | setbacks |
| negative setback | yes | structure |
| no spans | yes | spans |
| negative span | yes | spans |
| span as text | yes | spans |
| unknown bridge type | yes | type |
| zero lanes | yes | lanes |
| half a lane | yes | lanes |
| cable-stayed with two spans | yes | cable_spans |
| girders missing | yes | structure |
| truss panel longer than half span | yes | truss_panel |
| unknown crossing | yes | structure |
| span of 2000 m | yes | spans, structure |

## Volume cross-check

94 volume checks (mesh volume in Blender against the Python quantity). Largest gap 0.0050 cubic metres, 0.0015 percent. The check allows 1 percent.

## Full builds with renders

Draft quality: 960 x 540, 24 samples, four stills plus GLB.

| Starting point | Result | Seconds | Device | Note |
|---|---|---|---|---|
| house_g1 | pass | 103.3 | CPU | No GPU was found for Cycles, so this build rendered on the CPU. |
| house_gable | pass | 107.4 | CPU | No GPU was found for Cycles, so this build rendered on the CPU. |
| house_30x40 | pass | 99.8 | CPU | No GPU was found for Cycles, so this build rendered on the CPU. |
| apartment_g3 | pass | 102.3 | CPU | No GPU was found for Cycles, so this build rendered on the CPU. |
| flyover | pass | 75.3 | CPU | No GPU was found for Cycles, so this build rendered on the CPU. |
| truss_river | pass | 80.1 | CPU | No GPU was found for Cycles, so this build rendered on the CPU. |
| cable_stayed | pass | 78.0 | CPU | No GPU was found for Cycles, so this build rendered on the CPU. |

Started 2026-12-08 16:01:53 UTC, finished 2026-12-08 16:14:00 UTC.
