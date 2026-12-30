// Display measured rows only. Confirm the timing against a half-bit queue
// inferred from the send schedule, including the deliberately miswired enable.
const source='https://github.com/vishrutsharma777/manchester-encoding @ 303153ed639a060edf928f36cc238112378adfd7'
const mutation='Temporary RTL: decoder enable en_d -> en, sha256=5e5b0693706bce3bb713dd25a69c629b5c4ea56641663ba3878c9bccd06b2289'
const reason='VALID_MISMATCH tick=5 expected=0 actual=1 illegal_pair=1'
const compile='$ iverilog -g2012 -Wall -s timeline -o timeline.vvp rtl/manchester_enc.v rtl/manchester_dec.v rtl/prbs_gen.v rtl/prbs_check.v rtl/link_top.v timeline.sv'
const endings=[
  ['TIMELINE PASS ticks=30 sent=12 received=12 checked=3','timeline.sv:36: $finish called at 306000 (1ps)',
    'EXIT 0','PASS manchester | 5 upstream rates | 4096-bit check | 4 independent probes'],
  ['FATAL: timeline.sv:25: '+reason,'       Time: 66000  Scope: timeline','EXIT 1','DETECTED manchester | '+reason]
]
const split=text=>text.replace(/\r\n/g,'\n').replace(/\n$/,'').split('\n')
let serial=0
function check(ok){
  if(!ok)throw new Error('Manchester evidence mismatch')
}

function readLog(log,bug){
  const lines=split(log)
  const at=lines.indexOf(compile)
  check(lines[0]===source && at>4 && at===lines.lastIndexOf(compile))
  check(/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}\+00:00$/.test(lines[1]) && Number.isFinite(Date.parse(lines[1])))
  check(lines[2]==='Icarus Verilog version 12.0 (stable) ()' && lines[3]==='Icarus Verilog runtime version 12.0 (stable) ()')
  check(lines[at-1]==='' && lines[at+1]==='EXIT 0' && lines[at+2]==='' && lines[at+3]==='$ vvp -N timeline.vvp')
  if(bug)check(at===6 && lines[4]===mutation)
  else{
    check(!lines.slice(0,at).some(l=>/^(?:TRACE |AFTER |Temporary RTL|FATAL|FAIL|EXIT [^0])/.test(l)))
    for(const [key,n] of [
      ['$ python3 scripts/run_all.py',1],['$ make all',1],['$ node demo/check_model.js',2],['ALL MODEL CHECKS PASSED',2],
      ['PAIRS PASS rows=32 changed=16 illegal=16',1],
      ['VERIFIED pairs.txt bytes=608 sha256=866dd51079ed96fa94f57a5208df0e7ccdcb46e6049c1da3d7fd0d8223dff3b8',1],
      ['STALLS PASS masks=4096 clocks=61440 halves=26624 delivered=13312',1],
      ['SWEEP PASS rows=3241 words=129640 changed=3200 illegal=6320',1]
    ])check(lines.filter(l=>l===key).length===n)
  }
  let cursor=at+4
  function read(label,want){
    const raw=lines[cursor++]
    check(raw===label+' '+Object.entries(want).map(([k,v])=>k+'='+v).join(' '))
    return {raw,line:cursor,...Object.fromEntries(raw.split(' ').slice(1).map(field=>{
      const [name,value]=field.split('=')
      return [name,Number(value)]
    }))}
  }
  const data=[...'000010001100'].flatMap(bit=>[+bit,1-bit])
  const frames=[]
  let delayed=0,wire=0,pending='',sent=0,accepted=0,valid=0,bit=0,viol=0,illegal=0
  for(let tick=0;tick<(bug?6:30);tick++){
    const en=+(tick===2 || tick>=5 && tick<=27)
    const dec=bug?en:delayed
    const pre=read('TRACE',{tick,rst_n:+(tick>0),en,delayed,dec,wire,slot:pending.length})
    accepted+=valid
    illegal+=viol
    if(dec)pending+=pre.wire
    const pair=pending
    valid=+(pair.length===2)
    viol=+(valid && pair[0]===pair[1])
    if(valid){
      bit=+pair[0]
      pending=''
    }
    if(en)wire=data[sent++]
    delayed=en
    const post=read('AFTER',{tick,tx:wire,next_slot:pending.length,valid,bit,viol,sent:Math.ceil(sent/2),
      locked:+(accepted>=9),checked:Math.max(0,accepted-9),errors:0,illegal})
    frames.push({pre,post,pair})
  }
  check(lines.slice(cursor).join('\n')===endings[+bug].join('\n'))
  return frames
}

