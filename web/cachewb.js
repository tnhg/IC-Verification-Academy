// Cache writeback lab. Check the exact measured CPU requests, responses and
// burst handshakes independently of the RTL. Never extrapolate a failed run.
const revision='https://github.com/tcheol/cache-controller @ 3d34592fa1ee771b68270c36dc8f1c8941d91d8d'
const mutation='Temporary RTL: writeback victim_tag -> req_tag, sha256=f227168024f8ee3fe6608bb9254ff5b7e3c4aa176a3c8f656f16ebafa00901e2'
const reason='WRITEBACK_ADDRESS tick=17 expected=00000010 actual=00000030 data=11ad33ef'
const compile='$ iverilog -g2012 -Wall -DCACHE_ASSERT -s probe -Pprobe.WAYS=1 -Pprobe.SETS=2 -Pprobe.WORDS=4 -o probe.vvp rtl/cache_controller.v probe.sv'
const cmd='$ vvp -N probe.vvp +mode=2 +count=40'
const tail='PASS cachewb | 4 upstream configurations | 12 geometry probes | 16 byte masks'
const finish=['PROBE PASS ticks=40 hits=1 misses=3 wb=1 beats=16 waits=8','probe.sv:90: $finish called at 406000 (1ps)','EXIT 0']
const fatal=['FATAL: probe.sv:76: '+reason,'       Time: 186000  Scope: probe','EXIT 1',
  'FAULT WRITE 00000030 11ad33ef','DETECTED cachewb | '+reason]
const parts=text=>text.replace(/\r\n/g,'\n').replace(/\n$/,'').split('\n')
const addresses={1:'10',11:'10',13:'30',30:'10'}
const old='11223344',other='55667788',input='deadbeef',merged='11ad33ef',zero='00000000'
const returns={10:zero,12:merged,29:other,38:merged}
const bursts=[
  {start:4,acks:[5,6,8,9],base:'10'},
  {start:15,acks:[17,18,20,21],base:'10',write:true},
  {start:23,acks:[24,25,27,28],base:'30'},
  {start:33,acks:[34,35,36,37],base:'10'}
]
let serial=0
function check(ok){
  if(!ok)throw new Error('Unexpected cache observation')
}

function masks(text){
  const rows=parts(text)
  check(rows.length===16)
  return rows.map((raw,i)=>{
    const mask=i.toString(2).padStart(4,'0')
    const cpu=[...mask].map((bit,j)=>(bit==='1'?input:old).slice(2*j,2*j+2)).join('')
    check(raw===[mask,old,input,cpu,cpu,other].join(' '))
    const [bits,prev,next,read,a,b]=raw.toUpperCase().split(' ')
    return {bits,prev,next,read,a,b,raw}
  })
}

