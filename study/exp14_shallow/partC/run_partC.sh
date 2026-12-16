#!/bin/bash
# Exp 14 Part C driver: for LArIAT and MOLLER, the corrected geometry (correct), a repeat of it with another seed (null)
# and the published geometry (published), 10000 primaries each, one process at a time at below-normal priority
# (sim_gdml.py sets it). Seeds continue Parts A/B (case index k = 6 LArIAT, 7 MOLLER): correct 100+k, null 200+k,
# published 300+10k. Resumable: a run with an output JSON is skipped. Before each run free memory is checked and the
# driver waits while it is under 3 GB.
PY=/c/Users/lyuho/Downloads/g4spec-work/g4spec/.venv/Scripts/python.exe
HERE=/c/Users/lyuho/Downloads/g4spec-paper/exp14_shallow/partC
N=10000
mkdir -p $HERE/runs
freegb() { powershell -NoProfile -c "[math]::Round((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1MB,2)" | tr -d '\r'; }
run() {  # case arm geomdir gdml seed
  local out=$HERE/runs/$1_$2
  [ -f $out.json ] && { echo "$(date +%T) skip $1 $2"; return; }
  while :; do f=$(freegb); awk "BEGIN{exit !($f >= 3)}" && break; echo "$(date +%T) free ${f} GB < 3, waiting"; sleep 120; done
  echo "$(date +%T) start $1 $2 seed $5 free ${f} GB"
  (cd $3 && $PY -I $HERE/sim_gdml.py $1 $4 $N $5 $out.json > $out.log 2>&1 < /dev/null)
  echo "$(date +%T) end $1 $2 exit $? $(grep @@DONE $out.log)"
}
run lariat correct   $HERE/geom/lariat_corrected            lariat.gdml       106
run lariat null      $HERE/geom/lariat_corrected            lariat.gdml       206
run lariat published $HERE/geom/lariat_published            lariat.gdml       360
run moller correct   $HERE/geom/moller_corrected/geometry   mollerMother.gdml 107
run moller null      $HERE/geom/moller_corrected/geometry   mollerMother.gdml 207
run moller published $HERE/geom/moller_published/geometry   mollerMother.gdml 370
echo "$(date +%T) ALLDONE"