function readPairs(text){
  const rows=split(text)
  check(rows.length===32)
  return rows.map((raw,i)=>{
    const bit=i>>4, pause=(i>>2)&3, first=(i>>1)&1, second=i&1
    const tx=''+bit+(1-bit), rx=''+(bit^first)+((1-bit)^second)
    check(raw===[bit,pause,''+first+second,tx,rx,rx[0],+(rx[0]===rx[1]),2+pause].join(' '))
    const [value,gap,mask,sent,got,data,viol,tick]=raw.split(' ')
    return {value,gap,mask,sent,got,data,viol,tick,raw}
  })
}

function explain(t,bug,frame){
  if(t===0)return '复位中。两个电平组成一位数据。先看第 2 拍，发送寄存器刚开始工作时，接收器能取走新值吗？'
  if(t===1)return '复位解除，两端都在等待。线上虽然是 0，接收器还没得到取样许可。'
  if(t===2)return bug?'接收端 dec=1，提前把初始的 0 收作第一半位。这里的旧值和新值恰好相等，只比较电平会漏掉偏差。':
    '发送器在沿后放出第一半位 0。接收端 dec=0，等下一拍再取，避免误收线上原来的值。'
  if(t===3)return bug?'上一拍发送了第一半位，接收端却因 dec=0 漏收了它。暂存的是之前误收的 0。':
    '发送暂停，接收仍然有效。延迟的使能让接收器正好取到上一拍放出的 0。'
  if(t===4)return '发送和接收都暂停。保留第一半位，等待第二次有效采样。'
  if(t===5)return bug?'接收器又取了旧线值 0，配成 00，提前报告 valid=1、viol=1。累计违规要再过一个沿才会更新。故障仿真在此停止。':
    '发送恢复。沿上仍是 0，沿后才写出第二半位 1。接收器要等到第 6 拍再拿走它。'
  if(t===6)return '收齐 01，交付数据 0。valid=1 表明本拍结果有效。下一拍检查器才读取这份结果。'
  if(t===22)return '第 9 位结果已经有效。检查器要再等一个沿才收齐这 9 位历史。'
  if(t===23)return '检查器收齐 9 位，建立序列历史，locked 变成 1。从下一份结果开始检查。'
  if(t===24)return '第 10 位结果到达。下一拍才会计入 checked。'
  if(t===25)return '检查器读到上一拍的有效结果，第一次比较完成。'
  if(t===27)return '最后一个半位已写到线上。发送完毕后还需要留出接收、比较的时间。'
  if(t===28)return '发送结束，接收端仍取最后一个半位。第 12 位数据在此交付。'
  if(t===29)return '最后一次比较已经完成。12 位中，前 9 位建立历史，后 3 位参与比较。'
  return frame.post.valid?'两次有效接收组成 '+frame.pair+'。第一半位决定数据，两个电平不同，编码有效。':
    '接收器存下第一半位，等到第二半位到达才会拉高 valid。'
}

const button=(id,text)=>'<button type="button" id="manchester'+id+'">'+text+'</button>'
const select=(id,label,n)=>'<label>'+label+'<select id="manchester'+id+'">'+
  Array.from({length:n},(_,i)=>'<option>'+i+'</option>').join('')+'</select></label>'

function setupMatrix(root,rows){
  const $=s=>root.querySelector(s)
  const table=$('#manchesterMatrix')
  const a=$('#manchesterBit'),b=$('#manchesterPause')
  let mask=0
  const pulse=value=>{
    const y=[32,8]
    return '<svg viewBox="0 0 138 40" fill="none" aria-hidden="true">'+
      '<path d="M69 0V40" stroke="currentColor" stroke-opacity=".45" stroke-dasharray="3 3"/>'+
      '<path d="M5 '+y[value[0]]+'H69V'+y[value[1]]+'H133" stroke="currentColor" stroke-width="3"/>'+
      '</svg><b>'+value+'</b>'
  }
  function render(){
    const i=16*Number(a.value)+4*Number(b.value)+mask
    const r=rows[i],wrong=r.data!==r.value
    table.dataset.row=String(i+1)
    for(const id of [0,1])$('#manchesterFlip'+id).setAttribute('aria-pressed',String(r.mask[id]==='1'))
    $('#manchesterTapes').innerHTML='<div><span>发出</span>'+pulse(r.sent)+'</div><div><span>收到</span>'+pulse(r.got)+'</div>'
    $('#manchesterLookup').innerHTML='<b>第 '+r.tick+' 拍交付 '+r.data+'</b><b data-error="'+wrong+'">'+
      (wrong?'数据改变':'数据相同')+'</b><b data-error="'+r.viol+'">编码违规 '+r.viol+'</b>'
    $('#manchesterNote').textContent=[
      '两个半位不同，第一半位就是原来的数据。',
      '只翻第二半位。两半位相同，编码违规，恢复数据仍正确。',
      '只翻第一半位。数据随之改变，两个半位又变得相同，编码违规。',
      '两半位一起翻转，结果仍是合法符号，数据却改变了。还要独立比较数据。'
    ][mask]
    $('#manchesterRow').textContent='pairs.txt · 第 '+(i+1)+' 行　'+r.raw
  }
  a.addEventListener('change',render)
  b.addEventListener('change',render)
  for(const id of [0,1])$('#manchesterFlip'+id).addEventListener('click',()=>{
    mask^=(2>>id)
    render()
  })
  $('#manchesterReset').addEventListener('click',()=>{
    mask=0
    a.value=b.value='0'
    render()
  })
  render()
}

