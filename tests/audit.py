"""Offline admission checks. Does not pretend to replace simulator regressions."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import threading
from urllib.request import Request, urlopen
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server


def require(ok, subject):
    if not ok:
        raise ValueError(subject)


def verify_files(base, entries):
    for rel, expected in entries.items():
        path = base/rel
        require(path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==expected, str(path))


def audit():
    d, files = server.library()
    from tools import core
    core.check(d,files)
    from tools import plan
    plan.check(d,files)
    from tools import reader
    reader.check(d)
    from tools import triage
    triage.check(d,files)
    chapters = d['chapters'] + [dict(lessons=d['source']),d['jobs']]
    lessons = [row for c in chapters for row in c['lessons']]
    items = lessons + d['projects']
    drills = (d['exercises'] + d['assertions'] + d['reorder'] + d['workshop'] + d['stimulus'] +
              d['methods'] + d['scorecode'] + d['constraints'] + d['properties'] + d['bins'])
    ids = [x['id'] for x in items + drills + d['closure']]
    require(len(ids)==len(set(ids)) and all(re.fullmatch('[a-z0-9-]+',x) for x in ids), 'Unique ids')
    pids = {p['id'] for p in d['projects']}
    lids = {l['id'] for l in lessons}
    projects = {p['id']: p for p in d['projects']}
    linked = {l['id']: l.get('project') for l in lessons}
    for item in items:
        for key in ('title','subtitle','minutes','quiz'):
            require(item[key], (item['id'],key))
        q = item['quiz']
        require(len(q['options'])==len(set(q['options']))==3 and q['answer'] in range(3)
                and q['why'] and q['q'], item['id'])
        if 'project' in item:
            require(item['project'] in pids,item['project'])
        if 'repo' in item:
            require(item['repo'].startswith('https://github.com/') and item['files'] and item['license'],item['id'])
            require(item['passed']>0 and files[item['logKey']].stat().st_size>0, item['log'])
            require(len(item['steps'])>=3 and item['challenge'],item['id'])
        else:
            require(item['body'] and item['exercise'] and item['pitfall'],item['id'])
    require(all(x['lesson'] in lids for x in d['exercises']), 'Missing experiment link')
    bin_links = {
        'bin-gate': ('sv-sample','uvm-bridge'),
        'bin-space': ('sv-ignore','syncfifo'),
        'bin-twice': ('sv-at-least','syncfifo'),
        'bin-waits': ('sv-cross-plan','uvm-bridge'),
    }
    require({c['id'] for c in d['bins']}==set(bin_links),'Coverage exercises')
    for c in d['bins']:
        name,lesson,project = c['id'],c['lesson'],c['project']
        require((lesson,project)==bin_links[name] and linked.get(lesson)==project and
                1<=c['week']<=len(d['weeks']),name+' links')
        week = d['weeks'][c['week']-1]
        require(name in week['labs'] and lesson in week['lessons'] and project in week['projects']
                and sum(w.get('labs',[]).count(name) for w in d['weeks'])==1,name+' week')
        require(c['task'] and c['hint'] and c['starter']!=c['reference'],name+' inputs')
        preview = server.bins.preview(dict(id=name,settings=c['reference']))
        require(preview['mode']=='preview' and not preview.get('passed') and 'log' not in preview and
                preview['correct'] and not preview['issues'] and preview['counts']==preview['goal'] and
                len(preview['counts'])==len(c['rows'])*len(c['cols']) and
                preview['rows'][-1]['counts']==preview['counts'] and
                projects[project]['commit'] in preview['source'] and 'pairs: cross ' in preview['source']
                and hashlib.sha256(preview['source'].encode()).hexdigest()==preview['sha'],name+' preview')
    require(set(next(c for c in d['bins'] if c['id']=='bin-waits')['extras'])==
            {c['id'] for c in d['closure']},'Bridge coverage supplements')
    require(d['properties'], 'Missing SVA writing labs')
    for c in d['properties']:
        name, lesson, project = c['id'], c['lesson'], c['project']
        require(project in pids and linked.get(lesson)==project and
                c['base'] in {a['id'] for a in d['assertions']}, name+' links')
        require(1<=c['week']<=len(d['weeks']), name+' week number')
        week = d['weeks'][c['week']-1]
        require(name in week['labs'] and lesson in week['lessons'] and project in week['projects']
                and sum(w.get('labs',[]).count(name) for w in d['weeks'])==1, name+' week')
        preview = server.properties.preview(dict(id=name,code=c['reference']))
        require(preview['mode']=='preview' and not preview['passed'] and 'log' not in preview
                and preview['matrix']['size']>0 and not preview['matrix']['different']
                and all(preview[k]==projects[project][k] for k in ('commit','repo')), name+' preview')
        normal, fault = preview['pair']
        require(not normal['fault'] and fault['fault'] and normal['checks'] and not normal['fails']
                and fault['fails']==[c['last']] and
                [(a['start'],a['end']) for a in fault['checks'] if not a['passed']]==[(c['first'],c['last'])],
                name+' SVA attempts')
    for c in d['constraints']:
        require(c['lesson'] in lids and c['project'] in pids and len(c['fields'])==len(c['fieldNotes']),c['id'])
        week=d['weeks'][c['week']-1]
        require(c['id'] in week['labs'] and c['lesson'] in week['lessons'],c['id']+' week')
        reference=server.constraints.preview(dict(id=c['id'],code=c['reference'],seed=c['seed']))
        require(reference['exact'] and reference['size']==c['total'] and reference['allowed'],c['id'])
    guides = {g['id']:g for g in d['scoreGuide']}
    require(len(guides)==len(d['scoreGuide'])==4 and list(guides)+['score-all']==
            [c['id'] for c in d['scorecode']], 'Scoreboard stages')
    for c in d['scorecode']:
        name = c['id']
        w = d['weeks'][c['week']-1]
        require(c['total']==74 and c['windows']==19 and c['lesson'] in w['lessons']
                and c['project'] in w['projects'] and name in w['labs'],name+' syllabus')
        if name in guides:
            g = guides[name]
            i = {'score-fire':0,'score-predict':6,'score-match':6,'score-close':4}[name]
            r = server.scorecode.archive({'id':name,'mode':'starter'})
            require(g['pick']==r['first'] and str(g['result'])==r['rows'][r['first']-1]['expected'][i]
                    and all(g[k] for k in ('ask','hint','why','next','risk'))
                    and g['rescue'] in ({'lesson/'+x for x in lids} |
                                        {'practice/'+x['id'] for x in d['exercises']}),name+' hand trace')
    for c in d['methods']:
        require(c['lesson'] in lids and c['project'] in pids and c['rules'] and c['keys'],c['id'])
        require(c['id'] in d['weeks'][c['week']-1]['labs'],c['id']+' week')
        require(c['total']>0 and c['context'].strip().endswith(('end',';')), c['id'])
    for c in d['stimulus']:
        require(c['lesson'] in lids and c['project'] in pids and len(c['faults'])==3,c['id'])
        require(c['id'] in d['weeks'][c['week']-1]['labs'], c['id']+' week')
        for vectors in (c['starter'],[c['blank']]):
            server.stimulus_models.validate(dict(id=c['id'],vectors=vectors))
    for c in d['workshop']:
        require(c['lesson'] in lids and c['project'] in pids and c['task'] and c['hint'],c['id'])
        require(c['total']>c['positives']>0,c['id'])
        for field in ('starter','solution'):
            _,source=server.engine.solve({'id':c['id'],'expr':c[field]})
            require('check_one(' in source and '$fatal' in source,c['id'])
    require(len(d['baseTrace'])==34 and len(d['closure'])==7, 'Closure inputs')
    for x in d['closure']:
        require(x['sourceKey'] and x['faultLogKey'] and x['logKey'] and x['title'],x['id'])
        observed=server.parse_trace(files[x['logKey']].read_text('utf-8'))
        require(observed==[dict(n=1,**{k:x[k] for k in ('write','addr','wait','err')})],x['id'])
    require({w.get('labRoute') for w in d['weeks']}=={None,'runs','runs/closure','runs/signoff'},'Batch activities')
    signing=server.signoff_audit.archive()
    require(signing['revision']==next(p['commit'] for p in d['projects'] if p['id']=='uvm-alu'),'ALU version')
    require([len(case['rows']) for case in signing['runs']]==[5,8,8,8,8,8],'ALU review records')
    for e in d['exercises']:
        require(len(set(e['options']))==3 and e['answer'] in range(3) and e['why'] and e['result'],e['id'])
    events = [e for e in d['exercises'] if e['runner']=='eventlab']
    require({e['id'] for e in events}=={'evt-slice','evt-data','evt-reset'},'Event exercises')
    tlm = [e for e in d['exercises'] if e['runner']=='tlmlab']
    tlm_projects = {'tlm-peek':'uvm-alu','tlm-snapshot':'uvm-spi','tlm-full':'uvm-spi'}
    require({e['id'] for e in tlm}==set(tlm_projects),'TLM exercises')
    factory = [e for e in d['exercises'] if e['runner']=='factorylab']
    factory_left = {'fac-type':(('add',9),('and',2)),'fac-path':(('mul',18),('add',9)),
                    'fac-order':(('mul',18),('xor',5))}
    require({e['id'] for e in factory}==set(factory_left),'Factory exercises')
    drains = [e for e in d['exercises'] if e['runner']=='drainlab']
    # Ordered child callbacks (time, component, parent total before propagation), comparison times and phase end.
    drain_plan = {
        'drn-path': (([(12,'A',1)],[10],12), ([(4,'A',1)],[],4)),
        'drn-overlap': (([(11,'B',2),(12,'A',1)],[9,14],16), ([(11,'B',2),(12,'A',1)],[9],12)),
        'drn-rearm': (([(18,'A',1)],[6,17],18), ([(12,'A',1)],[6],12)),
    }
    require({e['id'] for e in drains}==set(drain_plan),'Drain exercises')
    byte_labs = [e for e in d['exercises'] if e['runner']=='bytelab']
    # Address zero always maps to one 16-bit register. One reg_ap callback is expected per accepted write.
    byte_plan = {
        'byt-mask':   (['c33c'],['a65a'],1),
        'byt-field':  (['a652','7b52','915e'],['d452','d452','915e'],2),
        'byt-repeat': (['b542'],['b542','a642'],1),
    }
    require({e['id'] for e in byte_labs}==set(byte_plan),'Byte prediction exercises')
    locks = [e for e in d['exercises'] if e['runner']=='locklab']
    # A/B/C own sequence requests. A grant precedes the actual acceptance edge by 5 ns.
    lock_plan = {
        'lck-pair': (('AW AR BW','LCK_RELEASE ns=27 who=A'), ('AW BW AR','LCK_RELEASE ns=17 who=A')),
        'lck-child': (('AW CR','LCK_REQ ns=17 who=C op=R own=0 blocked=0'),
                      ('AW -- CR','LCK_REQ ns=17 who=C op=R own=0 blocked=1')),
        'lck-grab': (('AW CR BW','LCK_WAIT ns=12 who=C kind=grab blocked=0'),
                     ('AW BW CR','LCK_REQ ns=12 who=C op=R own=0 blocked=0')),
    }
    require({e['id'] for e in locks}==set(lock_plan),'Sequencer lock exercises')
    packs = [e for e in d['exercises'] if e['runner']=='packlab']
    # Protocol word, negative-control wire stream, first bad edge and received fields.
    pack_plan = {
        'pck-order': ('396','669',2,3,'96'),
        'pck-align': ('001','0010',13,0,'01'),
        'pck-swap': ('2a7','2a7',0,7,'54'),
    }
    require({e['id'] for e in packs}==set(pack_plan),'SPI pack exercises')
    taps = [e for e in d['exercises'] if e['runner']=='taplab']
    require({e['id'] for e in taps}=={'tap-route','tap-order','tap-reset'},'Tap exercises')
    barriers = [e for e in d['exercises'] if e['runner']=='barrierlab']
    require({e['id'] for e in barriers}=={'bar-count','bar-reuse','bar-reset'},'Barrier exercises')
    fields = [e for e in d['exercises'] if e['runner']=='fieldlab']
    require({e['id'] for e in fields}=={'fld-compare','fld-print','fld-pack'},'Field automation')
    sequences = [e for e in d['exercises'] if e['runner']=='vseqlab']
    require({e['id'] for e in sequences}=={'vsq-ready','vsq-join','vsq-stop'},'Dual-sequencer exercises')
    for e in events+tlm+factory+drains+byte_labs+locks+packs+taps+barriers+fields+sequences:
        prefix = {'eventlab':'EVT','tlmlab':'TLM','factorylab':'FAC','drainlab':'DRN',
                  'bytelab':'BYT','locklab':'LCK','packlab':'PCK','taplab':'TAP','barrierlab':'BAR','fieldlab':'FLD','vseqlab':'VSQ'}[e['runner']]
        project = {'FAC':'uvm-alu','DRN':'uvm-async','LCK':'uvm-bridge','TAP':'credit','BAR':'cdcbus','VSQ':'uvm-async'}.get(prefix,tlm_projects.get(e['id'],'uvm-spi'))
        lesson = 'uvm-'+{'EVT':'event','DRN':'drain','BYT':'byte','LCK':'lock','PCK':'pack','FLD':'field','VSQ':'vseq'}.get(prefix,prefix.lower())+'-'+e['id'][4:]
        require(e['lesson']==lesson and linked[lesson]==project and any(e['id'] in w.get('labs',[]) and
                lesson in w['lessons'] and project in w['projects'] for w in d['weeks']) and
                sum(w.get('labs',[]).count(e['id']) for w in d['weeks'])==1,e['id']+' week')
        require(files[e['key']].name==e['id']+'.sv' and files[e['fixtureKey']].name=='fixture.sv'
                and e['result']!=e['faultResult'] and len(e['logDigests'])==2,e['id']+' inputs')
        for i,(key,result) in enumerate((('logKey','result'),('faultLogKey','faultResult'))):
            raw = files[e[key]].read_bytes()
            rows = raw.decode('utf-8').splitlines()
            start = f"{prefix}_BEGIN ns=0 case={e['id']} fault={i}"
            if prefix=='VSQ':
                start=f"VSQ_BEGIN ns=31 case={e['id']} fault={i}"
                ignored=int(i==1 and e['id']=='vsq-ready')
                require('VSQ_DONE ns=45 child=writer' in rows and 'VSQ_WRITE ns=55 data=a1 full=0' in rows
                        and 'VSQ_VISIBLE ns=104 empty=0' in rows and
                        'VSQ_READ ns=152 empty=0 accepted=1 data=a1' in rows and
                        rows.count('VSQ_READ ns=88 empty=1 accepted=0 data=--')==ignored and
                        e[result]==f'RESULT write=1 read=1 ignored={ignored} matched=1 pending=0 bad={i} end_ns=250',
                        'Write, visibility, reject and read '+e['id'])
            if prefix=='FLD':
                require('FLD_LEGACY ns=0 source=5a copied=5a equal=1 bits=8' in rows and
                        len([r for r in rows if r.startswith('FLD_VIEW ')])==5 and
                        sum(r.startswith('UVM_ERROR ') and '[FLD_CHECK]' in r for r in rows)==i,
                        'Field evidence '+e['id'])
            if prefix=='BAR':
                start += ' threshold=2 auto='+str(1-int(i and e['id']=='bar-reuse'))
            if prefix=='TAP':
                start += ' in_links=2 out_links='+str(2-int(i and e['id']=='tap-route'))
                ticks = {'tap-route':3,'tap-order':4,'tap-reset':5}[e['id']]
                require([int(s.split('tick=')[1].split()[0]) for s in rows if s.startswith('TAP_PIN ')]==
                        list(range(1,ticks+1)) and sum('[TAP_CHECK]' in s and s.startswith('UVM_ERROR ') for s in rows)==i,
                        e['id']+' observation evidence')
            if prefix=='FAC':
                start += ' env=uvm_test_top.env_h requested=and_tester'
                actual,value = factory_left[e['id']][i]
                via = 'new' if i and e['id']=='fac-type' else 'factory'
                created = f'FAC_CREATE ns=0 via={via} path=uvm_test_top.env_h.left actual={actual}_tester'
                called = f'FAC_CALL ns=10 site=left a=6 b=3 y={value}'
                require(rows.count(created)==rows.count(called)==1 and rows.index(created)<rows.index(called),
                        e['id']+' creation and operation')
            if prefix=='DRN':
                callbacks,times,end = drain_plan[e['id']][i]
                n = 1 if e['id']=='drn-path' else 2
                expected = f'RESULT sent={n} compared={n-i} pending={i} wrong=0 end_ns={end}'
                require([line for line in rows if line.startswith('DRN_ALL ')]==
                        [f'DRN_ALL ns={t} at={k} from={k} parent_total={count}' for t,k,count in callbacks] and
                        [int(line.split()[1][3:]) for line in rows if line.startswith('DRN_CHECK ')]==times and
                        rows.count(f'DRN_TOP ns={end} from=A total=0 pending={i}')==1 and e[result]==expected and
                        sum(line.startswith('UVM_ERROR ') and '[DRAIN_CHECK]' in line for line in rows)==i,
                        e['id']+' callbacks and final comparison')
            if prefix=='BYT':
                hardware,fault_mirrors,failures = byte_plan[e['id']]
                mirrors = fault_mirrors if i else hardware
                start = (f"BYT_BEGIN ns=6 case={e['id']} fault={i} whole={i*int(e['id']=='byt-field')} "
                         f"toggle={int(e['id']=='byt-repeat')} q=a63c mirror=a63c")
                checks = [r for r in rows if r.startswith('BYT_CHECK ')]
                require([r.split(' mirror=')[-1] for r in rows if r.startswith('BYT_PRED ')]==mirrors and
                        [r.split()[3] for r in checks]==['q='+v for v in hardware] and
                        sum(r.endswith(' bad=1') for r in checks)==i*failures and
                        sum(r.startswith('UVM_ERROR ') and '[BYTE_CHECK]' in r for r in rows)==i and
                        e[result]==f'RESULT writes={len(hardware)} predictions={len(mirrors)} '
                                   f'errors={i*failures} end_ns={6+10*len(hardware)}',
                        e['id']+' physical writes, predictor notifications and mismatches')
            if prefix=='LCK':
                start = f"LCK_BEGIN ns=6 case={e['id']} fault={i} q=00"
                schedule,indicator = lock_plan[e['id']][i]
                trace,word,read = [],'00',None
                for k,(who,op) in enumerate(schedule.split(),1):
                    t = 10*k
                    if who=='-':
                        trace.append(f'LCK_IDLE ns={t}')
                        continue
                    trace.append(f'LCK_GRANT ns={t} who={who} op={op}')
                    old = word
                    if op=='W':
                        word = {'A':'a5','B':'3c'}[who]
                    else:
                        read = word
                    bad = int(op=='R' and (t+5>25 or word!='a5'))
                    trace += [f'LCK_PIN ns={t+5} who={who} op={op} data={word} old={old}',
                              f'LCK_CHECK ns={t+6} q={word} bad={bad}']
                child = e['id']=='lck-child'
                end = 28 if child and not i else 37
                require(rows.count(indicator)==1 and
                        [r for r in rows if r.startswith(('LCK_GRANT ','LCK_IDLE ','LCK_PIN ','LCK_CHECK '))]==trace and
                        e[result]==f'RESULT beats={2 if child else 3} reads=1 data={read} errors={i} end_ns={end}' and
                        sum(r.startswith('UVM_ERROR ') and '[LOCK_CHECK]' in r for r in rows)==i,
                        e['id']+' lock ownership, arbitration, accepted accesses and deadline')
            if prefix=='PCK':
                word,damaged,first,rx_addr,rx_data = pack_plan[e['id']]
                start = f"PCK_BEGIN ns=6 case={e['id']} fault={i} write=1 addr={word[0]} data={word[1:]} expected={word}"
                wire = damaged if i else word
                n = 4*len(wire)
                end = 10*(n+1)
                want = f'{int(word,16):012b}'
                got = f'{int(wire,16):0{n}b}'
                pins = [f'PCK_PIN ns={15+10*k} edge={k+1} got={bit} want={want[k] if k<12 else -1}'
                        for k,bit in enumerate(got)]
                wire_bad = int(wire!=word)
                decoded_bad = int(i and e['id']=='pck-swap')
                if not i:
                    rx_addr,rx_data = word[0],word[1:]
                frame = f'PCK_FRAME ns={end} count={n} first={wire[:3]} last={wire[-3:]} mismatch={i*first} bad={wire_bad}'
                decoded = (f'PCK_DECODE ns={end} swap={decoded_bad} used=12 write=1 addr={rx_addr} '
                           f'data={rx_data} bad={decoded_bad}')
                expected = (f'RESULT edges={n} first_bad={i*first} wire_bad={wire_bad} '
                            f'decoded_bad={decoded_bad} end_ns={end}')
                big = int(not (i and e['id']=='pck-order'))
                octets = word+'0' if big else '6609'
                stream = (f'PCK_STREAM ns=6 big={big} bits=12 raw={wire[:3]} bytes=2 '
                          f'b0={octets[:2]} b1={octets[2:]} clocks={n}')
                require([r for r in rows if r.startswith('PCK_')]==[start,stream,*pins,frame,decoded] and
                        e[result]==expected and sum(r.startswith('UVM_ERROR ') and '[PACK_CHECK]' in r for r in rows)==i,
                        e['id']+' bit order, byte capacity, active edges and decoded fields')
            require(hashlib.sha256(raw).hexdigest()==e['logDigests'][i] and
                    rows.count(start)==1 and rows.count(e[result])==1,
                    e['id']+' '+key)
    bridge = projects['uvm-bridge']
    bridge_files = {f['path']:files[f['key']] for f in bridge['files']}
    for name,line,token in [('tests/axi_lite_seq_lib',68,'finish_item(req)'),
                            ('tests/axi_lite_seq_lib',72,'start_item(req)'),
                            ('tests/axi_to_apb_base_test',40,'wr_rd_seq.start(env.axi_agt.sqr)'),
                            ('tests/axi_to_apb_base_test',43,'wr_rd_seq.start(env.axi_agt.sqr)'),
                            ('tests/axi_to_apb_base_test',49,'rand_seq.start(env.axi_agt.sqr)'),
                            ('agents/axi_lite_driver',37,'seq_item_port.item_done()'),
                            ('env/axi_to_apb_scoreboard',78,'axi.rdata !== apb.prdata')]:
        path = 'bridge/tb/'+name+'.sv'
        require(path in bridge_files and token in bridge_files[path].read_text('utf-8').splitlines()[line-1],
                f'Bridge arbitration navigation {path} L{line}')
    base = files[bridge['logKey']].read_text('utf-8').splitlines()
    for j,(addr,wait,value) in enumerate([('00001000',7,'a5a51234'),('00002004',3,'5a5a9876')]):
        first = 133+4*j
        require(base[first]==f'BRIDGE_TRACE n={2*j+1} write=1 addr={addr} wait={wait} err=0' and
                base[first+1].endswith(f'WRITE PASS: Addr=0x{addr} Data=0x{value}') and
                base[first+2]==f'BRIDGE_TRACE n={2*j+2} write=0 addr={addr} wait=0 err=0' and
                base[first+3].endswith(f'READ PASS: Addr=0x{addr} RData=0x{value}'),
                'Sequential bridge write and read evidence '+addr)
    alu = projects['uvm-alu']
    alu_files = {f['path']:files[f['key']] for f in alu['files']}
    folder = 'alu/tb/alu_classes/'
    for name,line,token in [('add_test',12,'set_type_override(add_tester::get_type())'),
                            ('add_test',13,'env::type_id::create("env_h", this)'),
                            ('random_test',12,'env::type_id::create("env", this)'),
                            ('random_tester',9,'$urandom_range(0,3)'),
                            ('random_tester',13,"$urandom() & 8'hFF"),
                            ('add_tester',9,'return OP_ADD'),('env',20,'random_tester::type_id::create("tester_h", this)')]:
        path = folder+name+'.svh'
        require(path in alu_files and token in alu_files[path].read_text('utf-8').splitlines()[line-1],
                f'ALU factory navigation {path} L{line}')
    alu_rows = files[alu['logKey']].read_text('utf-8').splitlines()
    for scoreboard,probe,env,counts in [(101,121,'env_h','add=10000 and=0 xor=0 mul=0'),
                                        (175,195,'env','add=2442 and=2759 xor=2523 mul=2276')]:
        require(f'uvm_test_top.{env}.scoreboard_h [scoreboard] Test PASS: 10000/10000' in alu_rows[scoreboard-1] and
                alu_rows[probe-1]==f'ALU_CHECK n=10000 {counts} pending=0','ALU factory evidence '+env)
    async_fifo = projects['uvm-async']
    async_files = {f['path']:files[f['key']] for f in async_fifo['files']}
    for path,line,token in [('async/tb/uvm/fifo_tests.svh',55,'env.sb.pending() != 0 && waited < 100000'),
                            ('async/tb/uvm/fifo_tests.svh',62,'#200ns'),
                            ('async/tb/uvm/fifo_tests.svh',63,'phase.drop_objection(this)'),
                            ('async/tb/uvm/fifo_wr_agent.svh',97,'s_winc && !s_wfull'),
                            ('async/tb/uvm/fifo_rd_agent.svh',86,'s_rinc && !s_rempty'),
                            ('async/tb/uvm/fifo_scoreboard.svh',36,'exp_q.pop_front()'),
                            ('async/tb/uvm/fifo_scoreboard.svh',50,'exp_q.size() != 0'),
                            ('checks/async.sv',17,'rempty && !prev_empty')]:
        require(path in async_files and token in async_files[path].read_text('utf-8').splitlines()[line-1],
                f'FIFO drain navigation {path} L{line}')
    async_rows = files[async_fifo['logKey']].read_text('utf-8').splitlines()
    for line,token in [(152,'reads accepted=297 ignored(empty)=5'),(154,'matches=297 mismatches=0'),
                       (155,'writes accepted=297 dropped(full)=203'),(182,'blocked=203 drain=1 ignored=5'),
                       (303,'blocked=413 drain=1 ignored=3'),(424,'blocked=0 drain=500 ignored=2914')]:
        require(token in async_rows[line-1],f'FIFO drain archive L{line}')
    spi_ral = projects['uvm-spi']
    spi_files = {f['path']:files[f['key']] for f in spi_ral['files']}
    ral = spi_files['spi/TB/spi/RAL/spi_ral.sv'].read_text('utf-8').splitlines()
    env = spi_files['spi/TB/spi/spi_env.sv'].read_text('utf-8').splitlines()
    require('super.new(name, 8,' in ral[7] and "rw.byte_en = 1'b1" in ral[123] and
            'spi_ap.connect(spi2reg_predictor.bus_in)' in env[32], 'SPI byte prediction navigation')
    spi_rows = files[spi_ral['logKey']].read_text('utf-8').splitlines()
    for name,line,token in [('spi_sequence_item',6,'bit [2:0] address'),
                            ('spi_sequence_item',12,'uvm_field_int(value, UVM_DEFAULT)'),
                            ('spi_driver',30,'spi_vif.mosi = ~req.write'),
                            ('spi_driver',37,'spi_vif.mosi = req.address[2-i]'),
                            ('spi_driver',44,'spi_vif.mosi = req.value[7-i]'),
                            ('spi_monitor',39,'@(posedge spi_vif.sclk)'),
                            ('spi_monitor',51,'value = data_in[7:0]'),
                            ('spi_monitor',55,'value = data_out[7:0]')]:
        path = 'spi/TB/spi/'+name+'.sv'
        require(path in spi_files and token in spi_files[path].read_text('utf-8').splitlines()[line-1],
                f'SPI frame navigation {path} L{line}')
    require(spi_rows[278]=='SPI_TRACE frame=3 read=0 addr=0 value=01' and
            spi_rows[289]=='SPI_TRACE frame=4 read=1 addr=0 value=01' and
            'gpio out : 01' in spi_rows[300], 'SPI byte write and read evidence')
    lanes = files[projects['axigpio']['logKey']].read_text('utf-8').splitlines()
    require(lanes[32:35]==[f'LANES order={i} masks=16 out=12345678' for i in range(3)] and
            lanes[35]=='LANES PASS combinations=48 gpio_width=32', 'AXI GPIO byte masks')
    for group in server.DRILLS:
        require(d[group], 'Missing '+group)
        for e in d[group]:
            require(all(e[k] for k in ('summary','title','tip','explanation','sourceKey','logKey')),e['id'])
            if group=='assertions':
                require(e['failCycle'] in e['checkCycles'] and e['failCycle']<=len(e['rows']),e['id'])
                require(len(e['rows'])==len(e['goodRows']) and e['faultLogKey'],e['id'])
            else:
                require(all(0<=e[k]<=len(e['events'])+1 for k in ('expected','fifoExpected')),e['id'])
    require(len(d['weeks'])==12,'Schedule')
    require(sorted(lids)==sorted(x for w in d['weeks'] for x in w['lessons']), 'Lesson allocation')
    require(pids==set(x for w in d['weeks'] for x in w['projects']), 'Project allocation')
    require(len(d['study']) == len(d['weeks']) == 12, 'Topic count')
    ordered = [i for u in d['study'] for i in u['order']]
    special = {'first','wave','map','runs','closure','signoff'}|{f'assemble-{i}' for i in range(1,5)}
    ram_class = d['assembly']
    require(ram_class['commit']==projects['ram']['commit'] and
            [c['id'] for c in ram_class['cases']]==['normal','unwired','early','drop'],'classroom RAM provenance')
    folder = ROOT/'labs/firstuvm'
    hashes = server.read(folder/'evidence.json')
    verify_files(folder,hashes)
    require(ram_class['version']==hashes['manifest.json'] and ram_class['sha']==hashes[ram_class['source']]
            and files[ram_class['sourceKey']]==folder/ram_class['source']
            and all(files[c['key']]==folder/c['log'] and c['sha']==hashes[c['log']] for c in ram_class['cases']),
            'classroom sources and raw logs')
    for script in ('audit.py','test_evidence.py'):
        subprocess.run([sys.executable,'-X','utf8','-B',str(folder/script)],cwd=ROOT,check=True)
    require(len(ordered)==len(set(ordered)) and set(ordered)==lids|pids|special, 'Daily syllabus')
    require(all(u['title'] and u['goal'] for u in d['study']),'Empty topic')
    require(ordered.index('fifo')<ordered.index('fifo-edge')<ordered.index('syncfifo') and
            ordered.index('uart-bits')<ordered.index('uart-noise')<ordered.index('uartvote'),
            'Prerequisite order')
    revisit = d['revisit']
    original = {lesson['id']:lesson['quiz']['q'] for lesson in lessons}
    require({'uvm-drain-path','uvm-drain-overlap','uvm-drain-rearm','job-drain-review'}<=revisit.keys(),
            'Drain transfer questions')
    require({'uvm-byte-mask','uvm-byte-field','uvm-byte-repeat','job-byte-review'}<=revisit.keys(),
            'Register byte transfer questions')
    require({'uvm-lock-pair','uvm-lock-child','uvm-lock-grab','job-lock-review'}<=revisit.keys(),
            'Sequencer lock transfer questions')
    require({'uvm-pack-order','uvm-pack-align','uvm-pack-swap','job-pack-review'}<=revisit.keys(),
            'SPI packing transfer questions')
    require(len(revisit)>=50 and all(len(set(w['lessons']) & revisit.keys())>=3
                                    for w in d['weeks']), 'Transfer questions for all 12 weeks')
    for name,question in revisit.items():
        require(name in original and question['q']!=original[name] and question['why'] and
                len(question['options'])==len(set(question['options']))==3 and
                question['answer'] in range(3),name+' transfer question')
    require({'sv-bank-map','sv-time-precision','job-alu-probe','uvm-field-compare','uvm-field-print','uvm-field-pack','job-field-review'}<=revisit.keys(),'ALU and SPI field review')
    require({'uvm-vseq-ready','uvm-vseq-join','uvm-vseq-stop','job-vseq-review'}<=revisit.keys(),'Virtual sequences')
    require({'secded-map','secded-flags','sv-handle-pass','uvm-analysis-alias','job-field-migrate'}<=revisit.keys(),'Memory and copy followups')
    require({'vga-raster','vga-tear','sv-pulse-window','job-first-pixel'}<=revisit.keys(),'VGA followups')
    require({'banks-contend','banks-response','job-bank-study'}<=revisit.keys(),'SRAM selection and backpressure')
    require({'firstuvm-route','firstuvm-clock','memuvm-path','memuvm-reset'}<=revisit.keys(),'RAM review')
    require({'mesi-state','mesi-proof','sv-full-witness','sv-env-filter','sv-past-valid','job-bound'}<=revisit.keys(),'Formal introduction review')
    require({'cdc-sample','cdc-return','uvm-bar-count','uvm-bar-reuse','uvm-bar-reset','job-bar-review','job-cdc-tools'}<=revisit.keys(),'CDC review exercises')
    require({'job-credit-selection','uvm-tap-route','uvm-tap-order','uvm-tap-reset','job-tap-review','credit-queue','credit-return'}<=revisit.keys(),'Credit review exercises')
    print('PASS 12 daily topics,',len(ordered),'ordered entries and',len(revisit),'transfer questions')
    scheduled = {x for w in d['weeks'] for x in w.get('labs',[])}
    require(scheduled=={e['id'] for e in drills}, 'Weekly lab allocation '+str(scheduled^{e['id'] for e in drills}))
    require(all(w['template'] and len(w['criteria'])>=3 for w in d['weeks']), 'Weekly deliverables')
    require(all(len(t)==4 and all(t) for t in d['terms']), 'Glossary entries')
    require(len(set(t[0].lower() for t in d['terms']))==len(d['terms']),'Duplicate term')
    arch = d['architecture']
    nodes = {n['id'] for n in arch['nodes']}
    require(arch['project'] in pids and len(nodes)==len(arch['nodes']), 'Architecture nodes')
    for n in arch['nodes']:
        source=files[n['key']].read_text(encoding='utf-8').splitlines()
        require(1<=n['line']<=n['end']<=len(source) and n['lesson'] in lids, n['path'])
    for e in arch['edges']:
        require(e['from'] in nodes and e['to'] in nodes, e['label'])
    require(all(t['node'] in nodes and t['text'] for t in arch['trace']),'Architecture trace')
    require(len(d['faults'])==len({f['project'] for f in d['faults']})==len(server.PROJECT_FAULTS) and
            {f['project'] for f in d['faults']}==set(server.PROJECT_FAULTS)==set(server.read(ROOT/'content/tickets.json')),
            'Defect report coverage')
    for f in d['faults']:
        transcript = files[f['key']].read_text(encoding='utf-8')
        require('DETECTED' in transcript and all(s in transcript for s in f['lines']),f['path'])
        require(f['answer'] in range(len(f['lines'])) and f['project'] in pids, f['project'])
        ticket = server.tickets.resolve(d,files,f['project'])
        project = projects[f['project']]
        require(ticket['id']==f['project'] and ticket['commit']==project['commit'] and
                ticket['normalCommand']==project['command'] and ticket['faultCommand'] and
                ticket['kind'] and ticket['tip'],f['project']+' ticket')
        for mode,key in (('normal',project['logKey']),('fault',f['key'])):
            span = ticket[mode]
            start = span['line']-1
            rows = files[key].read_text('utf-8-sig').splitlines()
            require(ROOT/span['path']==files[key] and span['lines'] and
                    rows[start:start+len(span['lines'])]==span['lines'],f['project']+' '+mode+' excerpt')
    for lesson,project in (('power-count','power'),('power-fault','power'),('fifo-edge','syncfifo'),
                           ('fifo-wrap','syncfifo'),('job-tlm-review','uvm-spi'),('job-bins-review','uvm-bridge'),
                           ('job-fac-review','uvm-alu'),('uart-bits','uartvote'),('uart-noise','uartvote'),
                           ('job-drain-review','uvm-async'),('manchester-pairs','manchester'),
                           ('manchester-phase','manchester'),('job-byte-review','uvm-spi'),
                           ('cache-lines','cachewb'),('cache-victim','cachewb'),('job-lock-review','uvm-bridge'),
                           ('job-pack-review','uvm-spi')):
        require(linked.get(lesson)==project and any(lesson in w['lessons'] and project in w['projects']
                for w in d['weeks']),lesson+' week')
    power = projects['power']
    power_files = {f['path']:files[f['key']] for f in power['files']}
    require(power['passed']==5 and power['canInject'] and
            {'timeline.sv','deadline.sv','interlock.sv','matrix.sv','logs/transitions.txt',
             'vendor/power/rtl/power_island_fsm.sv','logs/power.fault.log'}<=power_files.keys(),'Power inputs')
    require(power_files['logs/power.fault.log']==files[next(f['key'] for f in d['faults'] if f['project']=='power')],
            'Power replay and ticket use different logs')
    fifo = projects['syncfifo']
    fifo_files = {f['path']:files[f['key']] for f in fifo['files']}
    require(fifo['passed']==14 and fifo['canInject'] and
            {'timeline.sv','replay.sv','vectors.py','logs/positions.txt','vendor/syncfifo/rtl/sync_fifo.v',
             'vendor/syncfifo/tb/tb_sync_fifo.v','logs/syncfifo.fault.log'}<=fifo_files.keys(),'Sync FIFO inputs')
    require(fifo_files['logs/syncfifo.fault.log']==files[next(f['key'] for f in d['faults']
            if f['project']=='syncfifo')],'Sync FIFO replay and ticket use different logs')
    require('TIMELINE PASS ticks=19 writes=9 reads=8 reset_drops=1' in files[fifo['logKey']].read_text('utf-8'),
            'Sync FIFO replay counts')
    uart = projects['uartvote']
    uart_files = {f['path']:files[f['key']] for f in uart['files']}
    origin = server.read(ROOT/'labs/uartvote/source.json')
    require(uart['passed']==9 and uart['canInject'] and
            all(uart[k]==origin[k] for k in ('repo','commit','license')) and
            {'timeline.sv','vendor/uartvote/rtl/uart_rx.v','logs/uartvote.fault.log'}<=uart_files.keys(),
            'UART vote project and replay inputs')
    require(uart_files['logs/uartvote.fault.log']==files[next(f['key'] for f in d['faults']
            if f['project']=='uartvote')],'UART replay and ticket use different logs')
    require('TIMELINE PASS samples=33 symbols=11 data=96' in files[uart['logKey']].read_text('utf-8'),
            'UART vote sample counts')
    man = projects['manchester']
    man_files = {f['path']:files[f['key']] for f in man['files']}
    origin = server.read(ROOT/'labs/manchester/source.json')
    require(man['passed']==10 and man['canInject'] and
            all(man[k]==origin[k] for k in ('repo','commit','license')) and
            {'timeline.sv','pairs.sv','logs/pairs.txt','logs/sweep.txt','logs/manchester.fault.log',
             'vendor/manchester/rtl/link_top.v','vendor/manchester/rtl/manchester_enc.v',
             'vendor/manchester/rtl/manchester_dec.v'}<=man_files.keys(),'Manchester project and replay inputs')
    require(man_files['logs/manchester.fault.log']==files[next(f['key'] for f in d['faults']
            if f['project']=='manchester')],'Manchester replay and ticket use different logs')
    require('TIMELINE PASS ticks=30 sent=12 received=12 checked=3' in files[man['logKey']].read_text('utf-8')
            and len(man_files['logs/sweep.txt'].read_text('utf-8').splitlines())==3241,
            'Manchester timeline and sweep counts')
    registered = d['aluProbe']
    require(len(registered)==20 and all(files[meta['key']]==ROOT/'labs/aluprobe'/name
            and hashlib.sha256(files[meta['key']].read_text('utf8').encode()).hexdigest()==meta['sha']
            for name,meta in registered.items()), 'ALU pin trace public digests')
    for script in ('audit.py','test_evidence.py'):
        subprocess.run([sys.executable,'-X','utf8','-B',str(ROOT/'labs/aluprobe'/script)],cwd=ROOT,check=True)
    mapping = d['bankMap']
    require(set(mapping)=={'normal','fault','sweep','rtl'} and all(
            files[meta['key']]==ROOT/'labs'/path and
            hashlib.sha256(files[meta['key']].read_text('utf8').encode()).hexdigest()==meta['sha']
            for key,path in [('normal','bankmap/logs/normal.log'),('fault','bankmap/logs/fault.log'),
                             ('sweep','bankmap/sweep.sv'),('rtl','banks/vendor/banks/rtl/bank_mapper.sv')]
            for meta in [mapping[key]]), 'Address mapping sources and public digests')
    irq = d['irq']
    require(all(files[irq[key]]==ROOT/'labs'/path for key,path in [
            ('key','irqbound/probe.sv'),('sourceKey','uvm/spi/TB/irq/irq_item.sv'),
            ('packageKey','uvm/spi/TB/irq/irq_pkg.svh'),('monitorKey','uvm/spi/TB/irq/irq_monitor.sv'),
            ('logKey','irqbound/logs/normal.log'),('faultLogKey','irqbound/logs/fault.log')])
            and irq['logDigests']==[hashlib.sha256(files[irq[key]].read_text('utf8').encode()).hexdigest()
                                    for key in ['logKey','faultLogKey']], 'IRQ port and log bindings')
    batch = d['bankStudy']
    require(set(batch)=={'study.md','inputs.json'} and all(files[v['key']]==(ROOT/'labs'/
            ('bankstudy' if k=='inputs.json' else 'banks/logs')/k) and
            hashlib.sha256(files[v['key']].read_text('utf8').encode()).hexdigest()==v['sha']
            for k,v in batch.items()),'T12 measured and reconstructed inputs')
    exercise_pins={e['id']:e for e in d['exercises'] if e['id'] in ('serial-window','shift-cast')}
    require(len(exercise_pins)==2 and all(hashlib.sha256(files[e[key]].read_bytes()).hexdigest()==e[sha]
            for e in exercise_pins.values() for key,sha in [('key','sourceSha'),('logKey','logSha')]),
            'Word alignment and sign experiments')
    require({'sv-word-start','sv-cast-order','secded-scrub'}<=revisit.keys(),'Serial and repair cases')
    require({'spi-edge','spi-commit','uvm-bash-flip','uvm-bash-mask','job-bash-review'}<=revisit.keys(),'Bit-bash and SPI followups')
    require(d['edgeScope'].keys()=={'sv','log'} and all(files[k]==ROOT/'research/round27/edge'/('edge.'+kind)
            for kind,k in d['edgeScope'].items()),'Four-edge XSim archive')
    require(set(d['bashScope'])=={'normal','stuck','masked','preload','resource','fixture'} and
            all(hashlib.sha256(files[f['key']].read_bytes()).hexdigest()==f['sha']
            for f in d['bashScope'].values()),'Five bit-bash cases')
    require({'sv-time-label','apbi2s-stream','apbi2s-irq','job-apbi2s-coverage','nec-envelope','nec-snapshot'}<=revisit.keys(),'Serial protocol followups')
    require(files[d['branchKey']]==ROOT/'research/round26/branch/branch.json','Coverage projections')
    for name,count,ok,bad in [('fir4',3,'probe=47719 cycles accepted=19067 retired=15247 flushed=3820','first_history=3 first_bad_valid=7 first_bad_pop=8'),
                              ('apbsram',2,'SRAM_END clocks=48 apb=21 starts=4 completions=3 rdata_checks=2','RDATA_MISMATCH tick=47 read=2 expected=12345678 actual=deadbeef'),
                              ('spislave',1,'sweep=7303 | timeline=845','first tick=270 we=1 expected=0 | tick=271 q=52'),
                              ('nec',4,'checked=432054 samples','first tick=56250 | env=0 expected=1'),
                              ('apbi2s',2,'25 APB, 3 frames, 193 samples','IRQ_MISMATCH step=20 tick=1065 expected=1 actual=0')]:
        proj=projects[name]
        paths={f['path']:files[f['key']] for f in proj['files']}
        injection=files[next(f['key'] for f in d['faults'] if f['project']==name)]
        require(proj['passed']==count and proj['commit']==server.read(ROOT/'labs'/name/'source.json')['commit']
                and files[proj['logKey']]==ROOT/'labs'/name/'logs'/(name+'.log') and ok in files[proj['logKey']].read_text('utf8')
                and injection==paths['logs/'+name+'.fault.log'] and bad in injection.read_text('utf8'),name+' source and logs')
    scope=ROOT/'research/round25/scrub'
    require(len(d['scrub'])==7 and all(files[d['scrub'][k+'Key']]==scope/'logs'/(k+'.log')
            for k in ('normal','blind','stale','steal')),'Scrub traces')
    sec=projects['secded']
    packed={f['path']:files[f['key']] for f in sec['files']}
    require(sec['passed']==1 and sec['commit']==server.read(ROOT/'labs/secded/source.json')['commit']
            and packed['logs/secded.fault.log']==files[next(f['key'] for f in d['faults'] if f['project']=='secded')]
            and 'sweep=12496 | timeline=20' in files[sec['logKey']].read_text('utf8')
            and 'timeline tick=13 ns=146 data=a5a51234 corr=0 expected=1' in packed['logs/secded.fault.log'].read_text('utf8')
            and packed['logs/sweep.log'].is_file(), 'SECDED sweep and corrected flag fault')
    for key,count in [('handlePass',6),('flagBridge',10)]:
        require(len(d[key])==count and all(hashlib.sha256(files[entry['key']].read_bytes()).hexdigest()==entry['sha']
                                          for entry in d[key].values()),key+' evidence')
    broadcast=[e for e in d['exercises'] if e['runner']=='broadcast']
    require(len(broadcast)==1 and broadcast[0]['id']=='broadcast-alias' and
            broadcast[0]['lesson']=='uvm-analysis-alias' and
            all(files[broadcast[0][key]].read_text('utf8').count(broadcast[0][result])==4
                for key,result in [('logKey','result'),('faultLogKey','faultResult')]),'UVM broadcast cases')
    display = projects['vga']
    assets = {f['path']:files[f['key']] for f in display['files']}
    trace = d['pulseWin']
    require(display['passed']==1 and display['commit']==server.read(ROOT/'labs/vga/source.json')['commit']
            and assets['logs/vga.fault.log']==files[next(f['key'] for f in d['faults'] if f['project']=='vga')]
            and 'PPM=2457600/2457600' in files[display['logKey']].read_text('utf8')
            and 'first=(3,240) | probe tick=4 x=80 y=0' in assets['logs/vga.fault.log'].read_text('utf8')
            and assets['vendor/vga/rtl/vga_timing.v']==files[trace['vga_timing.v']['key']]
            and assets['logs/language.log']==files[trace['language.log']['key']]
            and set(trace)=={'window.sv','window.log','vga_timing.v','startup.v','language.log','xsim-v.log','xsim-sv.log'}
            and all(files[v['key']].name==k and hashlib.sha256(files[v['key']].read_text('utf8').encode()).hexdigest()==v['sha']
                    for k,v in trace.items()),'VGA startup and timing artifacts')
    bank = projects['banks']
    bankfiles = {f['path']:files[f['key']] for f in bank['files']}
    require(bank['passed']==15 and bank['commit']==server.read(ROOT/'labs/banks/source.json')['commit']
            and bankfiles['logs/banks.fault.log']==files[next(f['key'] for f in d['faults'] if f['project']=='banks')]
            and bankfiles['vendor/banks/rtl/bank_mapper.sv']==files[mapping['rtl']['key']]
            and 'SVA AST_ONE_OUTSTANDING C2 | probe tick=5 C0' in bankfiles['logs/banks.fault.log'].read_text('utf8')
            and 'PASS banks | smoke=15/15' in files[bank['logKey']].read_text('utf8'),
            'Bank mapper was tested alongside the full arbiter')
    mem = projects['memuvm']
    memfiles = {f['path']:files[f['key']] for f in mem['files']}
    require(mem['passed']==3 and mem['commit']==server.read(ROOT/'labs/memuvm/source.json')['commit']
            and memfiles['logs/memuvm.fault.log']==files[next(f['key'] for f in d['faults'] if f['project']=='memuvm')]
            and 'cell0 tick=7 RDATA tick=9 HOLD tick=10' in memfiles['logs/memuvm.fault.log'].read_text('utf8')
            and 'checked_ops=414 | input vectors=32768 | readbacks=524288' in files[mem['logKey']].read_text('utf8'),
            'RAM UVM requests and reset-write mutation')
    mesi = projects['mesi']
    ms = {f['path']:files[f['key']] for f in mesi['files']}
    require(mesi['passed']==4 and mesi['commit']==server.read(ROOT/'labs/mesi/source.json')['commit']
            and ms['logs/mesi.fault.log']==files[next(f['key'] for f in d['faults'] if f['project']=='mesi')]
            and 'P2 P8 step=4 | first violation step=3' in ms['logs/mesi.fault.log'].read_text('utf8')
            and ms['logs/formal.log'].read_text('utf8').count('successful proof by k-induction.')==2,'MESI verification tasks')
    cdc = projects['cdcbus']
    cdc_files = {f['path']:files[f['key']] for f in cdc['files']}
    require(cdc['passed']==12 and cdc['commit']==server.read(ROOT/'labs/cdcbus/source.json')['commit']
            and cdc_files['logs/cdcbus.fault.log']==files[next(f['key'] for f in d['faults'] if f['project']=='cdcbus')]
            and 'EARLY_IDLE tick=11 ns=57 | DELIVERY tick=18 ns=84' in cdc_files['logs/cdcbus.fault.log'].read_text('utf8'),'CDC checks')
    credit = projects['credit']
    cred = {f['path']:files[f['key']] for f in credit['files']}
    require(credit['passed']==14 and credit['commit']==server.read(ROOT/'labs/credit/source.json')['commit']
            and cred['logs/credit.fault.log']==files[next(f['key'] for f in d['faults'] if f['project']=='credit')]
            and 'observed_outputs=10 pending=0' in cred['logs/uvm-reset.log'].read_text('utf8')
            and 'covergroup 52/52' in cred['logs/credit.full.log'].read_text('utf8'),'Credit evidence')
    apb = projects['apbscore']
    apb_files = {f['path']:files[f['key']] for f in apb['files']}
    require(apb['passed']==50 and apb['commit']==server.read(ROOT/'labs/apbscore/source.json')['commit']
            and apb_files['logs/apbscore.fault.log']==files[next(f['key'] for f in d['faults'] if f['project']=='apbscore')]
            and len(apb_files['logs/coverage.csv'].read_text('utf8').splitlines())==61,'APB source and evidence')
    sale = projects['vending']
    vm_files = {f['path']:files[f['key']] for f in sale['files']}
    require(sale['passed']==12 and sale['commit']==server.read(ROOT/'labs/vending/source.json')['commit'] and
            len(vm_files['logs/sales.txt'].read_text('utf8').splitlines())==128 and
            vm_files['logs/vending.fault.log']==files[next(f['key'] for f in d['faults'] if f['project']=='vending')],
            'Vending machine revision, sales and fault log')
    cache = projects['cachewb']
    cache_files = {f['path']:files[f['key']] for f in cache['files']}
    origin = server.read(ROOT/'labs/cachewb/source.json')
    require(cache['passed']==32 and cache['canInject'] and
            all(cache[k]==origin[k] for k in ('repo','commit','license')) and
            {'probe.sv','model.py','logs/masks.txt','logs/cachewb.fault.log',
             'vendor/cachewb/rtl/cache_controller.v','vendor/cachewb/tb/main_memory.sv',
             'vendor/cachewb/tb/tb_cache_controller.sv'}<=cache_files.keys(),'Cache writeback project and sources')
    require(cache_files['logs/cachewb.fault.log']==files[next(f['key'] for f in d['faults']
            if f['project']=='cachewb')],'Cache replay and ticket use different logs')
    cache_rows = files[cache['logKey']].read_text('utf-8').splitlines()
    require('PROBE PASS ticks=40 hits=1 misses=3 wb=1 beats=16 waits=8' in cache_rows and
            cache_rows[-1]=='PASS cachewb | 4 upstream configurations | 12 geometry probes | 16 byte masks',
            'Cache writeback coverage')
    require({p['id'] for p in d['projects'] if p['canInject']}=={f['project'] for f in d['faults']},
            'Fault injection and course cases disagree')
    verify_files(ROOT/'labs/sv/spi',server.read(ROOT/'labs/sv/evidence.json'))
    spi = (ROOT/'labs/sv/spi/run.log').read_text(encoding='utf-8')
    require('SWEEP PASS 1024' in spi and spi.count('Sent out')==10 and 'PASS spi 5/5' in spi, 'SPI evidence')
    bonus = server.read(ROOT/'labs/bonus/source.json')
    verify_files(ROOT/'labs/bonus/vendor/cordic', bonus['files'])
    cordic = next(x for x in d['projects'] if x['id']=='cordic')
    require(bonus['commit']==cordic['commit'] and 'PASS cordic | 11 tests | 0 failed | 0 skipped' in
            files[cordic['logKey']].read_text(encoding='utf-8'), 'CORDIC evidence')
    for args in (['tests/catalog.py'], ['labs/fir4/test_evidence.py'], ['research/round30/fir-board/test_evidence.py'], ['labs/exercises/audit_fir.py'], ['labs/exercises/calibrate_fir.py','--audit'], ['tests/fire_vectors.py','--archive-only'], ['research/round29/spi-byte/run.py','--audit'],
                 ['research/round29/spi-byte/byte_audit.py'], ['research/round29/loading/connection_check.py'],
                 ['labs/predlab/audit.py'], ['labs/predlab/test_evidence.py'],
                 ['research/round28/apbsram_oracle.py'], ['labs/apbsram/test_evidence.py'], ['labs/exercises/audit_miso.py'],
                 ['research/round27/edge/run.py','--audit'], ['research/round27/spi-impl/audit.py'],
                 ['research/round27/spislave-screen/proof.py'],
                 ['research/round27/apbi2s-rerun/audit.py'], ['labs/bashlab/audit.py'], ['labs/bashlab/test_evidence.py'],
                 ['research/round26/time-format/run.py','--audit'], ['research/round26/branch/audit.py'],
                 ['labs/apbi2s/test_evidence.py'], ['research/round25/scrub/audit.py'], ['research/round25/scrub/reject.py'],
                 ['research/round24/secded-gate.py'], ['labs/flagbridge/audit.py'], ['labs/flagbridge/test_evidence.py'], ['research/round24/omit/audit.py'],
                 ['labs/broadcast/test_evidence.py'], ['research/round24/handles/audit.py'],
                 ['labs/pulsewin/run.py','--audit'], ['research/round23/startup/run.py','--audit'],
                 ['labs/bankstudy/audit.py'], ['labs/bankmap/audit.py'], ['labs/bankmap/test_evidence.py'],
                 ['labs/irqbound/run.py','--audit'], ['labs/irqbound/test_evidence.py'],
                 ['content/uvm/check.py'], ['research/round20/cross/verify.py'], ['labs/scorecode/test_evidence.py'], ['labs/taplab/check_credit.py'],
                 ['labs/vseqlab/test_evidence.py'], ['labs/fieldlab/test_evidence.py'], ['labs/barrierlab/test_evidence.py'], ['labs/barrierlab/crosscheck.py'], ['labs/taplab/test_evidence.py'], ['labs/uvm/audit.py'], ['labs/rtl/audit.py'],
                 ['labs/exercises/run.py','all','--audit']):
        subprocess.run([sys.executable,'-X','utf8','-B',*args], cwd=ROOT, check=True)
    groups = set(server.DRILLS) | {'triage','closure','stimulus','constraints','methods','scorecode','signoff','properties','bins'} | {e['runner'] for e in d['exercises']} | {
        p['command'].split('/')[1] for p in d['projects']}
    for group in sorted(groups-{'sv','uvm','rtl','exercises'}):
        subprocess.run([sys.executable,'-X','utf8','-B',f'labs/{group}/audit.py'], cwd=ROOT, check=True)
    print('PASS',len(lessons),'lessons,',len(pids),'projects,',sum(p['passed'] for p in d['projects']),
          'normal cases,',len(d['faults']),'fault cases,',len(d['exercises']),'exercises,',
          len(d['terms']),'terms,',len(d['weeks']),'weeks.',flush=True)
    print('PASS',len(d['assertions']),'SVA pairs and',len(d['reorder']),'scoreboard traces',flush=True)
    print('PASS',len(d['properties']),'SVA writing labs,',len(events),'event pairs,',len(d['faults']),'verified tickets')
    print('PASS',len(d['bins']),'cross coverage labs,',len(tlm),'TLM pairs and sync FIFO replay')
    print('PASS',len(factory),'factory pairs, ALU operation evidence and UART voting')
    print('PASS',len(drains),'drain pairs, async FIFO shutdown evidence and Manchester replay')
    print('PASS',len(byte_labs),'byte-prediction pairs, SPI and AXI GPIO masks and cache writeback')
    print('PASS',len(locks),'sequencer lock pairs, grant timing and bridge readback evidence')
    print('PASS',len(sequences),'virtual sequence pairs, notifications and actual readback')
    print('PASS',len(fields),'field automation pairs and SPI IRQ tolerance source')
    print('PASS',len(barriers),'UVM barrier pairs and dual-clock completion')
    print('PASS',len(taps),'UVM observation pairs, credit transfer and cancellation')
    print('PASS',len(packs),'pack pairs and SPI bit order, frame length and decoding')
    print('PASS',len(d['closure']),'directed bridge pairs on a',len(d['baseTrace']),'transaction baseline')
    print('PASS',len(d['workshop']),'checker exercises, templates and lesson links')
    print('PASS',len(d['stimulus']),'stimulus plans,',len(d['constraints']),'constraint labs,',len(d['methods']),'UVM coding labs,',len(d['scorecode']),'scoreboard tasks,',
          len(signing['runs']),'verdicts,',len(drills)+len(d['closure'])+len(signing['runs']),'classroom exercises')


def guards():
    # Reject invalid POST payloads and unknown files before invoking any external tools.
    srv = server.ThreadingHTTPServer(('127.0.0.1',0), server.App)
    base = 'http://127.0.0.1:'+str(srv.server_port)
    threading.Thread(target=srv.serve_forever,daemon=True).start()

    def api(path, body=None):
        request = Request(base+'/api/'+path,data=json.dumps(body).encode() if body is not None else None,
                          headers={'Content-Type':'application/json','Origin':base})
        with urlopen(request,timeout=8) as response:
            return json.load(response)

    try:
        # Only exercise read-only endpoints here. Compiling a learner's solution is a separate test.
        data = api('library')
        for c in data['properties']:
            preview = api('properties/preview',dict(id=c['id'],code=c['reference']))
            archive = api('properties/archive',dict(id=c['id'],kind='reference'))
            require(not preview['passed'] and preview['mode']=='preview' and archive['passed'] and
                    archive['mode']=='reference' and archive['sha']==preview['sha'] and
                    archive['pair'][1]['fails']==[c['last']],c['id']+' HTTP evidence')
        for c in data['bins']:
            name = c['id']
            for kind in ('starter','reference'):
                preview = api('bins/preview',dict(id=name,settings=c[kind]))
                archive = api('bins/archive',dict(id=name,kind=kind))
                correct = kind=='reference'
                require(preview['mode']=='preview' and not preview.get('passed') and 'log' not in preview
                        and archive['mode']==kind and archive['passed']==correct and archive['correct']==correct
                        and all(archive[k]==preview[k] for k in ('id','sha','settings','samples','counts','hits','total'))
                        and archive['log']==(ROOT/'labs/bins/logs'/f'{name}-{kind}.log').read_text('utf-8'),
                        name+' '+kind+' HTTP evidence')
                rows = archive['rows']
                lines = archive['log'].splitlines()
                require(len(rows)==len(preview['rows'])>0 and
                        all(row['i']==i and 1<=row['proof']<=len(lines) and
                            lines[row['proof']-1].startswith(f"CHECK n={i} key={row['key']} take={row['pick']} pct=")
                            for i,row in enumerate(rows,1)),name+' '+kind+' HTTP sampling lines')
        for e in data['exercises']:
            if e['runner'] in ('eventlab','tlmlab','factorylab','drainlab','bytelab','locklab','packlab','taplab','barrierlab','fieldlab','vseqlab'):
                for key in ('key','fixtureKey','logKey','faultLogKey'):
                    text = api('text/'+e[key])['text']
                    require(text and text==srv.course_files[e[key]].read_text('utf-8-sig'),e['id']+' '+key)
        alu = next(p for p in data['projects'] if p['id']=='uvm-alu')
        keys = {f['path']:f['key'] for f in alu['files']}
        for name in ('random_test','random_tester'):
            path = f'alu/tb/alu_classes/{name}.svh'
            require(api('text/'+keys[path])['text']==(ROOT/'labs/uvm'/path).read_text('utf-8-sig'),
                    'ALU factory HTTP source '+name)
        power = next(p for p in data['projects'] if p['id']=='power')
        ticket = api('tickets/power')
        require(ticket['id']=='power' and ticket['commit']==power['commit'],'Power ticket API')
        keys = {f['path']:f['key'] for f in power['files']}
        for mode,key in [('normal',power['logKey']),('fault',keys['logs/power.fault.log'])]:
            log = api('text/'+key)['text']
            span = ticket[mode]
            start = span['line']-1
            require(log.splitlines()[start:start+2]==span['lines'] and
                    span['lines'][0].startswith('AFTER tick=4 state='+('2 ' if mode=='normal' else '6 ')) and
                    span['lines'][1].startswith('TRACE tick=5 '),'Power '+mode+' HTTP evidence')
        fifo = next(p for p in data['projects'] if p['id']=='syncfifo')
        ticket = api('tickets/syncfifo')
        require(ticket['id']=='syncfifo' and ticket['commit']==fifo['commit'],'Sync FIFO ticket API')
        keys = {f['path']:f['key'] for f in fifo['files']}
        for mode,key in [('normal',fifo['logKey']),('fault',keys['logs/syncfifo.fault.log'])]:
            lines = api('text/'+key)['text'].splitlines()
            span = ticket[mode]
            start = span['line']-1
            state = 'count=3 full=0 empty=0 dout=c3 wp=6 rp=3' if mode=='normal' else 'count=4 full=1 empty=0 dout=b2 wp=6 rp=2'
            require(lines[start:start+len(span['lines'])]==span['lines'] and
                    lines[start-1].startswith('TRACE tick=9 rst_n=1 wr=1 rd=1 din=f6 count=3 ') and
                    lines[start]=='AFTER tick=9 '+state+' m0=e5 m1=f6 m2=c3 m3=d4' and
                    ('TRACE tick=10 ' if mode=='normal' else 'QUEUE_MISMATCH tick=9 ') in lines[start+1],
                    'Sync FIFO '+mode+' HTTP evidence')
        uart = next(p for p in data['projects'] if p['id']=='uartvote')
        ticket = api('tickets/uartvote')
        require(ticket['id']=='uartvote' and ticket['commit']==uart['commit'],'UART vote ticket API')
        keys = {f['path']:f['key'] for f in uart['files']}
        for mode,key,vote,word in [('normal',uart['logKey'],0,'96'),('fault',keys['logs/uartvote.fault.log'],1,'9e')]:
            lines = api('text/'+key)['text'].splitlines()
            span = ticket[mode]
            start = span['line']-1
            samples = [s for s in lines if s.startswith('SAMPLE tick=4 ')]
            require(samples==['SAMPLE tick=4 cycle=288 os=7 wire=0 synced=0',
                              'SAMPLE tick=4 cycle=292 os=8 wire=0 synced=1',
                              'SAMPLE tick=4 cycle=296 os=9 wire=0 synced=0'] and
                    lines[start:start+len(span['lines'])]==span['lines'] and lines[start-1]==samples[-1] and
                    lines[start]==f'DECIDE tick=4 cycle=296 samples=010 vote={vote} noisy=1',
                    'UART vote '+mode+' D3 evidence')
            end = [s for s in lines if s.startswith('AFTER tick=10 ')]
            require(len(end)==1 and f'cycle=680 shift={word} acc=1 par=0 valid=1 data={word} noise=1 error={vote} ' in end[0]
                    and lines.index(end[0])>start,'UART vote '+mode+' final word')
        man = next(p for p in data['projects'] if p['id']=='manchester')
        ticket = api('tickets/manchester')
        require(ticket['id']=='manchester' and ticket['commit']==man['commit'],'Manchester ticket API')
        keys = {f['path']:f['key'] for f in man['files']}
        pairs = api('text/'+keys['logs/pairs.txt'])['text'].splitlines()
        require(len(pairs)==32 and len(set(pairs))==32 and
                {(int(r[0]),int(r[1]),r[2]) for r in map(str.split,pairs)}==
                {(b,g,f'{mask:02b}') for b in (0,1) for g in range(4) for mask in range(4)},
                'Manchester bit, pause and flip table')
        tracks = []
        for mode,key,dec in [('normal',man['logKey'],0),('fault',keys['logs/manchester.fault.log'],1)]:
            lines = api('text/'+key)['text'].splitlines()
            span = ticket[mode]
            start = span['line']-1
            track = [s for s in lines if s.startswith(('TRACE tick=','AFTER tick='))]
            tracks.append(track)
            require(len(track)==(12 if dec else 60) and lines[start:start+len(span['lines'])]==span['lines']
                    and track[4]==lines[start]==f'TRACE tick=2 rst_n=1 en=1 delayed=0 dec={dec} wire=0 slot=0'
                    and track[5].startswith(f'AFTER tick=2 tx=0 next_slot={dec} valid=0 ')
                    and track[11].startswith(f'AFTER tick=5 tx=1 next_slot={1-dec} valid={dec} bit=0 viol={dec} '),
                    'Manchester '+mode+' phase alignment')
            if dec:
                reason = 'VALID_MISMATCH tick=5 expected=0 actual=1 illegal_pair=1'
                require(lines[start+8].startswith('FATAL: ') and lines[start+8].endswith(reason) and
                        lines[-1]=='DETECTED manchester | '+reason,'Manchester first rejection')
            else:
                require(track[13].startswith('AFTER tick=6 tx=0 next_slot=0 valid=1 bit=0 viol=0 '),
                        'Manchester first valid pair')
        require(tracks[0][:4]==tracks[1][:4] and tracks[0][4]!=tracks[1][4],'Manchester first divergence')
        import csv
        apb=next(p for p in data['projects'] if p['id']=='apbscore')
        keys={f['path']:f['key'] for f in apb['files']}
        coverage=list(csv.DictReader(api('text/'+keys['logs/coverage.csv'])['text'].splitlines()))
        labels=list(coverage[0])[7:]
        require(len(labels)==31 and len(coverage)==60,'APB functional coverage table')
        for variant,runs,failed in [('normal',50,0),('BUG_STRB',5,3),('BUG_W1C',5,2)]:
            subset=[r for r in coverage if r['variant']==variant]
            require(len(subset)==runs and sum(r['result']=='FAIL' for r in subset)==failed and
                    all(any(int(r[l]) for r in subset) for l in labels), 'APB coverage and failure summary '+variant)
        for log,pos,want in [(apb['logKey'],210,'11bb33dd'),(keys['logs/apbscore.fault.log'],47,'55667788')]:
            rows=api('text/'+log)['text'].splitlines()
            require(rows[pos-1]=='AFTER tick=8 ready=1 rd='+want and rows[pos].startswith('TRACE tick=9 ')
                    and 'ready=0' in rows[pos-2] and 'ready=1' in rows[pos], 'APB wait and acceptance')
        cache = next(p for p in data['projects'] if p['id']=='cachewb')
        ticket = api('tickets/cachewb')
        require(ticket['id']=='cachewb' and ticket['commit']==cache['commit'],'Cache writeback ticket API')
        keys = {f['path']:f['key'] for f in cache['files']}
        masks = api('text/'+keys['logs/masks.txt'])['text'].splitlines()
        require(len(masks)==16,'Cache byte mask population')
        for i,row in enumerate(masks):
            # Read mask bits left-to-right alongside the displayed bytes, high byte first.
            merged = ''.join(new if select=='1' else old for select,new,old in
                             zip(f'{i:04b}',('de','ad','be','ef'),('11','22','33','44')))
            require(row==f'{i:04b} 11223344 deadbeef {merged} {merged} 55667788',f'Cache mask {i}')
        tracks = []
        for mode,key,base_addr,a,b in [('normal',cache['logKey'],'10','11ad33ef','55667788'),
                                       ('fault',keys['logs/cachewb.fault.log'],'30','11223344','11ad33ef')]:
            lines = api('text/'+key)['text'].splitlines()
            span = ticket[mode]
            start = span['line']-1
            track = [s for s in lines if s.startswith(('TRACE tick=','AFTER tick='))]
            tracks.append(track)
            require(len(track)==(80 if mode=='normal' else 36) and lines[start:start+len(span['lines'])]==span['lines']
                    and lines[start]==track[30],'Cache '+mode+' HTTP evidence')
            for tick in (15,16,17):
                require(track[2*tick].startswith(f'TRACE tick={tick} ') and
                        track[2*tick].endswith(f'mem=1 wr=1 base={base_addr} beat=0 ack={int(tick==17)} bus=11ad33ef'),
                        f'Cache {mode} writeback address at tick {tick}')
            require(all('a=11223344 b=55667788 ' in track[i] for i in (31,33)) and
                    f'a={a} b={b} ' in track[35], 'Cache '+mode+' update only on acceptance')
            if mode=='fault':
                reason = 'WRITEBACK_ADDRESS tick=17 expected=00000010 actual=00000030 data=11ad33ef'
                require(lines[start+6].startswith('FATAL: ') and lines[start+6].endswith(reason) and
                        lines[-2:]==['FAULT WRITE 00000030 11ad33ef','DETECTED cachewb | '+reason],
                        'Cache incorrect write destination detected at tick 17')
        require(tracks[0][:30]==tracks[1][:30] and tracks[0][30]!=tracks[1][30],
                'Cache first divergence at tick 15')
        with urlopen(base+'/',timeout=10) as response:
            html=response.read().decode('utf8')
        links=server.STYLE_LINK.findall((ROOT/'web/index.html').read_text('utf8'))
        blocks=re.findall(r'<style data-source="([^"]+)">\n(.*?)\n</style>',html,re.S)
        require(len(links)==len(set(links)) and links and [name for name,body in blocks]==links
                and all(body==(ROOT/'web'/name).read_text('utf-8-sig') for name,body in blocks),
                'Stylesheet order and content')
        print('PASS',len(blocks),'stylesheets delivered in order')
        for asset in ('fir4','firReview','firButton','firfixed','spiByte','predScope','apbsram','miso','spislave','edgeScope','bashScope','nec','apbi2s','branchCase','scrub','wordScope','handlePass','secded','objectMap','flagbridge','vga','vseq','pulseWin','factoryDesk','event','power','properties','tickets','tlm','syncfifo','bins','lineage','factory','uartvote',
                      'drain','manchester','byte','cachewb','lock','vending','triage','pack','reader','apbscore'):
            for suffix in ('js','css'):
                path = asset+'.'+suffix
                with urlopen(base+'/'+path,timeout=4) as response:
                    require(response.read()==(ROOT/'web'/path).read_bytes(),path)
        for url,body,origin,expected in [
            ('/api/run',{'id':'not-a-lab','fault':False},base,400),
            ('/api/run',{'id':'spi-master','fault':False},'http://example.invalid',403),
            ('/api/run',{'id':'spi-master','fault':'true'},base,400),
            ('/api/run',{'id':'cross-id','fault':True},base,400),
            ('/api/run',{'id':'same-cycle','fault':1},base,400),
            ('/api/run',{'id':'../reorder/run.py','fault':False},base,400),
            ('/api/signoff',{'file':'alternative.sv'},base,400),
            ('/api/signoff',{},'http://example.invalid',403),
            ('/api/wave',{'write':'101','read':'b'*12},base,400),
            ('/api/constraints',{'id':'addr-set','seed':False,'code':'addr == 7;'},base,400),
            ('/api/constraints/preview',{'id':'addr-set','seed':7,'code':'addr = 7;'},base,400),
            ('/api/constraints/archive',{'id':'addr-set','kind':'live'},base,400),
            ('/api/constraints',{},'http://example.invalid',403),
            ('/api/properties/preview',{'id':'no-entry','code':'valid'},base,400),
            ('/api/properties/archive',{'id':'no-entry','kind':'live'},base,400),
            ('/api/properties',{},'http://example.invalid',403),
            ('/api/properties/preview',{},'http://example.invalid',403),
            ('/api/properties/archive',{},'http://example.invalid',403),
            ('/api/bins/preview',{'id':'bin-gate','settings':{'gate':['sel','sel']}},base,400),
            ('/api/bins/archive',{'id':'bin-gate','kind':'live'},base,400),
            ('/api/bins',{},'http://example.invalid',403),
            ('/api/bins/preview',{},'http://example.invalid',403),
            ('/api/bins/archive',{},'http://example.invalid',403),
            ('/api/tickets/not-a-lab',None,base,404),
            ('/api/judge',{'id':'fire','expr':'bogus'},base,400),
            ('/api/judge',{'id':'fire','expr':'valid && ready'},'http://example.invalid',403),
            ('/api/text/no-such-key',None,base,404),
            ('/server.py',None,base,404)]:
            request = Request(base+url,data=json.dumps(body).encode() if body is not None else None,
                              headers={'Content-Type':'application/json','Origin':origin})
            try:
                urlopen(request,timeout=4)
            except HTTPError as exc:
                require(exc.code==expected,(url,exc.code))
            else:
                raise ValueError('Unexpected success '+url)
    finally:
        srv.shutdown()
        srv.server_close()
    print('PASS local HTTP checks')


if __name__=='__main__':
    audit()
    guards()
