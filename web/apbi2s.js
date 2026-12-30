// APB visits are numbered 1..25. The reader keeps a zero-based index, not a PCLK time.
let token=0
const ensure=ok=>{if(!ok)throw Error('Unexpected APB or I²S observation')}
const hex=(v,n=2)=>v.toString(16).toUpperCase().padStart(n,'0')
const ids=['logs/apbi2s.log','logs/apbi2s.fault.log','logs/timing.log','probe.sv','vendor/apbi2s/apb_i2s/rtl/verilog/apb_i2s.v']
const pins=[
 "e9c3313775bdc1083030b8c42b56aac66d7eee7b4091ee0b4e098704c5f8f48b",
 "ce7cf7baa87d8ab586a4e8e125e81e10b9564702c2661477f3013f60be3ae3cd",
 "87bf1d5a5686d1c7abf4f1e6a5cb70f45362d0968cfefe5df51419ef06aef838",
 "7ad8fc78013cac9c9bec444828fa41511d9bfe5ce7727be4b11d5f377c0caa8d",
 "ab3bb004d9eff367eaf615cfac4ef6784710d2699d1c33619faa25018dbfe491"
]
const regs={4:'CTRL',12:'STATUS',16:'THRESH',20:'IRQ_EN',24:'IRQ_PEND',28:'TXDATA',40:'FORMAT'}
async function fetchFiles(project,text){
 const jobs=ids.map(async(path,i)=>{
  const entry=project.files.find(f=>f.path===path)
  const raw=(await text(entry.key)).replaceAll('\r','')
  const buf=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(raw))
  ensure(Array.from(new Uint8Array(buf),b=>b.toString(16).padStart(2,'0')).join('')===pins[i])
  return raw.split('\n')
 })
 return Promise.all(jobs)
}
function readTrace(lines,fault){
 const bus=[],frames=[],errors=[]
 const values=line=>Object.fromEntries(line.split(' ').slice(1).map(s=>s.split('=')))
 let fifo=[],threshold=0,enable=0,sticky=0,format=2
 for(const [i,line] of lines.entries()){
  const evidence='L'+(i+1)+'  '+line
  if(line.startsWith('APB step=')){
   const r=values(line)
   const step=+r.step,tick=+r.tick,addr=parseInt(r.addr,16),wr=+r.wr,lanes=parseInt(r.strb,16)
   const value=parseInt(r.data,16),pre=+r.irq_pre,post=+r.irq_post
   ensure(step===bus.length+1&&regs[addr]&&Number.isInteger(value))
   if(step===12||step===18)fifo.shift()
   if(wr){
    if(addr===28&&lanes===15)fifo.push(value)
    if(addr===16)threshold=value
    if(addr===20)enable=value
    if(addr===24){
     const event=tick===1065?4:0
     const clear=lanes&1?value&4:0
     sticky=fault?(sticky|event)&~clear:event|(sticky&~clear)
    }
    if(addr===40&&tick<41)format=value
   }
   const pend=sticky|Number(fifo.length<=threshold)
   ensure(post===Number(!!(pend&enable)))
   if(!wr&&addr===24)ensure(pend===value)
   if(!wr&&addr===40)ensure(format===value)
   if(!wr&&addr===12)ensure((value&0x1ff)===fifo.length)
   bus.push({step,tick,addr,wr,lanes,value,pre,post,evidence,pend,enable,threshold,fifo:[...fifo]})
  }else if(line.startsWith('FRAME index=')){
   const r=values(line)
   ensure(+r.index===frames.length+1&&+r.last-Number(r.first)===504&&r.right+r.left===r.word)
   frames.push({...r,evidence})
  }else if(line.startsWith('IRQ_MISMATCH ')||line.startsWith('READ_MISMATCH ')){
   errors.push({step:+values(line).step,evidence})
  }
 }
 ensure(bus.length===25&&frames.length===3&&errors.length===(fault?3:0))
 ensure(lines.includes('FINAL start=41 transactions=25 frames=3 samples=193 errors='+(fault?3:0)))
 return {bus,frames,errors}
}
const prompts=[
 '先读格式寄存器。这里的复位值 2 对应每路 32 个位时钟，数据占 16 位，首位延后一拍。',
 '队列为空，TX_LOW 有效。还没有开启对应中断，IRQ 可以为 0。',
 '只允许 TX_LOW 发通知。没有写数据，IRQ 也会拉高。',
 'PSTRB=3 只选择低两个字节。这份设计只让完整的四字节写进入 TX FIFO。下一笔查 STATUS。',
 '刚才的部分写被忽略，STATUS[8:0]仍为 0。',
 '低水位门限改为 1，队列长度小于或等于 1 时都满足条件。',
 '完整写入第一个字。队列长度等于门限，低水位仍然成立。低半字 8001 将先送到左路。',
 'STATUS[8:0]为 1。用它核对上次写入实际进队的数量。',
 '第二次完整写入，队列长度超过门限，IRQ 降低。此时还没有开始移出。',
 'STATUS[8:0]为 2。三次尝试写 TXDATA，只有两次真正入队。',
 '开启发送。下一 PCLK 开始第一帧，先取走第一笔数据。',
 '第一帧已取走一个字。队列剩 1 项，又满足低水位条件。',
 '尝试在运行期间写 FORMAT。总线受理并不保证这个字段改变，下一笔看回读。',
 '读回仍为 2。当前传输期间格式配置锁定，上一笔写入的 8 没有生效。',
 '向实时水位位写 1，无法消除当前队列过低这一事实。',
 '只允许 TX_UNDER 通知。此刻有低水位，但尚未欠载，所以 IRQ 降低。',
 '读回 PEND=1。把原因位与 IRQ_EN 相与，能解释当前输出。',
 '第二帧已取走剩余的字。队列空了，当前帧仍在送出，尚未再次请求数据。',
 '空队列与欠载不同。观察下一帧开始时有无新的数据可取。',
 '第三帧开始却没有数据，硬件要置位 TX_UNDER。此时软件恰好写 1 清同一位。先看沿后 IRQ，再读下一笔。',
 '这次读回能证实上一拍谁获胜。bit 0 是水位，bit 2 是欠载事件。',
 '再次写 1 清除 bit 2。这次没有新事件，两组执行后的 IRQ 都为 0。',
 'PEND 只剩实时水位。只看这次读回会错过前一次竞争。',
 '停止发送。第三帧仍会收完，最后再查状态。',
 '最后一笔状态读回是 0。三帧数据一致，也不能代替检查先前的 IRQ。'
]
function build(root,files,{esc,link,modal},initial){
 const [normal,fault,clock,probe,rtl]=files
 const runs=[readTrace(normal,false),readTrace(fault,true)]
 ensure(runs[0].frames.every((f,i)=>f.word===runs[1].frames[i].word))
 ensure(runs[0].bus.findIndex((r,i)=>r.post!==runs[1].bus[i].post)===19)
 ensure(runs[0].bus.findIndex((r,i)=>r.value!==runs[1].bus[i].value)===20)
 const q=id=>root.querySelector('#apbi2s'+id)
 let index=initial,mode=0
 const steps=[[3,'部分写'],[9,'检查入队'],[14,'水位清除'],[18,'队列空'],[19,'抢同一拍'],[20,'后续读回'],[21,'最后一次清除']]
 root.innerHTML=`<h3>两次写入，三帧发送</h3>
 <p>沿着 25 次 APB 访问查 FIFO、串行字和中断。横轴按访问序号前进，相邻两笔的时钟间隔可能不同。</p>
 <div class="aiButtons"><button id="apbi2sNormal">正常组</button><button id="apbi2sFault">注错组</button><button id="apbi2sDiff">首个 IRQ 差异</button></div>
 <div class="aiKey"><b id="apbi2sCounter"></b><span id="apbi2sClock"></span></div>
 <div class="aiSlider"><button id="apbi2sPrev" aria-label="上一次访问">−</button><input type="range" id="apbi2sRange" min="0" max="24" step="1" aria-label="APB 访问"><button id="apbi2sNext" aria-label="下一次访问">+</button></div>
 <div class="aiButtons">${steps.map(([x,label])=>`<button data-ai-step="${x}">${x+1} · ${label}</button>`).join('')}</div>
 <div class="aiAccess" aria-live="polite">
 <b id="apbi2sReg"></b><code id="apbi2sData"></code>
 <div class="aiQueue" id="apbi2sFifo"></div><p id="apbi2sNote"></p></div>
 <h4>同一笔访问，两组结果</h4>
 <div id="apbi2sCompare"></div>
 <div class="aiButtons"><button id="apbi2sNoteHere" data-rd-work-note>记下这笔访问</button></div>
 <p>IRQ 前值取自 ACCESS 完成沿，后值在该沿后 1 ns 采样。队列与待处理位由课堂规则推导，状态读回和 IRQ 来自探针。</p>
 <details open><summary>三帧串行读数</summary>
 <p>这里列出整场仿真。左路先传低 16 位，右路再传高 16 位。点击一帧可查对应的总线操作。</p>
 <div id="apbi2sFrames"></div><p>第三帧开始时没有新字，发出两个零。两组的三个串行字完全一样。</p></details>
 <details><summary>查看当前访问的原始行号</summary>
 <pre id="apbi2sRaw"></pre>
 <div class="aiButtons"><button id="apbi2sProbe">探针如何采样</button><button id="apbi2sRtl">中断逻辑</button></div></details>
 <details><summary>为什么不能只读退出码和时间标签</summary>
 <p>上游测试台通过 $finish 收尾，故障组也可能退出 0。要逐项核对测试名和仿真结论。原日志在 %t 后写死 ns，部分行把实际时间放大十倍。下方是独立观测，不与课堂的 PCLK 计数混用。</p>
 <div class="aiButtons"><button id="apbi2sReadTime">正常 APB 读</button><button id="apbi2sFaultTime">故障上报</button></div>
 <div id="apbi2sTimes"></div>${link('lesson/sv-time-label','在 SV 中复现时间标签错误','inline')}</details>
 <div class="aiButtons">${link('lesson/sv-word-start','先看 8 位采样窗口','inline')}${link('lesson/w1c-priority','复习写 1 清零','inline')}</div>`
 const show=(name,rows,lo,hi)=>modal(`<h2>${name}</h2><pre class="aiSource">${esc(rows.slice(lo-1,hi).map((s,j)=>String(lo+j).padStart(3,' ')+'  '+s).join('\n'))}</pre>`)
 q('Probe').onclick=()=>show('probe.sv',probe,27,129)
 q('Rtl').onclick=()=>show('apb_i2s.v',rtl,576,592)
 function timing(bad){
  const lines=clock.map((line,i)=>({line,i})).filter(r=>r.line.startsWith('OBS '+(bad?'error':'read')+'_ns='))
  ensure(lines.length===2)
  const all=lines.map(({line,i},k)=>{
   const [value,stamp]=[line.match(/real_ns=(\d+\.0)/)[1],line.match(/fmt_t=(\d+)/)[1]]
   ensure(+stamp===+value*(k?1:10))
   return `<b>${k?'设为 ns 后':'上游默认'} · 实测 ${value} ns</b><pre>L${i}  ${esc(clock[i-1])}\nL${i+1}  ${esc(line)}</pre>`
  })
  q('Times').innerHTML=all.join('')
  q('ReadTime').setAttribute('aria-pressed',String(!bad))
  q('FaultTime').setAttribute('aria-pressed',String(bad))
 }
 q('ReadTime').onclick=()=>timing(false)
 q('FaultTime').onclick=()=>timing(true)
 timing(false)
 function paint(){
  const run=runs[mode],r=run.bus[index],a=runs[0].bus[index],b=runs[1].bus[index]
  Object.assign(root.dataset,{mode:mode?'fault':'normal',tick:index,step:r.step,clock:r.tick})
  q('Normal').setAttribute('aria-pressed',String(!mode))
  q('Fault').setAttribute('aria-pressed',String(!!mode))
  root.querySelectorAll('[data-ai-step]').forEach(node=>node.setAttribute('aria-pressed',String(+node.dataset.aiStep===index)))
  q('Prev').disabled=index===0
  q('Next').disabled=index===24
  q('Range').value=index
  q('Range').setAttribute('aria-valuetext','第 '+r.step+' 笔，PCLK 计数 '+r.tick)
  q('Counter').textContent='第 '+r.step+' / 25 笔'
  q('Clock').textContent='PCLK 计数 '+r.tick
  q('Reg').textContent=(r.wr?'写入 ':'读回 ')+regs[r.addr]+' · 0x'+hex(r.addr)
  q('Data').textContent='0x'+hex(r.value,8)+(r.wr?'　PSTRB='+r.lanes.toString(2).padStart(4,'0'):'')
  q('Fifo').innerHTML='<span>推导的队列 · 队首在左</span>'+(r.fifo.length?r.fifo.map(x=>'<code>'+hex(x,8)+'</code>').join(''):'<code>空</code>')
  q('Note').textContent=prompts[index]
  q('Compare').innerHTML=[a,b].map((v,j)=>`<div class="${mode===j?'aiChosen':''}">
   <b>${j?'注错':'正常'}</b><span>IRQ ${v.pre} → ${v.post}</span>
   <span>PEND 0x${hex(v.pend)}</span><span>EN 0x${hex(v.enable)}</span>
   ${!v.wr?'<code>读回 '+hex(v.value,8)+'</code>':''}</div>`).join('')+
   `<p class="${a.post!==b.post||a.value!==b.value?'aiDiff':''}">${index===19?'首个差异在写入后，注错组丢了新欠载通知。':index===20?'PEND 读回也不同。0x05 与 0x01 只差 bit 2。':index===21?'沿前仍不同，沿后都清零。':'两组的本次总线数据与 IRQ 读数一致。'}</p>`
  q('Frames').innerHTML=run.frames.map((f,j)=>`<button data-ai-frame="${j}"><b>帧 ${j+1}</b><span>左 ${f.left.toUpperCase()}</span><span>右 ${f.right.toUpperCase()}</span><small>PCLK ${f.first}–${f.last}</small><small>${['第 7 笔写入','第 9 笔写入','第 20 笔欠载'][j]} · L${f.evidence.split(' ')[0].slice(1)}</small></button>`).join('')
  q('Raw').textContent=['正常  '+a.evidence,'注错  '+b.evidence,...runs[1].errors.filter(e=>e.step===r.step).map(e=>'注错  '+e.evidence),...run.frames.map(v=>v.evidence)].join('\n')
 }
 root.addEventListener('click',e=>{
  const btn=e.target.closest('button')
  if(!btn)return
  if(btn.id==='apbi2sNormal')mode=0
  else if(btn.id==='apbi2sFault')mode=1
  else if(btn.id==='apbi2sDiff'){mode=1;index=19}
  else if(btn.id==='apbi2sNext')index++
  else if(btn.id==='apbi2sPrev')index--
  else if(btn.dataset.aiStep!==undefined)index=+btn.dataset.aiStep
  else if(btn.dataset.aiFrame!==undefined){
   index=[6,8,19][+btn.dataset.aiFrame];q('Counter').scrollIntoView({block:'center'})
  }else return
  paint()
 })
 q('Range').oninput=e=>{index=+e.target.value;paint()}
 paint()
}
export function apbi2sWidget(project,env,irq=false){
 const id=++token
 requestAnimationFrame(async()=>{
  const root=document.querySelector('#apbi2sLab[data-id="'+id+'"]')
  if(!root)return
  try{
   const files=await fetchFiles(project,env.text)
   if(!root.isConnected)return
   build(root,files,env,irq?18:3)
   root.dataset.state='ready'
  }catch{
   root.dataset.state='error'
   root.innerHTML='<p role="alert">APB、串行帧、时间证据或源码未通过核对，请检查本地归档。</p>'
  }
 })
 return `<section id="apbi2sLab" data-id="${id}" data-state="loading">正在核对两份探针记录与上游时间对照…</section>`
}
