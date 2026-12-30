// The directed FIFO probe is a separate top. TRACE samples precede the active
// edge. Only the interface fields are observed. Queue contents are predictions.
let instance=0
const pin='https://github.com/G1974/nmea0183-fpga @ efe5dc0a90f7a573bba1227a7238025228c12f85'
const mutation='Scratch only: rtl/nmea_fifo.sv if (rd_valid && rd_ready) => if (rd_valid || rd_ready)'
const fatal='[65] %Fatal: probe.sv:15: Assertion failed in TOP.probe.a_hold_byte: HOLD_VIOLATION tick=5'
const footer=[
  ['PROBE COMPLETED ticks=26','- probe.sv:61: Verilog $finish','EXIT 0',
    'PASS nmea | upstream CI + wave | 8 supplemental seed histograms | FIFO 26 ticks'],
  [fatal,'%Error: probe.sv:15: Verilog $stop','Aborting...','EXIT -6',
    'DETECTED nmea | a_hold_byte tick=5 | ready=0 valid=1 expected=a1 got=b2']
]
const inputs={1:'A1',2:'B2',3:'C3',7:'D4',8:'E5',9:'F6',12:'30',13:'31',14:'32',
  15:'33',16:'34',17:'7A',20:'88',23:'99'}
const titles=['开始复位','暂存 A1','暂存 B2','写入并提交','背压开始','检查保持','读出 A1',
  '暂存 D4','撤销并写 E5','第二次提交','读出 E5','读出 F6','开始长句','暂存 31','暂存 32',
  '写满四格','超容量提交','溢出脉冲','读出 7A','空队列','提交 88','等待接收 88','同步复位','提交 99','读出 99','检查排空']
const stops=[3,4,5,8,9,16,17,21,22,25]

function requireTrace(ok) {
  if(!ok)throw new Error('Invalid FIFO witness')
}

function trace(log,fault) {
  const lines=log.replace(/\r\n/g,'\n').replace(/\n$/,'').split('\n')
  const command='$ ./obj_dir/Vprobe'
  const start=lines.indexOf(command)+1
  const count=fault?6:26
  requireTrace(lines[0]===pin && start>1 && start===lines.lastIndexOf(command)+1)
  const builds=lines.slice(0,start-1).filter(s=>s.startsWith('$ verilator ') && s.includes('--top-module probe '))
  requireTrace(builds.length===1 && builds[0].includes(' --assert ') &&
    builds[0].endsWith(' rtl/nmea_fifo.sv probe.sv') && lines[start-3]==='EXIT 0')
  requireTrace(lines.filter(s=>s.startsWith('Scratch only:')).length===+fault && (!fault||lines[2]===mutation))
  requireTrace(lines.filter(s=>s.startsWith('TRACE')).length===count &&
    lines.filter(s=>s.includes('HOLD_VIOLATION')).length===+fault &&
    lines.filter(s=>s.startsWith('PROBE COMPLETED')).length===(fault?0:1) &&
    lines.slice(start+count).join('\n')===footer[+fault].join('\n'))
  return decode(lines,start,count,fault)
}

function decode(lines,start,count,fault){
  // Oracle for probe.sv 37–59. This particular four-byte run attempts its
  // first over-capacity write at the same edge as commit (tick 16).
  let published=[],pending=[],reads=[],overflow=false
  const snapshot=()=>({published:[...published],pending:[...pending]})
  const frames=[]
  for(let i=0;i<count;i++){
    const raw=lines[start+i]
    const m=raw.match(/^TRACE tick=(0|[1-9]\d*) rst=([01]) wr=([01]) in=([a-f0-9]{2}) commit=([01]) abort=([01]) ready=([01]) valid=([01]) out=([a-f0-9]{2}) ovf=([01])$/)
    requireTrace(m)
    const r={tick:+m[1],rst:+m[2],wr:+m[3],byte:m[4].toUpperCase(),commit:+m[5],abort:+m[6],
      ready:+m[7],valid:+m[8],out:m[9].toUpperCase(),ovf:+m[10],line:start+i+1,raw}
    requireTrace(r.tick===i && r.rst===+([0,22].includes(i)) && r.wr===+(i in inputs) &&
      r.byte===(inputs[i]||'00') && r.commit===+([3,9,16,17,20,23].includes(i)) &&
      r.abort===+(i===8) && r.ready===+([6,18,19,24,25].includes(i)||i>=8&&i<=16))
    requireTrace(r.valid===+!!published.length && r.ovf===+overflow &&
      r.out===(fault && i===5?'B2':published[0]||'00'))
    r.before=snapshot()
    overflow=false
    if(r.rst){
      published=[]
      pending=[]
    }else{
      if(r.abort)pending=[]
      if(r.wr)pending.push(r.byte)
      if(r.commit){
        overflow=published.length+pending.length>4
        if(!overflow)published.push(...pending)
        pending=[]
      }
      if(r.valid && r.ready)reads.push(published.shift())
    }
    r.after=snapshot()
    r.reads=reads.join(' ')
    frames.push(r)
  }
  if(fault)frames[count-1].fatal=lines[start+count]
  else requireTrace(!pending.length&&!published.length&&reads.join(' ')==='A1 B2 C3 E5 F6 7A 99')
  return frames
}

