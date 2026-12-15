#!/bin/bash
# Exp 13 driver: g4spec, then Geant4 at 1000 and 10000 points, one process at a time.
PY=/c/Users/lyuho/Downloads/g4spec-work/g4spec/.venv/Scripts/python.exe
SRC=C:/Users/lyuho/Downloads/g4spec-release/src
HERE=$(pwd)
for f in data/sbnd/*.gdml data/microboone/*.gdml data/lariat/*.gdml data/dune/*.gdml data/g4_G01/*.gdml; do
  d=$(dirname $f); s=$(basename $d)_$(basename $f .gdml)
  [ -f out/g4spec_$s.json ] || (cd $d && timeout 3h $PY -I $HERE/g4spec_on_gdml.py $SRC $(basename $f) $HERE/out/g4spec_$s.json single > $HERE/out/g4spec_$s.log 2>&1)
  echo "$(date +%T) g4spec $s $(grep RESULT out/g4spec_$s.log | cut -c1-200)"
  for res in 1000 10000; do
    [ -f out/g4_${res}_$s.json ] || (cd $d && timeout 6h $PY -I $HERE/g4_on_gdml.py $(basename $f) $res $HERE/out/g4_${res}_$s.json > $HERE/out/g4_${res}_$s.log 2>&1)
    echo "$(date +%T) g4 $res $s $(grep RESULT out/g4_${res}_$s.log)"
  done
done
echo ALLDONE
