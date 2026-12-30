let serial=0
const stamps=['69a3790fb5bf4f6d28443cc29bd77bc276c3ca6ae23d7816100ae3f15a153450','452ba41cbd79ac63e49eed5996513090161ed60774960d32a1ffdfae78436ece']
const hex=bits=>parseInt(bits,2).toString(16).toUpperCase().padStart(2,'0')
const check=ok=>{if(!ok)throw Error('SPI evidence')}
const titles=['读编号','截短写','读回','超长写','超长读']
const edges=[76,268,364,556,772]
const fields=[['cs_n','CS_N'],['sclk','SCLK'],['mosi','MOSI'],['miso','MISO','em'],['we','写使能','ew'],['q','存储值','eq']]

async function decode(raw,bug){
  const text=raw.replaceAll('\r\n','\n')
  const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text))
  check([...new Uint8Array(hash)].map(v=>v.toString(16).padStart(2,'0')).join('')===stamps[bug])
  const rows=[],frames=[]
  text.split('\n').forEach((line,j)=>{
    if(!line.startsWith('TRACE '))return
    const row=Object.fromEntries(line.split(' ').slice(1).map(p=>p.split('=')))
    check(+row.tick===rows.length)
    const prev=rows.at(-1)
    row.rise=prev?.sclk==='0'&&row.sclk==='1'&&row.cs_n==='0'
    row.excerpt=(bug?'spislave.fault.log':'spislave.log')+'\n'+(j+1)+'   '+line
    rows.push(row)
    if(prev?.cs_n==='1'&&row.cs_n==='0')frames.push({start:+row.tick,bits:[]})
    if(row.rise)frames.at(-1).bits.push(row)
    if(prev?.cs_n==='0'&&row.cs_n==='1')frames.at(-1).end=+row.tick
    row.frame=Math.max(frames.length-1,0)
    row.count=frames.at(-1)?.bits.length??0
  })
  check(rows.length===845&&frames.length===5&&frames.map(f=>f.bits.length).join()==='16,15,16,24,24')
  for(const f of frames){
    const command=f.bits.slice(0,8).map(r=>r.mosi).join('')
    const wire=command[0]==='1'?'miso':'mosi'
    const data=f.bits.slice(8,16).map(r=>r[wire]).join('')
    Object.assign(f,{cmd:hex(command),address:hex(command.slice(1)),wire,data,
        value:data.length===8?hex(data):data+'·'})
  }
  check(frames.map(f=>f.value).join()===`B5,1010010·,${bug?'52':'00'},69,${bug?'34':'69'}`)
  return {rows,frames}
}

function explain(t,r,f,bug){
  const hints={
    0:'复位期间还没有选中设备。先点「读编号」，看主机第一次采到的回答。',
    12:'第一位 MOSI 为 1，表示读。接下来七位给出寄存器地址。',
    72:'第八次下降沿到来，地址 00 已发送完，等待从机把回答放到 MISO。',
    74:'MISO 已升高，但串行时钟仍为低。等到上升沿再记下这一位。',
    76:'主机在第九个上升沿读到 1。这是编号 B5 的最高位。点下方位格，沿着八个上升沿读完回答。',
    132:'读完最后一位。按先后顺序，1011 和 0101 拼成 B5。',
    140:'片选拉高，从机释放 MISO。Z 表示高阻，和主动输出 0 有区别。',
    268:'只有十五次上升沿，写 A5 还缺最后一位。两份记录完全相同。接下来看同步后有没有写脉冲。',
    269:'外部第十五个上升沿已发生。同步链还在传递这次变化，写使能仍为 0。',
    270:bug?'首次偏离。沿前只收了十四位，当前是第十五位。提前写入的 52 来自地址末位 0 和七个数据位 1010010。存储值仍是 00。':'数据只传了七位，写使能保持 0。切到注错版，看同一拍的写数据。',
    271:bug?'上一拍的写脉冲生效了。虽然当前写使能已经归零，寄存器却从 00 变成 52。':'没有写脉冲，寄存器仍是 00。未完成的写应当整笔丢弃。',
    276:'片选拉高，MISO 已释放。Z 只能说明从机不再驱动总线。下一帧再检查是否留下了错误数据。',
    356:'读回数据的最高位。00 和 52 的最高位都是 0，还看不出外部差异。',
    362:bug?'MISO 已经不同。这一拍还在低电平阶段，主机要等到第 364 拍采样。':'MISO 仍为 0。切到注错版，对照外部引脚首次变化的时刻。',
    364:bug?'主机第一次在上升沿采到错误位。读回数据的第二位为 1，完整字节为 52。':'读回数据的第二位为 0。完整字节为 00，先前那次截短写没有改变存储。',
    550:bug?'又提前一位发出了写脉冲。这次地址末位 0 拼上 69 的高七位，得到 34。':'第十五次采样传到从机。还缺最后一位，不能产生写脉冲。',
    556:'主机发完 69，第十六次上升沿成立。再往后两拍看写使能。',
    558:bug?'本应产生写脉冲。注错版此前已经过早写成 34。':'正常写脉冲出现，地址 04、数据 69。寄存器组要到下一拍才看到这次写入。',
    559:bug?'正确数据应为 69。注错版留下了 34，多出的八个时钟无法弥补。':'写脉冲已撤销，寄存器刚变成 69。后面八个时钟不能再触发写入。',
    772:'第十七个上升沿超出了读数据范围。从机仍被选中，MISO 主动输出 0。到第 836 拍再看。',
    836:'最后一次撤选。和第 772 拍对比，MISO 从主动输出 0 变成了 Z。'
  }
  if(hints[t])return hints[t]
  if(r.cs_n==='1')return '片选为高，MISO 处于高阻态。下方位格保留整帧读数，方便回看。'
  if(r.count>16)return '本帧已经收满十六位。片选没有重新拉低，多出的时钟不会开始新帧。'
  if(r.we==='1')return '寄存器组将在下一个系统上升沿看到这次写。'
  if(!r.rise)return '当前没有新的串行上升沿。每个 SCLK 周期只采样一次。'
  if(r.count<=8)return '当前采样属于报头。第一位决定读写，后面七位是地址。'
  return '第 '+(r.count-8)+' 个数据位，采样 '+f.wire.toUpperCase()+' 上的 '+r[f.wire]+'。'
}

