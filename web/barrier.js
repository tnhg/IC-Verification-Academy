// Align by observed ns, including the cases where only one run returned.
let serial=0
const cases={
 'bar-count':{
   title:'两个人到了，两个域都到了吗？',
   times:[0,16,22,45,100],diff:22,effect:45,ask:22,answer:1,
   context:'第一轮的门槛是 2。先辨认第二名到达的是谁，再查交付有没有真实发生。',
   decision:'22 ns 的第二位观察者仍在源侧。真实的目的端登记在 45 ns，要等到那时才有双方证据。'
 },
 'bar-reuse':{
   title:'第一轮等齐后，第二轮还会等吗？',
   times:[0,16,22,45,100,106,112,135,190],diff:106,effect:135,ask:135,answer:0,
   context:'两笔数据复用同一扇门。先看 0 ns 的自动复位设置，再观察第二笔是否重新等待。',
   decision:'135 ns 时 B2 已有源端和目的端两份记录，可以确认本轮交付。硬件仍然忙，不能立刻发下一笔。'
 },
 'bar-reset':{
   title:'进程被唤醒，还是数据真的送到了？',
   times:[0,16,22,25,40,46,65,118],diff:25,effect:65,ask:25,answer:2,
   context:'第一笔还在传输时发生复位，两组都唤醒等待者。检查返回时的复位代号，判断该不该计入完成数。',
   decision:'25 ns 复位代号从 0 变为 1，A1 被取消。正常组放弃这次提交，后续的 B2 要作为新一笔处理。'
 }
}
const norm=s=>s.replaceAll('\r\n','\n')
const assert=ok=>{if(!ok)throw Error('barrier evidence mismatch')}
async function digest(s){
 const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(norm(s)))
 return Array.from(new Uint8Array(hash),n=>n.toString(16).padStart(2,'0')).join('')
}
const titles={BEGIN:'建立屏障',SRC:'源端登记',WAIT:'查看等待数',RETURN:'源侧等待返回',DST:'目的端登记',DROP:'复位取消',IDLE:'源端空闲'}
function parse(log,ex,index,plan){
 const rows=norm(log).split('\n'),frames=new Map(plan.times.map(n=>[n,[]]))
 const result=index?ex.faultResult:ex.result
 let last=-1
 rows.forEach((line,i)=>{
   if(!line.startsWith('BAR_'))return
   const name=line.split(' ')[0].slice(4)
   const e={name,line,no:i+1,...Object.fromEntries([...line.matchAll(/ (\w+)=(\S+)/g)].map(m=>[m[1],m[2]]))}
   assert(Object.hasOwn(titles,name)&&frames.has(+e.ns)&&+e.ns>=last)
   frames.get(+e.ns).push(e)
   last=+e.ns
 })
 const start=frames.get(0)[0]
 assert(start.name==='BEGIN'&&start.case===ex.id&&+start.fault===index&&start.threshold==='2')
 assert(rows.filter(l=>l.startsWith('RESULT ')).join('')===result)
 let round=0,epoch=0,src='',dst='',ret=null,committed=0,delivered=0,cancelled=0
 const track=Array.from(frames,([ns,events])=>{
   assert(events.length)
   for(const e of events){
     if(e.name==='SRC'){
       assert(+e.round===round+1&&e.busy==='1'&&+e.epoch===epoch)
       round++
       src=e.data.toUpperCase();dst='';ret=null
     }else if(e.name==='DST'){
       assert(e.data.toUpperCase()===src&&e.busy==='1'&&+e.epoch===epoch)
       dst=src;delivered++
     }else if(e.name==='DROP'){
       epoch++;cancelled++
       assert(+e.epoch===epoch&&dst==='')
     }else if(e.name==='RETURN'){
       assert(!ret&&+e.seen===Number(!!dst)&&+e.epoch===epoch)
       committed+=+e.commit
       ret=e
     }
     if(e.name!=='BEGIN')assert(+e.round===round)
   }
   return {ns,events,round,epoch,src,dst,ret,committed,delivered,cancelled,auto:start.auto}
 })
 assert(result.startsWith('RESULT sent='+round+' seen='+delivered+' cancelled='+cancelled+' committed='+committed+' '))
 track.at(-1).result='L'+(rows.indexOf(result)+1)+'  '+result
 return track
}
function guide(id,f){
 const ns=f.ns
 if(ns===0)return '门槛 2 指两个等待进程。这里希望每轮各有一名源侧和目的侧观察者，硬件本身不会读取这项配置。'
 if(id==='bar-count'&&ns===22)return '先看 BAR_WAIT，采样时只有一人在等。故障组的第二名源侧进程接着加入，人数达到 2。该组的 BAR_RETURN 已经出现，目的端却没有登记。'
 if(id==='bar-count'&&ns===45)return '同一个 A1 在两组都到达目的端。正常组此时才放行，故障组早在 22 ns 就计入完成。补到的数据不能把当时的判定变正确。'
 if(id==='bar-reuse'&&ns===106)return '上一轮放行后，故障组没有重新关上屏障。第二笔刚登记就从 wait_for 返回。区分这次返回与下一次目的端登记。'
 if(id==='bar-reuse'&&ns===112)return '正常组有一名源侧观察者在等。故障组的等待数为 0，原因是刚才已经直接返回，并非目的端已经收到。'
 if(id==='bar-reuse'&&ns===135)return '两组目的端都登记了 B2。故障组没有新的返回记录，它在 106 ns 就宣布成功。查看上一条 BAR_RETURN 的 seen 值。'
 if(id==='bar-reset'&&ns===25)return '两组的等待者都被 reset(1) 唤醒。对比 start_epoch 和 epoch，旧请求已经失效。正常组 commit=0，故障组误计为成功。'
 if(id==='bar-reset'&&ns===40)return '这是复位后新发出的 B2。两组都开始新的等待，累计宣布完成次数却已不同。'
 if(id==='bar-reset'&&ns===65)return '这一次返回属于新一轮，代号保持 1，且 B2 已交付。两组实际只收到一笔。检查故障组为什么多算了一次。'
 if(f.events.some(e=>e.name==='IDLE'))return (ns-1)+' ns 源侧确认应答已回落，1 ns 后记录 busy=0。目的端登记、屏障放行和硬件可再次发送是三件事。'
 if(f.events.some(e=>e.name==='WAIT'))return '这里的等待数在第二名源侧观察者决定是否加入之前读取。它是此刻的快照，无法单独识别已经到场的域。'
 if(f.events.some(e=>e.name==='DST'))return (ns-1)+' ns 目的端交付，1 ns 后记录。此时 busy=1，测试台可以确认数据已到，但硬件尚未允许下一次发送。'
 return (ns-1)+' ns 源时钟沿接受 '+f.src+'。1 ns 后观察进程保存本轮代号，调用 wait_for 等待。'
}
function show(root,ex,plan,tracks,fixture,{esc,ic,lines,modal}){
 const q=s=>root.querySelector(s),times=plan.times
 let at=0
 root.innerHTML=`<div class="titleline"><h3>${esc(plan.title)}</h3><small>双时钟实测 · UVM 1.2</small></div>
   <p>${esc(plan.context)}</p>
   <div class="brKeys"><button class="sub" id="barDiff">看提前或错误提交</button>
    <button class="sub" id="barEffect">看实际交付</button><button class="more" id="barFixture">${ic('FileText',16)}共用测试台</button></div>
   <div class="brNav"><button id="barPrev" aria-label="上一时刻">${ic('ChevronLeft',16)}</button>
    <div class="brTimes">${times.map(n=>`<button data-bar-step="${n}" aria-label="${n} 纳秒">${n}</button>`).join('')}</div>
    <button id="barNext" aria-label="下一时刻">${ic('ChevronRight',16)}</button></div>
   <small>按记录时刻排列，单位 ns，间距不代表持续时间。</small>
   <div id="barCompare" aria-live="polite"></div>
   <p id="barWhy"></p>
   <details id="barEvidence"><summary>逐行核对本时刻的实测记录</summary><pre id="barRaw"></pre></details>
   <div id="barQuestion"><b>停下来想一想</b><p>${plan.ask} ns 的记录全部出现后，按本课规则，这一轮该怎样处理？</p>
     <div class="brKeys">${['确认本轮交付','继续等目的端','取消，不计成功'].map((s,i)=>`<button class="sub" data-bar-answer="${i}">${s}</button>`).join('')}</div>
     <p id="barFeedback" role="status"></p></div>
   <small>两组使用同一份 <a href="#/project/cdcbus">四相握手 RTL</a>。源端、目的端与空闲记录在对应变化后 1 ns 打印。等待者和复位记录按操作当时的时刻打印。</small>`
 function select(t){
   if(!times.includes(t))return
   at=times.indexOf(t)
   root.dataset.ns=String(t)
   q('#barPrev').disabled=at===0
   q('#barNext').disabled=at===times.length-1
   for(const b of root.querySelectorAll('[data-bar-step]'))b.setAttribute('aria-pressed',String(+b.dataset.barStep===t))
   const both=tracks.map(track=>track[at]),f=both[0]
   const detail=(label,fn)=>{
     const [a,b]=both.map(fn).map(String)
     return `<div class="${a===b?'':'brDiff'}"><small>${label}</small><b>${esc(a)}</b><b>${esc(b)}</b></div>`
   }
   const waiters=g=>g.events.find(e=>e.waiters!==undefined)?.waiters??'—'
   const clock=f.events.find(e=>['SRC','DST','IDLE'].includes(e.name))
   const pins=clock?'　·　busy = '+clock.busy:''
   q('#barCompare').innerHTML=`<div class="titleline"><b>${t} ns　·　${f.round?'第 '+f.round+' 轮':'配置'}</b><small>复位代号 ${f.epoch}${pins}</small></div>
     <div class="brFlow"><span>源端登记 <b>${f.src||'—'}</b></span>${ic('ArrowRight',16)}<span>目的端登记 <b>${f.dst||(f.events.some(e=>e.name==='DROP')?'已取消':'—')}</b></span></div>
     <div class="brTable"><div><small>观察点</small><small>正常组</small><small>故障组</small></div>
       ${detail('本时刻记录',g=>g.events.map(e=>titles[e.name]).join(' · '))}
       ${detail('自动复位',g=>g.auto==='1'?'开':'关')}
       ${detail('等待数快照',waiters)}
       ${detail('本轮等待返回',g=>g.ret?g.ret.ns+' ns':g.round?'还在等':'—')}
       ${detail('返回时已收到',g=>g.ret?g.ret.seen==='1'?'是':'否':'—')}
       ${detail('本轮宣布完成',g=>g.ret?g.ret.commit==='1'?'是':'否':'—')}
       ${detail('累计实际交付',g=>g.delivered)}
       ${detail('累计宣布完成',g=>g.committed)}
     </div>`
   q('#barWhy').textContent=guide(ex.id,f)
   q('#barRaw').textContent=both.map((g,i)=>[(i?'故障组':'正常组'),...g.events.map(e=>'L'+e.no+'  '+e.line),g.result].filter(Boolean).join('\n')).join('\n\n')
 }
 root.onclick=e=>{
   const b=e.target.closest('button')
   if(!b||b.disabled)return
   if(b.id==='barFixture'){
     const [a,z]=at===0?[13,26]:times[at]===plan.diff?[63,79]:[81,97]
     modal(`<h2>fixture.sv · 采样和等待</h2><p>第 13–26 行连接原版 RTL 并独立计数，第 63–79 行登记返回，第 81–97 行安排观察任务。</p><div class="codebody full">${lines(fixture,a,z,true)}</div>`,true)
     const focused=document.querySelector('#dialog .lit')
     if(focused)document.querySelector('#dialog .codebody').scrollTop=focused.offsetTop-55
     return
   }
   if(b.hasAttribute('data-bar-answer')){
     select(plan.ask)
     const ok=+b.dataset.barAnswer===plan.answer
     q('#barFeedback').dataset.ok=String(ok)
     q('#barFeedback').textContent=ok?'判断正确。'+plan.decision:'再看一次。先核对这一轮的复位代号与目的端登记，不能只凭等待返回。'
     return
   }
   select(({barPrev:times[at-1],barNext:times[at+1],barDiff:plan.diff,barEffect:plan.effect})[b.id]??Number(b.dataset.barStep))
 }
 select(0)
 root.dataset.state='ready'
}
export function barrierWidget(ex,env){
 const stamp=++serial
 requestAnimationFrame(async()=>{
   const root=document.querySelector('#barrierLab[data-token="'+stamp+'"]')
   if(!root)return
   try{
     const plan=cases[ex.id]
     const raw=await Promise.all([ex.logKey,ex.faultLogKey,ex.fixtureKey,ex.key].map(k=>env.text(k)))
     const hashes=await Promise.all(raw.map(digest))
     const tracks=raw.slice(0,2).map((log,i)=>{
       assert(hashes[i]===ex.logDigests[i])
       assert(norm(log).startsWith('SOURCE src/fixture.sv SHA256 '+hashes[2]+'\n')&&norm(log).includes('\nSOURCE '+ex.file+' SHA256 '+hashes[3]+'\n'))
       return parse(log,ex,i,plan)
     })
     tracks[0].forEach((f,i)=>{
       const peer=tracks[1][i]
       for(const key of ['ns','round','src','dst','epoch','delivered','cancelled'])assert(f[key]===peer[key])
     })
     if(root.isConnected)show(root,ex,plan,tracks,raw[2],env)
   }catch{
     if(!root.isConnected)return
     root.dataset.state='error'
     root.innerHTML='<p role="alert">实测日志与源码无法核对。已停止展示，请检查归档版本。</p>'
   }
 })
 return '<section id="barrierLab" data-state="loading" data-token="'+stamp+'">正在核对两组时钟与观察记录…</section>'
}
