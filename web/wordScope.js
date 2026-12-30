// Compare three observation windows on the same XSim pin records.
let seq=0
const hex=x=>x.toString(16).toUpperCase().padStart(2,'0')
const bin=x=>x.toString(2).padStart(8,'0')
const signed=x=>x>=128?x-256:x
const need=ok=>{if(!ok)throw Error('Serial trace differs from archive')}
async function pinned(fetch,key,sha){
 const raw=(await fetch(key)).replaceAll('\r','')
 const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(raw))
 need(Array.from(new Uint8Array(digest),v=>v.toString(16).padStart(2,'0')).join('')===sha)
 return raw
}
function decode(log){
 const traces=new Map([8,12].map(w=>[w,{pins:[],words:[]}]))
 for(const [i,line] of log.split('\n').entries()){
  if(!line.startsWith('PIN ')&&!line.startsWith('CHECK '))continue
  const obj=Object.fromEntries(line.split(' ').slice(1).map(pair=>pair.split('=')))
  const {pins,words}=traces.get(+obj.slot)
  const info={line,no:i+1}
  if(line.startsWith('PIN ')){
   const n=+obj.n,ws=+obj.ws,sd=+obj.sd,shift=parseInt(obj.shift,16)
   need(n===pins.length&&ws===Math.floor(n/+obj.slot)%2&&(sd===0||sd===1))
   need(shift===(((pins.at(-1)?.shift||0)*2+sd)&255))
   pins.push({...info,n,ws,sd,shift})
  }else{
   const index=+obj.index,start=index*(+obj.slot)
   const windows=['early','actual','late'].map(v=>parseInt(obj[v],16))
   const expected=parseInt(obj.expected,16)
   need(index===words.length&&windows[1]===expected&&signed(expected)===+obj.signed)
   need(windows.every((v,k)=>pins[start+7+k].shift===v))
   words.push({...info,index,start,expected,windows})
  }
 }
 for(const [slot,t] of traces)need(t.words.length===6&&t.pins.length===slot*6+2)
 need(log.includes('RESULT words=12 correct=12 early_misses=10 late_misses=10'))
 return traces
}
function plot(samples,offset,focus){
 // SD and WS change on falling edges. Rising edges are at cell centers.
 const wave=(field,y)=>samples.map((p,i)=>{
  const v=p[field]?y:y+18
  return (i?'V'+v:'M0 '+v)+'H'+((i+1)*48)
 }).join('')
 const before=samples[0].ws?61:43
 const clock=samples.map((p,i)=>'M'+(i*48)+' 24h24V6h24V24').join('')
 const lines=samples.map((p,i)=>`<path d="M${i*48+24} 6V105" stroke="currentColor" opacity=".18" stroke-dasharray="3 3"/>`).join('')
 const dots=samples.map((p,i)=>`<circle cx="${i*48+24}" cy="${p.sd?80:98}" r="3" fill="var(--blue)"/>`).join('')
 return `<svg viewBox="0 0 480 110" preserveAspectRatio="none" role="img" aria-label="从上到下是时钟、通道选择和数据，圆点为采样位置">
  <rect x="${offset*48}" width="384" height="110" fill="var(--blue)" opacity=".08"/>
  <rect x="${focus*48+1}" y="1" width="46" height="108" rx="5" fill="var(--blue)" fill-opacity=".10" stroke="var(--blue)" stroke-width="1.5"/>
  ${lines}
  <g fill="none" stroke-width="2.4" stroke-linejoin="round">
   <path d="${clock}" stroke="var(--body)"/>
   <path d="M-12 ${before}H0V${samples[0].ws?43:61}${wave('ws',43)}" stroke="var(--green,#14876f)"/>
   <path d="${wave('sd',80)}" stroke="var(--blue)"/>
  </g>${dots}</svg>`
}
function serial(root,log,{link}){
 const traces=decode(log)
 let slot=8,index=2,offset=0,focus=0
 const nav=(name,values)=>values.map(([k,label])=>`<button data-bw-${name}="${k}">${label}</button>`).join('')
 root.innerHTML=`<h3>移动采样窗口</h3>
 <p>先选一个字，再选从哪拍收。蓝色区域是你的 8 位窗口，换起点时光标也会移过去。</p>
 <div class="bwControls">${nav('slot',[[8,'每槽 8 拍'],[12,'每槽 12 拍']])}</div>
 <div class="bwWords">${nav('word',traces.get(8).words.map(w=>[w.index,(w.index%2?'右':'左')+(1+(w.index>>1))+' · '+hex(w.expected)]))}</div>
 <div class="bwControls">${nav('offset',[[0,'从 0 开始'],[1,'从 +1 开始'],[2,'从 +2 开始']])}</div>
 <div id="bwAnchor"></div>
 <div class="bwScope">
  <b>相对</b><div class="bwTen" id="bwNumbers"></div>
  <div class="bwAxis"><b>SCK</b><b>WS</b><b>SD</b></div><div id="bwPlot"></div>
  <b>窗口位</b><div class="bwTen" id="bwPositions"></div>
  <b>读数</b><div class="bwTen" id="bwStream"></div>
 </div>
 <div class="bwSlider"><button id="bwPrev" aria-label="前一个采样点">−</button><input type="range" min="0" max="9" value="0" step="1" id="bwFocus" aria-label="相对采样位置"><button id="bwNext" aria-label="后一个采样点">+</button></div>
 <div id="bwNote" aria-live="polite"></div>
 <div class="bwVerdict" aria-live="polite" id="bwCheck"></div>
 <div class="bwControls"><button id="bwLucky">找一次碰巧通过</button><button id="bwMiss">找一次错读</button></div>
 <details><summary>核对当前拍与整字记录</summary><p>PIN 记录光标所在拍，shift 还可能保留上一字的位。CHECK 到相对 +9 才对照三种窗口的最终读数。</p><pre id="bwRaw"></pre></details>
 <p>采样间距按时钟周期绘制。未测引脚延迟和建立保持时间。<a class="inline" href="https://www.nxp.com/docs/en/user-manual/UM11732.pdf#page=4" target="_blank" rel="noopener noreferrer">I²S 规范第 3 节</a></p>
 ${link('lesson/sv-cast-order','下一步 · 把 85 看成有符号数','inline')}`
 const q=s=>root.querySelector('#bw'+s)
 const mark=(name,value)=>root.querySelectorAll('[data-bw-'+name+']').forEach(b=>b.setAttribute('aria-pressed',String(b.getAttribute('data-bw-'+name)===String(value))))
 const row=func=>Array.from({length:10},(_,j)=>`<span class="${j>=offset&&j<offset+8?'bwOn':''} ${j===focus?'bwNow':''}">${func(j)}</span>`).join('')
 function paint(){
  const t=traces.get(slot),w=t.words[index],pins=t.pins.slice(w.start,w.start+10),sample=pins[focus]
  const {expected}=w,got=w.windows[offset]
  Object.assign(root.dataset,{slot,index,offset,focus,got:hex(got)})
  mark('slot',slot);mark('word',index);mark('offset',offset)
  q('Anchor').textContent='相对 0 = 第 '+w.start+' 拍 · WS '+(pins[0].ws?'↑ 预告右路':'↓ 预告左路')+'。窗口位标出接收端打算把 SD 写到哪一位。'
  q('Plot').innerHTML=plot(pins,offset,focus)
  q('Numbers').innerHTML=row(j=>j)
  q('Positions').innerHTML=row(j=>j<offset||j>offset+7?'·':7+offset-j)
  q('Stream').innerHTML=row(j=>pins[j].sd)
  q('Focus').value=focus
  q('Prev').disabled=!focus
  q('Next').disabled=focus===9
  const part=focus===0?index===0?'开头预留的零':slot===8?'上一字的最低位':'上一槽末尾的补零':focus<=8?'本字的 b'+(8-focus):slot===8?(index===5?'末尾保护字的最高位':'下一字的最高位'):'本槽内的补零'
  q('Note').textContent=`第 ${sample.n} 拍 · WS=${sample.ws}，SD=${sample.sd}，来自${part}。${focus>=offset&&focus<offset+8?'写到窗口 b'+(7+offset-focus)+'。':'在窗口外。'}移位寄存器为 ${hex(sample.shift)}。`
  const errors=t.words.filter(r=>r.windows[offset]!==r.expected).length
  q('Check').innerHTML=`<div><span>期望</span><b>0x${hex(expected)}</b><code>${bin(expected)}</code></div><div><span>收满 8 位</span><b>0x${hex(got)}</b><code>${bin(got)}</code></div><p>${!offset?'早一拍':offset===1?'对齐':'晚一拍'} · ${expected!==got?'此字不匹配':offset===1?'此字匹配':'此字碰巧相同'}。按这一起点读完本组，6 个字中有 ${errors} 个不匹配。</p>`
  q('Lucky').disabled=q('Miss').disabled=offset===1
  q('Raw').textContent='L'+sample.no+'  '+sample.line+'\nL'+w.no+'  '+w.line
 }
 root.onclick=e=>{
  const b=e.target.closest('button')
  if(!b)return
  if(b.hasAttribute('data-bw-slot'))slot=+b.dataset.bwSlot
  else if(b.hasAttribute('data-bw-word'))index=+b.dataset.bwWord
  else if(b.hasAttribute('data-bw-offset')){offset=+b.dataset.bwOffset;focus=offset}
  else if(b.id==='bwNext')focus++
  else if(b.id==='bwPrev')focus--
  else if(b.id==='bwMiss'||b.id==='bwLucky'){
   const t=traces.get(slot)
   for(let step=1;step<=6;step++){
    const r=t.words[(index+step)%6]
    if((r.windows[offset]===r.expected)===(b.id==='bwLucky')){index=r.index;break}
   }
   focus=offset===2?9:0
  }else return
  paint()
 }
 q('Focus').oninput=e=>{focus=+e.target.value;paint()}
 paint()
}
function cast(root,log,{esc,link}){
 const output=log.split('\n').map((s,i)=>({line:s,no:i+1})).filter(r=>r.line.startsWith('RESULT ')||r.line.startsWith('SAMPLE '))
 need(output.length===2&&output[0].line==='SAMPLE low=85 signed=-123 half=-62'&&output[1].line==='RESULT slice=42 cast_before=c2 cast_after=42')
 root.innerHTML=`<h3>先圈出补进来的那一位</h3>
 <p>拖动数值，或点击下方例子。保留 8 位，右移 1 位。蓝色是从左侧补进来的比特。</p>
 <div class="bwControls"><button data-bw-byte="133">85 · 负数</button><button data-bw-byte="82">52 · 正数</button><button data-bw-byte="255">FF · −1</button></div>
 <label id="bwCastLabel" for="bwByte">低字节 <output id="bwCurrent"></output></label><div class="bwSlider"><button id="bwByteDown" aria-label="低字节减一">−</button><input id="bwByte" aria-labelledby="bwCastLabel" type="range" min="0" max="255" value="133"><button id="bwByteUp" aria-label="低字节加一">+</button></div>
 <div id="bwCastRows" aria-live="polite"></div><div id="bwCastNotice"></div>
 <details><summary>查看 XSim 固定输入 85 的证据</summary><pre>${esc(output.map(r=>'L'+r.no+'  '+r.line).join('\n'))}</pre></details>
 ${link('lesson/sv-word-start','回到串行字的采样位置','inline')}`
 const q=s=>root.querySelector('#bw'+s)
 function paint(){
  const x=+q('Byte').value
  q('ByteDown').disabled=x===0
  q('ByteUp').disabled=x===255
  root.dataset.byte=x
  root.querySelectorAll('[data-bw-byte]').forEach(b=>b.setAttribute('aria-pressed',String(+b.dataset.bwByte===x)))
  q('Current').textContent=`0x${hex(x)} · ${bin(x)} · 补码 ${signed(x)}`
  const y=x>>1,z=(signed(x)>>1)&255
  q('CastRows').innerHTML=[['pair[7:0] >>> 1',y],['$signed(pair[7:0]) >>> 1',z],['$signed(pair[7:0] >>> 1)',y]].map(([code,v])=>`<div><code>${code}</code><span><strong>${bin(v)[0]}</strong>${bin(v).slice(1)}</span><b>0x${hex(v)} · ${signed(v)}</b></div>`).join('')
  q('CastNotice').textContent=(x===133?'XSim 的固定输入。三份位串与下方实测一致。':'浏览器按本课的 8 位规则推演，未启动模拟器。')+
   '每行末尾按 8 位补码读结果。'+(y===z?'这个输入看不出先后顺序的区别。':'移位后再转符号无法改变补进来的零。')
 }
 q('Byte').oninput=paint
 q('ByteDown').onclick=()=>{q('Byte').stepDown();paint()}
 q('ByteUp').onclick=()=>{q('Byte').stepUp();paint()}
 root.querySelectorAll('[data-bw-byte]').forEach(b=>b.onclick=()=>{q('Byte').value=b.dataset.bwByte;paint()})
 paint()
}
export function wordScope(entries,isCast,env){
 const token=++seq,id=isCast?'castOrder':'wordScope'
 requestAnimationFrame(async()=>{
  const root=document.querySelector('#'+id+'[data-token="'+token+'"]')
  if(!root)return
  try{
   const ex=entries.find(e=>e.id===(isCast?'shift-cast':'serial-window'))
   const [log]=await Promise.all([pinned(env.text,ex.logKey,ex.logSha),pinned(env.text,ex.key,ex.sourceSha)])
   if(!root.isConnected)return
   ;(isCast?cast:serial)(root,log,env)
   root.dataset.state='ready'
  }catch{
   root.dataset.state='error'
   root.innerHTML='<p role="alert">无法核对 XSim 源码或观测记录，请检查本地文件。</p>'
  }
 })
 return `<section class="bwLab" id="${id}" data-state="loading" data-token="${token}">正在核对实测记录…</section>`
}
