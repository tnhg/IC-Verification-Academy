"""Optional private GTKWave cache and isolated viewer smoke check. No global install."""
from pathlib import Path
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from model import check,sha

ROOT=Path(__file__).resolve().parent


def packages(download=False):
    raw=(ROOT/"gtk.json").read_bytes()
    check(sha(raw)=="00fbd8fd528854eb202f7cd258e9ad6530ca149e2a44879b8ca68e4981e9a5e2","Wave package list")
    for name,row in json.loads(raw).items():
        path=ROOT/".cache"/(name+".deb")
        if download and not path.exists():
            path.parent.mkdir(exist_ok=True)
            curl="curl.exe" if os.name=="nt" else "curl"
            with tempfile.TemporaryDirectory(dir=path.parent) as where:
                part=Path(where)/path.name
                subprocess.run([curl,"--proto","=https","--max-filesize",str(row["size"]),"--max-time","90",
                                "--retry","2","-fsSL","-o",str(part),row["url"]],check=True,timeout=300)
                check(sha(part.read_bytes())==row["sha256"],name+" checksum")
                part.replace(path)
        check(path.is_file() and sha(path.read_bytes())==row["sha256"],"Prepare python labs/spislave/viewer.py for "+name)
        yield path


def viewer():
    # Only a disposable Xvfb session launched by this runner can receive Ctrl+Q.
    work=Path(os.environ["TMPDIR"]).resolve()
    auth=Path(os.environ["XAUTHORITY"]).resolve()
    check(re.fullmatch(r":\d+",os.environ["DISPLAY"]) and auth.parent.parent==work and
          auth.parent.name.startswith("xvfb-run.") and Path.cwd()==work/"spi","Not the private viewer")
    print("$ make wave",flush=True)
    child=subprocess.Popen(["make","wave"])
    try:
        for _ in range(120):
            time.sleep(.125)
            check(child.poll() is None,"Viewer exited too early")
            cmd=["xdotool","search","--onlyvisible","--name",r"tb_baby_spi_top\.vcd"]
            r=subprocess.run(cmd,stdout=subprocess.PIPE,text=True)
            if r.returncode==0:
                break
        else:
            raise RuntimeError("Waveform window did not open")
        window,=r.stdout.splitlines()
        title=subprocess.check_output(["xdotool","getwindowname",window]).decode().strip()
        check("GTKWave" in title and "tb_baby_spi_top.vcd" in title,"Unexpected window")
        print("WINDOW",title,flush=True)
        subprocess.run(["xdotool","windowfocus","--sync",window,"key","ctrl+q"],check=True,timeout=4)
        status=child.wait(timeout=6)
        print("EXIT",status,flush=True)
        check(status==0,"Waveform test failed")
    finally:
        if child.poll() is None:
            child.terminate()
            child.wait(timeout=3)


def measure(work,env,log):
    gtk=work/"gtk"
    for path in packages():
        subprocess.run(["dpkg-deb","-x",path,gtk],check=True,stdout=log,stderr=subprocess.STDOUT)
    schemas=gtk/"usr/share/glib-2.0/schemas"
    subprocess.run(["glib-compile-schemas",schemas],env=env,check=True,stdout=log,stderr=subprocess.STDOUT)
    env.update(GSETTINGS_SCHEMA_DIR=str(schemas),GSETTINGS_BACKEND="memory",NO_AT_BRIDGE="1",
               PATH=str(gtk/"usr/bin")+":"+env["PATH"],LD_LIBRARY_PATH=str(gtk/"usr/lib/x86_64-linux-gnu"),
               TCL_LIBRARY=str(gtk/"usr/share/tcltk/tcl8.6"),TK_LIBRARY=str(gtk/"usr/share/tcltk/tk8.6"))
    (work/".gtkwaverc").write_text("enable_fast_exit 1\n")
    cmd=["xvfb-run","-a","-e","/dev/stderr","-s","-screen 0 1024x768x24 -nolisten unix",
         "python3","-B",str(ROOT/"viewer.py"),"--viewer"]
    child=subprocess.Popen(cmd,cwd=work/"spi",env=env,start_new_session=True,stdout=log,stderr=subprocess.STDOUT)
    try:
        check(child.wait(40)==0,"GTKWave smoke")
    finally:
        if child.poll() is None:
            os.killpg(child.pid,signal.SIGTERM)
            child.wait(5)


if __name__=="__main__":
    if sys.argv[1:]==["--viewer"]:
        viewer()
    else:
        for p in packages(True):
            print("Verified",p.name)

