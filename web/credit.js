// Replay the frozen 3-deep diagnostic and the separate 8-deep upstream UVM run.
let serial=0
const hashes=['9df56bdae40ce3e0d97716ae39b4b5f8806a909b05fa03cc18df697b9f006962',
  '1bfd70c1b7d031eb44fecb13625999593eaa04640302708402a16a17053763d8',
  'ec7f3fec2a71dff631ac0f9039f06b372781acd7756bff298abac645a5cace17']
function check(ok){if(!ok)throw Error('CreditBridge data mismatch')}
async function verified(body,index){
 const s=body.replaceAll('\r\n','\n')
 const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(s))
 check([...new Uint8Array(digest)].map(b=>b.toString(16).padStart(2,'0')).join('')===hashes[index])
 return s.split('\n')
}
const short=v=>v?v.slice(6).toUpperCase():'—'
const tag=v=>v?short(v).split('/')[0]:'—'
function parse(lines,bug){
 const pattern=/^TRACE tick=(\d+) rst=(\d) valid=(\d) ready=(\d) in=(\w+\/\w\/\d) ret=(\d) credits=(\d) push=(\d) send=(\d) out=(\w+\/\w\/\d) level=(\d)$/
 const next=/^AFTER tick=(\d+) credits=(\d) level=(\d) link=(\d) head=(\w+\/\w\/\d)$/
 const rows=[],queue=[]
 let left=0,held,seen=0,sent=0,flushed=0
 for(const [i,line] of lines.entries()){
   if(!line.startsWith('TRACE '))continue
   const [,n,r,v,rd,input,ret,credits,push,send,output,level]=line.match(pattern)
   const t=Number(n),before=queue.slice()
   const row={t,rst:+r,valid:+v,ready:+rd,input,ret:+ret,credits:+credits,push:+push,send:+send,output,before,raw:line}
   const expected=queue[0]
   check(t===rows.length&&queue.length===+level&&left===row.credits)
   check(!held||row.rst||row.valid&&held===input)
   check(row.send===Number(!!(expected&&left&&!row.rst)))
   check(row.ready===Number(queue.length<3||!!row.send))
   check(row.push===Number(!!(row.ready&&row.valid&&!row.rst)))
   if(bug&&t===9){
     check(expected==='000000b2/7/1'&&output==='000000c2/1/1'&&lines[i+1].includes('BEAT_MISMATCH tick=9'))
     row.halt=lines[i+1]
     row.raw+='\n'+row.halt
   }else{
     held=row.valid&&!row.ready&&!row.rst?input:null
     if(row.rst){flushed+=queue.length;queue.length=0;left=2}
     else{
       if(row.send){check(queue.shift()===output);sent++;left--}
       if(row.push){queue.push(input);seen++}
       left+=row.ret
     }
     const [,number,afterCredit,afterLevel,link,head]=lines[i+1].match(next)
     check(+number===t&&left===+afterCredit&&queue.length===+afterLevel&&left>=0&&left<=2)
     check(+link===Number(!!(queue.length&&left)))
     if(+link)check(head===(bug&&t===8?'000000c2/1/1':queue[0]))
     Object.assign(row,{after:queue.slice(),left,head:+link?head:null,seen,sent,flushed})
     row.raw+='\n'+lines[i+1]
   }
   rows.push(row)
 }
 check(bug?rows.length===10&&rows.at(-1).halt:rows.length===20&&seen===8&&sent===7&&flushed===1&&!queue.length)
 return rows
}
function parseReset(lines){
 const q=[],events=new Map()
 let discarded=0,received=0,sent=0
 for(const line of lines){
   const r=line.match(/ @ (\d+): .* \[SB_(INPUT|OUTPUT|RESET)\] (.+)$/)
   if(!r)continue
   const [,clock,kind,msg]=r
   const t=+clock
   if(!events.has(t))events.set(t,{before:q.slice(),lines:[]})
   const event=events.get(t)
   event.lines.push(line)
   if(kind==='RESET'){
     event.flush=q.splice(0)
     discarded+=event.flush.length
   }else{
     const [,when,data,last,size]=msg.match(/^t=(\d+) data=([a-f0-9]{8}) last=([01]) q=(\d+)$/)
     check(+when===t)
     const item=data.toUpperCase()+'/'+last
     if(kind==='INPUT'){q.push(item);received++}
     check(+size===q.length)
     if(kind==='OUTPUT'){check(q.shift()===item);sent++}
   }
   event.after=q.slice()
 }
 check(received===11&&sent===10&&discarded===1&&!q.length&&events.get(55).flush[0]==='A0000002/0')
 const finish=lines.find(s=>s.includes('[SB_ACTIVITY] accepted_inputs=11 observed_outputs=10 pending=0'))
 check(finish&&lines.some(s=>s.includes('Verilator: $finish at 275ps')))
 events.set(275,{before:[],after:[],lines:[finish]})
 return events
}
function mount(root,normal,fault,events,{esc,ic}){
 const $=s=>root.querySelector(s)
 const node=(beat,title='')=>beat?`<b class="cbToken" title="${esc(beat)}">${tag(beat)}<small>${short(beat).slice(3)}</small></b>`:`<b class="cbBlank">${title||'—'}</b>`
 const fifo=q=>`<div class="cbQueue">${[0,1,2].map(n=>node(q[n],'空')).join('')}</div>`
 const counters=v=>`<span class="cbBalance" aria-label="可用额度 ${v} 个">${[0,1].map(i=>`<i class="${v>i?'on':''}"></i>`).join('')}${v} / 2</span>`
 const notes=[
   '同步复位把队列清空，沿后可用额度恢复到 2。计拍从 0 开始。',
   'A1 刚被接收。发送端在这个沿之前还看不到它，只能从下一拍起发送。',
   '发出 A1 消耗一个额度，同时收下 A2。A2 是包尾，包尾标记本身不会归还额度。',
   '沿上发出旧队首 A2，把 B1 排到队尾。可用额度降到 0。仍有数据等着发。',
   '没有可用额度，输出无效。队列仍有空位，输入侧继续接收 B2。',
   '收下 C1 后三个位置全部用满。额度仍是 0，暂时不能向下游发送。',
   '队列满，没有额度。C2 要保持数据、有效字节与包尾不变，等 ready 变高。',
   '本拍 ret=1。沿前没有可用额度，不能发送 B1，也没有空位接收 C2。沿后额度变为 1。',
   '旧队首 B1 发走，C2 补到尾部。沿后最早一笔应是 B2。归还和消耗各 1，额度保持 1。',
   '发送 B2，额度减至 0。C1 和 C2 仍在队里，即使数据存在也不能把无效输出算作发送。',
   '此沿归还一个额度，沿后才看到有效的 C1。C1 在下一拍发送。',
   '发送 C1 的同时归还一个额度，C2 成为下一笔，额度仍为 1。',
   'C2 的数据、有效字节掩码和包尾全部保留。它在第 6 拍出现，到第 8 拍才被接收。',
   '队列空了，接收端仍可归还之前消耗的额度。只还额度，不发送。',
   '收下 D1 并归还一个额度。D1 到队首时，两个发送额度都可用。',
   'rst=1 优先。D1 被清掉，E1 虽有效且 ready=1，仍不能接收。丢弃数增加 1。',
   '重新开始。第一个新请求是 F1，不能再排在 D1 后面。',
   '发送 F1，预期队列清空。还有一个额度需要下游归还。',
   '最后一个额度归还。额度回到上限，队列仍为空。',
   '排空完成。接收 8 笔，发送 7 笔，复位清掉 1 笔。等待中的 C2 只算一次。'
 ]
 let bug=false,t=0
 root.innerHTML=`<div class="cbTop titleline"><h2>跟着一笔数据过桥</h2><small>独立探针 · 深度 3 · 额度 2</small></div>
 <p>输入要握手，输出只要有待发数据和可用额度。下游归还一个额度，桥才可以再发一笔。先看 C2 在第 6 至 8 拍发生了什么。</p>
 <div class="row wrap cbModes"><button id="creditNormal">正常实测</button><button id="creditFault">注错实测</button>
 <button id="creditDiff" class="more">首处差异</button><button id="creditFail" class="more">首次报错</button></div>
 <div class="titleline"><button id="creditPrev" aria-label="上一拍">${ic('ChevronLeft',17)}</button>
 <strong id="creditNow"></strong><button id="creditNext" aria-label="下一拍">${ic('ChevronRight',17)}</button></div>
 <input type="range" min="0" max="19" step="1" id="creditRange" aria-label="逐拍回放">
 <div class="cbStops">${[[1,'接收'],[6,'等待'],[7,'归还'],[8,'进出'],[9,'发出'],[15,'复位'],[19,'排空']].map(([k,s])=>`<button data-c-tick="${k}">${k} ${s}</button>`).join('')}</div>
 <div id="creditFrame" aria-live="polite"></div>
 <details><summary>展开沿上与沿后原始记录</summary><pre id="creditRaw"></pre></details>
 <details><summary>这三个字段分别读什么</summary><p>数据用十六进制显示，省去前导零。B2 下方的 7/1 表示四位有效字节掩码 0111、包尾标志 1。先用 TRACE 看上升沿的成交，再看 AFTER 的新输出。队列由接收、发送和复位推算。输出无效时忽略数据。</p></details>
 <div id="creditMatrix"><div class="titleline"><h3>少发的一笔去了哪里</h3><small>独立 UVM 复位测试 · 种子 710</small></div>
 <p>这次队列深度和额度都是 8。全程接收 11 笔，只发出 10 笔，最终待比为 0。用下方日志找出少掉的那一笔。结束记录为 275 ps。这里保留原始时间 t，与上方拍号各自独立。</p>
 <div class="cbStops">${[25,35,45,55,85,95,275].map(v=>`<button data-c-reset="${v}">t=${v}</button>`).join('')}</div>
 <div id="creditResetNote" aria-live="polite"></div>
 <details><summary>查看此时的记分板记录</summary><pre id="creditResetRaw"></pre></details>
 </div>`
 function render(){
   const rows=bug?fault:normal
   t=Math.max(0,Math.min(t,rows.length-1))
   const s=rows[t]
   root.dataset.mode=bug?'fault':'normal';root.dataset.tick=String(t)
   $('#creditNow').textContent='第 '+t+' 拍 · '+(s.rst?'复位':s.halt?'故障终止':s.send&&s.push?'同拍进出':s.send?'发送':s.push?'接收':s.valid?'等待':s.ret?'归还':'空闲')
   $('#creditNormal').setAttribute('aria-pressed',String(!bug))
   $('#creditFault').setAttribute('aria-pressed',String(bug))
   $('#creditNext').disabled=t===rows.length-1;$('#creditPrev').disabled=!t
   $('#creditRange').max=rows.length-1;$('#creditRange').value=t
   for(const b of root.querySelectorAll('[data-c-tick]')){
     b.disabled=+b.dataset.cTick>=rows.length
     b.setAttribute('aria-pressed',String(+b.dataset.cTick===t))
   }
   const messages=[
    ['输入端',s.valid?s.input:null,s.rst?'复位忽略':s.push?'接收一笔':s.valid?'保持等待':'暂无输入'],
    ['发送端',s.send?s.output:null,s.send?'发送一笔':s.rst?'复位忽略':'没有发送'],
    ['归还额度',null,s.ret?'归还一个':'本拍未还']
   ]
   const account=(label,q,v)=>`<div class="cbAccount"><span>${label}</span>${fifo(q)}${counters(v)}</div>`
   const wrong=bug&&t>=8
   const note=s.halt?'第 9 拍实际发出 C2，应该发出 B2。探针在采样后停止，本拍没有沿后实测。':
      wrong?'第 8 拍沿上发出的 B1 仍正确。写入 C2 后读指针没有前进，沿后已能看到 C2/1/1，正确队首应为 B2/7/1。下一拍才会按错序实际发送。':notes[t]
   const exp=normal[t]
   $('#creditFrame').innerHTML=`<div class="cbPanel">
    <div class="cbPins"><span>rst ${s.rst}</span><span>valid ${s.valid}</span><span>ready ${s.ready}</span><span>ret ${s.ret}</span></div>
    <div class="cbActions">${messages.map(([name,beat,desc],i)=>`<div><small>${name}</small>${i===2?`<b class="cbReturn">+${s.ret}</b>`:node(beat)}<span>${desc}</span></div>`).join('')}</div>
    <div class="titleline"><b>应有队列 · 左边先发</b><small>可用额度</small></div>
    ${account('沿前',s.before,s.credits)}
    ${account(s.halt?'推算':'沿后',exp.after,exp.left)}
    <div class="cbCompare ${wrong?'cbRed':''}"><span>${s.halt?'沿上应发':'沿后应见'} <b>${short(s.halt?exp.output:exp.head)}</b></span><span>实测 <b>${short(s.halt?s.output:s.head)}</b></span></div>
    <small>${s.halt?'本拍不展示沿后实测。':s.rst?'同步复位清空队列，恢复全部额度。':`<span>队列 ${s.before.length} + ${s.push} − ${s.send} = ${s.after.length}</span> <span>额度 ${s.credits} + ${s.ret} − ${s.send} = ${s.left}</span>`}</small>
    </div><p id="creditExplain">${note}</p>${s.halt?`<pre id="creditHalt">${esc(s.halt)}</pre>`:''}`
   $('#creditRaw').textContent=s.raw
 }
 function reset(time){
   const item=events.get(time),explanations={
     25:'第一笔 A0000000 成交。这里按上升沿采样，队列记录数据和包尾。',
     35:'先登记 A0000001，再取走 A0000000。两行都写 q=2，打印完第二行才移除队首。',
     45:'收到 A0000002，发出 A0000001。SB_OUTPUT 中 q=2 是出队前的长度。处理完还剩 1 笔 A0000002。',
     55:'同步复位删除尚未发出的 A0000002。这笔被取消，不再等待它返回。t=65、75 仍在复位，队列已经空了。',
     85:'复位解除后接收 A0000003。现在它是第一笔。若忘记清空旧队列，排在它前面的会是 A0000002。',
     95:'发出 A0000003，待比变为 0。漏掉复位处理的参考模型此时会误以为应该收到 A0000002。',
     275:'后来又收发了 7 笔。11 笔接收 − 10 笔发出 − 1 笔复位取消 = 0 笔待比。这次少发一笔符合规格。'
   }
   for(const b of root.querySelectorAll('[data-c-reset]'))b.setAttribute('aria-pressed',String(Number(b.dataset.cReset)===time))
   const show=q=>q.length?q.map(x=>x.split('/')[0]).join(' → '):'空'
   $('#creditResetNote').innerHTML=`<div class="cbReset"><small>依据日志重建</small><b>${show(item.before)}　→　${show(item.after)}</b></div><p>${explanations[time]}</p>`
   $('#creditResetRaw').textContent=item.lines.join('\n')
 }
 root.addEventListener('click',e=>{
   const b=e.target.closest('button')
   if(!b||b.disabled)return
   if(b.dataset.cReset)return reset(+b.dataset.cReset)
   if(b.dataset.cTick)t=+b.dataset.cTick
   if(b.id==='creditPrev')t--
   if(b.id==='creditNext')t++
   if(b.id==='creditNormal')bug=false
   if(b.id==='creditFault')bug=true
   if(b.id==='creditDiff'){bug=true;t=8}
   if(b.id==='creditFail'){bug=true;t=9}
   render()
 })
 $('#creditRange').oninput=e=>{t=Number(e.target.value);render()}
 render();reset(45);root.dataset.state='ready'
}
export function creditWidget(project,helpers){
 if(project?.id!=='credit')return ''
 const token=++serial
 requestAnimationFrame(async()=>{
   const root=document.querySelector('#creditLab[data-instance="'+token+'"]')
   if(!root)return
   try{
     function key(path){
       const matches=project.files.filter(f=>f.path===path)
       check(matches.length===1&&matches[0].key)
       return matches[0].key
     }
     const ids=[project.logKey,key('logs/credit.fault.log'),key('logs/uvm-reset.log')]
     const [a,b,c]=await Promise.all(ids.map(async(k,i)=>verified(await helpers.text(k),i)))
     if(root.isConnected)mount(root,parse(a,false),parse(b,true),parseReset(c),helpers)
   }catch{
     root.dataset.state='error'
     root.innerHTML='<p role="alert">未能核对流控桥的正常、故障和复位记录。回放已停，请检查原始实测日志。</p>'
   }
 })
 return `<section id="creditLab" data-instance="${token}" data-state="loading" aria-label="信用流控桥逐拍回放">正在核对三份实测日志…</section>`
}