function parse(text,bug,rows){
  const lines=parts(text)
  const at=lines.indexOf(cmd),build=lines.indexOf(compile)
  check(lines[0]===revision && Number.isFinite(Date.parse(lines[1])) && lines[1].endsWith('+00:00'))
  check(lines[2]==='Icarus Verilog version 12.0 (stable) ()' && lines[3]==='Icarus Verilog runtime version 12.0 (stable) ()')
  check(at>build && build>4 && at===lines.lastIndexOf(cmd) && build===lines.lastIndexOf(compile))
  check(lines[build+1]==="rtl/cache_controller.v:161: warning: @* is sensitive to all 4 words in array 'tag_ram'." &&
    lines[build+2]==='EXIT 0' && lines[build+3]==='')
  if(bug)check(lines[4]===mutation && lines[5]==='' && build===6 && at===10)
  else{
    check(lines.at(-1)===tail && !lines.some(l=>/^(?:FAIL|FATAL|Temporary RTL|EXIT [^0])/.test(l)))
    for(const [line,n] of [
      [' RESULT     : *** PASS ***',4],['   all 4096 test-region words match the reference model',4],
      ['$ vvp cache_tb.vvp',4],['$ vvp -N probe.vvp +mode=1 +count=40',15],
      ...finish.map(s=>[s,s==='EXIT 0'?53:16])
    ])check(lines.filter(l=>l===line).length===n)
    check(lines.filter(l=>l.startsWith('VERIFIED ways=')).length===28)
    check(lines.filter(l=>l.startsWith('MASK ')).join('\n')===rows.map(r=>'MASK '+r.raw).join('\n'))
  }
  let cursor=at+1
  function record(type,want){
    const raw=lines[cursor++]
    check(raw===type+' '+Object.entries(want).map(([k,v])=>k+'='+v).join(' '))
    return {raw,line:cursor,...Object.fromEntries(raw.split(' ').slice(1).map(f=>f.split('=')))}
  }
  const frames=[]
  let a=old,b=other
  for(let tick=0;tick<(bug?18:40);tick++){
    const addr=addresses[tick]||'00',we=+(tick===1)
    const burst=bursts.find(r=>tick>=r.start && tick<=r.acks[3])
    const wr=+(!!burst?.write)
    const base=bug && wr?'30':burst?.base||'00'
    const beat=burst?burst.acks.filter(k=>k<tick).length:0
    const ack=+(!!burst?.acks.includes(tick))
    const bus=!burst?zero:beat?((parseInt(burst.base,16)+beat*4)*0x10101+0x4010203).toString(16).padStart(8,'0'):
      wr?merged:base==='30'?b:a
    const pre=record('TRACE',{tick,rst_n:+(tick>0),cpu:+(addr!=='00'),we,addr,data:we?input:zero,be:we?'0101':'0000',
      mem:+(!!burst),wr,base,beat,ack,bus})
    if(wr && ack && beat===0){
      if(base==='10')a=pre.bus
      else b=pre.bus
    }
    const post=record('AFTER',{tick,ready:+(tick in returns),value:returns[tick]||zero,a,b,
      hits:+(tick>=12),misses:[2,14,31].filter(k=>k<=tick).length,wb:+(tick>=14)})
    frames.push({pre,post})
  }
  if(bug)check(lines.slice(cursor).join('\n')===fatal.join('\n'))
  else{
    check(lines.filter(l=>/^(TRACE|AFTER) /.test(l)).length===80)
    check(lines.slice(cursor,cursor+4).join('\n')===['MASK '+rows[5].raw,...finish].join('\n'))
    check(lines[cursor+4]==='VERIFIED ways=1 sets=2 words=4 vectors=1c462637e190ecfefda2aaa6368003e378da979e16de4a5ec6d8001f8fe3e2be writes=cd645d6b7b84a494aa56cd14f3031494de53b4593b96ff1ea7c632e5a73590df')
  }
  return frames
}

function explain(t,bug,p){
  if(t===0)return '复位时缓存为空。先去第 12 拍看看，CPU 命中读回的数据和主存 A 一样吗？'
  if(t===1)return '写 A。掩码 0101 选中第 2 和第 0 字节，要把 11223344 改成 11AD33EF。'
  if(t===2 || t===3)return 'A 还没在缓存中。先从主存取回整行，再合并本次写入的两个字节。'
  if(t===10)return '写请求完成，缓存里已有新数据，主存 A 并未改变。脏位表示将来要写回。'
  if(t===11)return '再读 A。这次能在缓存中找到它。'
  if(t===12)return 'CPU 读到 11AD33EF，主存 A 仍为 11223344。两个版本读回都对，仍要看驱逐时写到哪里。'
  if(t===13)return '请求 B。两个地址都在组 1，单路缓存只能保留一行。旧行 A 有更新，必须先写回。'
  if(t===14)return '决定写回，wb 已经增加。主存还没有确认写入，继续看下一拍的目的地。'
  if(t===15 || t===16)return bug?'写回地址错成了新行 0x30，应为旧行 0x10。此时 ack=0，两处主存仍未改变。':
    '写回旧行，基地址 0x10 正确。ack=0，控制器必须保持地址和数据不变。'
  if(t===17)return bug?'ack=1，第一字成交。新值误写到 B，A 仍是旧值。检查器报错，注错仿真停在这里。':
    'ack=1，主存 A 收到第一字 11AD33EF，B 保持不变。还要写完另外三个字。'
  if(t===21)return '整行四个字全部写回。观察下一拍的空隙，避免两次突发相连。'
  if(t===22)return '两次突发之间留出一拍。接下来要把 B 从主存搬进缓存。'
  if(t===29)return '读 B 完成，返回 55667788。旧行的写回没有覆盖这个地址。'
  if(t===30)return '再次读 A。A 已经被替换，需要从主存重新获取。'
  if(t===31 || t===32)return '刚才只读过 B，这是一条干净的行，不必先写回。'
  if(t===38)return '从主存重新取回 A，再读仍为 11AD33EF，验证数据在被替换后仍可见。'
  if(t===39)return '四笔 CPU 请求全部完成。三次未命中，一次命中，一次写回。'
  return p.ack==='1'?'主存确认，完成这一行的第 '+(+p.beat+1)+' 个字。地址保持行首，字序号按成交次数推进。':
    '主存尚未确认，这一字仍在等待。当前数据明确可见，计数要等到 ack=1 才推进。'
}

