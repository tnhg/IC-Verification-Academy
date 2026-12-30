// The two archives are aligned by clock edge, including cycles with no callbacks.
let serial=0
const spec={
 route:{ticks:3,diff:2,consequence:2,title:'一根线没接，哪一条路径还能工作？',
  note:'两组的输出端口分别连了两个和一个接收者。第 0 时刻连接数已不同。沿上第一次能看到数据去向不同，是有实际输出的那一拍。'},
 order:{ticks:4,diff:2,consequence:4,title:'同一个上升沿，两个回调谁先执行？',
  note:'课堂禁止空队列同拍直通。两组使用相同输入，最后一拍故意给出无旧请求可配的响应。程序明确指定两个 write 的先后，避免依赖调度巧合。'},
 reset:{ticks:5,diff:3,consequence:5,title:'清空 FIFO 后，消费者还握着哪一笔？',
  note:'预取槽是消费者已经从 FIFO 拿走、暂时保管的一笔数据。复位前记作第 0 轮，复位后记作第 1 轮。即使数据相同也要分清轮次。'}
}
function check(b){if(!b)throw Error('Tap evidence mismatch')}
const normalized=s=>s.replaceAll('\r\n','\n')
async function digest(s){
 const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(normalized(s)))
 return [...new Uint8Array(hash)].map(n=>n.toString(16).padStart(2,'0')).join('')
}
function parse(ex,j,txt,plan){
 const rows=normalized(txt).split('\n')
 const events=[]
 rows.forEach((line,i)=>{
   if(!line.startsWith('TAP_'))return
   events.push({name:line.split(' ')[0].slice(4),line,number:i+1,...Object.fromEntries([...line.matchAll(/ (\w+)=(\S+)/g)].map(m=>[m[1],m[2]]))})
 })
 const first=events.shift()
 check(first.name==='BEGIN'&&first.case===ex.id&&+first.fault===j&&first.ns==='0')
 const frames=[]
 let seen=0,paired=0,cancel=0,extra=0
 for(let t=1;t<=plan.ticks;t++){
   const ns=t*10-5,records=[]
   function take(name){
     const e=events.shift()
     check(e.name===name&&+e.tick===t&&+e.ns===ns)
     records.push(e)
     return e
   }
   const pin=take('PIN'),calls=[]
   for(const port of pin.order){
     const use=port==='I'?pin.push:port==='O'?pin.pop:'0'
     if(use!=='1')continue
     const call=take('CALL')
     check(call.port===port&&call.data===(port==='I'?pin.din:pin.dout))
     calls.push(call)
   }
   const raw=take('RAW'),fifo=take('FIFO')
   if(+pin.rst)cancel=seen-paired
   else{
     if(+pin.pop){if(seen>paired+cancel)paired++;else extra++}
     seen+=+pin.push
   }
   check(+raw.accepted===seen&&+raw.paired===paired&&+raw.extra===extra&&+raw.cancel===cancel&&+raw.pending===seen-paired-cancel)
   const local=ex.id==='tap-order'?take('ORDER'):ex.id==='tap-reset'?take('RESET'):null
   frames.push({t,ns,pin,calls,raw,fifo,local,records})
 }
 check(!events.length&&rows.includes(j?ex.faultResult:ex.result))
 return {first,frames}
}
function hint(kind,t){
 if(kind==='route')return [
   '这一拍只有输入。两组输入 FIFO 都收到了第一笔，暂时不能凭数据断定输出端接得对。',
   '两组输出回调都记了一笔。故障组的输出 FIFO 仍为空，看 out_links 和 out_fifo。这里没有读者，不能把空解释为刚刚被取走。',
   '两次直接比较均完成，故障组的输出回调也执行了两次。输出 FIFO 却一直收不到数据。检查这一路的连接目标。'][t-1]
 if(kind==='order')return [
   '只有输入，两个回调次序还没有机会造成差异。两边各存入一笔。',
   '正常组先发输出回调，故障组先发输入回调。旧队列中已有一笔，先把新值排到队尾仍取到旧值。两组比较结果相同。',
   '上一个请求已等到响应。两组都已经配对两次，队列为空。先想想下一拍的输出是否有资格被接受。',
   '直接检查报告多余输出 1 笔，保留新请求 1 笔。输入回调抢先时，故障组把同拍新请求拿去配对，误判为三笔都匹配。'][t-1]
 return [
   '第一笔已被取到预取槽。FIFO 深度为零，只能说明这笔已经取走。',
   '旧 A 在预取槽，B 留在输入 FIFO。此时直接检查还有两笔待配。',
   '复位取消两笔。两个 FIFO 都清空了，故障组仍然保留第 0 轮的一笔。flush 无法收回已经交给消费者的值。',
   '新 A 到达。正常组取出第 1 轮的新值，故障组预取槽仍被第 0 轮的旧值占用，新 A 还在 FIFO。',
   '两组的数值比较错数都是 0。故障组用第 0 轮的旧 A 配第 1 轮的响应，再从 FIFO 取出新 A。错误跨轮一次，新值还留在预取槽。'][t-1]
}
function show(host,ex,runs,fixture,plan,{lines,modal,esc,ic}){
 const kind=ex.id.slice(4),$=s=>host.querySelector(s)
 let tick=1
 host.innerHTML=`<div class="titleline"><h3>${plan.title}</h3><small>双组实测 · UVM 1.2</small></div>
   <p>${plan.note}</p>
   <div class="row wrap tapLinks"><button id="tapDiff" class="sub">沿上首次差异</button><button id="tapConsequence" class="sub">看实际影响</button>
    <button id="tapFixture" class="more">${ic('FileText',16)}共用测试台</button></div>
   <div class="tapTrack"><button id="tapPrev" aria-label="上一拍">${ic('ChevronLeft',17)}</button>
    ${runs[0].frames.map(f=>`<button data-tap-step="${f.t}">${f.t}</button>`).join('')}
    <button id="tapNext" aria-label="下一拍">${ic('ChevronRight',17)}</button></div>
   <div id="tapCompare" aria-live="polite"></div><p id="tapWhy"></p>
   <details><summary>看两份实测原文和所在行</summary><pre id="tapRaw"></pre></details>
   <p>这里的输入由课堂给定。对照 <a href="#/project/credit">信用流控桥</a> 的 cb_scoreboard.sv，查清真实比较器读的是引脚还是回调队列。</p>`
 function select(n){
   if(n<1||n>plan.ticks)return
   tick=n;host.dataset.tick=String(tick)
   $('#tapPrev').disabled=tick===1;$('#tapNext').disabled=tick===plan.ticks
   for(const b of host.querySelectorAll('[data-tap-step]'))b.setAttribute('aria-pressed',String(Number(b.dataset.tapStep)===tick))
   const pair=runs.map(r=>r.frames[tick-1])
   const {pin,ns}=pair[0]
   const val=(v,data)=>+v?data.toUpperCase():'—'
   const row=(label,fn)=>{
     const [a,b]=pair.map(fn)
     return `<div class="${a===b?'':'tapDelta'}"><small>${label}</small><b>${esc(String(a))}</b><b>${esc(String(b))}</b></div>`
   }
   const field=(title,part,k)=>row(title,f=>f[part][k])
   const steps=f=>f.calls.map(e=>e.port==='I'?'入':'出').join(' → ')||'无'
   const direct=pair[0].raw
   const part=kind==='order'?field('回调已配对','local','paired')+field('回调多余','local','extra')+field('回调待配对','local','pending'):
      kind==='reset'?field('预取槽有效','local','held')+row('预取轮次',f=>f.local.held_epoch==='-1'?'空':f.local.held_epoch)+field('载荷错','local','bad')+field('跨轮配对','local','cross'):
      row('输出订阅者',(_,i)=>runs[i].first.out_links)+field('直接配对','raw','paired')
   $('#tapCompare').innerHTML=`<div class="titleline"><b>第 ${tick} 拍　·　${ns} ns</b><small>复位 ${pin.rst}　·　第 ${pin.epoch} 轮</small></div>
    <div class="tapPins"><span>输入 <b>${val(pin.push,pin.din)}</b></span><span>输出 <b>${val(pin.pop,pin.dout)}</b></span></div>
    <div class="tapDirect"><b>共同的引脚检查</b>　配对 ${direct.paired}　多余 ${direct.extra}　取消 ${direct.cancel}　待配 ${direct.pending}</div>
    <div class="tapTable"><div><small>观察点</small><small>正常组</small><small>故障组</small></div>
     ${row('回调顺序',steps)}${field('输入回调','fifo','in_seen')}${field('输出回调','fifo','out_seen')}
     ${field('输入 FIFO 深度','fifo','in_fifo')}${field('输出 FIFO 深度','fifo','out_fifo')}${part}</div>`
   $('#tapWhy').textContent=hint(kind,tick)
   $('#tapRaw').textContent=pair.map((f,i)=>(i?'故障组':'正常组')+'\n'+[runs[i].first,...f.records].map(e=>'L'+e.number+'  '+e.line).join('\n')).join('\n\n')
 }
 host.onclick=e=>{
   const b=e.target.closest('button')
   if(!b||b.disabled)return
   if(b.id==='tapFixture'){
     const [start,end]=tick===plan.consequence?[51,70]:[72,101]
     modal(`<h2>fixture.sv · 共用测试台</h2><p>第 51–70 行先核旧响应，第 72–101 行依次采样、发布和记录。当前题的回调函数在页面上方的代码中。</p><div class="codebody full">${lines(fixture,start,end,true)}</div>`,true)
     const lit=document.querySelector('#dialog .lit')
     if(lit)document.querySelector('#dialog .codebody').scrollTop=lit.offsetTop-55
     return
   }
   select(({tapPrev:tick-1,tapNext:tick+1,tapDiff:plan.diff,tapConsequence:plan.consequence})[b.id]??Number(b.dataset.tapStep))
 }
 select(1)
 host.dataset.state='ready'
}
export function tapWidget(ex,env){
 const token=++serial
 requestAnimationFrame(async()=>{
   const host=document.querySelector('#tapLab[data-token="'+token+'"]')
   if(!host)return
   try{
     const src=await Promise.all([ex.logKey,ex.faultLogKey,ex.fixtureKey,ex.key].map(k=>env.text(k)))
     const hashes=await Promise.all(src.map(digest))
     const plan=spec[ex.id.slice(4)]
     const runs=src.slice(0,2).map((txt,j)=>{
       check(hashes[j]===ex.logDigests[j])
       const s=normalized(txt)
       check(s.startsWith('SOURCE src/fixture.sv SHA256 '+hashes[2]+'\n')&&s.includes('\nSOURCE '+ex.file+' SHA256 '+hashes[3]+'\n'))
       return parse(ex,j,s,plan)
     })
     for(let i=0;i<plan.ticks;i++){
       const [a,b]=runs.map(r=>r.frames[i])
       check(a.raw.line===b.raw.line&&a.pin.line.split(' order=')[0]===b.pin.line.split(' order=')[0])
     }
     if(host.isConnected)show(host,ex,runs,src[2],plan,env)
   }catch{
     if(!host.isConnected)return
     host.dataset.state='error'
     host.innerHTML='<p role="alert">实测日志或源码核对失败。已停止比较，请检查本机文件。</p>'
   }
 })
 return `<section id="tapLab" data-token="${token}" data-state="loading">正在核对两条观察路径…</section>`
}
