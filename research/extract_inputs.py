"""Extract only the study's three inputs from the existing dashboard bundle."""
from pathlib import Path
from zipfile import ZipFile
import hashlib

HERE = Path(__file__).resolve().parent
FILES = ("matches.csv", "team_match.csv", "passing_edges.csv")

if __name__ == "__main__":
    target = HERE / "data"
    target.mkdir(exist_ok=True)
    with ZipFile(HERE.parent / "european-nights-2025-26.zip") as bundle:
        for name in FILES:
            payload = bundle.read("european-nights-2025-26/data/" + name)
            (target / name).write_bytes(payload)
            print(hashlib.sha256(payload).hexdigest(), name)