const button=(id,text)=>'<button type="button" id="cachewb'+id+'">'+text+'</button>'
function setupMatrix(root,rows){
  const $=s=>root.querySelector(s)
  let n=5
  function draw(){
    const row=rows[n]
    $('#cachewbMatrix').dataset.row=String(n+1)
    for(let i=0;i<4;i++){
      const k=3-i,bit=row.bits[i],b=$('#cachewbMask'+k)
      b.setAttribute('aria-pressed',String(bit==='1'))
      b.setAttribute('aria-label','选择字节 '+k)
      b.innerHTML='<small>字节 '+k+'</small><strong>'+bit+'</strong>'
    }
    const bytes=(word,active)=>[0,1,2,3].map(i=>'<b data-on="'+(active===row.bits[i])+'">'+word.slice(2*i,2*i+2)+'</b>').join('')
    $('#cachewbMerge').innerHTML='<span>原值</span>'+bytes(row.prev,'0')+'<span>写入</span>'+bytes(row.next,'1')+
      '<span>合并</span>'+bytes(row.read)
    $('#cachewbLookup').innerHTML='<b>CPU 读 '+row.read+'</b><span>主存 A '+row.a+'</span><span>主存 B '+row.b+'</span>'
    $('#cachewbNote').textContent=n===0?'数据没有改变。本实现仍把写命中的行标脏，驱逐时仍有四次写成交。':
      '每列选中一个字节。掩码 '+row.bits+' 的 1 选择写入值，0 保留原值。主存列显示驱逐完成后的结果。'
    $('#cachewbRow').textContent='masks.txt · 第 '+(n+1)+' 行　'+row.raw
  }
  for(let i=0;i<4;i++)$('#cachewbMask'+i).addEventListener('click',()=>{n^=1<<i;draw()})
  $('#cachewbReset').addEventListener('click',()=>{n=5;draw()})
  draw()
}

