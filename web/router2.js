// The stored timeline uses rightmost bit 0. Each output stores one packet.
// Never infer a completed transfer from the last, pre-edge failure sample.
const lastBad=4
const title=['复位','争用 O0','另一路可入','只放行 O1','检查保持','同拍换包','两路换包','两路暂停','只放行 O1','只放行 O0','送出末包','排空']
const guide={
  1:'I0 和 I1 都要去 O0。这个设计优先 I0。比较两个输入的就绪位，再预测谁能进 O0。',
  3:'两个出口里都有包，但只有一个下游就绪。看清 O0 的就绪位，再决定旧包能否换掉。',
  5:'找到 O0 沿前的旧包和打算进入 O0 的新包。数一数本拍有几次输入和输出交接。'
}
const questions={
  1:{ask:'第 2 拍，O0 应该显示哪个包？',options:['A001','B001'],answer:'A001',hint:'两路都想去 O0。看输入行，只有 ready 为 1 的包可以在上升沿进入。'},
  3:{ask:'第 4 拍，O0 应该保留哪个包？',options:['A001','B001'],answer:'A001',hint:'O0 的 ready 是 0。O1 送走一个包，能让 O0 的旧包也消失吗？'},
  5:{ask:'第 6 拍，O0 应该显示哪个包？',options:['A001','B001'],answer:'B001',hint:'先看 O0 交给下游的旧包，再看哪一个输入包在同一上升沿进入这个出口。'}
}
const notes=[
  'rst=1，同步复位。输出端即使就绪，也没有有效包可以送。第 1 拍才开始发送请求。',
  '两个输入都要去 O0。这里固定优先 I0，所以只接收 A001。I1 保持 B001，等自己的 ready 变成 1。',
  'O0 已存 A001，正在等待。O1 还是空的，即使下游没准备好，也能先接收 I0 的 A002。',
  '只有 O1 能送走 A002。O0 仍被 A001 占用，去 O0 的 B001 必须继续等。检查 O0 时只看自己的 ready。',
  '检查上一拍的承诺。O0 的 valid、来源和 A001 必须保持。O1 已经空出，可以接收 A003。',
  '上升沿交付 O0 里原来的 A001，同时接收 I1 的 B001。新包从下一行才能在 O0 看见。',
  '两路都能送走旧包，也都能在同一沿换入新包。送出的分别是 B001、A003，接收的是 A004、B002。',
  '两个出口都在等下游。对比下一拍，两个出口的包和两个未获接收的输入都应保持。',
  'O1 在上升沿交付 B002 并接收 B003。O0 仍需保持 A004，I0 也继续提供 A005。',
  'O0 交付 A004 并换入 A005。O1 等待下游接收 B003。',
  '本拍没有新包进入。两个输出一起交付各自最后的包，再走一拍检查是否排空。',
  '两个输出的 valid 都是 0，原版共接收 8 包、送出 8 包。数量相等还要逐包核对目的地、来源和内容。'
]
let instance=0
function check(ok){
  if(!ok)throw new Error('Inconsistent router timeline')
}

// Match the directed input script, including withdrawal of B001 only after
// observed acceptance. Data and destination are independent fields.
function offers(t,pending){
  const words=[
    [],['a001','b001'],['a002','b001'],[null,'b001'],['a003',pending?'b001':null],
    [null,'b001'],['a004','b002'],['a005','b003'],['a005','b003'],['a005'],[],[]
  ][t]
  return [0,1].map(i=>words[i]?{src:i,word:words[i],dest:i===0?+(t===2||t===4):+(t>=6)}:null)
}
const pair=(a,b)=>String(+!!b)+String(+!!a)
const bit=(mask,p)=>mask[1-p]==='1'
const bits=a=>pair(a[0],a[1])
const hex=s=>s.toUpperCase()
const word=p=>p?.word||'0000'

