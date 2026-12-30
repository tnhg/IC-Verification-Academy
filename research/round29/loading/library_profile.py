"""In-process read-only profile of server.library, run separately from browser timing."""
import cProfile
import json
from pathlib import Path
import pstats
import sys
from time import perf_counter

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'server.py').is_file())
sys.path.insert(0,str(ROOT))
sys.dont_write_bytecode=True
import server

for i in range(3):
    t=perf_counter()
    catalog,registry=server.library()
    elapsed=perf_counter()-t
    t=perf_counter()
    encoded=json.dumps(catalog,ensure_ascii=False).encode()
    print(f'build={elapsed*1000:.1f}ms, JSON={(perf_counter()-t)*1000:.1f}ms, bytes={len(encoded)}, files={len(registry)}')
profile=cProfile.Profile()
profile.runcall(server.library)
pstats.Stats(profile).strip_dirs().sort_stats('cumulative').print_stats(20)