// A local window of measured system samples. Z is a dashed middle line.
function plot(rows,t){
  const start=Math.max(0,Math.min(t-8,rows.length-17))
  const region=rows.slice(start,start+17)
  const x=(t-start)*16+8
  const labels=['SCLK','MOSI','MISO','WE']
  const high=['sclk','mosi','miso','we'].map((k,i)=>{
    const y=v=>i*22+(v==='1'?4:v==='0'?18:11)
    const lines=region.map((r,j)=>{
      const p=j*16,v=y(r[k]),old=y(region[j-1]?.[k]??r[k])
      return `<path d="M${p} ${old}V${v}h16" ${r[k]==='z'?'stroke-dasharray="3 3"':''}/>`
    }).join('')
    return lines
  }).join('')
  const grid=region.map((r,i)=>r.rise?`<path d="M${i*16} 0v88" stroke-dasharray="2 2" opacity=".48"/>`:'').join('')
  return `<div class="spsAxes">${labels.map(s=>'<span>'+s+'</span>').join('')}</div>
    <svg aria-hidden="true" viewBox="0 0 272 88" preserveAspectRatio="none" fill="none" stroke="currentColor">
    <rect x="${x-8}" y="0" width="16" height="88" stroke="none" fill="currentColor" opacity=".16"/>
    ${grid}<g stroke-width="1.8" stroke-linejoin="round">${high}</g></svg>
    <div class="spsScale"><span>${start}</span><span>阴影为第 ${t} 拍</span><span>${start+16}</span></div>`
}

