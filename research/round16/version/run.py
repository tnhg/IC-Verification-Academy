"""Reproduce the compatibility check with an unmodified 2020.3.1 source tree."""
from pathlib import Path
import shutil,tempfile,subprocess,os,re
root=Path(__file__).resolve().parent
src=(root/'../../../content/uvm/core/src').resolve()
assert (src/'uvm_pkg.sv').exists(),src
env=os.environ.copy()
env.setdefault("PROCESSOR_ARCHITECTURE","AMD64")
with tempfile.TemporaryDirectory(dir=root) as work:
 w=Path(work)
 text=''
 for cmd in (['xvlog','-sv','-d','UVM_NO_DPI','-i',str(src),str(src/'uvm_pkg.sv'),str(root/'probe.sv')],['xelab','probe','-s','trial','-mt','2','-timescale','1ns/1ps'],['xsim','trial','-R']):
  result=subprocess.run([shutil.which(cmd[0]),*cmd[1:]],env=env,cwd=w,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=180)
  text+='$ '+' '.join(cmd)+'\n'+result.stdout.decode('utf8','replace').replace('\r','')+'\nEXIT '+str(result.returncode)+'\n'
  for path,mark in ((src,'<core>'),(w,'<work>'),(root,'<fixture>')):
   text=text.replace(str(path),mark).replace(path.as_posix(),mark)
  text=re.sub(r"(?m)^Running: .+?[/\\]xelab\.exe ", "Running: xelab ", text)
  (root/'latest.log').write_bytes(text.encode())
  print(cmd[0],result.returncode,flush=True)
  if result.returncode:
   raise SystemExit(result.returncode)
if 'PORTABLE n=16 bits=80 m=16 bytes=10' not in text or 'Fatal:' in text or 'ERROR:' in text:
 raise SystemExit("Unexpected layout or incomplete trace. See latest.log.")
