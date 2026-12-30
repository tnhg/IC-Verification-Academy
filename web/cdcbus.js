let serial=0
const hashes=['befe72553b389d00223568e638c1d5643f594a97272a0b4efbfe654f46c4f67e',
              '9b7d8b839ea4ec0df42e68596677079afbe6ecc7af30ff21e423f52c522ff07d']
function requireLog(ok){if(!ok)throw new Error('cdcbus evidence')}
async function records(body,fault){
  const source=body.replaceAll('\r\n','\n')
  const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(source))
  requireLog([...new Uint8Array(digest)].map(b=>b.toString(16).padStart(2,'0')).join('')===hashes[+fault])
  const lines=source.split('\n'),events=[]
  const pins=line=>Object.fromEntries(line.split(' ').slice(1).map(word=>word.split('=')))
  let accepted=0,delivered=0
  for(const [i,line] of lines.entries()){
    if(!line.startsWith('TRACE '))continue
    const before=pins(line),after=pins(lines[i+1])
    const t=+before.tick,ns=+before.ns,edge=before.edge
    requireLog(t===events.length&&lines[i+1].startsWith(`AFTER tick=${t} ns=${ns} edge=${edge} `))
    requireLog(ns>(events.at(-1)?.ns||0)&&((edge==='S'&&ns%6===3)||(edge==='D'&&ns%10===4)))
    const input=edge==='S'&&before.send==='1'&&before.busy==='0'
    const output=edge==='D'&&after.recv==='1'
    if(input)accepted++
    if(output)delivered++
    const extra=fault&&t===11?1:fault&&t===18?2:0
    const raw=lines.slice(i,i+2+extra).map((row,n)=>`${i+n+1}   ${row}`).join('\n')
    events.push({before,after,ns,t,edge,raw,input,output,accepted,delivered})
  }
  requireLog(events.length===(fault?19:47)&&accepted===2&&delivered===(fault?1:2))
  requireLog(events[11].ns===57&&events[11].after.busy===(fault?'0':'1'))
  return events
}
function plot(series,row,bug,width){
  // Show only measured rising edges and the request levels between events.
  const w=Math.max(210,Math.min(width||380,850)),pad=w<310?45:60
  const span=w<320?32:44,lo=Math.max(13,Math.min(191-span,row.ns-span/2)),hi=lo+span
  const x=ns=>pad+(w-pad-14)*(ns-lo)/span
  const selected=x(row.ns),all=series[0].filter(v=>v.ns>=lo&&v.ns<=hi)
  const label=(px,y,text,cls='')=>`<text x="${px}" y="${y}" class="${cls}">${text}</text>`
  const req=(arr,n)=>{
    const end=arr.at(-1).ns,y=bit=>(n?163:116)-(bit==='1'?22:0)
    if(lo>end)return label((w+pad)/2,157,'84 ns 已停止','dim')
    const first=arr.filter(v=>v.ns<=lo).at(-1)?.after||arr[0].before
    let d=`M ${x(Math.max(lo,15))} ${y(first.req)}`
    for(const v of arr)if(v.ns>lo&&v.ns<=hi)d+=` H ${x(v.ns)} V ${y(v.after.req)}`
    d+=` H ${x(Math.min(end,hi))}`
    const circles=arr.filter(v=>v.edge==='D'&&v.ns>=lo&&v.ns<=hi).map(v=>
      `<circle cx="${x(v.ns)}" cy="${y(v.before.req)}" r="3.3" class="sample"/>`).join('')
    return `<g class="${n?'mut':'norm'}"><path d="${d}" class="signal"/>${circles}</g>`+
       (n&&end<hi?label(x(end)-4,137,'止','end'): '')
  }
  const marks=all.map(v=>{
    const px=x(v.ns),src=v.edge==='S',y=src?27:66
    return `<g class="${src?'src':'dst'}"><path d="M${px},${y} v10 M${px-3},${y+4} l3,-4 3,4" class="edge"/>
      ${label(px,y-5,v.ns,v.ns===row.ns?'bold':'')}</g>`
  }).join('')
  const grid=all.filter(v=>v.edge==='D').map(v=>`<path class="grid" d="M${x(v.ns)},70 V171"/>`).join('')
  const inGap=lo<63&&hi>57
  return `<svg viewBox="0 0 ${w} 180" width="100%" role="img" aria-label="从 ${lo} 到 ${hi} 纳秒，选中 ${row.ns} 纳秒的${row.edge==='S'?'源':'目的'}上升沿。故障版请求的 57 至 63 纳秒低电平未被目的端采到。">
    <g class="left">${label(1,24,'S ↑','src')+label(1,63,'D ↑','dst')+label(1,108,'正常','norm')+label(1,155,'故障','mut')}</g>
    ${inGap?`<rect x="${x(Math.max(lo,57))}" width="${x(Math.min(hi,63))-x(Math.max(lo,57))}" y="132" height="41" rx="3" class="gap"/>`:''}
    <rect x="${selected-11}" y="2" width="22" height="170" rx="5" class="now"/>
    ${grid}${marks}${req(series[0],0)}${req(series[1],1)}
    <path class="cursor" d="M${selected},76 V172"/><circle class="cursorDot" cx="${selected}" cy="${(bug?163:116)-(row.after.req==='1'?22:0)}" r="3.4"/>
  </svg>`
}
function explain(v,bug){
  const {t,after:a,edge}=v
  if(v.input)return `源端接收 ${a.hold.toUpperCase()}，把 req 拉高并保存数据。${bug&&t===12?'此时上一轮的应答还没有归零。':'外部输入随后可以改变。'}`
  if(v.output)return `目的端交付 ${a.dout.toUpperCase()}，recv 和 ack 同时拉高。源端还需等待应答返回。`
  if(t===2||t===26)return '第一级 q1 读到高电平。第二级 q2 仍读取沿前的 q1。'
  if(t===5||t===29)return 'q2 在这个沿后变高。接收逻辑刚才读取的 q2 还是 0，要再等一个目的沿。'
  if(t===11)return bug?'第一处偏差。a2 仍为 1，源端却提前撤销 busy，允许下一笔进入。':'req 已经拉低，busy 仍为 1。要等目的端看到低电平，撤下 ack 并传回源端。'
  if(t===13)return bug?'目的端在 54 和 64 ns 都采到高。57 到 63 ns 之间的低电平没有被采到，B2 失去了新请求的标记。':'目的端在 64 ns 采到低电平，q1 先降为 0。再过两个目的上升沿，ack 才降为 0。'
  if(t===18)return bug?'目的端应当在 63 ns 后的第 3 个目的沿交付 B2，此时 recv 仍为 0，dout 留在 A1。':'目的端撤下 ack。返回侧还需要 87 和 93 ns 两次采样，源端在 99 ns 才能空闲。'
  if(t===22||t===46)return t===22?'归零完成，busy 变低。下一源上升沿 105 ns 可以接收 B2。':'两次握手全部完成。两笔均已交付，源端重新空闲。'
  if(bug&&t>13)return '目的端尚未看到第二次请求的上升。B2 的独立交付检查将在 84 ns 到期。'
  if(edge==='S'&&a.recv==='1')return 'recv 仍高，但这是源沿。按目的沿统计交付，不能把同一个脉冲重复记账。'
  if(a.send==='1')return 'B2 已经摆到输入线上，这次却是目的沿。等下一次源沿才可能成交。'
  if(edge==='D')return '目的端在上升沿采样 req。下方两级 q1、q2 依次保留新的样本与上次的样本。'
  return '源端在上升沿读取返回的应答。先看 a1、a2 的旧值，再看忙信号是否可以撤销。'
}
function mount(root,series,{ic,esc}){
  const $=s=>root.querySelector('#cdcbus'+s)
  root.innerHTML=`<h3>双时钟实测回放</h3>
    <p>先在两行时钟中找到目的沿 D，再看它采到的请求 req。下方的两条线分别来自正常与故障日志。</p>
    <div class="cdButtons"><button id="cdcbusNormal">正常</button><button id="cdcbusFault">注错</button>
       <button id="cdcbusReceive">接收 A1</button><button id="cdcbusDiff">首次偏差</button>
       <button id="cdcbusMiss">漏采低电平</button><button id="cdcbusFail">交付失败</button></div>
    <div class="cdNav"><button id="cdcbusPrev" aria-label="上一个上升沿">${ic('ChevronLeft',16)}</button>
       <strong id="cdcbusNow"></strong><button id="cdcbusNext" aria-label="下一个上升沿">${ic('ChevronRight',16)}</button></div>
    <input type="range" min="0" max="46" step="1" id="cdcbusRange" aria-label="双时钟上升沿事件">
    <div id="cdcbusScope"></div>
    <div class="cdCaption">上升沿时间用 ns 表示。绿点是目的端采到的 req，竖线是当前事件。红色底纹标出故障版短暂的低电平。</div>
    <div id="cdcbusFrame" aria-live="polite"></div>
    <p id="cdcbusHalt" hidden>DELIVERY · 仿真在 84 ns 终止，故障版没有后续数据。</p>
    <details><summary>核对这一沿的原始记录</summary><pre id="cdcbusRaw"></pre>
       <p>TRACE 为沿前，AFTER 在该上升沿后 0.1 ns 读取。编号 tick 混合排列两组上升沿。源端下降沿后根据 busy 准备下一笔，所以故障版发送 B2 的时间会提前。</p>
    </details>`
  let bug=false,t=0
  const draw=()=>$('Scope').innerHTML=plot(series,series[+bug][t],bug,$('Scope').clientWidth)
  function render(){
    const all=series[+bug],max=all.length-1
    t=Math.max(0,Math.min(t,max))
    const row=all[t],{before:b,after:a}=row
    root.dataset.mode=bug?'fault':'normal'
    root.dataset.tick=String(t)
    $('Normal').setAttribute('aria-pressed',String(!bug))
    $('Fault').setAttribute('aria-pressed',String(bug))
    $('Range').max=max
    $('Range').value=t
    $('Now').textContent=`${t} / ${max} · ${row.ns} ns · ${row.edge==='S'?'源沿 S':'目的沿 D'}`
    $('Range').setAttribute('aria-valuetext',$('Now').textContent)
    $('Prev').disabled=t===0
    $('Next').disabled=t===max
    $('Halt').hidden=!(bug&&t===18)
    $('Raw').textContent=row.raw
    const chain=(title,keys)=>`<div class="cdChain"><b>${title}</b>${keys.map(k=>
      `<span class="${b[k]!==a[k]?'changed':''}">${k}<strong>${b[k]!==a[k]?b[k]+' → ':''}${a[k]}</strong></span>`).join('')}</div>`
    $('Frame').innerHTML=`<p id="cdcbusExplain" class="${bug&&t>=11?'cdAlert':''}">${esc(explain(row,bug))}</p>
      <div class="cdStats"><span>源端保存 <b>${a.hold.toUpperCase()}</b></span><span>目的输出 <b>${a.dout.toUpperCase()}</b></span>
      <span>已收 / 已发 <b>${row.delivered} / ${row.accepted}</b></span></div>
      ${chain('请求',['req','q1','q2','recv'])}
      ${chain('应答',['ack','a1','a2','busy'])}
      <div class="cdCaption">变化的信号按沿前 → 沿后显示。q1、q2 是目的侧两级采样，a1、a2 是源侧两级采样。</div>`
    draw()
  }
  const jumps={Receive:7,Diff:11,Miss:13,Fail:18}
  root.addEventListener('click',e=>{
    const button=e.target.closest('button')
    if(!button||button.disabled)return
    const key=button.id.slice(6)
    if(key==='Normal'||key==='Fault')bug=key==='Fault'
    else if(key==='Next'||key==='Prev')t+=key==='Next'?1:-1
    else if(Object.hasOwn(jumps,key)){t=jumps[key];if(key!=='Receive')bug=true}
    else return
    render()
  })
  $('Range').oninput=e=>{t=+e.target.value;render()}
  render()
  const observer=new ResizeObserver(()=>{if(!root.isConnected)observer.disconnect();else draw()})
  observer.observe($('Scope'))
  root.dataset.state='ready'
}
export function cdcbusWidget(project,{text,ic,esc}){
  if(project?.id!=='cdcbus')return ''
  const instance=++serial
  requestAnimationFrame(async()=>{
    const root=document.querySelector(`#cdcbusLab[data-instance="${instance}"]`)
    if(!root)return
    try{
      const fault=project.files.filter(f=>f.path==='logs/cdcbus.fault.log')
      requireLog(fault.length===1&&fault[0].key&&project.logKey)
      const data=await Promise.all([project.logKey,fault[0].key].map(async(k,i)=>records(await text(k),!!i)))
      if(root.isConnected)mount(root,data,{ic,esc})
    }catch{
      root.dataset.state='error'
      root.innerHTML='<p role="alert">无法核对正常与故障的两份实测记录。回放已停，请检查原始日志。</p>'
    }
  })
  return `<section id="cdcbusLab" data-instance="${instance}" data-state="loading" aria-label="跨时钟四相握手实测回放">核对实测记录中…</section>`
}