function mount(root,normal,fault,rows,{ic,esc}){
  const $=s=>root.querySelector(s)
  const first=fault.findIndex((r,i)=>r.pre.raw!==normal[i].pre.raw)
  check(first===15)
  let tick=0,bug=false
  root.innerHTML=`
    <div class="cwHeader"><h3>${ic('Activity',20)} 脏行写回</h3><span>实测 · 单路 · 两组 · 每行四字</span></div>
    <p>A 和 B 都在组 1。写 A 后改读 B，旧行应当写回哪里？</p>
    <div class="cwModes">${button('Normal','原版 · 40 拍')}${button('Fault','注错 · 18 拍')}
      ${button('Diff','首次偏差')}${button('Fail','首次报错')}</div>
    <div class="cwNav">${button('Prev',ic('ChevronLeft',16)+'上一拍')}
      <strong role="status"><span id="cachewbTick"></span><small id="cachewbState"></small></strong>${button('Next','下一拍'+ic('ChevronRight',16))}</div>
    <input type="range" min="0" step="1" max="39" value="0" id="cachewbRange" aria-label="选择上升沿拍号">
    <div class="cwStops"></div>
    <div id="cachewbCpu"></div>
    <div class="cwBus">
      <div class="cwHeader"><b id="cachewbBus"></b><span id="cachewbAck"></span></div>
      <div id="cachewbWords"></div>
    </div>
    <div class="cwMemory">
      <div><span>主存 A · 0x10</span><b id="cachewbA"></b></div>
      <div><span>主存 B · 0x30</span><b id="cachewbB"></b></div>
    </div>
    <div id="cachewbCompare"></div>
    <p id="cachewbExplain" aria-live="polite"></p>
    <div id="cachewbHalt" hidden></div>
    <details id="cachewbLog"><summary>核对这一拍的日志与行号</summary>
      <p>TRACE 看上升沿的 CPU 请求和主存命令。base 是行首字节地址，beat 是从 0 开始的字序号。AFTER 看沿后 1 ns 的完成脉冲和主存结果。wb 在控制器决定写回整行时加 1。主存要等 4 次 ack 才能收齐这一行。</p>
      <div class="cwRaw"></div></details>
    <div id="cachewbMatrix">
      <div class="cwHeader"><h4>字节掩码 · 16 组实测</h4>${button('Reset','恢复 0101')}</div>
      <p>点击各列切换 0 和 1，查询另一次完整运行。上方回放固定使用 0101。</p>
      <div class="cwPick"><span>掩码</span>${[3,2,1,0].map(i=>button('Mask'+i,'')).join('')}</div>
      <div id="cachewbMerge"></div>
      <div id="cachewbLookup" aria-live="polite"></div>
      <p id="cachewbNote"></p>
      <details><summary>查看对应实测行</summary>
        <p>从左至右为字节掩码、原值、写数据、CPU 命中读、最终主存 A、最终主存 B。</p>
        <code id="cachewbRow"></code></details>
    </div>`
  setupMatrix(root,rows)
  function draw(){
    const stream=bug?fault:normal
    const max=stream.length-1
    tick=Math.min(max,Math.max(0,tick))
    const {pre:p,post:q}=stream[tick]
    const stopped=bug && tick===max
    root.dataset.mode=bug?'fault':'normal'
    root.dataset.tick=String(tick)
    $('#cachewbNormal').setAttribute('aria-pressed',String(!bug))
    $('#cachewbFault').setAttribute('aria-pressed',String(bug))
    $('#cachewbPrev').disabled=tick===0
    $('#cachewbNext').disabled=tick===max
    $('#cachewbRange').max=String(max)
    $('#cachewbRange').value=String(tick)
    $('#cachewbTick').textContent='第 '+tick+' 拍'
    const phase=$('#cachewbState')
    phase.textContent=bug && tick>=15?(stopped?'错写已成交':'错址未成交'):
      tick===14?'决定写回':+p.mem?(+p.ack?'本字已成交':'等主存确认'):+q.ready?'CPU 已完成':tick===0?'复位':tick===39?'空闲':'处理中'
    phase.dataset.error=String(bug && tick>=15)
    const stops=$('.cwStops')
    if(stops.dataset.mode!==root.dataset.mode){
      const links=bug?[[1,'写入'],[12,'读回'],[15,'错址'],[17,'错写']]:
        [[1,'写入'],[12,'读回'],[13,'冲突'],[15,'写回'],[17,'首字'],[21,'末字'],[29,'读 B'],[38,'读 A']]
      stops.innerHTML=links.map(([k,title])=>'<button type="button" data-cw-tick="'+k+'">'+k+' '+title+'</button>').join('')
      stops.dataset.mode=root.dataset.mode
    }
    stops.querySelectorAll('button').forEach(b=>b.setAttribute('aria-current',+b.dataset.cwTick===tick?'step':'false'))
    const request=+p.cpu?(+p.we?'写 0x10':'读 0x'+p.addr):+q.ready?(tick===10?'写完成':'读回 '+q.value.toUpperCase()):
      tick===0?'复位':tick===39?'空闲':'等待完成'
    $('#cachewbCpu').innerHTML='<b>CPU · '+request+'</b><span>命中 '+q.hits+'</span><span>未命中 '+q.misses+'</span><span>决定写回 '+q.wb+'</span>'
    $('#cachewbBus').textContent=+p.mem?(+p.wr?'写回基址':'读取基址')+' 0x'+p.base+' · '+p.bus.toUpperCase():'主存接口空闲'
    $('#cachewbBus').dataset.error=String(bug && tick>=first)
    $('#cachewbAck').textContent='ack='+p.ack+(+p.ack?' 已成交':+p.mem?' 等待':'')
    $('#cachewbWords').innerHTML=[0,1,2,3].map(i=>{
      const used=+p.mem && i<+p.beat+(+p.ack)
      const pending=+p.mem && i===+p.beat && !used
      return '<span data-kind="'+(used?(stopped?'wrong':'ok'):pending?'wait':'idle')+'">字 '+i+' '+(used?(stopped?'错':'✓'):pending?'等':'·')+'</span>'
    }).join('')
    for(const key of ['a','b']){
      const node=$('#cachewb'+key.toUpperCase())
      node.textContent=q[key].toUpperCase()
      node.parentNode.dataset.change=String(tick>0 && stream[tick-1].post[key]!==q[key])
      node.parentNode.dataset.error=String(key==='b' && stopped)
    }
    const compare=(r,title)=>'<div><b>'+title+'</b><span>写回 0x'+r.pre.base+'</span><span>ack='+r.pre.ack+'</span></div>'
    $('#cachewbCompare').innerHTML=tick>=first && tick<fault.length?
      compare(normal[tick],'原版')+compare(fault[tick],'注错'):''
    $('#cachewbExplain').textContent=explain(tick,bug,p)
    $('#cachewbHalt').hidden=!stopped
    $('#cachewbHalt').textContent=stopped?reason:''
    $('.cwRaw').innerHTML=[normal,fault].map((r,i)=>{
      const a=r[tick]
      if(!a)return '<p>注错日志到第 17 拍为止。</p>'
      return '<b>cachewb'+(i?'.fault':'')+'.log</b>'+[a.pre,a.post].map(
        l=>'<code>'+l.line+'　'+esc(l.raw)+'</code>').join('')
    }).join('')
  }
  root.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b || b.disabled || b.closest('#cachewbMatrix'))return
    if(b.dataset.cwTick!=null)tick=+b.dataset.cwTick
    else if(b.id==='cachewbPrev')tick--
    else if(b.id==='cachewbNext')tick++
    else if(b.id==='cachewbDiff'){bug=true;tick=first}
    else if(b.id==='cachewbFail'){bug=true;tick=fault.length-1}
    else if(b.id==='cachewbFault' || b.id==='cachewbNormal')bug=b.id==='cachewbFault'
    draw()
  })
  $('#cachewbRange').addEventListener('input',e=>{tick=+e.target.value;draw()})
  draw()
  root.dataset.state='ready'
}

export function cachewbWidget(project,{text,ic,esc}){
  if(project?.id!=='cachewb')return ''
  const id=++serial
  requestAnimationFrame(async()=>{
    const root=document.querySelector('#cachewbLab[data-instance="'+id+'"]')
    if(!root)return
    try{
      const key=path=>{
        const list=project.files?.filter(v=>v.path===path)
        check(list?.length===1 && list[0].key)
        return list[0].key
      }
      check(project.logKey)
      const paths=[project.logKey,key('logs/cachewb.fault.log'),key('logs/masks.txt')]
      const [a,b,c]=await Promise.all(paths.map(k=>text(k)))
      if(root.isConnected){
        const rows=masks(c)
        mount(root,parse(a,false,rows),parse(b,true,rows),rows,{ic,esc})
      }
    }catch{
      if(!root.isConnected)return
      root.dataset.state='error'
      root.innerHTML='<p role="alert">缓存证据核对失败，已停止回放。请检查两份日志和 16 组掩码记录。</p>'
    }
  })
  return '<section id="cachewbLab" data-state="loading" data-instance="'+id+'" aria-label="缓存写回回放">正在核对两份日志和字节掩码…</section>'
}
