import statistics
import time
from pathlib import Path

from eval import TESTS
from localsearch import DB, connect, get_model, retrieve, MODEL

queries = [t[1] for t in TESTS]
get_model()                      # load the model before timing starts
retrieve("warm up", 5, "hybrid")

times = []
for q in queries:
    t0 = time.perf_counter()
    retrieve(q, 5, "hybrid")
    times.append((time.perf_counter() - t0) * 1000)
times.sort()

con = connect()
n_chunks = con.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
n_files = con.execute("SELECT COUNT(*) FROM files").fetchone()[0]
print(f"model={MODEL.split('/')[-1]}")
print(f"queries={len(times)}  median={statistics.median(times):.0f} ms  "
      f"p95={times[int(0.95 * len(times)) - 1]:.0f} ms  max={times[-1]:.0f} ms")
print(f"files={n_files}  chunks={n_chunks}  db={Path(DB).stat().st_size / 1e6:.1f} MB")