function readTrace(log,fault){
  const lines=log.replace(/\r\n/g,'\n').replace(/\n$/,'').split('\n')
  const source='https://github.com/avkcode/verilator-k8s @ cd387daa832be20d74dd8b98b861c3ede8ebf7e9'
  const mutation='Scratch only: free_out = (~out_valid) | {2{|out_ready}};'
  check(lines[0]===source && lines.includes(mutation)===fault)
  const compile='$ verilator -Wall --binary --timing --assert -j 4 --top-module timeline packet_router.sv timeline.sv'
  const cmd='$ ./obj_dir/Vtimeline'
  const command=lines.indexOf(cmd), start=command+1
  const count=fault?5:12
  const end=fault?[
    '[51] %Fatal: timeline.sv:41: Assertion failed in TOP.timeline.step.unnamedblk1: HOLD_BROKEN tick=4 out=0 expected=a001 got=b001',
    '%Error: timeline.sv:41: Verilog $stop','Aborting...','EXIT -6',
    'DETECTED router2 | HOLD_BROKEN tick=4 out=0 expected=a001 got=b001'
  ]:[
    'TIMELINE PASS ticks=12 accepted=8 delivered=8','- timeline.sv:75: Verilog $finish',
    'EXIT 0','PASS router2 | upstream 6 seeds | 3 independent probes'
  ]
  check(lines.includes(compile) && lines.indexOf(compile)<command)
  check(command>=2 && command===lines.lastIndexOf(cmd) && lines[command-2]==='EXIT 0' && lines[command-1]==='')
  check(lines.slice(start+count).join('\n')===end.join('\n'))
  check(lines.filter(s=>s.startsWith('TRACE ')).length===count)
  check(lines.filter(s=>s.includes('%Fatal: timeline.sv:')).length===+fault)
  check(lines.filter(s=>s.startsWith('TIMELINE PASS ')).length===+!fault)
  const slot=[null,null], rows=[]
  let pending=true, accepted=0, delivered=0
  for(let t=0;t<count;t++){
    const ready=['11','11','00','10','00','01','11','00','10','01','11','11'][t]
    const src=offers(t,pending)
    const send=slot.map((p,k)=>p && bit(ready,k))
    const take=[false,false], claims=[false,false]
    for(const p of src){
      if(!p)continue
      const d=p.dest
      if(claims[d] || (slot[d] && !send[d] && !(fault && ready!=='00')))continue
      claims[d]=true
      take[p.src]=true
    }
    const expected={
      tick:t,rst:+(t===0),iv:bits(src),ir:bits(take),dest:bits(src.map(p=>p?.dest)),
      i0:word(src[0]),i1:word(src[1]),ov:bits(slot),or:ready,src:bits(slot.map(p=>p?.src)),
      o0:word(slot[0]),o1:word(slot[1]),take:bits(take),send:bits(send)
    }
    const raw=lines[start+t]
    check(raw==='TRACE '+Object.entries(expected).map(([k,v])=>k+'='+v).join(' '))
    const obs=Object.fromEntries(raw.split(' ').slice(1).map(s=>s.split('=')))
    const stopped=fault && t===lastBad
    if(!stopped){
      for(let d=0;d<2;d++)if(send[d]){slot[d]=null;delivered++}
      for(const p of src)if(p && take[p.src]){slot[p.dest]=p;accepted++}
      if(t===3)pending=!bit(obs.take,1)
    }
    rows.push({t,raw,line:start+t+1,obs,stopped,accepted,delivered,fatal:stopped?lines[start+t+1]:null})
  }
  if(!fault)check(accepted===8 && delivered===8 && slot.every(p=>!p))
  return rows
}

