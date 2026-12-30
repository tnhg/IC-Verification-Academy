"""Check the bank_mapper lesson against XSim snapshots and an independent inverse map.

Run python tests/bankmap_ui.py [--shots DIR] [--port PORT] alongside bridge_ui.py.
Only GET requests in temporary Chrome profiles. Never executes an HDL simulator.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from urllib.request import urlopen
sys.dont_write_bytecode=True
from bridge_ui import ROOT, Visit, site, expect, sync_playwright

ROUTE="lesson/sv-bank-map"
COUNTS=(1,2,4,8,16)
ROW="#bmRows [data-address][data-bank][data-row][data-alias]"
MAP=re.compile(r'MAP a=(\d+) n=(\d+) mode=(\d+) bank=(\d+) row=(\d+) first=(-?\d+)')
PRESETS={
    "Conflict":(False,0,(0,4,8,12)),
    "Spread":(False,1,(0,4,8,12)),
    "Reverse":(False,1,(0,5,10,15)),
    "Alias":(True,1,(1,4,2,3))
}


def oracle():
    """Recover expected addresses by enumerating physical row and bank, then check logged records."""
    folder=ROOT/'labs/bankmap'
    pins=json.loads((folder/'evidence.json').read_text(encoding='utf8'))
    snapshots={}
    for fault,name in enumerate(('normal','fault')):
        path='logs/'+name+'.log'
        raw=(folder/path).read_text(encoding='utf8')
        assert sha256(raw.encode()).hexdigest()==pins[path]
        observed={}
        for line_no,line in enumerate(raw.splitlines(),1):
            if not line.startswith('MAP '):continue
            x,n,mode,bank,row,first=map(int,MAP.fullmatch(line).groups())
            key=(n,mode,x)
            assert key not in observed,key
            observed[key]=(bank,row,first,line_no,line)
        assert len(observed)==2560
        repeated=0
        for n in COUNTS:
            for mode in (0,1):
                aliases=0
                for row in range(256//n):
                    for bank in range(n):
                        address=row*n+(bank^(row%n) if mode else bank)
                        alias=bool(fault and mode and n>1 and row%2)
                        physical=row-int(alias)
                        first=(row-1)*n+(bank^((row-1)%n)) if alias else -1
                        key=n,mode,address
                        actual=observed[key]
                        assert actual[:3]==(bank,physical,first),(key,actual)
                        snapshots[(fault,)+key]=actual
                        aliases+=int(alias)
                assert aliases==(128 if fault and mode and n>1 else 0)
                repeated+=aliases
        assert f'RESULT locations=2560 distinct={2560-repeated} aliases={repeated}' in raw
    print("PASS 5,120 XSim MAP records checked by inverse addressing; aliases 0 vs 512",flush=True)
    return snapshots,pins


class MapVisit(Visit):
    def arrive(self):
        self.page.goto(self.base+"#/"+ROUTE)
        self.q(f'#main[data-route="{ROUTE}"]').wait_for()
        if self.damage:
            self.q('#bankMap[data-state=error]').wait_for()
            assert self.changed
            expect(self.q('#bankMap [role=alert]')).to_be_visible()
            assert not self.q('#bankMap :is(button,input,select)').count()
            return
        self.q('#bankMap[data-state=ready]').wait_for()
        assert self.q('#bmCount option').evaluate_all("options=>options.map(o=>Number(o.value))")==list(COUNTS)
        assert self.q('#bmMode option').evaluate_all("options=>options.map(o=>Number(o.value))")==[0,1]
        assert self.q(ROW).count()==4
        self.fit()

    def fit(self):
        bad=self.q("#bankMap").evaluate("""e=>{
           const list=[]
           if(document.documentElement.scrollWidth>innerWidth+1)list.push('page')
           if(e.scrollWidth>e.clientWidth+1)list.push('component')
           for(const node of e.querySelectorAll("label,button,select,input,summary,#bmRows,#bmSummary")){
             if(!node.clientWidth)continue
             const box=node.getBoundingClientRect()
             if(box.left< -1||box.right>innerWidth+1||node.scrollWidth>node.clientWidth+1)
                list.push([node.outerHTML.slice(0,90),node.scrollWidth,node.clientWidth])
           }
           return list
        }""")
        assert not bad,(self.width,bad[:5])

    def touch(self,sel):
        e=self.q(sel)
        result=e.evaluate("""e=>{
            e.scrollIntoView({block:'center',behavior:'instant'})
            const rect=e.getBoundingClientRect()
            const top=document.elementFromPoint(rect.left+rect.width/2,rect.top+rect.height/2)
            return [!!top&&e.contains(top),top?.outerHTML.slice(0,110)]
        }""")
        assert result[0],(self.width,sel,result[1])
        self.tap(sel)

    def config(self,fault,n,mode):
        self.q('#bmCount').select_option(str(n))
        self.q('#bmMode').select_option(str(mode))
        self.q('#bmFault').set_checked(bool(fault))

    def addresses(self,values):
        for i,address in enumerate(values):
            el=self.q('#bmAddr'+str(i))
            el.fill(str(address))
            el.press("Tab")

    def compare(self,oracle,fault,n,mode,values):
        assert self.q('#bmFault').is_checked()==bool(fault)
        assert self.q('#bmCount').input_value()==str(n)
        assert self.q('#bmMode').input_value()==str(mode)
        entries=self.q(ROW).evaluate_all("""els=>els.map(e=>['address','bank','row','alias'].map(k=>Number(e.dataset[k])))""")
        expected=[oracle[fault,n,mode,x] for x in values]
        assert entries==[[x,*r[:3]] for x,r in zip(values,expected)],(self.width,fault,n,mode,values,entries)
        assert [self.q(f'#bmAddr{i}').input_value() for i in range(4)]==list(map(str,values))
        lines=self.q("#bmTrace").text_content()
        assert MAP.findall(lines)==[MAP.fullmatch(r[4]).groups() for r in expected],lines
        assert lines=="\n".join(f"C{i} L{r[3]}  {r[4]}" for i,r in enumerate(expected))
        assert self.q('#bmFile').text_content().startswith('logs/'+('fault' if fault else 'normal')+'.log')
        banks=len({r[0] for r in expected})
        summary=self.q("#bmSummary").inner_text()
        assert f'{banks} / 4' in summary and f'{4-banks} 个请求需等待' in summary,(values,banks,summary)
        clashes=sum(values[i]!=values[j] and expected[i][:2]==expected[j][:2]
                    for i in range(4) for j in range(i+1,4))
        state=self.q('#bankMap').evaluate('el=>({...el.dataset})')
        assert state['accepts']==str(banks) and state['clashes']==str(clashes)
        assert state['valid']=='true' and state['fault']==str(bool(fault)).lower()
        assert state['mode']==str(mode) and state['count']==str(n)
        if fault and mode and n>1:
            expect(self.q('#bmExplain')).to_contain_text('128')
            expect(self.q('#bmExplain')).to_contain_text('未选')
            labels=self.q(ROW+' small').all_text_contents()
            for address,location,label in zip(values,expected,labels):
                mate,=[other for other in range(256) if other!=address and oracle[fault,n,mode,other][:2]==location[:2]]
                prefix="本拍与地址" if mate in values else "另与未选地址"
                assert label==f"{prefix} {mate} 别名",(values,location,label)
            assert len(labels)==4
        if clashes:expect(self.q('#bmExplain')).to_contain_text('位置')
        if len(set(values))<len(values) and not clashes:expect(self.q('#bmExplain')).to_contain_text('重复')
        self.fit()

    def sweep(self,oracle):
        # Group four consecutive logical addresses in one UI update. All 5,120 mapped
        # words must agree with both the archived scan and its independently derived inverse.
        checked=0
        for fault in (0,1):
            for n in COUNTS:
                for mode in (0,1):
                    self.config(fault,n,mode)
                    data=self.page.evaluate("""row=>{
                      const results=[]
                      for(let base=0;base<256;base+=4){
                        for(let k=0;k<4;k++){
                          const input=document.querySelector('#bmAddr'+k)
                          input.value=String(base+k)
                          input.dispatchEvent(new Event('input',{bubbles:true}))
                        }
                        results.push([...document.querySelectorAll(row)].map(e=>[
                          +e.dataset.address,+e.dataset.bank,+e.dataset.row,+e.dataset.alias
                        ]))
                      }
                      return results
                    }""",ROW)
                    assert len(data)==64
                    for j,group in enumerate(data):
                        addresses=range(j*4,j*4+4)
                        assert group==[[a,*oracle[fault,n,mode,a][:3]] for a in addresses],(fault,n,mode,j,group)
                        checked+=len(group)
                    self.compare(oracle,fault,n,mode,(252,253,254,255))
        assert checked==5120
        print(f"PASS {self.width}px all {checked} displayed locations in 20 configurations",flush=True)

    def inspect(self,oracle):
        self.arrive()
        if self.width==390:
            self.tap('#header [data-action="theme"]')
            self.q('html.dark').wait_for()
        state=self.untouched()
        self.shot('map-start','#bmCount')
        self.compare(oracle,0,4,0,(0,4,8,12))
        for preset,(fault,mode,values) in PRESETS.items():
            self.touch('#bmPreset'+preset)
            self.compare(oracle,fault,4,mode,values)
            self.shot('map-'+preset.lower(),'#bmRows')
        for values in ((4,5,6,7),(4,1,4,1),(0,0,255,255)):
            self.addresses(values)
            self.compare(oracle,1,4,1,values)
            if values==(4,5,6,7):self.shot('map-unselected','#bmRows')
        self.addresses((0,1,254,255))
        for fault,n,mode in ((1,1,1),(1,16,1),(1,16,0),(0,16,1),(0,8,1),(0,2,0)):
            self.config(fault,n,mode)
            self.compare(oracle,fault,n,mode,(0,1,254,255))
        self.tiles(oracle)
        self.boundaries(oracle)
        self.sources()
        if self.width==1440:self.sweep(oracle)
        assert self.untouched()==state
        self.page.reload()
        self.q('#bankMap[data-state=ready]').wait_for()
        self.fit()
        print(f"PASS {self.width}px presets, aliases, duplicate addresses, boundaries, tile selection and reload",flush=True)

    def tiles(self,oracle):
        self.touch('#bmPresetSpread')
        values=[0,4,8,12]
        self.touch('#bmRaw > summary')
        expect(self.q('#bmTrace')).to_be_visible()
        for page in range(8):
            i=page%4
            self.q('#bmTarget').select_option(str(i))
            self.q('#bmPage').select_option(str(page))
            tiles=self.q('#bmTile [data-bm-word]').evaluate_all("""nodes=>nodes.map(v=>[
              Number(v.dataset.bmWord),v.getAttribute('aria-label'),v.getAttribute('aria-pressed')
            ])""")
            assert len(tiles)==32
            for offset,(address,name,pressed) in enumerate(tiles):
                assert address==page*32+offset
                bank,row=oracle[0,4,1,address][:2]
                assert name==f'字地址 {address}，存储体 {bank}，行 {row}'
                assert pressed==str(address in values).lower()
            chosen=page*32+(31 if page%2 else 1)
            button=f'#bmTile [data-bm-word="{chosen}"]'
            self.touch(button)
            values[i]=chosen
            self.compare(oracle,0,4,1,values)
            expect(self.q(button)).to_have_attribute("aria-pressed","true")
            expect(self.q(button)).to_be_focused()
            explanation=self.q('#bmBits').inner_text()
            assert f'C{i}' in explanation and f'0x{chosen:02X}' in explanation
            assert f'{chosen:08b}' in explanation and f'B{oracle[0,4,1,chosen][0]}' in explanation
        self.shot('map-tiles','#bmTile')
        self.shot('map-raw','#bmTrace')
        self.touch('#bmRaw > summary')

    def boundaries(self,oracle):
        self.touch('#bmPresetConflict')
        field=self.q('#bmAddr1')
        for invalid in ('', '-1', '256','1.5'):
            field.fill(invalid)
            expect(self.q('#bmError')).to_be_visible()
            expect(self.q('#bmResult')).to_be_hidden()
            state=self.q('#bankMap').evaluate('e=>({...e.dataset})')
            assert state['valid']=='false' and 'accepts' not in state and 'clashes' not in state
            field.fill('0')
            expect(self.q('#bmError')).to_be_hidden()
            self.compare(oracle,False,4,0,(0,0,8,12))
        field.fill('255')
        self.compare(oracle,False,4,0,(0,255,8,12))
        expect(self.q('#bmTarget')).to_have_value('1')
        expect(self.q('#bmPage')).to_have_value('7')
        field.fill('256')
        self.touch('#bmPresetAlias')
        self.compare(oracle,True,4,1,(1,4,2,3))

    def sources(self):
        for target,path in (('Rtl','banks/vendor/banks/rtl/bank_mapper.sv'),('Tb','bankmap/sweep.sv')):
            self.touch('#bm'+target)
            pre=self.q('#dialog pre')
            raw=(ROOT/'labs'/path).read_text(encoding="utf8").rstrip()
            expected='\n'.join(f'{i:3}  {s}' for i,s in enumerate(raw.splitlines(),1))
            assert pre.text_content()==expected
            self.page.keyboard.press("Escape")
            expect(pre).not_to_be_visible()


def run(base,shots):
    ref,pins=oracle()
    with urlopen(base+'api/library',timeout=20) as request:files=json.load(request)['bankMap']
    for name,path in [('normal','logs/normal.log'),('fault','logs/fault.log'),('sweep','sweep.sv')]:
        assert files[name]['sha']==pins[path]
    invalid=(
        ('alias','fault','MAP a=4 n=4 mode=1 bank=1 row=0 first=1','MAP a=4 n=4 mode=1 bank=1 row=0 first=0'),
        ('bank','normal','MAP a=4 n=4 mode=1 bank=1','MAP a=4 n=4 mode=1 bank=0'),
        ('truncated','normal','MAP a=255 n=16 mode=1 bank=0 row=15 first=-1',''),
        ('summary','fault','aliases=512','aliases=0'),
        ('sweep','sweep','address = a[7:0]','address = a[6:0]'),
        ('rtl','rtl','B+1','B+2'))
    errors=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel="chrome")
        for width in (320,390,1440):
            v=MapVisit(browser,base,width,shots,errors)
            try:v.inspect(ref)
            finally:v.ctx.close()
        for i,(name,key,old,new) in enumerate(invalid):
            v=MapVisit(browser,base,320,shots,errors,(files[key]['key'],lambda s:s.replace(old,new,1)))
            try:
                v.arrive()
                if not i:v.shot("map-invalid","#bankMap")
                print("PASS rejected",name,flush=True)
            finally:v.ctx.close()
        browser.close()
    assert not errors,errors
    print("PASS bank mapping lesson, no simulation")


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--shots',type=Path)
    parser.add_argument('--port',type=int)
    args=parser.parse_args()
    with site(args.port) as base:
        run(base,args.shots)
