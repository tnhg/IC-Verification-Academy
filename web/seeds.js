const names=['其他语句','RMC','HDT','DPT','CRLF','LF','CR','纬度小数 0 位','纬度小数 1 位','纬度小数 2 位','纬度小数 3 位','纬度小数 4 位','纬度小数 5 位','位置留空','不注错','翻转字符','校验值错误','非法十六进制','缺少校验值','截断','过长','缺少结束符']
const groups=['语句类型','结束符','RMC 位置','错误激励']
const ranges=[0,4,7,14,22]
function need(v){if(!v)throw Error('Unverified report')}
function parse(log,gap=false){
  const rows=log.split(/\r?\n/), docs=[]
  const sum=(arr,a,b)=>arr.slice(a,b).reduce((x,y)=>x+y,0)
  for(const [i,line] of rows.entries()){
    if(!line.startsWith('tb_nmea_core: seed='))continue
    const header=line.match(/^tb_nmea_core: seed=(\d+) n=(\d+) err=(\d+)%  CLK=11059200 in=115200 out=(\d+) fifo=(\d+)$/)
    need(header)
    const [seed,n,err,baud,depth]=header.slice(1).map(Number)
    const take=(off,regex)=>{
      const m=rows[i+off]?.match(regex);need(m);return m.slice(1).map(Number)
    }
    need(rows[i+1]==='---- functional coverage ----'&&rows[i+14]==='---- result ----')
    const bins=[...take(2,/^  messages   OTHER=(\d+) RMC=(\d+) HDT=(\d+) DPT=(\d+)$/),
      ...take(3,/^  terminator CRLF=(\d+) LF=(\d+) CR=(\d+)$/),
      ...take(4,/^  lat decimals 0\.\.5: (\d+) (\d+) (\d+) (\d+) (\d+) (\d+)$/),
      ...take(5,/^  RMC with empty position: (\d+)$/)]
    const fields=['NONE','FLIP_CHAR','BAD_CSUM','BAD_HEX','NO_CSUM','TRUNCATE','TOO_LONG','NO_TERM']
    fields.forEach((key,j)=>bins.push(...take(j+6,new RegExp('^  inject INJ_'+key+' +([0-9]+)$'))))
    const [good,bad,forward,drop]=take(15,/^  good (\d+)  bad (\d+)  repeated (\d+)  dropped\(ovf\) (\d+)$/)
    need(sum(bins,0,4)===n&&sum(bins,4,7)===n&&sum(bins,7,14)===bins[1]&&sum(bins,14,22)===n&&
      bins[14]+2===good&&sum(bins,15,22)===bad&&good===forward+drop)
    const pos=docs.length, config=gap?[7,500]:pos===0?[1,2000]:pos===1?[1,600]:pos===10?[1,20]:[pos<10?pos-1:pos-10,1000]
    need(seed===config[0]&&n===config[1]&&err===(gap?0:30)&&baud===(n===600?57600:230400)&&depth===(n===600?128:256))
    const hits=bins.filter(Boolean).length
    if(gap)need(hits===15&&good===502&&drop===0&&rows[i+16].endsWith('ERROR: 7 coverage bins not hit')&&rows[i+17]==='TEST FAILED (1 errors)'&&rows.includes('EXIT 2'))
    else need(rows[i+16]==='TEST PASSED'&&hits===(n===20?14:22)&&(n===600?drop===102:drop===0))
    docs.push({seed,n,bins,hits,good,bad,forward,drop,line:i+1,raw:rows.slice(i,i+(gap?18:17)).join('\n')})
  }
  need(docs.length===(gap?1:19))
  return docs
}
function mount(node,main,gap,esc){
  const docs=parse(main), [negative]=parse(gap,true)
  const distinct=start=>new Set(docs.slice(start,start+8).map(r=>r.bins.join(','))).size
  need(distinct(2)===1&&distinct(11)===8&&main.includes('COVERAGE main=22/22 wave=14/22 original_seed_histograms=1/8 simulator_seed_histograms=8/8'))
  let mode=0,seed=1
  node.innerHTML=`<p>每个分箱统计一种输入选择。点选一组，观察 22 个分箱中哪些有样本。统计对象是生成器的选择，跟最终转发的语句分开计算。</p>
    <div class="seedModes">${['主测','溢出','短波形','关闭注错','对比种子'].map((v,i)=>`<button class="sub" data-seed-mode="${i}">${v}</button>`).join('')}</div>
    <div class="seedPick" hidden>${Array.from({length:8},(_,i)=>`<button data-seed-n="${i+1}">${i+1}</button>`).join('')}</div>
    <div class="seedResult" aria-live="polite"></div><div class="seedRows"></div>
    <details><summary>定位实测日志行号</summary><div class="seedRaw"></div></details>`
  function render(){
    const cmp=mode===4
    const left=cmp?docs[1+seed]:[docs[0],docs[1],docs[10],negative][mode]
    const right=cmp?docs[10+seed]:null
    const pick=node.querySelector('.seedPick')
    pick.hidden=!cmp
    node.querySelectorAll('[data-seed-mode]').forEach(b=>b.setAttribute('aria-pressed',String(+b.dataset.seedMode===mode)))
    pick.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(+b.dataset.seedN===seed)))
    const notes=['2000 条随机输入之外还有 2 条有效定向输入。1407 条有效语句全部转发。',
      '本轮同时减小队列、放慢输出。444 条有效语句中，342 条转发，另外 102 条因队列溢出丢弃。',
      '只发 20 条随机输入，原测试台在 N 不足 500 时允许存在空箱。请数一数哪些没有出现。',
      '所有 502 条都正确转发。N 达到 500 时要求没有空箱。关闭错误注入后，7 个错误分箱仍然是 0，Make 返回 2。',
      '选一个种子编号。左列只传测试台的 +SEED，右列还传仿真器的 +verilator+seed。两列各跑 8 轮，左列只出现 1 种计数分布，右列有 8 种。分布不同不能证明样本相互独立。']
    node.querySelector('.seedResult').innerHTML=`<b>${cmp?'种子 '+seed+' · 原始与补充各 1000 条随机输入':left.hits+' / 22 个分箱命中 · '+(mode===3?'按预期被拒绝':'通过本轮要求')}</b><p>${notes[mode]}</p>`
    const series=[left,right].filter(Boolean)
    const cell=(v,total)=>`<span class="${v?'':'emptyBin'}"><i style="width:${v*100/total}%"></i><b>${v}</b></span>`
    node.querySelector('.seedRows').innerHTML=groups.map((label,j)=>{
      const denom=j===2?1:0
      return `<div class="seedHdr"><b>${label}</b>${cmp?'<span>原始</span><span>补充</span>':'<span>计数</span>'}</div>`+
        names.slice(ranges[j],ranges[j+1]).map((name,i)=>`<div><span>${name}</span>${series.map(r=>cell(r.bins[ranges[j]+i],denom?r.bins[1]:r.n)).join('')}</div>`).join('')
    }).join('')
    node.querySelector('.seedRaw').innerHTML=series.map((r,i)=>`<small>${i?'补充 · ':''}${mode===3?'coverage-gap.log':'nmea.log'} · 第 ${r.line} 行起</small><pre>${esc(r.raw)}</pre>`).join('')
    node.dataset.mode=mode
  }
  node.addEventListener('click',e=>{
    const btn=e.target.closest('button')
    if(!btn)return
    if(btn.dataset.seedMode)mode=+btn.dataset.seedMode
    if(btn.dataset.seedN)seed=+btn.dataset.seedN
    render()
  })
  render()
  node.dataset.state='ready'
}
export function seedView(project,{text,esc}){
  if(!project)return ''
  requestAnimationFrame(()=>{
    const el=document.querySelector('#seedPanel')
    if(!el||el.dataset.bound)return
    el.dataset.bound='true'
    const node=el.querySelector('.seedBody')
    el.addEventListener('toggle',async()=>{
      if(!el.open||['loading','ready'].includes(node.dataset.state))return
      node.dataset.state='loading';node.textContent='读取覆盖报告…'
      try{
        const key=project.files.find(f=>f.path==='logs/coverage-gap.log').key
        const [a,b]=await Promise.all([text(project.logKey),text(key)])
        if(el.isConnected)mount(node,a,b,esc)
      }catch{
        node.dataset.state='error'
        node.textContent='未能核对全部覆盖报告，请折叠后重新打开。'
      }
    })
  })
  return '<details id="seedPanel"><summary>核对 22 个分箱 · 为什么同样能转发，验收结果却不同？</summary><div class="seedBody"></div></details>'
}