function mount(root,data){
  let bug=0,t=0
  const node=id=>root.querySelector('#spislave'+id)
  const btn=(id,txt)=>`<button type="button" id="spislave${id}">${txt}</button>`
  const jumps={Start:[0,'复位'],HighZ:[140,'撤选'],Cut:[268,'第 15 沿'],Store:[271,'存入'],Read:[364,'读回'],Pulse:[558,'完整写'],Tail:[772,'多余时钟']}
  root.innerHTML=`<div class="spsRow"><h3>从引脚读出一帧</h3><div>${btn('Normal','原版')}${btn('Fault','注错')}${btn('First','首次偏离')}</div></div>
    <p>片选拉低后，每个 SCLK 上升沿收一位。先看报头，再看数据。点选位格可以跳到那次采样。</p>
    <div id="spislaveFrames">${titles.map((s,i)=>btn('Frame'+(i+1),(i+1)+' · '+s)).join('')}</div>
    <div class="spsRow"><b id="spislaveDecoded"></b><small id="spislaveCount"></small></div>
    <div class="spsWords">${[0,1].map(k=>`<div><div class="spsCaption" id="spislaveTitle${k}"></div><div class="spsBits">${Array.from({length:8},(_,i)=>btn('Bit'+(k*8+i),'')).join('')}</div></div>`).join('')}</div>
    <div class="spsRow"><b id="spislaveTime"></b><div>${btn('Prev','上一拍')}${btn('Next','下一拍')}</div></div>
    <input id="spislaveRange" type="range" min="0" max="844" step="1" aria-label="系统时钟采样拍">
    <div class="spsRow" id="spislaveJumps">${Object.entries(jumps).map(([k,v])=>btn(k,v[1])).join('')}</div>
    <div id="spislavePlot"></div>
    <div id="spislavePins"></div>
    <div id="spislaveEvent"></div>
    <p id="spislaveExplain" aria-live="polite"></p>
    <details><summary>查看这一拍的原始记录</summary><pre id="spislaveSource"></pre>
    <small>上升沿后 1 ns 采样。em、ew、eq 是健康参考。无写脉冲时 addr、wd 遮为 00。虚线竖线标出 SCLK 上升沿，MISO 中部短虚线表示高阻态。</small></details>`
  function show(tick){
    t=tick
    const {rows,frames}=data[bug],r=rows[t],f=frames[r.frame]
    Object.assign(root.dataset,{mode:bug?'fault':'normal',tick:t,frame:r.frame+1})
    node('Time').textContent=`第 ${t} 拍 · ${6+t*10} ns`
    node('Range').value=t
    node('Prev').disabled=t===0
    node('Next').disabled=t===844
    const press=(id,value)=>node(id).setAttribute('aria-pressed',String(!!value))
    press('Normal',!bug)
    press('Fault',bug)
    titles.forEach((s,i)=>press('Frame'+(i+1),r.frame===i))
    node('Decoded').textContent=`整帧回看 · ${f.wire==='miso'?'读':'写'}地址 ${f.address} · ${f.data.length===8?f.value:'缺一位'}`
    node('Count').textContent=`已采 ${r.count} / ${f.bits.length} 位`
    node('Title0').textContent='报头 MOSI · '+f.cmd
    node('Title1').textContent='数据 '+f.wire.toUpperCase()+' · '+(f.data.length===8?f.value:'末位未发')
    for(let i=0;i<16;i++){
      const key='Bit'+i,button=node(key),row=f.bits[i]
      const bit=row?.[i<8?'mosi':f.wire]??'×'
      button.disabled=!row
      button.textContent=bit
      button.dataset.seen=String(i<r.count)
      button.setAttribute('aria-label',`第 ${i+1} 位，${row?bit+'，第 '+row.tick+' 拍':'未送出'}`)
      press(key,row&&r.count===i+1&&r.cs_n==='0')
      button.onclick=()=>row&&show(+row.tick)
    }
    node('Plot').innerHTML=plot(rows,t)
    node('Pins').innerHTML=fields.map(([k,label,w])=>`<span data-match="${!w||r[k]===r[w]}">${label}
      <b>${r[k].toUpperCase()}</b>${w&&r[k]!==r[w]?'<small>应为 '+r[w].toUpperCase()+'</small>':''}</span>`).join('')
    node('Event').textContent=(r.cs_n==='1'?'未选中':r.rise?'SCLK 上升沿 · 采样第 '+r.count+' 位':'选中 · 等待下一次采样')+
      (r.we==='1'?' · 写 '+r.addr.toUpperCase()+' ← '+r.wd.toUpperCase():'')
    node('Explain').textContent=explain(t,r,f,bug)
    node('Source').textContent=r.excerpt
  }
  node('Normal').onclick=()=>{bug=0;show(t)}
  node('Fault').onclick=()=>{bug=1;show(t)}
  node('First').onclick=()=>{bug=1;show(270)}
  node('Prev').onclick=()=>show(t-1)
  node('Next').onclick=()=>show(t+1)
  node('Range').oninput=e=>show(+e.target.value)
  titles.forEach((s,i)=>node('Frame'+(i+1)).onclick=()=>show(edges[i]))
  Object.entries(jumps).forEach(([k,[v]])=>node(k).onclick=()=>show(v))
  show(0)
  root.dataset.state='ready'
}

export function spislaveWidget(project,{text,ic,esc}){
  if(project?.id!=='spislave')return ''
  const id=++serial
  requestAnimationFrame(async()=>{
    const root=document.querySelector(`#spislaveLab[data-instance="${id}"]`)
    if(!root)return
    try{
      const files=project.files.filter(x=>x.path==='logs/spislave.fault.log')
      check(files.length===1&&files[0].key&&project.logKey&&files[0].key!==project.logKey)
      const data=await Promise.all([project.logKey,files[0].key].map(async(k,i)=>decode(await text(k),i)))
      if(root.isConnected)mount(root,data)
    }catch{
      root.dataset.state='error'
      root.innerHTML='<p role=alert>SPI 实测记录缺失或与归档不符，已停止回放。请检查原版和注错日志。</p>'
    }
  })
  return `<section id="spislaveLab" data-instance="${id}" data-state="loading" aria-label="SPI 从机逐拍实测">正在核对两份时序记录…</section>`
}
