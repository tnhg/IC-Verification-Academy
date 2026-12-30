"""Local-only learning application. Run with python server.py --open."""
import argparse
import hashlib
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen
from tools import tickets
from tools.batches import Batches, Busy, parse_trace
from labs.workshop import engine
from labs.scorecode import run as scorecode
from labs.methods import run as methods
from labs.constraints import run as constraints
from labs.properties import run as properties
from labs.bins import run as bins
from labs.signoff import run as signoff, audit as signoff_audit
from labs.stimulus import run as stimulus, models as stimulus_models

ROOT = Path(__file__).resolve().parent
WEB = ROOT / 'web'
LOCK = threading.Lock()
WAVE = ROOT / 'tools/wave.sv'
APP = 'ic-verify-academy'
SIMULATORS = ('xvlog', 'xelab', 'xsim')
PROJECT_FAULTS = {'uvm-alu', 'uvm-bridge', 'uvm-async', 'uvm-spi', 'uart', 'spi-master', 'cordic',
                  'systolic', 'pwm', 'ram', 'rv32i', 'rr', 'divider', 'seqdet', 'axigpio', 'axiswide', 'traffic', 'ttt', 'nmea', 'apbtimer', 'router2', 'rle', 'power', 'syncfifo', 'uartvote', 'manchester', 'cachewb', 'vending', 'apbscore', 'credit', 'cdcbus', 'mesi', 'memuvm', 'banks', 'vga', 'secded', 'apbi2s', 'nec', 'spislave', 'apbsram', 'fir4'}
DRILLS = ('assertions', 'reorder')


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig')) if path.is_file() else []


def unique_keys(pairs):
    obj = dict(pairs)
    if len(pairs) != len(obj):
        raise ValueError('同一个字段不能重复填写。')
    return obj


def signature(path):
    try:
        x=path.stat()
    except FileNotFoundError:
        return None
    return x.st_mtime_ns, x.st_size, x.st_ino


class Catalog:
    """Share validated GET metadata. Simulations always build their own fresh catalog."""
    def __init__(self):
        self.lock=threading.Lock()
        self.snapshot=None
        self.created=self.checked=0

    def get(self):
        arrived=time.perf_counter()
        with self.lock:
            if arrived<self.checked and self.snapshot is not None:
                return self.snapshot
            # A project can be added or removed without touching the old manifests.
            indexes=sorted((ROOT/'labs').glob('*/index.json'))
            if (self.snapshot is None or indexes!=self.indexes or arrived-self.created>=60
                    or self.path!=os.environ.get('PATH')
                    or any(signature(p)!=version for p,version in self.watched.items())):
                watched={}
                data,files=library(watched,indexes)
                body=json.dumps(data,ensure_ascii=False).encode()
                self.snapshot=(data,files,body)
                self.watched,self.indexes=watched,indexes
                self.path=os.environ.get('PATH')
                self.created=time.perf_counter()
            self.checked=time.perf_counter()
            return self.snapshot


def library(watched=None,indexes=None):
    def read_catalog_file(path):
        if watched is not None:
            watched[path]=signature(path)
        return read(path)
    return _build_library(read_catalog_file,watched,indexes)


