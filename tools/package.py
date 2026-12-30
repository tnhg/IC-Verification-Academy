"""Package course sources and reconstruct a fresh tree for an offline acceptance check."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import stat
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT/'output'
PATHS = ['README.md','CHANGELOG.md','server.py','启动芯验学堂.cmd','.gitattributes','.gitignore',
         'web','content','tools','tests','research','labs']


def main():
    DIST.mkdir(exist_ok=True)
    # Freeze one reviewed Git tree. Exclude other work in progress and all local runs.
    tree = subprocess.check_output(['git','write-tree'],text=True,cwd=ROOT).strip()
    target = DIST/'芯验学堂-本地版.zip'
    scratch = DIST/'芯验学堂-自检中.zip'
    subprocess.run(['git','archive','--format=zip','--prefix=IC-Academy/',
                    '--output',str(scratch),tree,'--',*PATHS],cwd=ROOT,check=True)
    with TemporaryDirectory(dir=DIST) as temp, ZipFile(scratch) as archive:
        if archive.testzip():
            raise ValueError('Archive failed CRC check')
        members = [info for info in archive.infolist() if not info.is_dir()]
        for item in members:
            file = Path(item.filename)
            if stat.S_ISLNK(item.external_attr >> 16) or file.parts[0]!='IC-Academy' or any(
                part in {'.runs','.runtime','.build','.cache','__pycache__','..'} for part in file.parts
            ):
                raise ValueError('Unexpected archive entry: '+item.filename)
        archive.extractall(temp)
        clean = Path(temp)/'IC-Academy'
        subprocess.run([sys.executable,'-X','utf8','-B','tests/audit.py'],cwd=clean,check=True)
    scratch.replace(target)
    print('PASS',len(members),'files,',target.stat().st_size,'bytes',target,'tree',tree)


if __name__=='__main__':
    main()