function mount(root,normal,fault,rows,{ic,esc}){
  const $=s=>root.querySelector(s)
  const first=fault.findIndex((r,i)=>r.pre.raw!==normal[i].pre.raw)
  check(first===2)
  let tick=0,bug=false
  root.innerHTML=`
    <div class="mcHeader"><h3>${ic('Activity',20)} 曼彻斯特链路</h3><span>实测 · 每拍一个上升沿</span></div>
    <p>先看沿上接收的旧线值，再看沿后写出的新值。发送 0 用 01，发送 1 用 10。</p>
    <div class="mcModes">${button('Normal','原版 · 30 拍')}${button('Fault','注错 · 6 拍')}
      ${button('Diff','首次偏差')}${button('Fail','首次报错')}</div>
    <div class="mcNav">${button('Prev',ic('ChevronLeft',16)+'上一拍')}
      <strong id="manchesterTick" role="status"></strong>${button('Next','下一拍'+ic('ChevronRight',16))}</div>
    <input type="range" min="0" step="1" max="29" value="0" id="manchesterRange" aria-label="选择上升沿拍号">
    <div class="mcStops"></div>
    <div class="mcPipe">
      <div><span>沿上 · 旧线值</span><b id="manchesterWire"></b><small id="manchesterGate"></small></div>
      <div><span>接收配对</span><b id="manchesterPair"></b><small id="manchesterSlot"></small></div>
      <div><span>沿后 · 新线值</span><b id="manchesterTx"></b><small id="manchesterEnable"></small></div>
    </div>
    <div id="manchesterOutput"></div>
    <div id="manchesterCompare"></div>
    <p id="manchesterExplain" aria-live="polite"></p>
    <div id="manchesterHalt" hidden></div>
    <details id="manchesterLog"><summary>核对这一拍的日志与行号</summary>
      <p>TRACE 读取沿上旧值，AFTER 等待 1 ns 后读取更新值。slot 为 0 等待第一半位，为 1 等待第二半位。dec 为接收端实际使能。</p>
      <div class="mcRaw"></div></details>
    <div id="manchesterMatrix">
      <div class="mcHeader"><h4>符号实验 · 32 组实测</h4>${button('Reset','恢复初始')}</div>
      <p>点击选择翻转位置，比较两次有效采样。这里的拍号单独计时，波形只画两个电平，省略中间停顿。</p>
      <div class="mcPick">${select('Bit','原始位',2)}${select('Pause','暂停拍数',4)}
        ${button('Flip0','翻第一半位')}${button('Flip1','翻第二半位')}</div>
      <div id="manchesterTapes"></div>
      <div id="manchesterLookup" aria-live="polite"></div>
      <p id="manchesterNote"></p>
      <details><summary>查看对应实测行</summary>
        <p>从左至右为原始位、暂停拍数、翻转掩码、发送符号、接收符号、恢复数据、编码违规和交付拍。掩码 10 表示只翻第一半位。</p>
        <code id="manchesterRow"></code></details>
    </div>`
  setupMatrix(root,rows)
  function draw(){
    const stream=bug?fault:normal
    const max=stream.length-1
    tick=Math.min(max,Math.max(0,tick))
    const frame=stream[tick],{pre,post,pair}=frame
    const stopped=bug && tick===max
    const differs=pre.dec!==pre.delayed
    root.dataset.mode=bug?'fault':'normal'
    root.dataset.tick=String(tick)
    $('#manchesterNormal').setAttribute('aria-pressed',String(!bug))
    $('#manchesterFault').setAttribute('aria-pressed',String(bug))
    $('#manchesterPrev').disabled=tick===0
    $('#manchesterNext').disabled=tick===max
    $('#manchesterRange').max=String(max)
    $('#manchesterRange').value=String(tick)
    $('#manchesterTick').textContent='第 '+tick+' 拍'
    const stops=$('.mcStops')
    if(stops.dataset.mode!==root.dataset.mode){
      const links=bug?[[0,'复位'],[2,'多收'],[3,'漏收'],[5,'报错']]:
        [[0,'复位'],[2,'首发'],[3,'暂停'],[5,'恢复'],[6,'交付'],[23,'锁定'],[28,'末位'],[29,'排空']]
      stops.innerHTML=links.map(([k,title])=>'<button type="button" data-mc-tick="'+k+'">'+k+' '+title+'</button>').join('')
      stops.dataset.mode=root.dataset.mode
    }
    stops.querySelectorAll('button').forEach(b=>b.setAttribute('aria-current',+b.dataset.mcTick===tick?'step':'false'))
    $('#manchesterWire').textContent=pre.wire
    $('#manchesterGate').textContent='dec='+pre.dec+(pre.dec?' 采样':' 不取')
    $('#manchesterGate').dataset.error=String(differs)
    $('#manchesterPair').innerHTML=[0,1].map(k=>'<i data-filled="'+(pair[k]!=null)+'">'+(pair[k]??'·')+'</i>').join('')
    $('#manchesterSlot').textContent=pair.length===2?'本拍收齐':pair.length?'等第二半位':'等第一半位'
    $('#manchesterTx').textContent=post.tx
    $('#manchesterEnable').textContent='en='+pre.en+(pre.en?' 写入':' 保持')
    $('#manchesterOutput').innerHTML='<b>valid='+post.valid+(post.valid?' · 交付 '+post.bit:' · 未交付')+'</b>'+
      '<span data-error="'+post.viol+'">违规 '+post.viol+'</span><span>已比较 '+post.checked+'</span><span>锁定 '+post.locked+'</span>'
    const compare=(r,title)=>'<div><b>'+title+'</b><span>dec='+r.pre.dec+'</span><span>valid='+r.post.valid+'</span></div>'
    $('#manchesterCompare').innerHTML=tick>=first && tick<fault.length?
      compare(normal[tick],'原版')+compare(fault[tick],'注错'):''
    $('#manchesterExplain').textContent=explain(tick,bug,frame)
    $('#manchesterHalt').hidden=!stopped
    $('#manchesterHalt').textContent=stopped?reason:''
    $('.mcRaw').innerHTML=[normal,fault].map((r,i)=>{
      const a=r[tick]
      if(!a)return '<p>注错日志到第 5 拍为止。</p>'
      return '<b>manchester'+(i?'.fault':'')+'.log</b>'+[a.pre,a.post].map(
        l=>'<code>'+l.line+'　'+esc(l.raw)+'</code>').join('')
    }).join('')
  }
  root.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b || b.disabled || b.closest('#manchesterMatrix'))return
    if(b.dataset.mcTick!=null)tick=+b.dataset.mcTick
    else if(b.id==='manchesterPrev')tick--
    else if(b.id==='manchesterNext')tick++
    else if(b.id==='manchesterDiff'){bug=true;tick=first}
    else if(b.id==='manchesterFail'){bug=true;tick=fault.length-1}
    else if(b.id==='manchesterFault' || b.id==='manchesterNormal')bug=b.id==='manchesterFault'
    draw()
  })
  $('#manchesterRange').addEventListener('input',e=>{tick=+e.target.value;draw()})
  draw()
  root.dataset.state='ready'
}

export function manchesterWidget(project,{text,ic,esc}){
  if(project?.id!=='manchester')return ''
  const id=++serial
  requestAnimationFrame(async()=>{
    const root=document.querySelector('#manchesterLab[data-instance="'+id+'"]')
    if(!root)return
    try{
      const key=path=>{
        const list=project.files?.filter(v=>v.path===path)
        check(list?.length===1 && list[0].key)
        return list[0].key
      }
      check(project.logKey)
      const paths=[project.logKey,key('logs/manchester.fault.log'),key('logs/pairs.txt')]
      const [a,b,c]=await Promise.all(paths.map(k=>text(k)))
      if(root.isConnected)mount(root,readLog(a,false),readLog(b,true),readPairs(c),{ic,esc})
    }catch{
      if(!root.isConnected)return
      root.dataset.state='error'
      root.innerHTML='<p role="alert">链路证据核对失败，已停止回放。请检查两份日志和 32 组符号记录。</p>'
    }
  })
  return '<section id="manchesterLab" data-state="loading" data-instance="'+id+'" aria-label="曼彻斯特编码与接收回放">正在核对两份日志和符号记录…</section>'
}
