# Known-bad test of check_geom_h_v2.py (2026-12-16, after Amendment 3)

Four copies of one clean capture (openai_gpt-oss-120b__g4spec__h1_nai_can__r0) were checked by
check_geom_h_v2.py, invoked with the relative path `runs` (the condition that broke the first pass):

| run | edit | n_checked | error found | depth (mm) | G4spec found |
|---|---|---|---|---|---|
| test__clean | none | 1 | no | 0 | no |
| test__protrude | crystal rmax 38.1 -> 39.5 mm inside a 39 mm reflector | 1 | yes | 0.5 | yes |
| test__inch | same protrusion written as rmax 1.5551181 in | 1 | yes | 0.5 | yes |
| test__overlap | lead ring rmin 50 -> 35 mm around a 40 mm can | 1 | yes | 5.0 | yes |

Outputs: runs/geomcheck.json and runs/*/capture_check/.
