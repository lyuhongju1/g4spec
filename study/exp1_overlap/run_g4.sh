#!/usr/bin/env bash
# Usage: run_g4.sh <in.jsonl> <out.jsonl> <resolution>
PY=/c/Users/lyuho/Downloads/g4spec-work/g4spec/.venv/Scripts/python.exe
REPO=/c/Users/lyuho/Downloads/g4spec-work/g4spec
cd "$(dirname "$0")"
: > "$2"
while IFS= read -r line; do
  id=$(printf '%s' "$line" | $PY -I -c "import json,sys; r=json.loads(sys.stdin.read()); open('cur.json','w').write(json.dumps(r['spec'])); print(r['id'])")
  res=$(nice -n 10 timeout 600 $PY -I g4check.py "$REPO" cur.json "$3" 2>/dev/null | grep -a '^RESULT ' | sed 's/^RESULT //')
  [ -z "$res" ] && res='{"g4_overlap": null, "error": "no result"}'
  printf '{"id": "%s", "res": %s, "g4": %s}\n' "$id" "$3" "$res" >> "$2"
done < "$1"
echo finished
