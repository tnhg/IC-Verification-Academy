"""Run the original Basys3 build from a new authenticated copy. Never opens hardware."""
from contextlib import contextmanager
import ctypes
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / 'labs/fir4/source.json').is_file())
VENDOR = ROOT / 'labs/fir4/vendor/fir4'
PIN = '861774a0699af71f1dcad8a1e84b5964d640afb82d82e62ed3ede6d0e25b6f41'
COMMIT = 'fd5a9d164efe89226ded684aa08eb67d785291bf'
TOP = 'fpga/basys3/basys3_top.v'
SYNC = '2ac5a77b54d0412635d166f1e047b06c3f22b5cb58193c3797d120ff90829853'


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def inventory(base, extra=False, revision=False):
    raw = (ROOT / 'labs/fir4/source.json').read_bytes().replace(b'\r\n', b'\n')
    check(digest(raw) == PIN, 'source manifest changed')
    info = json.loads(raw)
    check(info['commit'] == COMMIT and info['license'] == 'MIT' and len(info['files']) == 64, 'wrong release')
    if not extra:
        files = {p.relative_to(base).as_posix() for p in base.rglob('*') if p.is_file()}
        check(files == {i['path'] for i in info['files']}, 'not a clean copy')
    for i in info['files']:
        p = base / i['path']
        want = SYNC if revision and i['path'] == TOP else i['sha256']
        check(not p.is_symlink() and digest(p.read_bytes()) == want, f'changed {i["path"]}')
    return len(info['files'])


@contextmanager
def two_cpus():
    """Restrict only this process and inherited build workers, restore at exit."""
    if os.name != 'nt':
        raise RuntimeError('This exact replay was validated on 64-bit Windows')
    lib = ctypes.WinDLL('kernel32', use_last_error=True)
    lib.GetCurrentProcess.restype = ctypes.c_void_p
    p = ctypes.c_void_p(lib.GetCurrentProcess())
    current, system = ctypes.c_size_t(), ctypes.c_size_t()
    check(lib.GetProcessAffinityMask(p, ctypes.byref(current), ctypes.byref(system)), 'GetProcessAffinityMask')
    allowed = [1 << n for n in range(current.value.bit_length()) if (1 << n) & current.value]
    mask = ctypes.c_size_t(sum(allowed[-2:]))
    check(lib.SetProcessAffinityMask(p, mask), 'narrow process affinity')
    try:
        yield
    finally:
        check(lib.SetProcessAffinityMask(p, current), 'restore process affinity')


def run(mode):
    vivado = shutil.which('vivado')
    check(vivado is not None, 'Vivado 2023.2 required on PATH')
    inventory(VENDOR)
    parent = HERE / '.runs'
    parent.mkdir(exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix=mode + '-', dir=parent))
    print('RUN', out.name, flush=True)
    repo = out / 'fir4'
    tmp = out / 'tmp'
    tmp.mkdir()
    shutil.copytree(VENDOR, repo)
    count = inventory(repo)
    env = os.environ.copy()
    env.update(TEMP=str(tmp), TMP=str(tmp), PYTHONDONTWRITEBYTECODE='1')
    env.setdefault('PROCESSOR_ARCHITECTURE', 'AMD64')
    env.pop('PYTHONOPTIMIZE', None)
    check(not (repo / 'build').exists(), 'stale outputs in vendor')
    tcl = 'fpga/basys3/build.tcl'
    if mode == 'revision':
        shutil.copyfile(HERE / 'revision/basys3_top.v', repo / TOP)
        inventory(repo, revision=True)
    if mode in ('inspect', 'revision'):
        shutil.copyfile(HERE / 'inspect_board.tcl', out / 'inspect_board.tcl')
        tcl = '../inspect_board.tcl'
    with (out / 'generator.log').open('wb') as log:
        subprocess.run([sys.executable, 'scripts/generate_extended.py', '--check'], cwd=repo,
                       env=env, check=True, stdout=log, stderr=subprocess.STDOUT)
    print('SOURCE', COMMIT, 'files', count, flush=True)
    start = time.monotonic()
    cmd = [vivado, '-mode', 'batch', '-source', tcl]
    with (out / 'console.log').open('wb') as log, two_cpus():
        result = subprocess.run(cmd, cwd=repo, env=env, stdout=log, stderr=subprocess.STDOUT)
    record = dict(mode=mode, command='vivado ' + ' '.join(cmd[1:]), commit=COMMIT, source_files=count,
                  exit=result.returncode, elapsed_seconds=round(time.monotonic()-start, 2))
    record['unchanged'] = inventory(repo, extra=True, revision=mode == 'revision') == count
    if mode == 'revision':
        record['replacement'] = {TOP: SYNC}
    files = repo / 'build/basys3'
    bit = files / 'basys3_top.bit'
    if bit.is_file():
        content = bit.read_bytes()
        offset = content.find(bytes.fromhex('aa995566'))
        check(offset > 0, 'no bitstream sync word')
        record.update(size=len(content), sha256=digest(content), sync=offset, synced_sha256=digest(content[offset:]))
    if (files / 'golden4096.mem').is_file():
        record['rom'] = digest((files / 'golden4096.mem').read_bytes())
    (out / 'result.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf8')
    print(json.dumps(record), flush=True)
    check(result.returncode == 0 and bit.is_file(), f"see {out.name}/console.log")
    return out


if __name__ == '__main__':
    if sys.argv[1:] not in (['original'], ['inspect'], ['revision'], ['all']):
        sys.exit('Use build.py original | inspect | revision | all')
    for mode in (('original','inspect','revision') if sys.argv[1] == 'all' else sys.argv[1:]):
        run(mode)
