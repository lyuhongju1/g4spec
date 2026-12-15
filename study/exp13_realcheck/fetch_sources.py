"""Exp 13: download the published GDML files listed in data/sources.json, data2/sources.json and history/fetched.txt
from GitHub at the recorded commits and verify their SHA-256 (the files themselves are not redistributed here).
Usage: fetch_sources.py   (run from this folder)"""
import hashlib, json, pathlib, urllib.request

def get(repo, commit, path, dest):
    url = f"https://raw.githubusercontent.com/{repo}/{commit}/{path}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url) as r:
        dest.write_bytes(r.read())
    return hashlib.sha256(dest.read_bytes()).hexdigest()

bad = 0
for base in ("data", "data2"):
    for rec in json.load(open(f"{base}/sources.json")):
        h = get(rec["repo"], rec["commit"], rec["path"], pathlib.Path(base, rec["local"]))
        if h != rec["sha256"]:
            bad += 1; print("HASH MISMATCH", rec["local"])
for line in pathlib.Path("history/fetched.txt").read_text().split():
    repo, commit, path = line.split("|")[:3]
    name = pathlib.Path(path).name
    sub = ("sbnd_" + name.split("_")[1] + "_" + name.split("_")[2]) if name.startswith("sbnd") else "ub_" + name[len("microboone"):].split("_")[0]
    get(repo, commit, path, pathlib.Path("history", sub, name))
print("done,", bad, "hash mismatches")
