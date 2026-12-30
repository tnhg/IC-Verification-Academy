let serial=0
const stamps=['3cb6effdc96ea38e0807a5d23e82ba7732747211eb124d427d8b95fb2d51e4d4','e21d0ff0eccf2d686ba36bbe8e55d7b910f205dc61cc9aa920c1f0f3323979a4']
const fields=['地址','地址反码','命令','命令反码']
const starts=[0,216010]
const first=56250
const unit=1125
const fmt=n=>n.toLocaleString('en-US')
const hex=n=>n.toString(16).padStart(2,'0').toUpperCase()
function check(value){if(!value)throw new Error('nec evidence')}

// Detect envelope edges on the output pins. Do not treat all TRACE rows as transitions.
function frame(rows,start){
  const end=start+216000
  const samples=rows.filter(r=>start<=r.tick&&r.tick<=end)
  check(samples[0].tick===start&&samples.at(-1).tick===end&&samples.at(-1).busy===0)
  check(samples.slice(0,-1).every(r=>r.busy===1))
  const edge=samples.filter((r,i)=>!i||r.env!==samples[i-1].env)
  check(edge.length===68&&edge[0].env===1&&edge[1].tick===start+18000&&edge[2].tick===start+27000)
  check(edge[66].tick===start+135000&&edge[67].tick===start+136125)
  const bits=Array.from({length:32},(_,i)=>{
    const [mark,space,next]=edge.slice(2+2*i,5+2*i).map(x=>x.tick)
    const width=(next-space)/unit
    check(space-mark===unit&&[1,3].includes(width))
    return {mark,space,next,width,value:Number(width===3)}
  })
  const bytes=fields.map((_,k)=>hex(bits.slice(8*k,8*k+8).reduce((v,b,i)=>v+(b.value<<i),0)))
  return {start,end,bits,bytes}
}
async function decode(raw,bug){
  const text=raw.replaceAll('\r\n','\n')
  const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text))
  check(Array.from(new Uint8Array(hash),v=>v.toString(16).padStart(2,'0')).join('')===stamps[bug])
  const rows=[]
  text.split('\n').forEach((line,i)=>{
    if(!line.startsWith('TRACE '))return
    const row=Object.fromEntries(line.split(' ').slice(1).map(part=>{
      const [key,value]=part.split('=')
      return [key,key==='din'?value.toUpperCase():+value]
    }))
    check(!rows.length||row.tick>rows.at(-1).tick)
    rows.push({...row,excerpt:(i+1)+'   '+line})
  })
  check(rows.length===(bug?188:172)&&rows.at(-1).tick===432037)
  const diff=rows.find(r=>r.busy!==r.wb||r.env!==r.we||r.ir!==r.wi)
  check(bug?diff?.tick===first:!diff)
  const frames=starts.map(start=>frame(rows,start))
  check(frames[0].bytes.join(' ')===(bug?'A5 A5 3C C3':'A5 5A 3C C3'))
  check(frames[1].bytes.join(' ')===(bug?'5A 5A 69 96':'5A A5 69 96'))
  return {frames,rows:rows.filter(r=>r.tick>=0)}
}

