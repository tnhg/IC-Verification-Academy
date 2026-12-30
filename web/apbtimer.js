// Five directed writes in timeline.sv, identified by the AXI acceptance edge.
// The fixed three-edge delay applies to these traces, not to APB in general.
const requests=[
  [1,'40001000','00000008','f','RELOAD'],
  [6,'40001008','00000007','1','CTRL'],
  [11,'40001000','00000005','f','RELOAD'],
  [19,'4000100c','00000001','1','清除请求'],
  [25,'4000100c','00000001','1','清除请求']
]
const stages=['接收写入','桥内选择','APB 准备','APB 提交','返回响应']
const compactLabels={0:'复位',22:'清除与到期',27:'准备时到期'}
const anchors=[[11,'接收'],[14,'提交'],[17,'到期'],[22,'同拍'],[28,'再清']]
const tests={
  14:{q:'正在计数时写入 RELOAD=5。这拍 COUNT 从 4 变为多少？',choices:['3','4','5'],key:'count',
    hint:'改写的是下一轮的长度。当前轮还没到期，也没有重写控制寄存器，仍要走一拍。'},
  17:{q:'周期模式下，COUNT 从 1 到期。这一沿后该显示多少？',choices:['0','5','8'],key:'count',
    hint:'本设计到期时直接重装。先回想第 14 拍给 RELOAD 写了多少。'},
  22:{q:'清除写入与到期同拍。沿后 pending 会是多少？',choices:['0','1'],key:'pending',
    hint:'同一个时序块里，清除之后还有一条处理新到期事件的赋值。最后生效的是哪条？'},
  28:{q:'上一拍已经到期，这一拍才提交清除。沿后 pending 会是多少？',choices:['0','1'],key:'pending',
    hint:'这一拍 COUNT 从 5 开始，没有新的到期事件。检查清除条件是否都已满足。'}
}
let instance=0

function requireTrace(ok){
  if(!ok)throw new Error('Inconsistent timer transcript')
}

function stateAt(t){
  const reload=t<4?0:t<14?8:5
  const count=t<9?0:t<17?17-t:5-(t-17)%5
  const pending=+(t>=17&&t<28)
  return {reload,count,run:+(t>=9),pending,irq:pending}
}

function readTrace(log,fault){
  const lines=log.replace(/\r\n/g,'\n').replace(/\n$/,'').split('\n')
  const source='https://github.com/Nitishkumar-eng/AXI4-Lite-to-APB4-SoC-Subsystem @ d8a7f568b86a8aa46c794984ba4a63c55e11cc16'
  const mutation='Scratch only: rtl/soc_top.sv running RELOAD write restarts COUNT'
  requireTrace(lines[0]===source && lines.includes(mutation)===fault)
  const compile='$ iverilog -Wall -g2012 -s timeline -o timeline.vvp rtl/bridge.sv rtl/soc_top.sv timeline.sv'
  const command='$ vvp -N timeline.vvp'
  const at=lines.indexOf(command)
  requireTrace(at>=3 && at===lines.lastIndexOf(command) && lines[at-3]===compile && lines[at-2]==='EXIT 0' && lines[at-1]==='')
  const tail=fault?['EXIT 1','DETECTED apbtimer | COUNT_MISMATCH tick=14 expected=3 got=5']:
    ['EXIT 0','PASS apbtimer | upstream complete | 4 independent probes']
  requireTrace(lines.slice(-2).join('\n')===tail.join('\n'))
  requireTrace(lines[at+1]?.startsWith('TRACE tick=0 '))
  return decode(lines.slice(0,-2),fault)
}