def _build_library(read,watched,indexes):
    data = dict(app=APP, projects=[], source=read(ROOT/'content/uvm/index.json'),
                chapters=read(ROOT/'content/lessons.json'), terms=read(ROOT/'content/terms.json'),
                xsim=all(shutil.which(t) for t in SIMULATORS))
    data['source'] += read(ROOT/'content/uvm/reporting.json')
    data['source'] += read(ROOT/'content/uvm/sequence.json')
    data['source'] += read(ROOT/'content/uvm/objects.json')
    data['source'] += read(ROOT/'content/uvm/signoff.json')
    data['source'] += read(ROOT/'content/uvm/config.json')
    data['source'] += read(ROOT/'content/uvm/random.json')
    data['source'] += read(ROOT/'content/uvm/event.json')
    data['source'] += read(ROOT/'content/uvm/tlm.json')
    data['source'] += read(ROOT/'content/uvm/factory.json')
    data['source'] += read(ROOT/'content/uvm/drain.json')
    data['source'] += read(ROOT/'content/uvm/byte.json')
    data['source'] += read(ROOT/'content/uvm/lock.json')
    data['source'] += read(ROOT/'content/uvm/pack.json')
    data['source'] += read(ROOT/'content/uvm/tap.json')
    data['source'] += read(ROOT/'content/uvm/barrier.json')
    data['source'] += read(ROOT/'content/uvm/field.json')
    data['source'] += read(ROOT/'content/uvm/vseq.json')
    data['source'] += read(ROOT/'content/uvm/broadcast.json')
    data['source'] += read(ROOT/'content/uvm/bash.json')
    data['source'] += read(ROOT/'content/uvm/pred.json')
    data['anchors'] = read(ROOT/'content/anchors.json')
    data['jobs'] = read(ROOT/'content/jobs.json')
    data['weeks'] = read(ROOT/'content/assignments.json')
    data['study'] = read(ROOT/'content/study.json')
    data['core'] = read(ROOT/'content/core.json')
    data['plans'] = read(ROOT/'content/plans.json')
    data['revisit'] = read(ROOT/'content/revisit.json') or {}
    data['faults'] = read(ROOT/'content/debug.json')
    data['architecture'] = read(ROOT/'content/architecture.json')
    data['exercises'] = []
    data['workshop'] = list(engine.CASES.values())
    data['methods'] = methods.catalog()
    data['scoreGuide'] = read(ROOT/'content/scoreguide.json')
    methods_list = scorecode.catalog()
    data['scorecode'] = [*methods_list, dict(
        id='score-all', title='合起来跑一次完整记分板', week=7,
        lesson='score-contract', project='uvm-alu', slot='mini_score',
        total=methods_list[0]['total'], windows=methods_list[0]['windows'],
        version=hashlib.sha256(''.join(x['version'] for x in methods_list).encode()).hexdigest(),
        summary='把四段草稿编入同一个测试台，检查每拍的中间状态和每组的最终结论。')]
    data['constraints'] = constraints.catalog()
    data['properties'] = properties.catalog()
    data['bins'] = bins.catalog()
    data['stimulus'] = list(stimulus_models.CASES.values())
    files = {'wave': WAVE}
    # A course catalog registers hundreds of files, often under the same root.
    # Reuse canonical roots and duplicate paths only within this catalog request.
    # GET /api/text still checks the target again immediately before reading.
    resolved = {}
    def canonical(path):
        if path not in resolved:
            resolved[path] = path.resolve(strict=True)
        return resolved[path]
    def register(base, name):
        path = canonical(base/name)
        if not path.is_relative_to(canonical(base)) or not path.is_file():
            raise FileNotFoundError(name)
        key = hashlib.sha256(str(path).encode()).hexdigest()[:24]
        files[key] = path
        return key
    base = ROOT/'labs/firstuvm'
    assembly = read(base/'manifest.json')
    fingerprints = read(base/'evidence.json')
    data['assembly'] = dict(assembly, version=fingerprints['manifest.json'],
                            sourceKey=register(base, assembly['source']), sha=fingerprints[assembly['source']],
                            cases=[dict(case, key=register(base, case['log']), sha=fingerprints[case['log']])
                                   for case in assembly['cases']])
    probe = ROOT/'labs/aluprobe'
    snapshots = read(probe/'evidence.json')
    data['aluProbe'] = {name:dict(key=register(probe,name),sha=sha)
                        for name,sha in snapshots.items()}
    # /api/text translates one original CRLF in this probe to LF for display.
    data['aluProbe']['inline.sv']['sha'] = '46305f648709d32e18c83c50af73b350132be4340f828c11bc705128ba1bd376'
    irq = ROOT/'labs/irqbound'
    spi = ROOT/'labs/uvm/spi/TB/irq'
    fingerprints = read(irq/'evidence.json')
    data['irq'] = dict(logKey=register(irq,'logs/normal.log'),faultLogKey=register(irq,'logs/fault.log'),
                       key=register(irq,'probe.sv'),sourceKey=register(spi,'irq_item.sv'),
                       packageKey=register(spi,'irq_pkg.svh'),monitorKey=register(spi,'irq_monitor.sv'),
                       logDigests=[fingerprints['logs/'+name+'.log'] for name in ('normal','fault')])
    mapping = ROOT/'labs/bankmap'
    fingerprints = read(mapping/'evidence.json')
    data['bankMap'] = {k:dict(key=register(mapping,path),sha=fingerprints[path])
                       for k,path in [('normal','logs/normal.log'),('fault','logs/fault.log'),('sweep','sweep.sv')]}
    data['bankMap']['rtl'] = dict(key=register(ROOT/'labs/banks','vendor/banks/rtl/bank_mapper.sv'),
                                  sha='c43943c106a06d9ab7b130fa648dea643bef9554f551c227067d7437290456c3')
    study32 = ROOT/'labs/bankstudy'
    fingerprints = read(study32/'evidence.json')
    data['bankStudy'] = {k:dict(key=register(folder,k),sha=fingerprints[k])
                         for k,folder in [('inputs.json',study32),('study.md',ROOT/'labs/banks/logs')]}
    pulse=ROOT/'labs/pulsewin'
    base=ROOT/'labs/flagbridge'
    data['flagBridge']={name:dict(key=register(base,name),sha=sha)
                        for name,sha in read(base/'evidence.json').items()}
    handles=read(ROOT/'research/round24/handles/evidence.json')
    data['handlePass']={name:dict(key=register(ROOT,info['file']),sha=info['sha'])
                        for name,info in handles.items()}
    base=ROOT/'research/round29/spi-byte'
    data['spiByte']={name:dict(key=register(base,'logs/'+name),sha=digest)
                     for name,digest in read(base/'evidence.json').items() if name.endswith('.log')}
    data['spiByte']['probe.sv']=dict(key=register(base,'probe.sv'),sha='5077a3c748f3df0f32e0e5b46c3be945f32d64aa882737feff008291b4d35461')
    base=ROOT/'labs/predlab'
    data['predScope']={Path(name).stem:dict(key=register(base,name),sha=digest)
                       for name,digest in read(base/'evidence.json').items()}
    base=ROOT/'labs/bashlab'
    pins=read(base/'evidence.json')
    data['bashScope']={Path(name).stem:dict(key=register(base,name),sha=digest) for name,digest in pins.items()}
    data['bashScope']['fixture']=dict(key=register(base,'fixture.sv'),sha='e306c6d930622006f65ccdee682b4f21866092aa0a4c0e95da1053fc5a222d66')
    edge=ROOT/'research/round27/edge'
    data['edgeScope']={name:register(edge,'edge.'+name) for name in ('sv','log')}
    branch=ROOT/'research/round26/branch'
    data['branchKey']=register(branch,'branch.json')
    scrub=ROOT/'research/round25/scrub'
    data['scrub']={name+'Key':register(scrub,'logs/'+name+'.log')
                   for name in ('normal','blind','stale','steal')}
    data['scrub'].update(controllerKey=register(scrub,'controller.sv'),
                         tbKey=register(scrub,'tb.sv'),readmeKey=register(scrub,'README.md'))
    raster=ROOT/'labs/vga'
    startup=ROOT/'research/round23/startup'
    pulses=read(pulse/'evidence.json')
    modes=read(startup/'evidence.json')
    boards=read(raster/'evidence.json')
    data['pulseWin']={name:dict(key=register(base,path),sha=pins[ref])
                      for name,base,path,pins,ref in [
        ('window.log',pulse,'logs/window.log',pulses,'window.log'),
        ('window.sv',pulse,'window.sv',pulses,'window.sv'),
        ('vga_timing.v',raster,'vendor/vga/rtl/vga_timing.v',pulses,'vga_timing.v'),
        ('startup.v',raster,'startup.v',boards,'startup.v'),
        ('language.log',raster,'logs/language.log',boards,'logs/language.log'),
        ('xsim-v.log',startup,'xsim-v.log',modes,'xsim-v.log'),
        ('xsim-sv.log',startup,'xsim-sv.log',modes,'xsim-sv.log')]}
    data['triage'] = read(ROOT/'content/triage.json')
    for case in data['triage']['cases']:
        case['rev'] = hashlib.sha256(json.dumps(case,sort_keys=True).encode()).hexdigest()
        for s in (case['log'],case['code'],*case['controls']):
            path = Path(s['path']).relative_to('labs')
            if path.suffix not in ('.log','.sv','.py'):
                raise ValueError('Invalid triage source')
            s['key'] = register(ROOT/'labs', path)
    for row in data['source']:
        row['key'] = register(ROOT/'content/uvm', row['file'])
    for folder in ('exercises','ralreset','reporting','seqflow','objects','broadcast','configlab','randomlab','eventlab','tlmlab','factorylab','drainlab','bytelab','locklab','packlab','taplab','barrierlab','fieldlab','vseqlab'):
        index = 'index.json' if folder=='exercises' else 'cases.json'
        directory = ROOT/'labs'/folder
        for row in read(directory/index):
            row['runner'] = folder
            row['key'] = register(directory, row['file'])
            row['logKey'] = register(directory, row['log'])
            if folder=='exercises' and row['id'] in ('fir-floor','fir-rails'):
                row['controlKey'] = register(directory,'controls/'+row['id']+'.log')
            if folder != 'exercises':
                row['faultLogKey'] = register(directory, row['faultLog'])
            if folder in ('configlab','randomlab','eventlab','tlmlab','factorylab','drainlab','bytelab','locklab','packlab','taplab','barrierlab','fieldlab','vseqlab'):
                manifest=read(directory/'evidence.json')
                row['fixtureKey']=register(directory,'src/fixture.sv')
                row['logDigests']=[manifest[row[name]] for name in ('log','faultLog')]
            data['exercises'].append(row)
    for group in (*DRILLS,'closure'):
        folder = ROOT/'labs'/group
        data[group] = read(folder/'cases.json')
        for row in data[group]:
            for field in ('source', 'log', 'faultLog') if group!='reorder' else ('source', 'log'):
                relative = Path(row[field]).relative_to('labs',group)
                row[field+'Key'] = register(folder,relative)
    for row in data['faults']:
        if not row['path'].startswith('labs/') or not row['path'].endswith('.log'):
            raise ValueError('Fault evidence must be a local log')
        row['key'] = register(ROOT/'labs',row['path'][5:])
    if data['architecture']:
        for node in data['architecture']['nodes']:
            node['key'] = register(ROOT/'labs/uvm',node['path'])
    for index in indexes if indexes is not None else sorted((ROOT/'labs').glob('*/index.json')):
        if index.parent.name == 'exercises':
            continue
        for item in read(index):
            if not item['passed'] or not re.fullmatch('[0-9a-f]{40}',item['commit']):
                raise ValueError('Invalid lab record')
            item['logKey'] = register(index.parent, item['log'])
            item['canInject'] = item['id'] in PROJECT_FAULTS
            for src in item['files']:
                src['key'] = register(index.parent, src['path'])
            data['projects'].append(item)
    bridge = next(row for row in data['projects'] if row['id']=='uvm-bridge')
    if watched is not None:
        watched[files[bridge['logKey']]]=signature(files[bridge['logKey']])
    data['baseTrace'] = parse_trace(files[bridge['logKey']].read_text('utf-8'))
    if len(data['baseTrace'])!=34:
        raise ValueError('桥接基线不完整')
    return data, files


