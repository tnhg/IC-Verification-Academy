// Pair input handshakes with outputs in order. Values are Q1.15 integer codes.
let serial=0
const stamps=['06dede141fca1c1a0029b23a3634f7987c504d53c4cfb26cf54e94e92dfcfc03',
              '65d4ab0acbe0e2e5cca318fcc9be48150c03070d38d1bb523cb6cbd0bd77562e']
const weights=[1,3,3,1]
const weighted=a=>a.reduce((sum,x,i)=>sum+x*weights[i],0)
const check=ok=>{if(!ok)throw Error('FIR evidence')}
const same=(a,b)=>a.every((x,i)=>x===b[i])
const history=r=>r?[r.z1,r.z2,r.z3]:[0,0,0]
const fields=l=>Object.fromEntries(l.split(' ').slice(1).map(s=>{
  const [k,v]=s.split('=')
  check(/^-?\d+$/.test(v))
  return [k,+v]
}))

async function decode(raw,bug){
  const text=raw.replaceAll('\r\n','\n')
  const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text))
  check([...new Uint8Array(hash)].map(v=>v.toString(16).padStart(2,'0')).join('')===stamps[bug])
  const lines=text.trimEnd().split('\n')
  const rows=[],txns=[],queue=[]
  let h=[0,0,0],prior=[]
  lines.forEach((line,i)=>{
    if(!line.startsWith('TRACE '))return
    const t=rows.length,r=fields(line)
    const j=lines[i+1].startsWith('MISMATCH ')?i+2:i+1
    check(r.tick===t&&lines[j].startsWith('AFTER ')&&fields(lines[j]).tick===t)
    const z=fields(lines[j])
    Object.assign(r,z,{source:lines.slice(i,j+1).map((l,k)=>(i+k+1)+'  '+l).join('\n')})
    check(r.push===(r.iv&r.ir)&&r.pop===(r.ov&r.ordy))
    if(r.rst){check(!queue.length&&!r.ov&&!r.ir);h=[0,0,0];prior=[]}
    if(r.ov){
      const out=r.out=queue[0]
      check(out&&t>=out.tick+2&&r.exp_w===out.sum&&r.exp_y===Math.floor(out.sum/8))
      if(out.seen===undefined)out.seen=t
      check(r.raw===4096*out.rtlSum&&r.y===Math.floor(out.rtlSum/8))
      r.wrong=r.raw!==4096*out.sum||r.y!==r.exp_y
      check(r.wrong===(j===i+2))
      if(r.pop){out.end=t;queue.shift()}
    }
    if(r.push){
      const taps=[r.x,...h],actual=[r.x,...history(rows[t-1])]
      const input=r.input={n:txns.length+1,tick:t,taps,actual,prior,sum:weighted(taps),rtlSum:weighted(actual)}
      txns.push(input)
      queue.push(input)
      prior=[input.n,...prior.slice(0,2)]
      h=taps.slice(0,3)
    }
    r.expected=h
    r.off=!same(h,history(r))
    r.focus=r.input||r.out||queue[0]
    check(queue.length===r.v1+r.v2&&queue.length<=2)
    rows.push(r)
  })
  check(rows.length===15&&txns.length===5&&!queue.length)
  check(rows.findIndex(r=>r.off)===(bug?3:-1))
  check(rows.findIndex(r=>r.wrong)===(bug?7:-1))
  check(rows.findIndex(r=>r.wrong&&r.pop)===(bug?8:-1))
  return {rows,txns}
}

function explain(r){
  if(r.rst)return '同步复位清空两级和三笔历史。无效的输出数值不参与比较。'
  if(r.iv&&!r.ir)return r.off?
    '没有输入成交，历史却写入了 16。此时对外输出仍然正确。':
    '两级都满了。上游把 16 保持在线上，但这一拍没有接收它。'
  if(r.wrong)return !r.pop?'输出已经有效，记分板应立即报错。下游还没有收到错误值。':
    r.tick===8?'上拍的错值一直保持到本拍。下游现在才收到第一笔错误结果。':'后面一笔也受历史污染。三次不匹配发生在两笔输出上。'
  if(r.push&&r.pop)return '一进一出。输入第 '+r.input.n+' 笔，交付第 '+r.out.n+' 笔，两端的编号不同。'
  if(r.tick===13)return '复位后只收过 −1，−1 ÷ 8 = −0.125。算术右移向下取整得到 −1。'
  if(r.push)return '接收第 '+r.input.n+' 笔。计算时使用上一个时刻的历史，计算后新样本才进入 z1。'
  if(r.pop)return '只交付队首，输入窗口不动。'
  if(r.ov)return '输出有效但下游暂停。载荷必须保持，队首暂不移除。'
  return r.v2?'这一拍没有成交。结果刚进入第二级，下一拍再看输出有效信号。':'没有成交。输出无效时，寄存器里残留的数据不代表新的结果。'
}