function decode(lines,fault){
  const start=lines.findIndex(s=>s.startsWith('TRACE '))
  const length=fault?15:31
  const pass='TIMELINE PASS ticks=31 writes=5 expiry=17,22,27 simultaneous_clear=22 cleared=28'
  const fatal='FATAL: timeline.sv:85: COUNT_MISMATCH tick=14 expected=3 got=5'
  requireTrace(start>=0 && lines.length===start+length+2 && lines.filter(s=>s.startsWith('TRACE ')).length===length)
  requireTrace(lines.filter(s=>s.startsWith('TIMELINE PASS')).length===(fault?0:1) &&
    lines.filter(s=>s.startsWith('FATAL: timeline.sv:')).length===+fault)
  requireTrace(lines[start+length]===(fault?fatal:pass) && lines[start+length+1]===(fault?
    '       Time: 166000  Scope: timeline':'timeline.sv:91: $finish called at 326000 (1ps)'))
  return Array.from({length},(_,t)=>{
    const raw=lines[start+t]
    const req=requests.find(([n])=>n<=t && t<=n+4)
    const phase=req?t-req[0]:-1
    const ax=+(phase===0), ap=+(phase===2||phase===3), commit=+(phase===3)
    const [addr,data,mask]=req?req.slice(1,4):[]
    const head={
      tick:t,resetn:+(t!==0),aw:ax,w:ax,b:+(phase===4),
      axaddr:ax?addr:'00000000',axdata:ax?data:'00000000',axstrb:ax?mask:'0',
      sel:ap,en:commit,ready:1,wr:ap,addr:ap?addr:'00000000',data:ap?data:'00000000',strb:ap?mask:'0',commit
    }
    const prior=stateAt(t-1), next=stateAt(t)
    if(fault&&t===14)next.count=5
    const fields=Object.keys(prior)
    for(const key of fields)head[key]=prior[key]+'->'+next[key]
    // Check the whole line including byte strobes, response handshakes and
    // both sides of each transition, then display the actual recorded fields.
    requireTrace(raw==='TRACE '+Object.entries(head).map(([k,v])=>k+'='+v).join(' '))
    const obs=Object.fromEntries(raw.split(' ').slice(1).map(pair=>pair.split('=')))
    for(const k of fields)obs[k]=obs[k].split('->')
    return {t,phase,register:req?.[4],obs,raw,line:start+t+1,
      fatal:fault&&t===14?lines[start+length]:null}
  })
}

function title(t,phase){
  if(t===0)return '低电平复位'
  if(t===17)return '首次到期'
  if(t===22)return '清除与到期同拍'
  if(t===27)return '准备阶段到期'
  return stages[phase]||'继续计数'
}

function explain(row){
  const {t,phase}=row
  if(t===0)return 'resetn=0 使定时器复位。从第 1 拍开始，先配置周期长度，再启动计数。'
  if(t===4)return 'RELOAD 收到 8。控制寄存器还没启动定时器，COUNT 仍为 0。'
  if(t===9)return 'CTRL 写入 7，低三位都是 1。启动、周期模式和中断使能同时打开。COUNT 装入 8。'
  if(t===11)return '写地址与写数据都被 AXI 桥接器接收，但 APB 还没有选中定时器。之前第 9 拍已经启动，COUNT 继续递减。'
  if(t===13)return 'APB 已选中定时器并给出写数据 5。虽然 ready=1，但 en=0，当前还只是准备阶段。'
  if(t===14)return '写 RELOAD 不会重启当前周期。原版 COUNT 正常减一，注错组却把新写入的 5 直接装入 COUNT，提前改变了当前周期。'
  if(t===15)return '桥返回本次写入的响应。上一拍已经提交，不能在响应时再写一次。'
  if(t===17)return '首次到期。第 9 拍装入 8，经过 8 拍到这里。周期模式直接把新值 5 装入 COUNT，同时置位 pending。中断已使能，所以 irq 也变为 1。'
  if(t===19||t===25)return '向偏移 0x0C 写入 1，请求清除中断挂起位。此时只是桥接器接收，清除动作要等到 APB 提交。'
  if(t===22)return '写 1 清除与新到期同时发生。这个设计先安排清零，再由到期分支置位。后一次赋值优先，pending 和 irq 都保持 1。'
  if(t===27)return 'COUNT 到期并重装。清除请求还在 APB 准备阶段，en=0，没有提交。观察下一拍。'
  if(t===28)return '这拍才提交清除，COUNT 从 5 减到 4，本拍没有新的到期事件。pending 和 irq 一起变为 0。'
  if(phase===0)return 'aw 和 w 表示写地址、写数据各自完成一次握手。桥先把它们保存下来，外设尚未更新。'
  if(phase===1)return '桥在上一个上升沿才保存好地址和数据。此沿根据已保存的标志选择写入，下一行会看到 APB 的准备信号。'
  if(phase===2)return 'sel=1 表示已选中外设，en=0 表示还在准备。等待进入访问阶段，不能提前修改寄存器。'
  if(phase===4)return 'b=1 表示 AXI 写响应完成握手。定时器在先前的 APB 提交沿已处理写入。'
  return '本拍没有新的写入提交，定时器继续倒数。注意 RELOAD 是重装值，COUNT 是当前计数。'
}