function closest(rows,t){
  return rows.reduce((a,b)=>Math.abs(b.tick-t)<Math.abs(a.tick-t)?b:a)
}
function note(t,r,bit){
  const events={
    0:'第一次发送已启动。包络为 1，但载波此刻为低，IR_OUT 也是 0。第 13 拍再看。',
    13:'载波升高，IR_OUT 跟着升高。包络仍为 1，还没有发出第一个数据位。',
    2000:'LOAD_ADDR 引脚变高，输入 5A。再过两拍，发送器才会采用这个地址。',
    2002:'忙时装入新地址 5A。第一帧已锁存 A5，第二帧才用 5A。切换上方帧号核对解码结果。',
    6002:'忙时遇到新的发送事件，命令 81 被忽略。这个请求不会排队。',
    18000:'引导段的 16 格闪烁结束。8 格静默之后，从地址最低位开始发送。',
    27000:'第 0 位从这里开始。先量一格高电平，再看静默是几格。',
    55125:'地址反码的最低位进入静默。正常应持续一格，也就是 1,125 拍。',
    56249:'两份实测仍相同。这是正常短静默的最后一拍。',
    56250:r.env?'原版在这一拍开始下一位。切到注错，比较同一拍的包络。':'首次偏离。正常包络应升高，实测仍为低。反码第 0 位的静默过长。',
    136125:'停止脉冲已经结束。余下 71 格都是静默，但 BUSY 仍为 1。',
    215998:'SEND 变高，输入命令 42。沿前仍忙，接下来要等同步事件到达。',
    215999:'BUSY 仍是 1。下一拍判定发送请求时，控制器看到的就是这个沿前状态。',
    216000:'沿前仍忙，命令 42 未被接受。沿后 BUSY 才变成 0，帧长正好 108 ms。',
    216001:'SEND 仍为高，但没有新的上升事件。发送器保持空闲。',
    216008:'新的 SEND 上升，输入命令 69。再经过两拍才会看到 BUSY 变高。',
    216010:'新请求启动第二帧。忙时装入的 5A 生效，命令为 69。命令 81、42 都没有排队。',
    432010:'第二帧结束，同样历时 216,000 拍。两帧都要单独比对每个字节。',
    432020:'第三帧刚刚开始。下一次复位会打断它，回放上方只列两帧完整解码。',
    432029:'第三帧的引导脉冲仍在发送。下一拍将同步复位。',
    432030:'同步复位生效。BUSY、ENVELOPE、IR_OUT 一同清零，第三帧按取消处理。',
    432037:'复位释放后仍保持空闲。实测到此结束。'
  }
  if(events[t])return events[t]
  if(!r.rst_n)return '同步复位期间，三个输出保持为 0。'
  if(!r.busy)return '发送器空闲。新的请求到达同步链末端后才可能触发发送。'
  const k=t-(t>=432020?432020:t>=216010?216010:0)
  if(k<27000)return '引导段先闪烁 16 格，接着静默 8 格。包络描述整串闪烁，IR_OUT 会在其中反复翻转。'
  if(k>=135000)return k>=136125?'包络回到 0，帧尾静默尚未结束。':'停止脉冲持续一格，之后还有 71 格静默。'
  return r.env!==r.we?'这拍实测包络与期望不同。比较两条轨迹，检查是哪个静默段被拉长或缩短。':
    `当前查看从 0 起编号的第 ${bit} 位。按位比较时要同时核对数值与起止拍。`
}
function pulse(b,title,active){
  const x=10+70*(1+b.width)
  return `<div class="necPulse" data-active="${active}" aria-label="${title}，高一格，静默${b.width}格，数值${b.value}">
    <div><b>${title}</b><span>静默 ${b.width} 格 → ${b.value}</span></div>
    <svg viewBox="0 0 300 44" aria-hidden="true" focusable="false">
      <rect x="10" y="7" width="70" height="30" fill="currentColor" opacity=".13"/>
      <rect x="80" y="7" width="${x-80}" height="30" fill="currentColor" opacity=".05"/>
      ${[10,80,150,220,290].map(v=>`<path stroke="currentColor" opacity=".34" stroke-dasharray="2 3" d="M${v} 1v42"/>`).join('')}
      <path stroke="currentColor" stroke-linejoin="round" stroke-width="3" fill="none" d="M10 37V7H80V37H${x}V7"/>
    </svg><span>${fmt(b.mark)} 起 · ${fmt(b.space)} 落 · ${fmt(b.next)} 升</span></div>`
}

