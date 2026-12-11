"""Fetch official UEFA Passing Distribution PDFs into a local cache (not redistributed)."""
import argparse, csv, subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

def retrieve(path, target):
    target.mkdir(parents=True,exist_ok=True)
    with path.open() as f:
        ids=sorted({int(r['uefa_match_id']) for r in csv.DictReader(f)})
    def one(i):
        out=target/f'{i}.pdf'
        if out.is_file() and out.stat().st_size>500: return (i,True)
        try:
            data=subprocess.check_output(["curl","-fsSL","--max-time","18", f"https://www.uefa.com/newsfiles/UCL/2026/{i}_TPD.pdf"],stderr=subprocess.DEVNULL)
            if not data.startswith(b'%PDF'): return i,False
            out.write_bytes(data)
            return i,True
        except (OSError,ValueError,subprocess.CalledProcessError):
            return i,False
    with ThreadPoolExecutor(max_workers=6) as pool:
        results=list(pool.map(one,ids))
    missing=[i for i,success in results if not success]
    print(f'UEFA Passing Distribution reports: {len(ids)-len(missing)}/{len(ids)}. Missing: {missing}')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('players',type=Path);p.add_argument('cache',type=Path)
    a=p.parse_args();retrieve(a.players,a.cache)
