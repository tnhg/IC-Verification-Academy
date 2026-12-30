// Both runs use the same clocked DUT. Pair stages by accepted write and publication index.
let serial=0
const plan={
  'byt-mask':['从引脚的使能查起。检查适配器送进预测器的两位掩码。','两组都有两个 8 位 RW 字段。高、低字节可独立更新。','故障组把引脚上的 10 改成 01。第 1 笔写就预测错了两个字节。'],
  'byt-field':['连看三笔写。记下第一笔偏差，再看全字覆盖后还能不能找到它。','正常组按字节定义字段，故障组将两个字节合为一个起点在位 0 的 16 位 RW 字段。','最后一次全写让硬件和镜像重新相同。逐笔统计仍保留前两次差异，由 check_phase 汇总成一次 BYTE_CHECK。'],
  'byt-repeat':['引脚只受理一次写。数一数每组把这次采样送进了几次预测器。','两组高字节都是 W1T，写入 1 的位置会翻转。低字节是普通 RW。','故障组一次硬件成交却发布两次。高字节翻回原值，低字节重复写相同的值。即使数值碰巧不变，次数检查仍会报错。']
}
const title={BEGIN:'布局',PIN:'采样',MAP:'转换',PRED:'预测',CHECK:'对比',RESULT:'汇总'}
const ensure=ok=>{if(!ok)throw Error('Invalid RAL evidence')}
const normalize=s=>s.replace(/\r\n/g,'\n')
const hex=n=>n.toString(16).toUpperCase().padStart(4,'0')
const bits=n=>n.toString(2).padStart(2,'0')
async function digest(s){
  const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(normalize(s)))
  return Array.from(new Uint8Array(bytes),v=>v.toString(16).padStart(2,'0')).join('')
}
function apply(pin,be,toggle){
  const original=parseInt(pin.old,16),input=parseInt(pin.data,16)
  const mask=[0,255,65280,65535][be]
  return hex((original&~mask)|((input^(toggle?original&65280:0))&mask))
}
function decode(log,ex,j){
  const records=[],beats=[]
  normalize(log).split('\n').forEach((raw,i)=>{
    const tag=raw.startsWith('BYT_')?raw.split(' ')[0].slice(4):
      raw.startsWith('RESULT ')?'RESULT':/^UVM_INFO .*\[TEST_DONE\]/.test(raw)?'DONE':
      /^UVM_ERROR .*\[BYTE_CHECK\]/.test(raw)?'ERROR':''
    if(!tag)return
    const v=Object.fromEntries([...raw.matchAll(/\b(\w+)=(\S+)/g)].map(m=>[m[1],m[2]]))
    records.push({tag,raw,line:i+1,...v})
  })
  const begin=records.shift()
  ensure(begin.tag==='BEGIN'&&begin.case===ex.id&&+begin.fault===j)
  let reports=0,errors=0,current=begin.q
  while(records[0]?.tag==='PIN'){
    const pin=records.shift(),stages=[pin]
    ensure(+pin.id===beats.length+1&&pin.old===current)
    while(records[0].tag==='MAP'){
      const map=records.shift(),pred=records.shift()
      ensure(pred.tag==='PRED'&&+pred.n===++reports&&pin.data===map.data&&pin.data===pred.data&&
        pin.ns===map.ns&&pin.ns===pred.ns)
      stages.push(map,pred)
    }
    const check=records.shift()
    ensure(stages.length>=3&&check.tag==='CHECK'&&pin.id===check.id&&+check.ns===+pin.ns+1&&
      check.mirror===stages.at(-1).mirror&&+check.reports===(stages.length-1)/2&&
      +check.bad===Number(check.q!==check.mirror||check.reports!=='1')&&
      apply(pin,parseInt(pin.lanes,2),+begin.toggle)===check.q.toUpperCase())
    errors+=+check.bad
    current=check.q
    beats.push({stages,check})
  }
  ensure(records.length===2+j&&records[0].tag==='DONE'&&records[1].tag==='RESULT'&&
    (!j||records[2].tag==='ERROR')&&records[1].raw===(j?ex.faultResult:ex.result)&&
    +records[1].writes===beats.length&&+records[1].predictions===reports&&+records[1].errors===errors)
  return {begin,beats,finish:records}
}
function align(runs){
  ensure(runs[0].beats.length===runs[1].beats.length)
  const steps=[{tag:'INTRO',rows:[[],[]]}]
  function add(tag,n,cols,again=false){
    const rows=cols.map(c=>Array.isArray(c)?c:c?[c]:[])
    const row=rows.flat().find(r=>r.tag===tag)
    ensure(row)
    steps.push({tag,n,rows,again,ns:row.ns??row.end_ns,caption:title[tag]+(again?'②':n&&runs[0].beats.length>1?n:'')})
  }
  add('BEGIN',0,runs.map(r=>r.begin))
  for(let k=0;k<runs[0].beats.length;k++){
    const pair=runs.map(r=>r.beats[k])
    ensure(pair[0].stages[0].raw===pair[1].stages[0].raw&&pair[0].check.q===pair[1].check.q)
    for(let i=0;i<Math.max(...pair.map(x=>x.stages.length));i++){
      add(i===0?'PIN':i%2?'MAP':'PRED',k+1,pair.map(x=>x.stages[i]),i>2)
    }
    add('CHECK',k+1,pair.map(x=>x.check))
  }
  add('RESULT',0,runs.map(r=>r.finish))
  return steps
}
function view(steps,index,j){
  const seen=steps.slice(0,index+1).flatMap(s=>s.rows[j])
  const last=tag=>seen.findLast(r=>r.tag===tag)
  const cur=steps[index],r=cur.rows[j].find(x=>x.tag===cur.tag)
  const start=last('BEGIN'),pin=last('PIN'),pred=last('PRED'),check=last('CHECK')
  const map=last('MAP')
  const be=map&&pin&&map.line>pin.line?map.be:null
  let note='等待打开布局记录。'
  if(start&&!r)note='本组没有第二次发布。保持前一条预测。'
  if(r?.tag==='BEGIN')note=+r.whole?'模型为一个 16 位 RW 字段。':+r.toggle?'高字节 W1T，低字节 RW。':'模型为两个 8 位 RW 字段。'
  if(r?.tag==='PIN')note='第 '+r.id+' 笔写入，采到沿前值 '+r.old.toUpperCase()+'。'
  if(r?.tag==='MAP')note='bus2reg 送出 '+r.be+'，与采样使能'+(r.be===pin.lanes?'相符。':'不符。')
  if(r?.tag==='PRED')note='第 '+r.n+' 条预测通知，镜像为 '+r.mirror.toUpperCase()+'。'
  if(r?.tag==='CHECK')note='本笔收到 '+r.reports+' 条通知，'+(+r.bad?'检查失败。':'比较通过。')
  if(r?.tag==='RESULT')note='共 '+r.writes+' 笔写，'+r.predictions+' 次预测，'+(+r.errors?'BYTE_CHECK 汇总 '+r.errors+' 笔错误。':'全部通过。')
  const sampled=pin&&(!check||check.line<pin.line)
  return {pin,be,note,start,mirror:pred?.mirror??start?.mirror,
    q:sampled?null:check?.q??start?.q,errors:seen.filter(r=>+r.bad).length,
    reports:pred?.n??0,sent:pin?.id??0,raw:cur.rows[j],sampled}
}
function panel(v,j,esc){
  const vals=(name,val,mask,compare)=>`<div class="bytRow"><span>${name}</span>${[0,1].map(n=>{
    const piece=val?.slice(2*n,2*n+2)
    const state=compare&&piece?(piece===compare.slice(2*n,2*n+2)?'same':'diff'):mask?.[n]==='1'?'active':''
    return '<b data-lane="'+state+'">'+(piece?esc(piece.toUpperCase()):'—')+'</b>'
  }).join('')}</div>`
  const mask=(label,val)=>`<div class="bytRow"><span>${label}</span>${[0,1].map(k=>'<b data-lane="'+(val?.[k]==='1'?'active':'')+'">'+(val?.[k]??'—')+'</b>').join('')}</div>`
  return `<section class="bytBox" data-errors="${v.errors}">
    <div class="bytHead"><b>${j?'故障组':'正常组'}</b><small>${!v.start?'待查看':+v.start.whole?'16 位字段':+v.start.toggle?'W1T + RW':'RW + RW'}</small></div>
    <div class="bytRow bytLabels"><span>信号</span><span>高字节</span><span>低字节</span></div>
    ${vals('写入数据',v.pin?.data,v.pin?.lanes)}
    ${mask('引脚使能',v.pin?.lanes)}
    ${mask('模型使能',v.be)}
    ${vals('预测镜像',v.mirror,null,v.q)}
    ${vals(v.sampled?'等待沿后值':'硬件值',v.q,null,v.mirror)}
    <div class="bytCount"><span>写入 <b>${v.sent}</b></span><span>预测 <b>${v.reports}</b></span><span>错误 <b>${v.errors}</b></span></div>
    <p>${esc(v.note)}</p>
  </section>`
}
function explain(s,ex){
  const notes=plan[ex.id]
  if(s.tag==='INTRO')return '先选布局，再逐步核对采样、转换、预测和沿后对比。灰色短线表示尚未取得当前值。'
  if(s.tag==='BEGIN')return notes[1]
  if(s.tag==='RESULT')return notes[2]
  if(s.tag==='PIN')return '上升沿接受本笔写。低字节由右侧使能控制，高字节由左侧使能控制。可先在下方试算硬件值。'
  if(s.again)return s.tag==='MAP'?'同一时刻又一次转换，检查有没有新的 BYT_PIN。':'高字节第二次与 13 异或，低字节仍然是 42。'
  if(s.tag==='MAP')return '两组引脚记录相同。先比较适配器传出的使能，再确认哪些字段会更新。'
  if(s.tag==='PRED'){
    if(ex.id==='byt-field')return ['整字段从位 0 开始。最低使能位为 1，整字段模型把未选中的 D4 也写进了镜像。','最低使能位为 0，整字段模型跳过整个更新。分字节模型更新高字节。','两个字节都使能，镜像重新相同。'][s.n-1]
    return ex.id==='byt-mask'?'模型对每个字段检查起始字节的使能。观察未使能的字节是否保留旧值。':'第一次通知里，A6 与 13 异或得到 B5。两组这一刻的镜像相同。'
  }
  return '这里已过上升沿 1 ns。直接采寄存器的 q，与镜像逐字节比较。还要核对本笔预测次数是否恰为 1。'
}
function mount(host,ex,runs,fixture,{ic,esc,lines,modal}){
  const steps=align(runs),last=steps.length-1
  const diff=steps.findIndex(s=>s.rows[0].map(r=>r.raw.replace('fault=0','')).join()!==s.rows[1].map(r=>r.raw.replace('fault=1','')).join())
  const pred=steps.findIndex(s=>s.tag==='PRED'&&s.again===(ex.id==='byt-repeat'))
  const check=steps.findIndex(s=>s.tag==='CHECK'&&s.rows[1][0].bad==='1')
  ensure(diff>0&&diff<=pred&&pred<check&&check<last)
  const q=selector=>host.querySelector(selector)
  let step=0
  host.innerHTML=`<div class="bytTitle"><h3>${ic('Workflow',18)}从引脚到预测镜像</h3><button class="more" id="bytFixture">${ic('FileCode',15)}共用测试台</button></div>
    <p>${plan[ex.id][0]}</p>
    <div class="bytSteps" role="group" aria-label="逐步查看原始记录">${steps.map((s,k)=>'<button data-byt-step="'+k+'">'+(s.caption??'起点')+'<small>'+(k?s.ns+' ns':'准备')+'</small></button>').join('')}</div>
    <div class="bytNav">
      <button id="bytPrev" class="sub" aria-label="上一步">${ic('ChevronLeft',16)}</button><b id="bytStamp"></b>
      <button id="bytNext" class="sub" aria-label="下一步">${ic('ChevronRight',16)}</button>
      <button id="bytDiff" class="sub">首处分歧</button><button id="bytPred" class="sub">查看预测</button>
      <button id="bytCheck" class="sub">首次报错</button><button id="bytResult" class="sub">最终检查</button>
    </div>
    <div class="bytStreams"></div>
    <small>蓝色标记使能选中的字节。硬件与镜像均已取得时，绿色表示相同，红色表示不同。错误数按出错的写入笔数累计。</small>
    <p id="bytNote" role="status"></p>
    <details id="bytCalc"><summary>换个掩码试算硬件值</summary><div></div></details>
    <details id="bytRaw"><summary>核对这一步的原始日志</summary><div></div></details>
    <small>XSim 2023.2 · UVM 1.2　写入数据、硬件值和镜像均为十六进制，使能为二进制。同一仿真时刻按日志顺序查看。</small>`
  function calc(mask,pin){
    const result=apply(pin,mask,ex.id==='byt-repeat')
    for(const b of host.querySelectorAll('[data-byt-mask]'))b.setAttribute('aria-pressed',String(+b.dataset.bytMask===mask))
    q('#bytAnswer').textContent='原值 '+pin.old.toUpperCase()+'　写 '+pin.data.toUpperCase()+'　使能 '+bits(mask)+'　算得 '+result
  }
  function render(){
    const s=steps[step],here=runs.map((_,j)=>view(steps,step,j))
    host.dataset.step=String(step)
    for(const [key,k] of Object.entries({change:diff,pred,check,report:last}))host.dataset[key]=String(step===k)
    for(const b of host.querySelectorAll('[data-byt-step]'))b.setAttribute('aria-pressed',String(+b.dataset.bytStep===step))
    q('#bytPrev').disabled=step===0
    q('#bytNext').disabled=step===last
    q('#bytStamp').textContent=(step+1)+' / '+steps.length+' · '+(s.caption??'起点')
    q('.bytStreams').innerHTML=here.map((v,j)=>panel(v,j,esc)).join('')
    q('#bytNote').textContent=explain(s,ex)
    const pin=here[0].pin
    q('#bytCalc>div').innerHTML=pin?`<p>按当前一笔的沿前值独立计算，不改变实测记录。${ex.id==='byt-repeat'?'高字节按位异或，低字节直接写入。':'使能的字节写入新数据。'}</p>
      <div class="bytMasks">${[0,1,2,3].map(n=>'<button data-byt-mask="'+n+'">'+bits(n)+'</button>').join('')}</div><p id="bytAnswer" role="status"></p>`:'<p>请先选择采样步骤，取得写数据和旧值。</p>'
    if(pin)calc(parseInt(pin.lanes,2),pin)
    q('#bytRaw>div').innerHTML=here.map((v,j)=>`<div><b>${j?'故障组':'正常组'}</b>${v.raw.map(r=>'<code>'+r.line+'　'+esc(r.raw)+'</code>').join('')||'<small>此步无新增原始记录</small>'}</div>`).join('')
  }
  host.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b||b.disabled)return
    if(b.hasAttribute('data-byt-mask')){calc(+b.dataset.bytMask,view(steps,step,0).pin);return}
    if(b.id==='bytFixture'){
      const [a,z]=({BEGIN:[65,73],PIN:[147,155],MAP:[48,57],PRED:[96,104],CHECK:[158,164],RESULT:[189,195]})[steps[step].tag]||[2,13]
      modal('<h2>fixture.sv · 共用测试台</h2><p>第 2–13 行定义硬件，第 48–57 行转换掩码，第 65–73 行定义字段，第 134–140 行连接预测器。第 142–165 行驱动、采样和检查。</p><div class="codebody full">'+lines(fixture,a,z,true)+'</div>',true)
      const lit=document.querySelector('#dialog .lit')
      if(lit)document.querySelector('#dialog .codebody').scrollTop=lit.offsetTop-55
      return
    }
    const target={bytPrev:step-1,bytNext:step+1,bytDiff:diff,bytPred:pred,bytCheck:check,bytResult:last}[b.id]??Number(b.dataset.bytStep)
    if(!Number.isInteger(target)||target<0||target>last)return
    step=target
    render()
  })
  render()
  host.dataset.state='ready'
}
export function byteWidget(ex,env){
  const token=++serial
  requestAnimationFrame(async()=>{
    const host=document.querySelector('#byteLab[data-byt-token="'+token+'"]')
    if(!host)return
    try{
      const raw=await Promise.all([ex.logKey,ex.faultLogKey,ex.fixtureKey,ex.key].map(k=>env.text(k)))
      const sums=await Promise.all(raw.map(digest))
      const logs=raw.slice(0,2).map((s,j)=>{
        ensure(sums[j]===ex.logDigests[j])
        ensure(normalize(s).startsWith('SOURCE src/fixture.sv SHA256 '+sums[2]+'\n'))
        ensure(normalize(s).includes('\nSOURCE '+ex.file+' SHA256 '+sums[3]+'\n'))
        return decode(s,ex,j)
      })
      if(host.isConnected)mount(host,ex,logs,raw[2],env)
    }catch{
      if(host.isConnected){
        host.dataset.state='error'
        host.innerHTML='<p role="alert">无法核对寄存器预测记录与源码，请重新加载后再试。</p>'
      }
    }
  })
  return '<section id="byteLab" data-byt-token="'+token+'" data-state="loading">正在核对预测记录…</section>'
}