function mount(root,data,esc){
  let bug=0,tick=0
  const get=s=>root.querySelector('#nec'+s)
  const btn=(id,label)=>`<button type="button" id="nec${id}">${label}</button>`
  root.innerHTML=`<div class="necRow"><h3>量一段静默</h3><div>${btn('Normal','原版')}${btn('Fault','注错')}${btn('First','首次偏离')}</div></div>
    <p>两帧都是 108 ms。点选一个字节，再读它的八位。每位先亮一格，随后静默一格表示 0，三格表示 1。</p>
    <div class="necRow"><div>${btn('Frame1','第一帧')}${btn('Frame2','第二帧')}</div><span id="necIntegrity"></span></div>
    <div id="necFields">${fields.map((s,i)=>btn('Byte'+i,`<span>${s}</span><b></b>`)).join('')}</div>
    <div class="necRow"><span id="necField"></span><small>先发低位 →</small></div>
    <div id="necBits">${Array.from({length:8},(_,i)=>btn('Bit'+i,'<small></small><b></b>')).join('')}</div>
    <div id="necMeasure"></div>
    <div id="necCompare"></div>
    <p class="necHint">两图按各自位起点对齐。每格 1,125 拍，约 562.5 µs。末尾上升沿表示下一段开始。</p>
    <div class="necRow"><b id="necTime"></b><div>${btn('Prev','上一处')}${btn('Next','下一处')}</div></div>
    <input id="necRange" aria-label="按拍号查找最近的实测点" type="range" min="0" max="432037" value="0">
    <div class="necJump">${[['Start','起点'],['Load','换地址'],['Busy','忙时发送'],['Last','帧尾请求'],['Reset','帧中复位']].map(x=>btn(...x)).join('')}</div>
    <div id="necPins"></div><p id="necExplain" aria-live="polite"></p>
    <details><summary>展开实测原文与采样口径</summary><pre id="necSource"></pre>
      <p>平台在原版与故障副本的外部引脚各检查 432,054 拍。回放拍号从第一次 BUSY 上升沿起算。滑块对齐到真实记录的关键点，两处可能相隔多拍。wb、we、wi 是三个输出应有的值。</p>
      <p>按键高电平保持四拍，输入数据也保持稳定。同步事件和帧字段依据源码及输出边沿判读。上游四个测试另行计时。</p></details>`
  function render(target){
    const {rows,frames}=data[bug]
    const row=closest(rows,target)
    tick=row.tick
    const idx=rows.indexOf(row), f=Number(tick>=starts[1])
    const {bits,bytes}=frames[f]
    const active=bits.findIndex(b=>tick<b.next)
    const bit=tick===first?8:active<0?31:active
    const field=Math.floor(bit/8),b=bits[bit]
    const cancelled=tick>=432020
    Object.assign(root.dataset,{mode:bug?'fault':'normal',tick,frame:f+1,bit,bytes:bytes.join(' ')})
    function press(id,on){get(id).setAttribute('aria-pressed',String(on))}
    press('Fault',bug===1);press('Normal',bug===0)
    press('Frame1',!f&&!cancelled);press('Frame2',!!f&&!cancelled)
    get('Integrity').textContent=cancelled?'保留第二帧解码':(bug?'地址反码不符':'两个反码都相符')
    fields.forEach((name,i)=>{
      const key='Byte'+i
      press(key,field===i)
      get(key).querySelector('b').textContent=bytes[i]
      get(key).setAttribute('aria-label',name+' '+bytes[i])
    })
    get('Field').textContent=`${fields[field]} · 第 ${8*field} 至 ${8*field+7} 位`
    for(let i=0;i<8;i++){
      const k=8*field+i,key='Bit'+i
      press(key,k===bit)
      get(key).querySelector('small').textContent=k
      get(key).querySelector('b').textContent=bits[k].value
      get(key).setAttribute('aria-label',`第 ${k} 位，值 ${bits[k].value}`)
    }
    get('Measure').textContent=`第 ${bit} 位 · ${fmt(b.next)} − ${fmt(b.space)} = ${fmt(b.next-b.space)} 拍`
    get('Compare').innerHTML=data.map(({frames},i)=>pulse(frames[f].bits[bit],i?'注错':'原版',i===bug)).join('')
    get('Time').textContent=`第 ${fmt(tick)} 拍 · ${fmt(tick/2)} µs`
    get('Range').value=tick
    get('Range').setAttribute('aria-valuetext',get('Time').textContent)
    get('Prev').disabled=idx===0
    get('Next').disabled=idx===rows.length-1
    get('Pins').innerHTML=[['BUSY',row.busy,row.wb],['ENVELOPE',row.env,row.we],['IR_OUT',row.ir,row.wi]].map(([s,v,w])=>
      `<div data-match="${v===w}">${s}<b>${v}${v!==w?' · 应为 '+w:''}</b></div>`).join('')
    get('Explain').textContent=note(tick,row,bit)
    get('Source').innerHTML=esc((bug?'nec.fault.log':'nec.log')+'\n'+row.excerpt)
  }
  const select=i=>{
    const bit=data[bug].frames[+root.dataset.frame-1].bits[i]
    // At 56250 the comparison is anchored to the end of bit 8.
    render(bit.mark===first?bit.space:bit.mark)
  }
  const move=d=>{
    const rows=data[bug].rows
    render(rows[rows.findIndex(r=>r.tick===tick)+d]?.tick??tick)
  }
  const jump={Start:0,Load:2002,Busy:6002,Last:216000,Reset:432030,Frame1:0,Frame2:216010}
  Object.entries(jump).forEach(([id,t])=>get(id).onclick=()=>render(t))
  for(let i=0;i<4;i++)get('Byte'+i).onclick=()=>select(i*8)
  for(let i=0;i<8;i++)get('Bit'+i).onclick=()=>select(Math.floor(+root.dataset.bit/8)*8+i)
  get('Normal').onclick=()=>{bug=0;render(tick)}
  get('Fault').onclick=()=>{bug=1;render(tick)}
  get('First').onclick=()=>{bug=1;render(first)}
  get('Prev').onclick=()=>move(-1)
  get('Next').onclick=()=>move(1)
  get('Range').oninput=e=>render(+e.target.value)
  get('Range').onkeydown=e=>{
    if(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key)){
      e.preventDefault()
      move(['ArrowLeft','ArrowDown'].includes(e.key)?-1:1)
    }
  }
  render(0)
  root.dataset.state='ready'
}

export function necWidget(project,{text,ic,esc}){
  if(project?.id!=='nec')return ''
  const id=++serial
  requestAnimationFrame(async()=>{
    const root=document.querySelector(`#necLab[data-instance="${id}"]`)
    if(!root)return
    try{
      const files=project.files.filter(x=>x.path==='logs/nec.fault.log')
      check(files.length===1&&files[0].key&&project.logKey&&files[0].key!==project.logKey)
      const data=await Promise.all([project.logKey,files[0].key].map(async(k,i)=>decode(await text(k),i)))
      if(root.isConnected)mount(root,data,esc)
    }catch{
      root.dataset.state='error'
      root.innerHTML='<p role=alert>NEC 实测记录缺失或与归档不符，已停止回放。请检查原版和注错日志。</p>'
    }
  })
  return `<section id="necLab" data-instance="${id}" data-state="loading" aria-label="NEC 实测包络判读">正在核对两份时序记录…</section>`
}