function snapshot(label,state){
  const slots=[]
  for(const b of state.published)slots.push(`<span class="hfReadable"><b>${b}</b>可读</span>`)
  for(const b of state.pending)slots.push(`<span class="hfPending"><b>${b}</b>暂存</span>`)
  while(slots.length<4)slots.push('<span class="hfFree" aria-label="空位">·</span>')
  return `<div class="hfRow"><strong>${label}</strong>${slots.join('')}</div>`
}

function port(row){
  const flag=name=>`<span data-high="${row[name]}">${name}=${row[name]}</span>`
  return `<div><span>写入</span><strong>${row.wr?row.byte:'—'}</strong>${flag('wr')}${flag('commit')}${flag('abort')}</div>
    <div><span>读出端</span><strong>${row.valid?row.out:'—'}</strong>${flag('valid')}${flag('ready')}${flag('ovf')}</div>`
}

function describe(r){
  if(r.rst)return r.tick===0?'上升沿同步复位，清空读写和提交位置。接下来先看 A1 写入后，读端能否立刻取走。':
    '复位已拉高，沿前还能看到 88。这一沿清空队列，不计读出。disable iff (rst) 取消上拍的保持检查。下一行再看 valid。'
  if(r.tick===3)return '提交包含同拍写入的 C3。此行是沿前记录，所以 valid 仍为 0。到第 4 拍，读端才看见 A1。'
  if(r.tick===4)return 'A1 已有效，下游还没准备好。此拍不能取走它。第 5 拍仍要输出 A1，即使那时 ready 变高。'
  if(r.tick===5)return '原版保持 A1，注错组提前变成 B2。两组 valid 都为 1，所以只检查 valid 会漏检。'
  if(r.tick===6)return '这一拍既要保持上拍的 A1，又要在上升沿交付 A1。下一个字节 B2 要到第 7 拍才出现在读端。'
  if(r.tick===7)return 'B2 已经有效但没有成交。D4 只写进暂存区，不能跟在 C3 后面直接读出。'
  if(r.abort)return '撤销丢弃暂存的 D4，同拍写入的 E5 留作下一句的开头。读端仍可取走先前提交的 B2。'
  if(r.tick===9)return 'C3 在这一沿成交，E5 和 F6 一起提交。观察第 10、11 拍，确认没有 D4。'
  if(r.tick===15)return '写入 33 后，四格都被未提交的字节占用。ready 为 1 也不能提前读取。'
  if(r.tick===16)return '第五个字节 34 放不下，提交时整句撤回。沿前 ovf 还是 0，下一拍才看到溢出脉冲。'
  if(r.ovf)return 'ovf=1 报告的是上一拍整句丢弃。当前写入并提交 7A，下一拍检查读端有无残留片段。'
  if(r.tick===21)return '88 有效却未被接收。下一拍复位，保持检查会被取消。要另看复位后的数据，才能确认旧字节没有泄漏。'
  if(r.tick===23)return '复位后 valid 为 0，旧字节 88 已不可读。当前提交的新字节 99 到下一拍才能被取走。'
  if(r.tick===25)return '队列已排空。七次读出里没有被撤销的 D4、超长句片段和被复位清除的 88。'
  if(r.commit)return '写入 '+r.byte+' 的同时提交，在下一拍观察它是否可读。'
  if(r.wr)return '写入 '+r.byte+' 但还没有提交，读端看不到它。'
  if(!r.valid)return '没有可读字节。ready 为 1 只表示下游愿意接收。'
  return 'valid 和 ready 都为 1，上升沿取走队首 '+r.out+'。'
}

