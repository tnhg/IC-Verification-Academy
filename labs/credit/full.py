"""Collect the unmodified make targets and full UVM mutation audit."""
from pathlib import Path
import tempfile

from suite import ROOT, prepare, upstream, pack
from databases import pack_dbs


def collect():
    runs = ROOT/".runs"
    runs.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="credit-full-",dir="/tmp") as tmp:
        work = Path(tmp)
        with (runs/"commands.log").open("w") as log:
            env, project = prepare(work,log)
            try:
                upstream(project,env,log,True)
            finally:
                pack(project/"results/latest",runs/"upstream.zip")
        results = project / "results/latest"
        files = {f.relative_to(results).as_posix():f for f in results.rglob("coverage.dat")}
        pack_dbs(files,runs/"databases.tar.xz")
    print("Full upstream evidence collected",flush=True)


if __name__=="__main__":
    import resource
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    collect()
