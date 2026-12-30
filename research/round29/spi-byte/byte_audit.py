"""Cross-check the XSim byte and stale-label examples without compiling or simulating."""
import hashlib
import re
from pathlib import Path

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'server.py').is_file())
CLASS=ROOT/'research/round29/spi-byte'
SPI=ROOT/'labs/sv/spi/Verilog'
RUN=CLASS/'logs'
TB=(SPI/'sim/SPI_Master_TB.sv').read_bytes()
DUT=(SPI/'source/SPI_Master.v').read_bytes()
OLD=b"SendSingleByte(8'hC1);"
assert TB.count(OLD)==1 and OLD in TB.splitlines()[74]
LABEL=TB.replace(OLD,b"SendSingleByte(8'h41);")
assert b'Sent out 0xC1' in LABEL.splitlines()[75]


def records(case,bench):
    lines=(RUN/(case+'.log')).read_text('utf-8').splitlines()
    assert lines[0]=='BENCH '+case+' '+hashlib.sha256(bench).hexdigest()
    assert lines[1]=='RTL '+hashlib.sha256(DUT).hexdigest()
    assert lines.count('EXIT 0')==3 and lines[-1]=='EXIT 0'
    assert not any(s.lower().startswith(('fatal:','error:','warning:')) for s in lines)
    return lines


def all_bytes():
    found={}
    check=re.compile(r'BYTE mode=([0-3]) tx=([0-9a-f]{2}) accept=(\d+) edge1=(\d+) '
                      r'pins=([01]{16}) sample1=(\d+) bits=([01]{8}) last=(\d+) dv=(\d+) rx=([0-9a-f]{2})')
    lines=records('all',(CLASS/'probe.sv').read_bytes())
    for n,s in enumerate(lines,1):
        if not s.startswith('BYTE '):
            continue
        row=check.fullmatch(s)
        assert row,s
        mode,tx,accept,edge1,pins,sample1,bits,last,dv,rx=row.groups()
        mode=int(mode)
        phase=mode & 1
        assert (mode,tx) not in found,(n,s)
        found[(mode,tx)]=n
        # Every other observed pin from the phase-selected edge.
        assert pins[phase::2]==bits==format(int(tx,16),'08b') and rx==tx,(n,s)
        assert int(accept)+50==int(edge1)
        assert int(edge1)+phase*40==int(sample1)
        assert int(sample1)+7*80==int(last)==int(dv)
    assert set(found)=={(m,f'{b:02x}') for m in range(4) for b in range(256)}
    assert lines.count('BYTE_END modes=4 frames=1024 edges=16384 samples=8192')==1
    print('Checked',len(found),'unique frames, independent pin, timing and RX checks passed')
    for tx in ('00','41','81','c0','c1'):
        for m in ([0,1,2,3] if tx=='41' else [3]):
            i=found[(m,tx)]
            print(f'all.log L{i}',lines[i-1])


def trace(case):
    data=(RUN/(case+'.vcd')).read_text('ascii')
    assert re.search(r'\$timescale\s+1ps\s+\$end',data)
    ids={}
    current={}
    time_ps=None
    for s in data.splitlines():
        if s.startswith('$var '):
            _,_,_,vid,name,*rest=s.split()
            ids.setdefault(vid,name)
        if s.startswith('#'):
            if time_ps is not None:yield time_ps,current.copy()
            time_ps=int(s[1:])
        elif time_ps is not None and s:
            if s[0]=='b':
                val,vid=s[1:].split()
            elif s[0] in '01xz':
                val,vid=s[0],s[1:]
            else:
                continue
            current[ids[vid]]=val
    if time_ps is not None:yield time_ps,current.copy()


def lab(case,bench,tx):
    lines=records(case,bench)
    sent=[(n,s) for n,s in enumerate(lines,1) if s.startswith('Sent out')]
    assert sent[0][1]==f'Sent out 0xC1, Received 0x{tx}'
    assert [s for _,s in sent[1:]]==['Sent out 0xBE, Received 0xbe','Sent out 0xEF, Received 0xef']
    prev={}
    sample=[]
    bits=''
    accept=[]
    strobe=[]
    for ps,row in trace(case):
        if ps>350000:break
        if prev.get('r_Clk')=='0' and row['r_Clk']=='1':
            if prev['r_Master_TX_DV']=='1' and prev['w_Master_TX_Ready']=='1':
                assert int(prev['r_Master_TX_Byte'],2)==int(tx,16)
                accept.append(ps)
        if prev.get('w_SPI_Clk')=='0' and row['w_SPI_Clk']=='1':
            assert row['w_SPI_MOSI']==prev['w_SPI_MOSI']
            sample.append(ps)
            bits+=row['w_SPI_MOSI']
        if prev.get('r_Master_RX_DV')=='0' and row['r_Master_RX_DV']=='1':
            strobe.append(ps)
            assert int(row['r_Master_RX_Byte'],2)==int(tx,16)
        prev=row
    assert sample==[122000+32000*i for i in range(8)] and strobe==[346000]
    assert accept==[86000] and int(bits,2)==int(tx,16)
    print(f'{case}.log L{sent[0][0]} {sent[0][1]} | {case}.vcd TX 0x{tx} accepted at 86 ns, '
          f'first/last rising edge 122/346 ns, MOSI {bits}, RX_DV at 346 ns')


if __name__=='__main__':
    all_bytes()
    lab('original',TB,'c1')
    lab('label',LABEL,'41')