def run_wave(write, read_):
    if not all(isinstance(x, str) and re.fullmatch('[01]{12}', x) for x in (write, read_)):
        raise ValueError('请给出 12 拍读写信号。')
    if not all(shutil.which(t) for t in SIMULATORS):
        raise RuntimeError('未找到 Vivado，请在带有 XSim 的环境中启动平台。')
    env = os.environ.copy()
    env.setdefault('PROCESSOR_ARCHITECTURE', 'AMD64')
    with tempfile.TemporaryDirectory(prefix='ic-wave-') as tmp:
        path = Path(tmp)
        (path/'vectors.txt').write_text(''.join(f'{a} {b}\n' for a,b in zip(write,read_)),encoding='ascii')
        shutil.copyfile(WAVE, path/'wave.sv')
        transcript = ''
        for tool, *args in [('xvlog','-sv','wave.sv'), ('xelab','-s','fifo_sim','wave'),
                            ('xsim','fifo_sim','-runall')]:
            result = subprocess.run([shutil.which(tool), *args], cwd=tmp, env=env, timeout=60,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            transcript += result.stdout.decode('utf-8', 'replace')
            if result.returncode or re.search('(?im)^(ERROR|Fatal):', transcript):
                raise RuntimeError(transcript[-1400:])
        rows = [[int(x) for x in line] for line in re.findall(r'TRACE (\d+) (\d+) (\d+)',transcript)]
        if [r[0] for r in rows] != list(range(1,13)) or '$finish' not in transcript:
            raise RuntimeError('仿真结果不完整。')
        return dict(rows=rows,log=transcript)


def rerun(project, fault, expected_commit=None):
    """Only dispatch pre-reviewed local launchers. No client command or path is accepted."""
    if type(project) is not str or type(fault) is not bool or not re.fullmatch('[a-z0-9-]+',project):
        raise ValueError('无效项目')
    if project=='aluprobe-compare':
        if fault or expected_commit is not None:
            raise ValueError('三种 ALU 观测方式均已包含正反对照')
        output = subprocess.run([sys.executable,'-X','utf8','-B','labs/aluprobe/run.py'],
                                cwd=ROOT,timeout=1800,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        detail = output.stdout.decode('utf-8','replace')
        marker = 'PASS 6 builds | 12 ALU UVM runs | 6 negative controls | confirmed command and return timing'
        if output.returncode or detail.rstrip().splitlines()[-1:] != [marker]:
            raise RuntimeError(detail[-1500:] or '未收到完整 ALU 记录')
        return {'output':detail}
    if project.startswith('firstuvm-'):
        key = project.removeprefix('firstuvm-')
        if fault or expected_commit is not None or key not in ('normal','early','unwired','drop'):
            raise ValueError('请选择 RAM 教学台中已有的组别')
        manifest = read(ROOT/'labs/firstuvm/manifest.json')
        case = next(x for x in manifest['cases'] if x['id']==key)
        output = subprocess.run([sys.executable, '-X', 'utf8', '-B', 'labs/firstuvm/run.py', key],
                                cwd=ROOT, timeout=300, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        detail = output.stdout.decode('utf-8','replace')
        lines = detail.rstrip().splitlines()
        marker = ('DETECTED '+key+' '+case['code'] if case['code'] else 'PASS normal')+' '+case['result']
        if (output.returncode or [l for l in lines if l.startswith('RESULT ')] != [case['result']]
                or lines[-1:] != [marker]):
            raise RuntimeError(detail[-2000:] or '没有收到仿真记录')
        return {'output':detail}
    data = library()[0]
    for group in ('exercises', *DRILLS, 'closure'):
        ex = next((e for e in data[group] if e['id']==project), None)
        if not ex:
            continue
        if fault and group not in ('assertions','closure'):
            raise ValueError('此实验不支持注错')
        if expected_commit and (group!='closure' or expected_commit!=next(
                p['commit'] for p in data['projects'] if p['id']=='uvm-bridge')):
            raise RuntimeError('实验版本已改变，请重新创建回归')
        runner = ex['runner'] if group=='exercises' else group
        command = [sys.executable, '-X', 'utf8', f'labs/{runner}/run.py', project]
        if fault:
            command.append('--fault')
        output = subprocess.run(command,
                                cwd=ROOT, timeout=300, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        detail = output.stdout.decode('utf-8','replace')
        marker = 'DETECTED' if fault else 'PASS'
        if output.returncode or not re.search(r'(?m)^'+marker+' '+re.escape(project)+r'(?:\s|$)', detail):
            raise RuntimeError(detail[-2000:])
        result = {'output':detail}
        if group=='closure' and not fault:
            result['trace']=parse_trace(detail)
            if result['trace'] != [dict(n=1,**{k:ex[k] for k in ('addr','wait','write','err')})]:
                raise RuntimeError('补测实际交易不符合用例定义')
        return result
    allowed = {row['id']: row for row in data['projects']}
    if project not in allowed:
        raise ValueError('无效项目')
    row = allowed[project]
    if expected_commit and row['commit']!=expected_commit:
        raise RuntimeError('项目版本已改变，请重新创建回归')
    match = re.fullmatch(r'python labs/(uvm/run|rtl/run|sv/check|bonus/run|newrtl/run|basics/run|compute/run|peripheral/run|arbitration/run|divider/run|sequence/run|axigpio/run|axiswide/run|traffic/run|ttt/run|nmea/run|apbtimer/run|router2/run|rle/run|power/run|syncfifo/run|uartvote/run|manchester/run|cachewb/run|vending/run|apbscore/run|credit/run|cdcbus/run|mesi/run|memuvm/run|banks/run|vga/run|secded/run|apbi2s/run|nec/run|spislave/run|apbsram/run|fir4/run)\.py ([a-z0-9_-]+)',row['command'])
    if not match or (fault and not row['canInject']):
        raise ValueError('此实验不支持该操作')
    family, case = match.groups()
    command = [sys.executable, '-X', 'utf8', f'labs/{family}.py', case]
    if fault and project == 'uart':
        command = [sys.executable, '-X', 'utf8', 'labs/rtl/mutation.py']
    elif fault:
        command.append('--fault')
    result = subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            timeout=1800 if project=='credit' else 1200 if project=='nmea' else 600, env={**os.environ, 'PYTHONUTF8': '1'})
    output = result.stdout.decode('utf-8', 'replace')
    marker='DETECTED' if fault else 'PASS'
    if result.returncode or not re.search(r'(?m)^'+marker+r'\b',output):
        raise RuntimeError(output[-3000:] or '执行未成功，请检查仿真环境。')
    receipt = {}
    if family == 'uvm/run':
        suffix = '.fault.log' if fault else '.log'
        log=(ROOT/'labs/uvm/.build'/(case+suffix)).read_text(encoding='utf-8',errors='replace')
        if not fault and not log.rstrip().endswith('PASS ALL'):
            raise RuntimeError('缺少 UVM 运行结束记录')
        if project=='uvm-bridge' and not fault:
            receipt['trace']=parse_trace(log)
            if len(receipt['trace'])!=34:
                raise RuntimeError('本次桥接回归交易数不完整')
        output += log[-1400:]
    receipt['output']=output[-4000:]
    return receipt


STYLE_LINK = re.compile(r'<link rel="stylesheet" href="/([A-Za-z0-9_-]+\.css)">')


def course_page():
    """Inline local styles in the declared order. Keep the individual assets usable too."""
    html = (WEB/'index.html').read_text('utf8')
    def inline(match):
        path = (WEB/match[1]).resolve(strict=True)
        if not path.is_relative_to(WEB):
            raise FileNotFoundError(match[1])
        css = path.read_text('utf-8-sig')
        if '</style' in css.lower():
            return match[0]
        return '<style data-source="'+match[1]+'">\n'+css+'\n</style>'
    return STYLE_LINK.sub(inline,html).encode('utf8')


class App(BaseHTTPRequestHandler):
    # A first visit loads many independent ES modules. Reuse browser GET sockets.
    protocol_version = 'HTTP/1.1'
    disable_nagle_algorithm = True
    timeout = 15

    def reply(self, obj, code=200, mime='application/json; charset=utf-8'):
        body = obj if isinstance(obj,bytes) else json.dumps(obj,ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
        if self.close_connection:
            self.send_header('Connection','close')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Security-Policy', "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
        self.send_header('X-Content-Type-Options','nosniff')
        try:
            self.end_headers()
            self.wfile.write(body)
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            # A tab may close or reload while a source preview is in flight.
            self.close_connection = True

    def valid(self):
        return self.headers.get('Host') in [f'{host}:{self.server.server_port}' for host in ('127.0.0.1','localhost')]

    def do_GET(self):
        if 'Transfer-Encoding' in self.headers or self.headers.get_all('Content-Length',[]) not in ([],['0']):
            self.close_connection=True
            return self.reply({},400)
        if not self.valid():
            return self.reply({},403)
        route = urlsplit(self.path).path
        if route == '/api/health':
            return self.reply(dict(app=APP))
        if route == '/api/library':
            catalog=getattr(self.server,'catalog',None)
            if catalog:
                _,registry,body=catalog.get()
            else:
                body,registry=library()
            self.server.course_files = registry
            return self.reply(body)
        if route == '/api/batches':
            return self.reply(self.server.batches.history())
        if re.fullmatch(r'/api/tickets/[a-z0-9-]+',route):
            try:
                return self.reply(tickets.resolve(*library(),route.rsplit('/',1)[1]))
            except KeyError:
                return self.reply({},404)
            except (ValueError,OSError):
                return self.reply(dict(error='证据无法核验。'),500)
        if route == '/api/signoff':
            try:
                return self.reply(signoff_audit.archive())
            except (ValueError,OSError) as ex:
                return self.reply(dict(error='签核实验归档未通过核验。'+str(ex)),500)
        if re.fullmatch(r'/api/batches/[0-9a-f]{16}',route):
            record = self.server.batches.get(route.rsplit('/',1)[1])
            return self.reply(record or {},200 if record else 404)
        if route.startswith('/api/text/'):
            registry = getattr(self.server, 'course_files', None)
            if registry is None:
                registry = self.server.course_files = library()[1]
            file = registry.get(route[10:])
            if file and file.is_file() and file.resolve() == file:
                return self.reply(dict(text=file.read_text('utf-8-sig',errors='replace')))
            return self.reply({},404)
        if route in ('/', '/index.html'):
            return self.reply(course_page(), mime='text/html; charset=utf-8')
        file = (WEB/route[1:]).resolve()
        if file.is_relative_to(WEB) and file.is_file():
            mime = 'text/javascript' if file.suffix=='.js' else mimetypes.guess_type(file.name)[0]
            return self.reply(file.read_bytes(), mime=mime or 'application/octet-stream')
        self.reply({},404)

    def reject_post(self,status,message=None):
        # On Windows, closing a socket with unread POST bytes can reset the connection
        # before the caller receives the error. Discard only a bounded body, never parse it.
        self.close_connection=True
        length=self.headers.get('Content-Length','')
        if re.fullmatch(r'[0-9]{1,5}',length) and 0<int(length)<=32768:
            prior=self.connection.gettimeout()
            try:
                self.connection.settimeout(0.5)
                self.rfile.read(int(length))
            except OSError:
                pass
            finally:
                self.connection.settimeout(prior)
        return self.reply({'error':message} if message else {},status)

    def do_POST(self):
        # Keep simulations and writes one request per connection.
        self.close_connection=True
        if 'Transfer-Encoding' in self.headers or len(self.headers.get_all('Content-Length',[]))!=1:
            return self.reject_post(400)
        if not self.valid() or self.headers.get('Origin') != 'http://'+self.headers.get('Host',''):
            return self.reject_post(403)
        stop = re.fullmatch(r'/api/batches/([0-9a-f]{16})/stop',self.path)
        large = ('/api/scorecode','/api/scorecode/preview','/api/scorecode/archive','/api/scorecode/combined',
                 '/api/bins','/api/bins/preview','/api/bins/archive',
                 '/api/properties','/api/properties/preview','/api/properties/archive',
                 '/api/constraints','/api/constraints/preview','/api/constraints/archive','/api/batches','/api/judge','/api/stimulus','/api/methods','/api/methods/preview','/api/methods/archive')
        if (not stop and self.path not in ('/api/run','/api/wave','/api/signoff',*large)) or self.headers.get_content_type() != 'application/json':
            return self.reject_post(404)
        try:
            length = int(self.headers['Content-Length'])
            limit = 16384 if self.path=='/api/scorecode/combined' else 4096 if self.path in large else 512
            if not 1 <= length <= limit:
                return self.reject_post(400,'数据长度错误')
            req = json.loads(self.rfile.read(length),object_pairs_hook=unique_keys)
            if self.path=='/api/run' and (not isinstance(req,dict) or set(req)!={'id','fault'}):
                raise ValueError('重跑请求只接受实验编号和注错开关')
            if self.path.startswith('/api/scorecode') and not isinstance(req,dict):
                raise ValueError('请求需要一个 JSON 对象。')
            if self.path=='/api/scorecode/preview':
                return self.reply(scorecode.preview(req))
            if self.path=='/api/scorecode/archive':
                return self.reply(scorecode.archive(req))
            if self.path=='/api/scorecode/combined' and req.get('mode')!='judge':
                return self.reply(scorecode.combined(req))
            if stop:
                if req!={}:
                    raise ValueError('停止命令不接受参数')
                return self.reply(self.server.batches.stop(stop[1]))
            if self.path=='/api/bins/preview':
                return self.reply(bins.preview(req))
            if self.path=='/api/bins/archive':
                return self.reply(bins.archive(req))
            if self.path=='/api/properties/preview':
                return self.reply(properties.preview(req))
            if self.path=='/api/properties/archive':
                return self.reply(properties.archive(req))
            if self.path=='/api/constraints/preview':
                return self.reply(constraints.preview(req))
            if self.path=='/api/constraints/archive':
                return self.reply(constraints.archive(req))
            if self.path=='/api/methods/preview':
                return self.reply(methods.preview(req))
            if self.path=='/api/methods/archive':
                return self.reply(methods.archive(req))
            if self.path=='/api/batches':
                return self.reply(self.server.batches.start(library()[0],req),202)
            if not LOCK.acquire(blocking=False):
                return self.reply(dict(error='正在仿真，请稍后重试。'),409)
            try:
                if self.path == '/api/signoff':
                    if req!={}:
                        raise ValueError('签核实训只支持完整复跑，无需输入参数。')
                    data=signoff.run()
                elif self.path == '/api/bins':
                    data=bins.judge(req)
                elif self.path == '/api/properties':
                    data=properties.judge(req)
                elif self.path == '/api/constraints':
                    data = constraints.judge(req)
                elif self.path == '/api/scorecode':
                    data = scorecode.judge(req)
                elif self.path == '/api/scorecode/combined':
                    data = scorecode.combined(req)
                elif self.path == '/api/methods':
                    data = methods.judge(req)
                elif self.path == '/api/stimulus':
                    data = stimulus.run(req)
                elif self.path == '/api/judge':
                    data = engine.judge(req)
                elif self.path == '/api/run':
                    data = rerun(req['id'], req['fault'])
                else:
                    data = run_wave(req['write'], req['read'])
            finally:
                LOCK.release()
            self.reply(data)
        except Busy as ex:
            self.reply(dict(error=str(ex)),409)
        except (KeyError, TypeError, ValueError, RecursionError) as ex:
            self.reply(dict(error=str(ex)),400)
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as ex:
            self.reply(dict(error=str(ex)),500)


class CourseServer(ThreadingHTTPServer):
    # A few simultaneous cold browser tabs each request multiple module files.
    # This queue only admits HTTP connections. Simulation still uses one lock.
    request_queue_size = 96

    def serve_forever(self, poll_interval=0.5):
        self.catalog=Catalog()
        # Start checking source paths while the browser is loading the frontend.
        threading.Thread(target=self.catalog.get,daemon=True,name='course-library').start()
        super().serve_forever(poll_interval)


def make_server(port, history, runner=rerun):
    server = CourseServer(('127.0.0.1',port),App)
    try:
        server.batches = Batches(history, LOCK, runner)
        return server
    except Exception:
        server.server_close()
        raise


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=38180)
    parser.add_argument('--open', action='store_true')
    args = parser.parse_args()
    url = f'http://127.0.0.1:{args.port}/'
    try:
        server = make_server(args.port, ROOT/'.runs'/str(args.port))
    except OSError:
        with urlopen(url+'api/health',timeout=2) as response:
            if json.load(response).get('app') != APP:
                raise RuntimeError('Port already in use by another application')
        server = None
    print(url,flush=True)
    if args.open:
        webbrowser.open(url)
    if server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            server.server_close()


if __name__ == '__main__':
    main()