function lane(row,input,n){
  const v=row.obs
  const port=(input?'I':'O')+n
  const valid=bit(input?v.iv:v.ov,n),ready=bit(input?v.ir:v.or,n)
  const data=valid?hex(v[(input?'i':'o')+n]):'—'
  const route=valid?(input?'去 O'+(+bit(v.dest,n)):'从 I'+(+bit(v.src,n))):''
  const action=!valid?'空':row.stopped?'已停止':ready?(input?'接收':'送出'):(input?'等待':'保持')
  const kind=!valid?'empty':row.stopped?'halt':ready?'flow':'wait'
  return '<div data-port="'+port+'" data-action="'+kind+'" class="rtLane">'+
    '<strong>'+port+'</strong><span class="rtData"><b>'+data+'</b><small>'+route+'</small></span>'+
    '<span class="rtBit">'+(+valid)+'</span><span class="rtBit">'+(+ready)+'</span><b class="rtAction">'+action+'</b></div>'
}
function compare(n,b,t){
  if(!b)return '注错组止于第 4 拍上升沿前。此处只有原版记录。'
  if(t<3)return '两组本拍的总线记录相同。'
  const cell=(label,v)=>'<div><small>'+label+'</small><b>'+v+'</b></div>'
  const view=x=>t===3?'ir='+x.ir+' · take='+x.take:'O0 ← I'+(+bit(x.src,0))+' · '+hex(x.o0)
  const explain=t===3?
    'I1 的 ready 首次不同。注错把 O1 就绪误当成 O0 也就绪，提前接收 B001。此时 O0 仍显示 A001。':
    'O0 的来源和数据一起改变。保持检查报 HOLD_BROKEN。故障组 I1 在上一拍已被接收，所以撤下 B001，本拍 iv=01。'
  return '<div class="rtPair">'+cell('原版',view(n.obs))+cell('注错',view(b.obs))+'</div><p>'+explain+'</p>'
}
function mount(host,normal,bad,{ic,esc}){
  const diff=bad.findIndex((row,i)=>row.raw!==normal[i].raw)
  check(diff===3 && bad[lastBad].fatal)
  const $=s=>host.querySelector(s)
  const label=(id,caption)=>'<button type="button" id="'+id+'">'+caption+'</button>'
  const options=title.map((s,i)=>'<option value="'+i+'">第 '+i+' 拍 · '+s+'</option>').join('')
  const jumps=[[1,'争用'],[3,'分歧'],[4,'报错'],[5,'换包'],[11,'排空']].map(([n,s])=>
    '<button type="button" data-router-tick="'+n+'"><b>'+n+'</b>'+s+'</button>').join('')
  let t=1,fault=false
  const answered=new Set()
  host.innerHTML='<div class="rtHead"><h3>'+ic('Route',18)+'两路包，谁要等？</h3>'+
    '<div>'+label('routerDiff','首处差异')+label('routerFail','定位报错')+'</div></div>'+
    '<p>I 表示输入，O 表示输出，每个出口只存一个包。有效和就绪都为 1 才能在上升沿交接。点右箭头，看 B001 何时进入 O0。</p>'+
    '<div class="rtJump" role="group" aria-label="关键拍号">'+jumps+'</div>'+
    '<div class="rtNav"><button type="button" id="routerPrev" class="sub" aria-label="上一拍">'+ic('ChevronLeft',17)+'</button>'+
    '<select id="routerScene" aria-label="选择实测拍号">'+options+'</select>'+
    '<button type="button" id="routerNext" class="sub" aria-label="下一拍">'+ic('ChevronRight',17)+'</button></div>'+
    '<div class="rtModes" role="group" aria-label="选择记录">'+label('routerNormal','原版')+label('routerFault','注错')+'</div>'+
    '<p id="routerHalt" role="status" hidden></p>'+
    '<div id="routerPorts"></div><div id="routerTotals"></div>'+
    '<div id="routerRead" aria-live="polite"></div><div id="routerCompare"></div><div id="routerAsk"></div>'+
    '<details id="routerLog"><summary>核对本拍日志与行号</summary>'+
    '<p>两位数左边是 1 号口，右边是 0 号口。例如 or=10 表示只有 O1 就绪。I 表示输入，O 表示输出。无效包的 0000 是占位，图中用 — 表示。</p>'+
    '<p>iv、ir、dest 表示各输入的有效、就绪、目的地。ov、or、src 表示各输出的有效、就绪、来源。take 和 send 分别按位计算输入与输出的 valid &amp; ready。</p>'+
    '<div class="rtRaw"></div></details>'
  function render(){
    const n=normal[t], b=bad[t]
    const row=fault?b:n
    const settled=row.stopped?t-1:t
    const q=!fault && questions[t]
    host.dataset.tick=String(t)
    host.dataset.mode=fault?'fault':'normal'
    host.dataset.event=t<diff?'match':t===diff?'difference':t===lastBad?'fatal':'normal-only'
    host.dataset.predict=q?(answered.has(t)?'revealed':'open'):'none'
    $('#routerPrev').disabled=t===0
    $('#routerNext').disabled=row.stopped || t===normal.length-1
    $('#routerScene').value=String(t)
    $('#routerNormal').setAttribute('aria-pressed',String(!fault))
    $('#routerFault').setAttribute('aria-pressed',String(fault))
    $('#routerFault').disabled=!b
    for(const c of host.querySelectorAll('[data-router-tick]')){
      if(+c.dataset.routerTick===t)c.setAttribute('aria-current','step')
      else c.removeAttribute('aria-current')
    }
    $('#routerHalt').hidden=!row.stopped
    $('#routerHalt').textContent=row.stopped?'沿前报错，尚未到第 4 拍上升沿。take=01 只是一组信号，不能算接收。切回原版继续。':''
    $('#routerPorts').innerHTML='<div class="rtCols"><span>端口</span><span>包与路线</span><span>有效</span><span>就绪</span><span>动作</span></div>'+
      [true,false].map(input=>'<div class="rtRows">'+lane(row,input,0)+lane(row,input,1)+'</div>').join('')
    $('#routerTotals').textContent='截至第 '+settled+' 拍沿后，接收 '+row.accepted+' 包，送出 '+row.delivered+' 包。'
    $('#routerRead').innerHTML='<b>'+(fault?'注错':'原版')+' · 第 '+t+' 拍</b><p>'+
      (fault&&t===diff?'I1 本该继续等，却收到 ready=1。下一拍对照 O0，确认旧包是否被覆盖。':
       row.stopped?'O0 仍在被阻塞，A001 却被 B001 替换。检查器在这一行停止，后面没有注错采样。':
       q&&!answered.has(t)?guide[t]:notes[t])+'</p>'
    $('#routerCompare').innerHTML=compare(n,b,t)
    $('#routerAsk').hidden=!q
    $('#routerAsk').innerHTML=!q?'':answered.has(t)?
      '<b>预测正确 · '+q.answer+'</b><div class="rtOptions">'+label('routerInspect','核对第 '+(t+1)+' 拍')+label('routerRetry','再预测')+'</div>':
      '<b>预测下一拍</b><p>'+q.ask+'</p><div class="rtOptions">'+q.options.map(x=>'<button type="button" data-router-answer="'+x+'">'+x+'</button>').join('')+'</div><p role="status" id="routerHint"></p>'
    const raw=(file,line,s)=>'<div><b>'+file+' 第 '+line+' 行</b><code>'+esc(s)+'</code></div>'
    $('.rtRaw').innerHTML=raw('router2.log',n.line,n.raw)+(b?raw('router2.fault.log',b.line,b.raw):'')+
      (b?.fatal?raw('router2.fault.log',b.line+1,b.fatal):'')
  }
  function seek(k,mode=fault){
    t=k
    fault=mode&&t<=lastBad
    render()
  }
  $('#routerScene').addEventListener('change',e=>seek(+e.target.value))
  host.addEventListener('click',e=>{
    const btn=e.target.closest('button')
    if(!btn || btn.disabled || !host.contains(btn))return
    const id=btn.id
    if(btn.dataset.routerTick)seek(+btn.dataset.routerTick)
    else if(id==='routerPrev')seek(t-1)
    else if(id==='routerNext'||id==='routerInspect')seek(t+1)
    else if(id==='routerDiff')seek(diff,true)
    else if(id==='routerFail')seek(lastBad,true)
    else if(id==='routerNormal'||id==='routerFault')seek(t,id==='routerFault')
    else if(id==='routerRetry'){
      answered.delete(t)
      render()
      $('[data-router-answer]').focus({preventScroll:true})
    }else if(btn.dataset.routerAnswer){
      if(btn.dataset.routerAnswer===questions[t].answer){
        answered.add(t)
        render()
        $('#routerInspect').focus({preventScroll:true})
      }else{
        $('#routerHint').textContent='再试一次。'+questions[t].hint
        btn.setAttribute('aria-pressed','true')
      }
    }
  })
  render()
  host.dataset.state='ready'
}
export function routerWidget(project,{text,esc,ic}){
  if(project?.id!=='router2')return ''
  const id=++instance
  requestAnimationFrame(async()=>{
    const host=document.querySelector('#routerLab[data-instance="'+id+'"]')
    if(!host)return
    try{
      const found=project.files?.filter(f=>f.path==='logs/router2.fault.log')
      check(project.logKey&&found?.length===1&&found[0].key)
      const [good,bad]=await Promise.all([text(project.logKey),text(found[0].key)])
      if(host.isConnected)mount(host,readTrace(good,false),readTrace(bad,true),{ic,esc})
    }catch{
      if(!host.isConnected)return
      host.dataset.state='error'
      host.innerHTML='<p role="alert">路由器记录核对失败，已停止回放。请核对两份日志的拍号、握手、包内容与停止位置。</p>'
    }
  })
  return '<section id="routerLab" data-state="loading" data-instance="'+id+'" aria-label="双路包路由器逐拍回放">正在核对两组路由器记录…</section>'
}
