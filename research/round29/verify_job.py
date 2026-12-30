"""Read-only checks for job-pred-review. No new simulation or imported lab code."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil

BASE = Path(__file__).resolve().parent
ROOT = next(p for p in BASE.parents if (p / 'content/uvm/manifest.json').is_file())
LAB = ROOT / 'labs/predlab'
PROJECT = ROOT / 'labs/apbsram/vendor/apbsram'
CORE = ROOT / 'content/uvm'
SHA = '912776f10e228f856ac2572d1f51f7df73307798'
SCENARIOS = {
    # first stale read, first reporting line, original model value, publication count
    'normal': (0, 0, '', 7), 'busy': (6, 99, 'feedface', 7),
    'quiet': (6, 0, 'feedface', 7), 'alias': (2, 81, '00000000', 6),
    'reset': (9, 113, '55667788', 7)
}


def require(ok, context):
    if not ok:
        raise ValueError(context)


def raw(path):
    return path.read_bytes().replace(b'\r\n', b'\n')


def data(path):
    return json.loads(raw(path))


def lines(path, anchors):
    rows = [''] + raw(path).decode('utf-8', errors='replace').splitlines()
    for n, token in anchors.items():
        require(token in rows[n], f'{path.name} L{n} expected {token!r}')
    return rows


def source_checks(xsim_source):
    spec = PROJECT / 'docs/spec.md'
    require(hashlib.sha256(raw(spec)).hexdigest() ==
            'f9a2d1ddbcec426c4eb2a265462aa8d6b299bcaa77cadf103eb1c91564f28f82', 'wrong spec.md')
    lines(spec, {18: 'all registers 0, except ID', 21: 'exactly 3 clock cycles',
                 24: 'ignored (no PSLVERR)', 28: 'Contents are not reset', 29: 'PADDR[1:0] are ignored'})
    lines(PROJECT / 'rtl/apb_regs.sv', {34: 'paddr[7:2]', 63: 'wdata_q <= 32', 70: '!sram_busy'})
    lines(LAB / 'fixture.sv', {27: 'payload.configure(this,32,0,"RW"', 42: 'set_check_on_read',
          70: 'UVM_IS_OK', 120: 'model.reset()', 136: 'due_ns', 143: 'stale=', 147: 'ap.write(tr)'})
    manifest = data(CORE / 'manifest.json')
    require(manifest['tag'] == '2020.3.1' and
            manifest['sha'] == '78c06547a2a0a29b3dc9dcafae62b75b2ff61544', 'wrong source commit')
    for fname, anchors in {
        'uvm_reg_predictor.svh': {171: 'bus2reg', 193: 'set_status(rw.status)', 225: 'get_check_on_read',
            226: 'UVM_NOT_OK', 227: 'rg.do_check', 230: 'pre_predict', 241: 'rg.do_predict', 253: 'reg_ap.write'},
        'uvm_reg.svh': {2785: 'UVM_NO_CHECK', 2790: 'actual&valid_bits_mask',
            2797: 'err_service.do_check_error', 2810: 'valid bit mask = 0x%h'}
    }.items():
        key = f'src/reg/{fname}'
        path = CORE / 'core' / key
        content = raw(path)
        blob = hashlib.sha1(f'blob {len(content)}\0'.encode() + content).hexdigest()
        require(blob == manifest['blobs'][key], key)
        lines(path, anchors)
    print('PASS local spec, fixture and two Accellera 2020.3.1 source blobs (inspection only)')
    if xsim_source is None:
        print('SKIP vendor source inspection (no xvlog on PATH, supply --xsim-source)')
        return
    sha = hashlib.sha256(raw(xsim_source)).hexdigest()
    require(sha == 'a117505a19dc293aa07bad6ec64e38e8e16f22992e458c24cd60e66f67b3b11b', 'wrong Vivado vendor source')
    src = lines(xsim_source, {27500: 'bus2reg', 27513: 'm_pending', 27520: 'item.kind',
        27545: 'get_check_on_read', 27546: 'UVM_NOT_OK', 27547: 'rg.do_check', 27550: 'pre_predict',
        27558: 'rg.do_predict', 27563: 'reg_ap.write', 30833: 'actual|dc', 30835: 'RegModel', 30846: 'uvm_info'})
    require('status' not in ''.join(src[27513:27524]), 'recheck first-item status transfer')
    require('valid bit mask' not in src[30835], 'recheck report text')
    print('PASS installed 2023.2 xlnx_uvm_package.sv (inspection only)')


def verify():
    job, = [row for row in data(ROOT/'content/jobs.json')['lessons'] if row['id']=='job-pred-review']
    key = 'job-pred-review'
    require(job['id'] == key and job['project'] == 'apbsram' and SHA in job['url'], 'course linkage')
    quiz = data(ROOT/'content/revisit.json')[key]
    for question, ans in [(job['quiz'], 1), (quiz, 2)]:
        require(len(set(question['options'])) == 3 and question['answer'] == ans, 'answers')
    require(0x36 ^ 0x16 == 1 << 5, 'alternate example')
    hashes = data(LAB / 'evidence.json')
    common = None
    for mode, (stale_n, alarm, old, pubs) in SCENARIOS.items():
        name = f'logs/{mode}.log'
        path = LAB / name
        require(hashlib.sha256(raw(path)).hexdigest() == hashes[name], name)
        rows = lines(path, {1: SHA, 17: 'Vivado Simulator v2023.2', 54: 'UVM-1.2',
                            72: 'Running test prediction_test', 74: f'case={mode} '})
        for n, file in enumerate(['apb_regs.sv', 'apb_top.sv', 'sram_ctrl.sv', 'fixture.sv'], 2):
            src = LAB / file if n == 5 else PROJECT / 'rtl' / file
            require(rows[n] == f'SOURCE {file} SHA256 {hashlib.sha256(raw(src)).hexdigest()}', file)
        require(rows.count('EXIT 0') == 3 and rows[-1] == 'EXIT 0', name)
        pins = [dict(p.split('=') for p in r.split()[1:]) for r in rows if r.startswith('PRED_PIN ')]
        actual = [tuple(p[k] for k in 'ns n wr addr data ready err'.split()) for p in pins]
        require(len(actual) == 10 and (common is None or common == actual), f'APB difference: {mode}')
        common = actual
        require(all(p['ready'] == '1' and p['err'] == '0' for p in pins), f'APB response: {mode}')
        require([p['data'] for p in pins if p['wr'] == '0'] ==
                ['11223344', '11223344', '00000000', '00000000'], f'physical reads: {mode}')
        stale = [int(p['n']) for p in pins if p['wr'] == '0' and p['before'] != p['data']]
        require(stale == ([stale_n] if stale_n else []), f'stale check: {mode}')
        if stale_n:
            require(pins[stale_n-1]['before'] == old, mode)
        alarms = [i for i, r in enumerate(rows) if r.startswith('UVM_ERROR <')]
        require(alarms == ([alarm] if alarm else []), f'wrong alarm: {mode}')
        if alarm:
            require(rows[alarm].endswith(f'(0x00000000{old})') and rows[alarm+1].startswith('UVM_INFO '), mode)
            require(re.fullmatch(r'\[RegModel\]\s+2', next(x for x in rows if x.startswith('[RegModel]'))), mode)
        require(sum(x.startswith('PRED_PUB ') for x in rows) == pubs, mode)
        expected = (f'PRED_END pins=10 hooks={pubs} published={pubs} stale_reads={len(stale)} '
                    f'errors={len(alarms)} final=00000000')
        require(expected in rows, mode)
        if mode in ('busy', 'quiet'):
            require('keep=0 value=feedface' in rows[94] and 'stale=1' in rows[97], mode)
            require(rows[99 if mode == 'busy' else 121] in job['code'].splitlines(), 'report quotation')
        if mode == 'quiet':
            require('mirror=11223344' in rows[100], mode)
        if mode == 'alias':
            require('addr=0f' in rows[77] and 'published=0' in rows[78], mode)
        if mode == 'reset':
            require('ns=188 index=2 sync=0 before=55667788 after=55667788' in rows[110], mode)
        print(f'PASS {mode} published={pubs} stale_at={stale} alarm_lines={alarms}')
    print('PASS job-pred-review and transfer quiz, 50 accesses, 2 verbatim records')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    xvlog = shutil.which('xvlog')
    auto = Path(xvlog).parents[1] / 'data/system_verilog/uvm_1.2/xlnx_uvm_package.sv' if xvlog else None
    parser.add_argument('--xsim-source', type=Path, default=auto)
    source_checks(parser.parse_args().xsim_source)
    verify()