function stalled(r){return !!(r && !r.rst && r.valid && !r.ready)}

function obligation(rows,tick) {
  const due=stalled(rows[tick-1]), row=rows[tick]
  if(due && row.rst)return '第 '+(tick-1)+' 拍触发的检查被复位取消，不能计为保持通过。'
  if(due && stalled(row))return '第 '+(tick-1)+' 拍触发，本拍检查。原版仍在背压，本拍再次触发，第 '+(tick+1)+' 拍还要检查。'
  if(due)return '第 '+(tick-1)+' 拍触发，本拍核对。即使现在能成交，沿前字节仍须与上拍相同。'
  if(stalled(row))return '本拍 valid=1、ready=0，触发保持检查。若中途没有复位，第 '+(tick+1)+' 拍仍须有效且数据不变。'
  return '上拍 valid=1 且 ready=0，这拍就要保持有效且数据不变。复位取消检查。'
}

function holding(label,rows,tick) {
  const r=rows[tick], prev=rows[tick-1]
  if(!r)return `<div class="hfCheck hfStopped"><h4>${label}</h4><b>已停止</b><span>第 5 拍后没有记录</span></div>`
  const due=stalled(prev)
  const bad=due && !r.rst && (!r.valid || r.out!==prev.out)
  const verdict=r.rst?(due?'复位取消检查':'复位禁用'):bad?'数据失稳':due?'保持通过':r.valid&&!r.ready?'下拍要检查':'本拍无到期检查'
  const value=x=>x?.valid?x.out:'—'
  return `<div class="hfCheck" data-fail="${!!bad}"><h4>${label}</h4>
    <b>${value(prev)} → ${value(r)}</b><span>valid=${r.valid} · ready=${r.ready}</span><strong>${verdict}</strong></div>`
}

