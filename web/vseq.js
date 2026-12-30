// Align both runs on their union of measured instants, retaining idle gaps.
let serial=0
const cases={
 'vsq-ready':{title:'第一次读，真的拿到了 A1 吗？',diff:89,ask:88,answer:1,
   context:'本题要求第一次尝试就能读走数据。观察写序列返回、实际写入和读侧采到非空的先后。',
   question:'故障组的读者已经收到完成通知。在 88 ns 的读沿上能否记一次有效读？',
   choices:['可以，序列已结束','不可以，采到空标志','要等写使能重新拉高'],
   decision:'此时读侧仍采到空，故障组的第一个请求被忽略。恢复序列会另外发起一笔读。'},
 'vsq-join':{title:'写者先完成，谁还在等？',diff:45,ask:137,answer:2,
   context:'两条有限子序列并发启动。检查宣布两路结束的时刻，另查 A1 何时真正被取走。',
   question:'137 ns 两条子序列和协调序列都已结束。数据检查应该怎样做？',
   choices:['把父序列返回记成读成交','认定硬件丢了数据','继续等待实际读口采样'],
   decision:'读驱动在 136 ns 通知了完成，下一次有效读沿在 152 ns。等待端口和计分板能避免过早签字。'},
 'vsq-stop':{title:'先取消，再读回，这一笔归谁？',diff:63,ask:152,answer:0,
   context:'读者在申请授权前暂停。取消后检查终态，用新序列取回已经写入的 A1。',
   question:'152 ns 读口接受 A1，这次操作应归给哪条序列？',
   choices:['新建的恢复读者','原先被取消的读者','同时记给两条序列'],
   decision:'原读者在 start_item 前被取消。105 ns 发起读的是 recovery，原读者仍处于停止状态。'}
}
const norm=s=>s.replaceAll('\r\n','\n')
const need=ok=>{if(!ok)throw Error('vseq evidence mismatch')}
async function digest(s){
 const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(norm(s)))
 return Array.from(new Uint8Array(hash),n=>n.toString(16).padStart(2,'0')).join('')
}
const names={BEGIN:'协调启动',CHILD:'读者启动',ISSUE:'发起读',DONE:'驱动完成通知',WRITE:'写成交',READ:'读沿',VISIBLE:'采到非空',KILL:'取消',RULE:'判定',RECOVER:'补救',RETURN:'父序列返回',SUMMARY:'收尾'}
function parse(log,ex,index,plan){
 const rows=norm(log).split('\n')
 const events=[]
 rows.forEach((line,i)=>{
   if(!line.startsWith('VSQ_'))return
   const name=line.split(' ')[0].slice(4)
   const e={name,line,no:i+1,...Object.fromEntries([...line.matchAll(/ (\w+)=(\S+)/g)].map(m=>[m[1],m[2]]))}
   need(Object.hasOwn(names,name)&&Number.isInteger(+e.ns)&&+e.ns>=(+(events.at(-1)?.ns||0)))
   events.push(e)
 })
 const result=index?ex.faultResult:ex.result
 need(events[0].line==='VSQ_BEGIN ns=31 case='+ex.id+' fault='+index)
 const rules=events.filter(e=>e.name==='RULE')
 need(rules.length===1&&+rules[0].bad===index&&(!index||+rules[0].ns===plan.diff))
 need(rows.filter(l=>l.startsWith('RESULT ')).join('')===result)
 const summary=rows.flatMap((line,i)=>line===result||/^UVM_(INFO .*?\[(RDMON|SB|WRMON)\]|ERROR .+?\[VSQ_CHECK\])/.test(line)?[{name:'SUMMARY',line,no:i+1,ns:'250'}]:[])
 need(summary.length===6+index)
 return [...events,...summary]
}
function snapshot(track,ns){
 const history=track.filter(e=>+e.ns<=ns)
 const pick=(name,child)=>history.find(e=>e.name===name&&(!child||e.child===child))
 const done=child=>pick('DONE',child)?.ns
 const rule=pick('RULE')
 function reader(child){
   const start=pick('CHILD',child)
   if(!start)return '未启动'
   if(child==='reader'&&pick('KILL'))return rule?.r_stopped==='1'?'已停止':'已调用 kill'
   if(done(child))return done(child)+' ns 返回'
   if(pick('ISSUE',child))return '已发起读'
   return start.parked==='1'?'授权前暂停':'等待非空'
 }
 const events=history.filter(e=>+e.ns===ns)
 const reads=history.filter(e=>e.name==='READ')
 const success=reads.find(e=>e.accepted==='1')
 return {events,writer:done('writer')?done('writer')+' ns 返回':'执行中',
   written:!!pick('WRITE'),visible:!!pick('VISIBLE'),reader:reader('reader'),recovery:reader('recovery'),
   ignored:reads.filter(e=>e.accepted==='0').length,
   read:success?success.ns+' ns · '+success.data.toUpperCase():'未读走',
   parent:pick('RETURN')?pick('RETURN').ns+' ns 返回':'协调中',
   rule:rule?rule.ns+' ns · '+(rule.bad==='1'?'错误':'符合'):'未判定',
   answer:rule?rule.want+' / '+rule.got:'—'}
}
function guide(id,t){
 if(t===31)return '父序列用 start(null) 启动，自己负责协调。写和读分别交给原工程的两个 sequencer。表中时间点来自日志，某一侧没有新记录时保留上一时刻的状态。'
 if(id==='vsq-join'&&t===45)return '故障组的 join_any 因写者先结束就继续。此时 r_finished=0，读者仍在等待非空。后续补等待无法抹去本次提前声明。'
 if(t===45)return '写子序列的 finish_item 已经返回。写使能在时钟沿后 1 ns 更新，FIFO 此刻还没有接受 A1。'
 if(t===46)return '正常读者先等非空。故障读者直接发起请求，最终是否接受要查读时钟上升沿。'
 if(t===55)return '写口现在接受 A1。写指针在读域还要经过两级同步，不能在写入时就假定读口可用。'
 if(t===62)return '超时分支对原读者调用 kill。它还没有执行 start_item，不存在已经交出的读请求。下一条记录将核对它的终态。'
 if(t===63)return '两组都看到 r_stopped=1、r_finished=0。故障组把等待任一终态返回当成了正常完成。两组随后都另起恢复读者。'
 if(t===72)return '故障读者已经收到 item_done。读使能要到下一次读时钟沿才接受检查。'
 if(t===88)return '写指针在 56、72 ns 同步。88 ns 上升沿更新空寄存器时，沿前采样仍为空。故障组读尝试被忽略，正常组尚未发出请求。'
 if(t===89)return '故障组首次读被忽略，本题要求已经违反。启动恢复读者是为了取回 A1，之前的空读仍单独计数。'
 if(t===104)return '读端监视时钟块第一次采到非空。它使用 input #1step，读到的是当前时钟沿之前的值。'
 if(t===105)return '等到非空的读者在采样后 1 ns 向读 sequencer 申请事务。查看 VSQ_ISSUE 的 child，辨别是原读者还是恢复读者。'
 if(t===136)return id==='vsq-join'?'正常组现在才宣告两路完成。故障组也等到了读者返回，但 45 ns 的提前声明仍在。':'读驱动通知此项结束。查看原读者和恢复读者两行，确认哪一位发出了本次请求。'
 if(t===137)return '两组父序列都返回了。此刻还没有读口接受数据的证据，测试继续保留 objection。'
 if(t===152)return '读口在非空条件下接受 A1。这个沿才是数据真正被取走的时刻。查看原读者与恢复读者的发项记录。'
 if(t===153)return '正常组在读沿过后核对首次尝试，规则满足。故障组的补读虽已成功，第一次仍然失败。'
 return id==='vsq-ready'?'两组最终均匹配一笔。故障组还命中了空读，读监视器覆盖达到 100%，但违反了课堂的首次读要求。':'两组最终都匹配一笔，原计分板均无数据失配。故障组另有一次 VSQ_CHECK，说明协调逻辑没有满足本题要求。'
}
function show(root,ex,plan,tracks,fixture,{esc,ic,lines,modal}){
 const q=s=>root.querySelector(s)
 const times=[...new Set(tracks.flat().map(e=>+e.ns))].sort((a,b)=>a-b)
 let at=0
 root.innerHTML=`<div class="titleline"><h3>${esc(plan.title)}</h3><small>双时钟 FIFO · UVM 1.2</small></div>
   <p>${esc(plan.context)}</p>
   <div class="vqKeys"><button class="sub" id="vsqDiff">定位判定错误</button>
    <button class="sub" id="vsqRead">看实际读回</button><button class="more" id="vsqFixture">${ic('FileText',16)}共用测试台</button></div>
   <div class="vqNav"><button id="vsqPrev" aria-label="上一时刻">${ic('ChevronLeft',16)}</button>
    <div class="vqTimes">${times.map(n=>`<button data-vsq-step="${n}" aria-label="${n} 纳秒">${n}</button>`).join('')}</div>
    <button id="vsqNext" aria-label="下一时刻">${ic('ChevronRight',16)}</button></div>
   <small>单位 ns，按钮仅列有记录的时刻。两组输入都是 A1。</small>
   <div id="vsqCompare" aria-live="polite"></div>
   <p id="vsqWhy"></p>
   <details id="vsqEvidence"><summary>逐行核对本时刻与判定依据</summary><pre id="vsqRaw"></pre></details>
   <div id="vsqQuestion"><b>换一个观察点</b><p>${esc(plan.question)}</p>
    <div class="vqKeys">${plan.choices.map((s,i)=>`<button class="sub" data-vsq-answer="${i}">${esc(s)}</button>`).join('')}</div>
    <p id="vsqFeedback" role="status"></p></div>
   <small>复用 <a href="#/project/uvm-async">异步 FIFO 工程</a> 的 RTL、两个代理与计分板。课堂换成有限子序列，原项目的后台读者会持续运行。</small>`
 function select(t){
   if(!times.includes(t))return
   root.dataset.ns=String(t)
   at=times.indexOf(t)
   q('#vsqPrev').disabled=at===0
   q('#vsqNext').disabled=at===times.length-1
   for(const b of root.querySelectorAll('[data-vsq-step]'))b.setAttribute('aria-pressed',String(+b.dataset.vsqStep===t))
   const both=tracks.map(track=>snapshot(track,t))
   const f=both[0]
   const detail=(title,fn)=>{
      const [a,b]=both.map(fn).map(String)
      return `<div class="${a===b?'':'vqDiff'}"><small>${title}</small><b>${esc(a)}</b><b>${esc(b)}</b></div>`
   }
   const current=g=>[...new Set(g.events.map(e=>names[e.name]))].join(' · ')||'—'
   const criterion={'vsq-ready':'首次读成交','vsq-join':'两条均结束','vsq-stop':'原读者完成'}[ex.id]
   q('#vsqCompare').innerHTML=`<div class="titleline"><b>${t} ns</b><small>写周期 10 ns · 读周期 16 ns</small></div>
     <div class="vqFlow"><span>写口 <b>${f.written?'已接收 A1':'未接收'}</b></span>${ic('ArrowRight',16)}<span>读口 <b>${f.visible?'曾采到非空':'未见非空'}</b></span></div>
     <div class="vqTable"><div><small>观察点</small><small>正常组</small><small>故障组</small></div>
       ${detail('本时刻记录',current)}
       ${detail('写者',g=>g.writer)}
       ${detail('原读者',g=>g.reader)}
       ${detail('恢复读者',g=>g.recovery)}
       ${detail('父序列',g=>g.parent)}
       ${detail('累计空读',g=>g.ignored)}
       ${detail('有效读回',g=>g.read)}
       ${detail(criterion,g=>g.answer)}
       ${detail('规则核验',g=>g.rule)}
     </div><small>“${criterion}”列出规则期望 / 本组结果，1 表示是，0 表示否。</small>`
   q('#vsqWhy').textContent=guide(ex.id,t)
   q('#vsqRaw').textContent=both.map((g,i)=>[i?'故障组':'正常组',...g.events.map(e=>'L'+e.no+'  '+e.line),...(!g.events.length?['本时刻无新增记录']:[])].join('\n')).join('\n\n')
 }
 root.onclick=e=>{
   const b=e.target.closest('button')
   if(!b||b.disabled)return
   if(b.id==='vsqFixture'){
     const [a,z]=at===0?[127,138]:times[at]===plan.diff?[79,101]:times[at]===152?[20,41]:[54,76]
     modal(`<h2>fixture.sv · 两条序列与真实读写</h2><p>第 20–41 行核对端口。第 54–76 行是读子序列，第 79–101 行检查协调结果，第 127–138 行由测试启动。</p><div class="codebody full">${lines(fixture,a,z,true)}</div>`,true)
     const first=document.querySelector('#dialog .lit')
     if(first)document.querySelector('#dialog .codebody').scrollTop=first.offsetTop-55
     return
   }
   if(b.hasAttribute('data-vsq-answer')){
     select(plan.ask)
     const ok=+b.dataset.vsqAnswer===plan.answer
     q('#vsqFeedback').dataset.ok=String(ok)
     q('#vsqFeedback').textContent=ok?'判断正确。'+plan.decision:'再看一次。把序列返回和硬件读口实际接收的证据分开。'
     return
   }
   select(({vsqPrev:times[at-1],vsqNext:times[at+1],vsqDiff:plan.diff,vsqRead:152})[b.id]??Number(b.dataset.vsqStep))
 }
 select(times[0])
 root.dataset.state='ready'
}
export function vseqWidget(ex,env){
 const stamp=++serial
 requestAnimationFrame(async()=>{
   const root=document.querySelector('#vseqLab[data-token="'+stamp+'"]')
   if(!root)return
   try{
     const plan=cases[ex.id]
     const raw=await Promise.all([ex.logKey,ex.faultLogKey,ex.fixtureKey,ex.key].map(k=>env.text(k)))
     const hashes=await Promise.all(raw.map(digest))
     const tracks=raw.slice(0,2).map((log,i)=>{
       need(hashes[i]===ex.logDigests[i])
       need(norm(log).startsWith('SOURCE src/fixture.sv SHA256 '+hashes[2]+'\n')&&norm(log).includes('\nSOURCE '+ex.file+' SHA256 '+hashes[3]+'\n'))
       return parse(log,ex,i,plan)
     })
     for(const tag of ['WRITE','VISIBLE']){
       const a=tracks[0].find(e=>e.name===tag),b=tracks[1].find(e=>e.name===tag)
       need(a&&b&&a.line===b.line)
     }
     if(root.isConnected)show(root,ex,plan,tracks,raw[2],env)
   }catch{
     if(!root.isConnected)return
     root.dataset.state='error'
     root.innerHTML='<p role="alert">实测日志与源码无法核对。已停止展示，请检查归档版本。</p>'
   }
 })
 return '<section id="vseqLab" data-state="loading" data-token="'+stamp+'">正在核对两组序列与读写记录…</section>'
}
