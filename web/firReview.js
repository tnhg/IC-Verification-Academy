// Four witnessed runs, plus two deliberately incomplete hand-offs cut from those runs.
const digests=[
 '4cc5a6772573684823901c814f5c447eceb8b8e3f5c6a529638f2175fc10614b',
 'abff21e52757e36b00160963373f94c1c9d495e933ef0210364e4aa3ae6e6779',
 'e7d2a5b3bb30373d08b8285445c14e832b0bd202f78a244b1b5745a59b492454',
 '717129af874e9ae98ad341f7189ed3431ca9825350a9e9dd74b715c5d90339c2'
]
const records=[
 [2,45,52,1,46,'右移改成除法','第 46 行报告约定的首错 w=-262143，第 47 行时间是 2 ns。第 52 行只说明工具返回了 0。'],
 [1,66,72,0,68,'两倍增益基线','第 67 行收发各 262144 笔，第 68 行给出完整结果。wrong 表示教学对照中截窄与饱和不同的次数。'],
 [3,46,50,2,0,'交接摘录 · 仅收到最后五行','只看得到结束与退出。还需第 44、45 行确认错误类型与发生时刻。'],
 [0,70,77,0,73,'右移基线','第 72 行遍历完整，第 73 行 misses 统计两种转换的差异。所测的滤波核心符合课堂期望。'],
 [1,66,67,2,0,'交接摘录 · 仅收到计数','收发数吻合是一项证据。还缺 RESULT 和正常结束，不能确认最后一次比较正确。'],
 [3,43,50,1,44,'去掉外接饱和','第 44 行的错误输入 v=-32768 和第 45 行的 65 ns 同时吻合，首次稳态就被捕获。']
]
const labels=['基线通过','指定故障被检出','证据不足']
let current=0
async function readLogs(items,text){
 const sources=['fir-floor','fir-rails'].map(name=>items.find(x=>x.id===name))
 return await Promise.all(digests.map(async(sha,k)=>{
   const ex=sources[k%2],key=k<2?ex.logKey:ex.controlKey
   if(!key)throw Error('missing FIR key')
   const raw=(await text(key)).replaceAll('\r\n','\n')
   const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(raw))
   if(Array.from(new Uint8Array(bytes),v=>v.toString(16).padStart(2,'0')).join('')!==sha)throw Error('FIR log mismatch')
   return raw.replace(/\n$/,'').split('\n')
 }))
}
function mount(root,logs,esc){
 let done=new Set(),index=0
 const get=id=>root.querySelector('#fr'+id)
 const bind=(attr,fn)=>root.querySelectorAll('[data-fr-'+attr+']').forEach(b=>b.onclick=()=>fn(+b.getAttribute('data-fr-'+attr)))
 function show(i){
   index=i
   root.dataset.item=i
   const [which,start,end,answer,pin,title,why]=records[i],lines=logs[which]
   const file=(which>1?'controls/':'logs/')+(which%2?'fir-rails':'fir-floor')+'.log'
   const reference=pin||(which===3?44:68)
   const numbered=lines.map((s,n)=>{
     const line=esc((n+1)+'  '+s)
     return n+1===reference?'<mark id="frHighlight">'+line+'</mark>':line
   }).join('\n')
   const code=(s,n)=>`<b>${n}</b><code>${esc(s)}</code>`
   root.innerHTML=`<div class="titleline wrap"><h3>回归交接 · 按行取证</h3><small id="frCount">本页已核对 ${done.size} / 6</small></div>
    <div class="row wrap frTabs">${records.map((_,j)=>`<button data-fr-tab="${j}" aria-pressed="${i===j}">${j+1}${done.has(j)?' ✓':''}</button>`).join('')}</div>
    <strong>${title}</strong>
    <p>${answer===2?'同事只发来以下片段。请仅根据收到的材料作答。注意不要把删节当作一次新的实测。':'已核验整份课堂归档，以下显示末段。请选择完整 RESULT 行或首次 Fatal 行。'}</p>
    <small>${file}　原始行号 ${start}–${end}</small>
    <div class="frLines">${lines.slice(start-1,end).map((s,j)=>s?`<button data-fr-line="${j+start}" aria-pressed="false">${code(s,j+start)}</button>`:'').join('')}</div>
    <button data-fr-line="0" aria-pressed="false">现有行无法判定</button>
    <p>选好依据后，再判定这份交接材料。</p>
    <div class="row wrap">${labels.map((s,k)=>`<button data-fr-verdict="${k}">${s}</button>`).join('')}</div>
    <p id="frFeedback" role="status"></p>
    <div id="frProof" hidden><details><summary>展开完整原文，核对上下文</summary><pre>${numbered}</pre></details>
    <button id="frNext">${i===5?'回看第一份':'核对下一份'}</button></div>
    <small>4 份 XSim 仿真归档与 2 份课堂删节。练习仅留在本页。</small>`
   let chosen
   root.dataset.result='open'
   const archive=get('Proof').querySelector('details')
   archive.ontoggle=()=>{
     if(!archive.open||archive.dataset.found)return
     const pre=archive.querySelector('pre')
     const top=get('Highlight').getBoundingClientRect().top-pre.getBoundingClientRect().top
     pre.scrollTop+=top-pre.clientHeight*0.35
     archive.dataset.found='yes'
   }
   bind('tab',show)
   bind('line',n=>{
     chosen=n
     root.dataset.result='open'
     root.querySelectorAll('[data-fr-line]').forEach(b=>b.setAttribute('aria-pressed',String(+b.dataset.frLine===n)))
     get('Feedback').textContent=(n?'已选第 '+n+' 行。':'已选证据不足。')+'请给出判定。'
     get('Proof').hidden=true
   })
   bind('verdict',k=>{
     const ok=chosen===pin&&k===answer
     root.dataset.result=ok?'correct':'retry'
     get('Proof').hidden=!ok
     get('Feedback').textContent=chosen===undefined?'先选择一条原文或“现有行无法判定”。':
       chosen!==pin?'再找一次。优先引用完整结果或首条报错，单独的退出码、结束时间和计数都不够。':
       k!==answer?'依据选对了。确认目标是检查正常输出，还是故意制造错误。缺少关键上下文时应向交接人索取原文。':
       '判断正确。'+why
     if(!ok)return
     done.add(i)
     get('Count').textContent='本页已核对 '+done.size+' / 6'
     root.querySelector('[data-fr-tab="'+i+'"]').textContent=(i+1)+' ✓'
   })
   get('Next').onclick=()=>{show((index+1)%records.length);root.scrollIntoView({block:'start'});root.querySelector('[data-fr-tab][aria-pressed=true]').focus({preventScroll:true})}
 }
 root.dataset.state='ready'
 show(0)
}
export function firReview(items,{text,esc}){
 const id=++current
 requestAnimationFrame(async()=>{
   const root=document.querySelector('#firReview[data-id="'+id+'"]')
   if(!root)return
   try{
     const logs=await readLogs(items,text)
     if(root.isConnected)mount(root,logs,esc)
   }catch{
     root.dataset.state='error'
     root.innerHTML='<p role="alert">有日志缺失或内容变化，已停止判题。请恢复四份原始仿真记录后再试。</p>'
   }
 })
 return `<section id="firReview" data-id="${id}" data-state="loading">核对正常与故障日志…</section>`
}