function mount(root,data,lesson){
  let mode=0,tick=lesson==='fir4-stall'?3:5,focus
  const node=id=>root.querySelector('#fir4'+id)
  const btn=(key,label)=>`<button type="button" id="fir4${key}">${label}</button>`
  root.innerHTML=`
    <div class="f4Row"><h3>四个样本怎样变成一个结果</h3>
      <div>${btn('Normal','原版')}${btn('Fault','注错')}${btn('First','首次偏离')}</div>
    </div>
    <div class="f4Line">${btn('Prev','上一拍')}<label for="fir4Range" id="fir4Tick"></label>${btn('Next','下一拍')}</div>
    <input id="fir4Range" aria-label="上升沿拍号" type="range" min="0" max="14" step="1">
    <div class="f4Pair">
      <div><small id="fir4InPins"></small><b id="fir4In"></b></div>
      <div><small id="fir4OutPins"></small><b id="fir4Out"></b></div>
    </div>
    <p id="fir4Explain" aria-live="polite"></p>
    <div class="f4History"><span>沿后历史 · 从新到旧</span><b id="fir4History"></b></div>
    <div class="f4History" id="fir4Compare"><span>按成交推算</span><b id="fir4Expected"></b></div>
    <hr>
    <h3>按输入成交顺序追踪</h3>
    <div class="f4Txns">${data[0].txns.map(tr=>btn('Txn'+tr.n,`第 ${tr.n} 笔<b>${tr.taps[0]}</b>`)).join('')}</div>
    <div class="f4Stops">${btn('Accept','')+btn('Visible','')+btn('Retire','')}</div>
    <p id="fir4Caption"></p>
    <div class="f4Products" id="fir4Window"></div>
    <div id="fir4Sum"></div><div id="fir4Actual"></div>
    <details id="fir4WhatIf"><summary>换个数试算 · 仅用公式推演</summary>
      <label for="fir4Try">替换这一笔的新样本，保留其余三格</label>
      <div class="f4Row"><input id="fir4Try" type="number" step="1" min="-32768" max="32767">
        <div>${btn('Minus','−1')}${btn('Zero','0')}${btn('Reset','恢复')}</div></div>
      <p id="fir4Calc" aria-live="polite"></p>
    </details>
    <details id="fir4Raw"><summary id="fir4EvidenceTitle"></summary>
      <p id="fir4File"></p>
      <div id="fir4InputRow"><b id="fir4EntryLabel"></b><pre id="fir4EntryLine"></pre></div>
      <b id="fir4Cursor"></b><pre id="fir4Source"></pre>
      <div id="fir4SeenRow"><b id="fir4SeenLabel"></b><pre id="fir4SeenLine"></pre></div>
      <small>TRACE 取上升沿的端口值，AFTER 取 1 ns 后的寄存器值。ov=0 时不检查输出数据。</small>
    </details>`
  function calculate(){
    const x=node('Try').valueAsNumber
    if(!Number.isInteger(x)||x< -32768||x>32767){
      node('Calc').textContent='请输入 −32768 至 32767 之间的整数。'
      return
    }
    const w=weighted([x,...focus.taps.slice(1)])
    node('Calc').textContent=`推演结果为 ${w} ÷ 8 = ${w/8}，向下取整得 ${Math.floor(w/8)}。实测记录保持不变。`
  }
  function show(time,selected){
    tick=Math.min(14,Math.max(0,time))
    const {rows,txns}=data[mode],r=rows[tick]
    root.dataset.tick=tick
    root.dataset.mode=mode?'fault':'normal'
    node('Normal').setAttribute('aria-pressed',String(!mode))
    node('Fault').setAttribute('aria-pressed',String(!!mode))
    node('Range').value=tick
    node('Tick').textContent=`第 ${tick} 拍 / 14`
    node('Prev').disabled=tick===0
    node('Next').disabled=tick===14
    node('InPins').textContent=`输入 · iv=${r.iv} ir=${r.ir}`
    node('In').textContent=r.rst?'复位':r.push?`收下第 ${r.input.n} 笔 · ${r.x}`:r.iv?`等待接收 · ${r.x}`:'暂无输入'
    node('OutPins').textContent=`输出 · ov=${r.ov} ordy=${r.ordy}`
    node('Out').textContent=r.ov?`${r.pop?'交付':'保持'}第 ${r.out.n} 笔 · ${r.y}${r.wrong?'（应为 '+r.exp_y+'）':''}`:'输出无效'
    node('Out').dataset.wrong=String(!!r.wrong)
    node('Explain').textContent=explain(r)
    node('History').textContent=history(r).join(' · ')
    node('History').dataset.wrong=String(r.off)
    node('Compare').hidden=!mode
    node('Expected').textContent=r.expected.join(' · ')
    node('File').textContent=mode?'logs/fir4.fault.log':'logs/fir4.log'
    node('Source').textContent=r.source
    const fallback=txns.find(tr=>tr.tick>=tick)||txns.at(-1)
    const prev=focus
    focus=selected?txns[selected-1]:(r.iv&&!r.ir?fallback:(r.focus||fallback))
    const {n,taps,actual,sum,rtlSum,seen,end}=focus
    root.dataset.item=n
    for(const tr of txns) node('Txn'+tr.n).setAttribute('aria-pressed',String(tr===focus))
    for(const [id,label,v] of [['Accept','接收',focus.tick],['Visible','首次有效',seen],['Retire','交付',end]]){
      node(id).innerHTML=`${label}<b>第 ${v} 拍</b>`
      node(id).setAttribute('aria-pressed',String(tick===v))
    }
    node('Caption').textContent=`第 ${n} 笔 · 第 ${focus.tick} 拍接收。按成交顺序往回找，遇到复位就补 0。`
    node('Window').innerHTML=taps.map((x,i)=>`<div><small>${!i?'新输入':focus.prior[i-1]?'第 '+focus.prior[i-1]+' 笔':'复位补 0'}</small>
      <b>${x}</b><span>× ${weights[i]}</span><strong>${x*weights[i]}</strong></div>`).join('')
    node('Sum').textContent=`合计 ${sum}，除以 8 得 ${sum/8}，向下取整为 ${Math.floor(sum/8)}。`
    const output=rows[seen]
    const entry='第 '+n+' 笔接收 · 第 '+focus.tick+' 拍'
    const visible='第 '+n+' 笔首次有效 · 第 '+seen+' 拍'
    node('EvidenceTitle').textContent='核对行号 · 游标第 '+tick+' 拍'+(seen===tick?'（首次有效）':' / 首次有效第 '+seen+' 拍')
    node('Cursor').textContent='当前游标 · '+(tick===seen?visible:tick===focus.tick?entry:'第 '+tick+' 拍')
    node('InputRow').hidden=tick===focus.tick
    node('EntryLabel').textContent=entry
    node('EntryLine').textContent=tick===focus.tick?'':rows[focus.tick].source
    node('SeenRow').hidden=tick===seen
    node('SeenLabel').textContent=visible
    node('SeenLine').textContent=tick===seen?'':output.source
    node('Actual').dataset.wrong=String(!!output.wrong)
    const correction=!same(taps,actual)?`注错时实际取 ${actual.join('、')}，加权和为 ${rtlSum}。`:''
    node('Actual').textContent=correction+`第 ${seen} 拍实测 raw=${output.raw}，y=${output.y}。`
    if(prev?.n!==n)node('Try').value=taps[0]
    calculate()
  }
  for(const tr of data[0].txns)node('Txn'+tr.n).onclick=()=>show(tr.tick,tr.n)
  node('Accept').onclick=()=>show(focus.tick,focus.n)
  node('Visible').onclick=()=>show(focus.seen,focus.n)
  node('Retire').onclick=()=>show(focus.end,focus.n)
  node('First').onclick=()=>{mode=1;show(data[1].rows.findIndex(r=>r.off),3)}
  node('Normal').onclick=()=>{mode=0;show(tick,focus.n)}
  node('Fault').onclick=()=>{mode=1;show(tick,focus.n)}
  node('Prev').onclick=()=>show(tick-1)
  node('Next').onclick=()=>show(tick+1)
  node('Range').oninput=e=>show(+e.target.value)
  node('Try').oninput=calculate
  for(const [key,x] of [['Minus',-1],['Zero',0],['Reset',null]]){
    node(key).onclick=()=>{node('Try').value=x??focus.taps[0];calculate()}
  }
  show(tick,lesson==='fir4-stall'?3:undefined)
  root.dataset.state='ready'
}

export function fir4Widget(project,{text,ic,esc},lessonId){
  if(project?.id!=='fir4')return ''
  const id=++serial
  requestAnimationFrame(async()=>{
    const root=document.querySelector(`#fir4Lab[data-instance="${id}"]`)
    if(!root)return
    try{
      const f=project.files.filter(x=>x.path==='logs/fir4.fault.log')
      check(f.length===1&&f[0].key&&project.logKey&&f[0].key!==project.logKey)
      const data=await Promise.all([project.logKey,f[0].key].map(async(k,i)=>decode(await text(k),i)))
      if(root.isConnected)mount(root,data,lessonId)
    }catch{
      root.dataset.state='error'
      root.innerHTML='<p role="alert">四抽头 FIR 的原版或注错记录缺失，或与归档不符。已停止回放。</p>'
    }
  })
  return `<section id="fir4Lab" data-state="loading" data-instance="${id}" aria-label="四抽头 FIR 逐拍实测">正在核对两份实测记录…</section>`
}