function busView(row){
  const v=row.obs
  const flags=names=>names.map(name=>`<span data-on="${v[name]}">${name}=${v[name]}</span>`).join('')
  const writing=v.aw==='1'||v.sel==='1'
  const addr=v.aw==='1'?v.axaddr:v.addr, value=v.aw==='1'?v.axdata:v.data
  const summary=writing?row.register+' · 写 '+parseInt(value,16)+' · 0x'+addr.toUpperCase():
    row.phase===1?'桥内已有地址和数据':row.phase===4?'写响应握手':'本拍没有写入'
  return `<div class="atSignal"><b>AXI</b>${flags(['aw','w','b'])}</div>
    <div class="atSignal"><b>APB</b>${flags(['sel','en','ready'])}</div>
    <div class="atWrite"><span>${summary}</span><b data-on="${v.commit}">commit=${v.commit}</b></div>`
}

function transition(v,key,label,hidden){
  const [before,after]=v[key]
  return `<div class="atReg" data-field="${key}" data-change="${!hidden&&before!==after}"><span>${label}</span>
    <b>${before} → ${hidden?'?':after}</b></div>`
}

function mount(host,normal,bad,{ic,esc}){
  const $=s=>host.querySelector(s)
  const latest=normal.length-1
  const diff=bad.findIndex((r,i)=>r.obs.count[1]!==normal[i].obs.count[1])
  requireTrace(diff===14)
  const seen=new Set()
  const choices=normal.map(r=>`<option value="${r.t}">第 ${r.t} 拍 · ${compactLabels[r.t]||title(r.t,r.phase)}</option>`).join('')
  const jumps=anchors.map(([n,text])=>`<button type="button" data-timer-tick="${n}" aria-label="第 ${n} 拍，${text}"><b>${n}</b>${text}</button>`).join('')
  let tick=11
  host.innerHTML=`
    <div class="atHead"><h3>${ic('Clock3',18)}定时器 · 从请求到到期</h3>
      <button type="button" id="timerDiff">${ic('Crosshair',15)}定位首错</button></div>
    <p>从第 11 拍开始，点右箭头逐拍跟踪写入。桥接收数据后，定时器何时采纳写入（commit=1）？寄存器读数按上升沿前 → 沿后排列。</p>
    <div class="atJump" role="group" aria-label="跳到关键拍">${jumps}</div>
    <div class="atNav">
      <button type="button" id="timerPrev" class="sub" aria-label="上一拍">${ic('ChevronLeft',16)}<span>上一拍</span></button>
      <select id="timerScene" aria-label="选择实测拍号">${choices}</select>
      <button type="button" id="timerNext" class="sub" aria-label="下一拍"><span>下一拍</span>${ic('ChevronRight',16)}</button>
    </div>
    <div id="timerBus"></div>
    <div id="timerRegs"></div>
    <div id="timerAsk"></div>
    <div id="timerCompare"></div>
    <div id="timerResult" aria-live="polite"></div>
    <details id="timerLog"><summary>核对本拍原始日志</summary><div class="atRaw"></div>
      <p>aw、w、b 分别指写地址、写数据、写响应完成握手。sel、en、ready 对应 APB 的选中、使能、就绪。这里的写入没有错误响应。</p>
      <p>总线按上升沿采样，箭头右侧在沿后 1 ns 读取。run 指运行状态，pending 指中断挂起位，irq 是中断引脚。本页只回放这一组固定请求。</p>
    </details>`
  function render(){
    const row=normal[tick], f=bad[tick], v=row.obs
    const quiz=tests[tick]
    const masked=!!quiz&&!seen.has(tick)
    host.dataset.tick=String(tick)
    host.dataset.phase=title(tick,row.phase)
    host.dataset.fault=!f?'stopped':masked&&tick===diff?'hidden':tick===diff?'mismatch':'matching'
    host.dataset.predict=masked?'open':quiz?'revealed':'none'
    for(const b of host.querySelectorAll('[data-timer-tick]')){
      if(+b.dataset.timerTick===tick)b.setAttribute('aria-current','step')
      else b.removeAttribute('aria-current')
    }
    $('#timerPrev').disabled=tick===0
    $('#timerNext').disabled=tick===latest
    $('#timerScene').value=String(tick)
    $('#timerBus').innerHTML=busView(row)
    const hide=key=>masked&&(key===quiz.key||key==='irq'&&quiz.key==='pending')
    $('#timerRegs').innerHTML=`<div class="atMain">
      ${transition(v,'reload','RELOAD · 重装值',false)}${transition(v,'count','COUNT · 当前值',hide('count'))}</div>
      <div class="atFlags">${transition(v,'run','运行 run',false)}${transition(v,'pending','挂起 pending',hide('pending'))}${transition(v,'irq','中断 irq',hide('irq'))}</div>`
    $('#timerAsk').hidden=!masked
    $('#timerAsk').innerHTML=masked?`<h4>先预测 · 第 ${tick} 拍</h4><p>${quiz.q}</p>
      <div class="atOptions">${quiz.choices.map(value=>`<button type="button" data-timer-answer="${value}" class="sub">${value}</button>`).join('')}
      <button type="button" id="timerReveal">看实测</button></div>
      <p id="timerHint" role="status"></p>`:''
    $('#timerCompare').hidden=masked||tick!==diff
    $('#timerCompare').innerHTML=masked||tick!==diff?'':`
      <div><span>原版 COUNT</span><b>${v.count.join(' → ')}</b></div>
      <div><span>注错 COUNT</span><b>${f.obs.count.join(' → ')}</b></div>`
    $('#timerResult').hidden=masked
    $('#timerResult').innerHTML=masked?'':`<div class="atResultHead"><strong>${tick===diff?'首错在 COUNT，两组 RELOAD 都为 5':title(tick,row.phase)}</strong>
      ${quiz?'<button type="button" id="timerRetry">再预测</button>':''}</div>
      <p>${explain(row)}</p>${f?'':'<small>注错仿真止于第 14 拍，当前仅有原版记录。</small>'}`
    $('#timerLog').hidden=masked
    const raw=(label,line,src)=>`<div><b>${label} 第 ${line} 行</b><code>${esc(src)}</code></div>`
    $('.atRaw').innerHTML=masked?'':raw('apbtimer.log',row.line,row.raw)+(f?raw('apbtimer.fault.log',f.line,f.raw):'')+
      (f?.fatal?raw('apbtimer.fault.log',f.line+1,f.fatal):'')
  }
  function seek(n){
    tick=Math.min(latest,Math.max(0,n))
    render()
  }
  function reveal(correct){
    seen.add(tick)
    render()
    if(correct)$('#timerResult strong').prepend('答对了 · ')
    $('#timerRetry').focus({preventScroll:true})
  }
  $('#timerScene').addEventListener('change',e=>seek(+e.target.value))
  host.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b||b.disabled||!host.contains(b))return
    if(b.dataset.timerTick)seek(+b.dataset.timerTick)
    else if(b.id==='timerPrev')seek(tick-1)
    else if(b.id==='timerNext')seek(tick+1)
    else if(b.id==='timerDiff'){seen.add(diff);seek(diff)}
    else if(b.id==='timerRetry'){
      seen.delete(tick)
      render()
      $('[data-timer-answer]').focus({preventScroll:true})
    }
    else if(b.id==='timerReveal')reveal(false)
    else if(b.dataset.timerAnswer){
      const quiz=tests[tick]
      if(b.dataset.timerAnswer===normal[tick].obs[quiz.key][1])reveal(true)
      else{
        for(const choice of host.querySelectorAll('[data-timer-answer]'))choice.setAttribute('aria-pressed',String(choice===b))
        $('#timerHint').textContent='再想一想。'+quiz.hint
      }
    }
  })
  render()
  host.dataset.state='ready'
}

export function timerWidget(project,{text,esc,ic}){
  if(project?.id!=='apbtimer')return ''
  const token=++instance
  requestAnimationFrame(async()=>{
    const host=document.querySelector(`#timerLab[data-instance="${token}"]`)
    if(!host)return
    try{
      const keys=project.files?.filter(x=>x.path==='logs/apbtimer.fault.log')
      requireTrace(project.logKey&&keys?.length===1&&keys[0].key)
      const [a,b]=await Promise.all([text(project.logKey),text(keys[0].key)])
      if(host.isConnected)mount(host,readTrace(a,false),readTrace(b,true),{ic,esc})
    }catch{
      if(!host.isConnected)return
      host.dataset.state='error'
      host.innerHTML='<p role="alert">定时器记录核对失败，已停止回放。请检查两份日志中的 TRACE 行、结束位置和首错。</p>'
    }
  })
  return `<section id="timerLab" data-state="loading" data-instance="${token}" aria-label="APB 定时器逐拍预测与日志核对">正在核对两组计时记录…</section>`
}