function mount(host,good,bad,{ic,esc}){
  const $=s=>host.querySelector(s)
  const last=good.length-1, diff=bad.findIndex((r,i)=>r.out!==good[i].out)
  requireTrace(diff===5)
  const choices=titles.map((s,i)=>`<option value="${i}">第 ${i} 拍 · ${s}</option>`).join('')
  const btn=(id,label)=>`<button type="button" id="${id}" class="sub">${label}</button>`
  let tick=0, timer=null, compare=false
  host.innerHTML=`<div class="hfHead">
      <h3>${ic('SquareActivity',18)}FIFO 逐拍回放</h3>
      <div class="hfMode" role="group" aria-label="回放视图">
        <button type="button" data-hold-mode="queue">队列变化</button>
        <button type="button" data-hold-mode="fault">背压对照</button>
      </div></div>
    <p>从第 0 拍开始。每行在上升沿前记录。非复位时，valid 和 ready 同时为 1 才取走队首。</p>
    <div class="hfJump"><select id="holdScene" aria-label="跳到指定拍">${choices}</select>
      ${btn('holdDiff',ic('Crosshair',15)+'定位首错')}</div>
    <div class="hfNav">${btn('holdPrev',ic('ChevronLeft',15)+'上一拍')}${btn('holdPlay','播放')}${btn('holdNext','下一拍'+ic('ChevronRight',15))}</div>
    <div class="hfPanel"><output id="holdStamp" aria-live="polite"></output><div class="hfPorts"></div></div>
    <div id="holdQueue">
      <h4>四格队列 · 按原版输入推演</h4><div id="holdBefore"></div><div id="holdAfter"></div>
      <p>队首在左。可读和暂存共用四格。</p>
    </div>
    <div id="holdCompare" hidden>
      <h4>读端实测 · 上一拍 → 本拍</h4><div class="hfChecks"></div>
      <p id="holdDue"></p>
    </div>
    <div class="hfExplain"><strong id="holdVerdict"></strong><p id="holdNote"></p></div>
    <details id="holdLog"><summary>查看本拍原始日志</summary>
      <div class="hfRaw"></div>
      <p>原版截至本拍已取走的字节</p><code id="holdReads"></code>
      <p>in 和 out 是十六进制。wr 或 valid 为 0 时，相应的 00 只是日志占位，回放显示为 —。队列由输入和握手规则推演，日志没有记录内部指针。</p>
    </details>`
  function pause(){if(timer!==null)clearInterval(timer);timer=null}
  function render(){
    const r=good[tick], f=bad[tick], stall=r.valid && !r.ready
    host.dataset.tick=String(tick)
    host.dataset.mode=compare?'fault':'queue'
    host.dataset.fault=!f?'stopped':tick===diff?'mismatch':'matching'
    host.dataset.playing=String(timer!==null)
    for(const b of host.querySelectorAll('[data-hold-mode]'))b.setAttribute('aria-pressed',String(b.dataset.holdMode===host.dataset.mode))
    $('#holdScene').value=String(tick)
    $('#holdPrev').disabled=tick===0
    $('#holdNext').disabled=tick===last
    $('#holdPlay').innerHTML=timer!==null?ic('Pause',15)+'暂停':tick===last?ic('RotateCcw',15)+'重播':ic('Play',15)+(tick?'继续':'播放')
    $('#holdStamp').textContent='原版实测 · 第 '+tick+' 拍 · rst='+r.rst
    $('.hfPorts').innerHTML=port(r)
    $('#holdQueue').hidden=compare
    $('#holdCompare').hidden=!compare
    $('#holdBefore').innerHTML=snapshot('沿前',r.before)
    $('#holdAfter').innerHTML=snapshot('沿后',r.after)
    $('.hfChecks').innerHTML=holding('原版',good,tick)+holding('注错组',bad,tick)
    $('#holdDue').textContent=obligation(good,tick)
    $('#holdVerdict').textContent=tick===diff?'注错组首错 · A1 提前换成 B2':
      r.rst?'同步复位':stall?'背压 · 暂不取走':r.valid?'成交 · 取走 '+r.out:r.ovf?'溢出 · 丢弃整句':'暂无可读字节'
    $('#holdNote').textContent=describe(r)
    const raw=(filename,line,content)=>`<div><b>${filename} 第 ${line} 行</b><code>${esc(content)}</code></div>`
    $('.hfRaw').innerHTML=raw('nmea.log',r.line,r.raw)+(f?raw('nmea.fault.log',f.line,f.raw):'')+
      (tick===diff?raw('nmea.fault.log',f.line+1,f.fatal):'')
    $('#holdReads').textContent=r.reads||'尚无成交'
  }
  function seek(i){pause();tick=Math.max(0,Math.min(last,i));render()}
  function play(){
    if(timer!==null){seek(tick);return}
    if(tick===last)tick=0
    $('#holdLog').open=false
    timer=setInterval(()=>{
      if(!host.isConnected){pause();return}
      if(document.hidden){seek(tick);return}
      tick++
      if(stops.includes(tick))pause()
      render()
    },1450)
    render()
  }
  $('#holdScene').addEventListener('change',e=>seek(+e.target.value))
  $('#holdLog').addEventListener('toggle',()=>{if($('#holdLog').open && timer!==null)seek(tick)})
  host.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b || b.disabled || !host.contains(b))return
    if(b.dataset.holdMode){compare=b.dataset.holdMode==='fault';seek(tick)}
    else if(b.id==='holdPrev')seek(tick-1)
    else if(b.id==='holdNext')seek(tick+1)
    else if(b.id==='holdDiff'){compare=true;seek(diff)}
    else if(b.id==='holdPlay')play()
  })
  render()
  host.dataset.state='ready'
}

export function holdWidget(project,{ic,text,esc}){
  if(project?.id!=='nmea')return ''
  const token=++instance
  requestAnimationFrame(async()=>{
    const host=document.querySelector(`#holdLab[data-instance="${token}"]`)
    if(!host)return
    try{
      const faults=project.files?.filter(f=>f.path==='logs/nmea.fault.log')
      requireTrace(project.logKey && faults?.length===1 && faults[0].key)
      const [a,b]=await Promise.all([text(project.logKey),text(faults[0].key)])
      if(host.isConnected)mount(host,trace(a,false),trace(b,true),{ic,esc})
    }catch{
      if(!host.isConnected)return
      host.dataset.state='error'
      host.innerHTML='<p role="alert">无法核对 FIFO 日志，已停止回放。请检查原版的 26 拍记录和注错组的断言位置。</p>'
    }
  })
  return `<section id="holdLab" data-instance="${token}" data-state="loading" aria-label="FIFO 读写与背压回放">正在核对两组 FIFO 记录…</section>`
}
