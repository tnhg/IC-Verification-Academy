// A single first obligation per reset-separated trajectory, sampled only at rising edges.
const receipt='c9c39e67dbf93be41562c9f542ddfba3b0d390fb3715adce9c9ffc56b6a83cdc'
const rules={
 free:['允许任意写请求',s=>true],
 apart:['禁止连续写',s=>!s.includes('11')],
 late:['首拍不写',s=>s.startsWith('0')],
 last:['末拍不写',s=>s.endsWith('0')]
}
const names={outside:'被筛掉',none:'未触发',waiting:'待定',caught:'已检出'}
let serial=0
function verify(ok){if(!ok)throw Error('Different witness data')}
async function load(project,text){
 const raw=(await text(project.files.find(f=>f.path==='logs/witness.log').key)).replaceAll('\r\n','\n')
 const id=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(raw))
 verify([...new Uint8Array(id)].map(x=>x.toString(16).padStart(2,'0')).join('')===receipt)
 const lines=raw.trimEnd().split('\n')
 const paths=new Map()
 let offset=0
 for(const [group,key] of [['normal','good'],['BUG_1','bad']]){
   verify(lines[offset++]==='RTL '+group)
   for(let n=2;n<=6;n++)for(let mask=0;mask<(1<<n);mask++){
     const bits=mask.toString(2).padStart(n,'0')
     if(!paths.has(bits))paths.set(bits,{bits})
     const p=paths.get(bits)
     const seq=p[key]=[]
     for(let t=1;t<=n;t++){
       const raw=lines[offset++]
       const f=raw.match(/^TRACE n=(\d+) mask=(\d+) t=(\d+) wr=([01]) pre=(\d) full=([01]) after=(\d)$/)
       verify(f&&+f[1]===n&&+f[2]===mask&&+f[3]===t&&f[4]===bits[t-1])
       const v={t,wr:+f[4],pre:+f[5],full:+f[6],after:+f[7],line:offset,raw}
       verify(v.pre===(seq.at(-1)?.after??0)&&v.full===+(v.pre===2))
       seq.push(v)
     }
     if(key==='good')continue
     const start=p.good.find(v=>v.wr&&v.full)?.t||0
     p.trigger=start
     p.status=!start?'none':start===n?'waiting':'caught'
     if(start)verify(p.bad[start-1].full&&p.bad[start-1].wr)
     if(start&&start<n)verify(p.good[start].pre===2&&p.bad[start].pre===3)
   }
   verify(lines[offset++]==='DONE paths=124 edges=640'&&lines[offset++].includes('$finish'))
 }
 verify(paths.size===124&&offset===lines.length)
 return [...paths.values()]
}
function mount(root,project,all,entry,{esc,ic,link,download,db,state,active,toast}){
 const $=s=>root.querySelector(s)
 let n=entry==='sv-full-witness'?3:4,rule=entry==='job-bound'?'apart':'free'
 let bits=entry==='sv-full-witness'?'111':entry==='job-bound'?'1010':'1110'
 let task=''
 const enabled=p=>rules[rule][1](p.bits)
 const kind=p=>enabled(p)?p.status:'outside'
 const current=()=>all.find(p=>p.bits===bits)
 const counts=size=>{
   const paths=all.filter(p=>p.bits.length===size)
   const total={outside:0,none:0,waiting:0,caught:0}
   for(const p of paths)total[kind(p)]++
   return {...total,paths,seen:total.waiting+total.caught,kept:paths.length-total.outside}
 }
 const describe=p=>{
   const t=p.trigger
   if(!enabled(p))return '这个输入被当前限制排除。仍可看原始运行，它不进入上面的统计。'
   if(!t)return '没有在沿前已满时请求写入。这条输入没有触发检查。'
   if(t===n)return '第 '+t+' 拍第一次满写。沿后已经能看到差异，但记录里没有第 '+(t+1)+' 个采样沿，次拍检查仍待定。'
   return '第 '+t+' 拍触发。第 '+(t+1)+' 拍沿前，正常计数为 2，BUG_1 的计数为 3。次拍规则抓住了错误。'
 }
 const result=()=>{
   const q=current()
   if(rule!=='apart')return '先选择“禁止连续写”。这次要检查一个有输入限制的场景。'
   if(!enabled(q))return '相邻的两次写违反限制。把它们隔开，再看检查拍。'
   if(!q.trigger)return '当前输入 '+bits+' 还没有发生满写。复位后先把两个空位填完，再翻转一个新增拍，尝试多写一次。'
   if(q.trigger===n)return '你找到了触发见证。再多观察一拍，让这条检查有机会结束。'
   if(all.some(p=>p.bits.length<n&&kind(p)==='caught'))return '有更短的反例，再缩短观察长度试试。'
   return '通过 · '+bits+' 是这组限制下的最短反例。三次写最早出现在第 1、3、5 拍。第 6 拍才检查计数。'
 }
 root.innerHTML=`<div class="titleline wrap"><b>满写之后，下一拍查什么</b><small>Icarus · 实际 RTL · 深度 2</small></div>
 <p>这里用独立的 RTL 仿真。全程只写不读，每条输入都从空队列开始。每一位是一拍，1 表示请求写入。第一次遇到“队列已满且仍请求写入”时，下一拍沿前计数应保持为 2。</p>
 <div class="wvOptions"><label>观察长度<select id="wvLength">${[2,3,4,5,6].map(i=>`<option value="${i}">${i} 拍</option>`).join('')}</select></label>
 <label>环境限制<select id="wvFilter">${Object.entries(rules).map(([k,v])=>`<option value="${k}">${v[0]}</option>`).join('')}</select></label></div>
 <div id="wvTotals"></div><div id="wvSummary" aria-live="polite"></div>
 <div class="wvPanel">
   <div class="titleline wrap"><b>修改写请求</b><small>点 0 或 1 翻转该拍</small></div>
   <p class="wvHint">正常和故障两行都是沿前计数。起表示首次满写，查表示下一拍要核对。</p>
   <div id="wvChosen" tabindex="-1"></div><div id="wvPlot"></div><p id="wvExplain" aria-live="polite"></p>
   <div class="row wrap"><button id="wvMore" class="sub">多看一拍 0</button><button id="wvRaw" class="more">对照原始行</button></div>
   <div id="wvTrace" hidden></div>
 </div>
 <details id="wvAll"><summary id="wvHeader"></summary><p>点任意序列切换上面的记录。未触发、待定、检出都按第一条检查计算。</p>
   <label class="wvSelect">筛选列表<select id="wvSubset"><option value="all">全部</option><option value="kept">符合限制</option><option value="waiting">待定</option><option value="caught">已检出</option><option value="none">未触发</option></select></label>
  <div id="wvMatrix"></div><p id="wvEmpty" hidden>没有符合这项筛选的记录。</p></details>
 <details class="wvChallenge" ${entry==='job-bound'?'open':''}><summary>进阶挑战 · 禁止连续写</summary><p>禁止连续两拍写入。怎样安排请求，才能让次拍检查抓到 BUG_1？试试改变观察长度，保留最短的失败记录。</p>
   <div class="row wrap"><button id="wvJudge" class="primary">检查我的输入</button><button id="wvReset" class="more">从两拍开始</button></div>
   <p id="wvVerdict" role="status"></p></details>
 <div class="row wrap"><button id="wvAttach" class="sub">加入第 10 周作品</button><button id="wvExport" class="more">${ic('Download',15)}下载逐拍记录</button></div>
 <p class="wvHint">此处重放 124 种输入的两套 Icarus 日志。长度只到 6 拍。输入过滤不改变已运行的波形，也没有给设计作无界证明。</p>
 ${link('project/syncfifo/run','在本机重跑同步 FIFO '+ic('ArrowRight',15),'more')}`
 const ledger=p=>['good','bad'].map((name,j)=>(j?'BUG_1':'正常')+'\n'+p[name].map(v=>'L'+v.line+'  '+v.raw).join('\n')).join('\n\n')
 function exportText(){
   const a=counts(n),p=current()
   return ['# 满写的最短反例练习','项目提交 '+project.commit+' · logs/witness.log',
     '限制为'+rules[rule][0]+'，共 '+a.paths.length+' 条输入，保留 '+a.kept+' 条。未触发 '+a.none+'，待定 '+a.waiting+'，次拍完成且检出 BUG_1 的有 '+a.caught+' 条。',
     '选中 '+bits+' · '+names[kind(p)],describe(p),task?'练习反馈 · '+task:'',
     '```text\n'+ledger(p)+'\n```','范围为深度 2、无读取、首个满写触发、无补拍。结论只覆盖所列记录。'].filter(Boolean).join('\n\n')
 }

 function show(){
   const a=counts(n),p=current(),t=p.trigger
   $('#wvChosen').textContent='当前输入 '+bits+' · mask='+parseInt(bits,2)+' · '+names[kind(p)]
   root.dataset.bits=bits
   root.dataset.outcome=kind(p)
   $('#wvLength').value=n
   $('#wvFilter').value=rule
   $('#wvTotals').innerHTML=[['kept','保留'],['none','未触发'],['waiting','待定'],['caught','已检出']].map(([k,v])=>`<div><b data-wv-stat="${k}">${a[k]}</b><small>${v}</small></div>`).join('')
   $('#wvSummary').textContent='共 '+a.paths.length+' 条输入，排除 '+a.outside+' 条。保留的输入里，有 '+a.seen+' 条遇到满写，其中 '+a.caught+' 条看到了检查拍。'
   const cells=(label,f)=>`<b>${label}</b>${p.good.map((v,j)=>{
     const key=!t?'':v.t===t?'wvBegin':v.t===t+1?'wvEnd':''
     return `<span class="${key}">${f(v,j)}</span>`
   }).join('')}`
   $('#wvPlot').style.setProperty('--steps',n)
   $('#wvPlot').innerHTML=cells('拍号',v=>v.t)+
     cells('写请求',(v,j)=>`<button data-wv-pos="${j}" aria-label="切换第 ${j+1} 拍的写请求" aria-pressed="${!!v.wr}">${v.wr}</button>`)+
     cells('正常',v=>v.pre)+
     cells('故障',(_,j)=>p.bad[j].pre)+
     cells('检查',v=>!t?'·':v.t===t?'起':v.t===t+1?'查':'·')
   $('#wvExplain').textContent=describe(p)
   $('#wvTrace').innerHTML=`<p>每行依次记录长度、输入串的十进制值、拍号、写请求、沿前计数、满标志和沿后计数。判定只读沿前值。</p><pre>${esc(ledger(p))}</pre>`
   $('#wvMore').disabled=n===6
   $('#wvRaw').textContent=$('#wvTrace').hidden?'对照原始行':'收起原始行'
   $('#wvHeader').textContent='查看全部 '+a.paths.length+' 条输入及结果'
   $('#wvMatrix').innerHTML=a.paths.map(v=>`<button data-wv-bits="${v.bits}" data-state="${kind(v)}" aria-pressed="${v.bits===bits}"><b>${v.bits}</b><small>${names[kind(v)]}</small></button>`).join('')
   filterMatrix()
   $('#wvVerdict').textContent=task
 }
 function filterMatrix(){
   const where=$('#wvSubset').value
   let shown=0
   for(const b of root.querySelectorAll('#wvMatrix button')){
     const k=b.dataset.state
     b.hidden=!(where==='all'||where===k||where==='kept'&&k!=='outside')
     if(!b.hidden)shown++
   }
   $('#wvEmpty').hidden=!!shown
 }
 $('#wvSubset').onchange=filterMatrix
 const update=()=>{task='';show()}
 function resize(length){
   n=length
   bits=bits.slice(0,n).padEnd(n,'0')
   update()
 }
 $('#wvLength').onchange=e=>resize(Number(e.target.value))
 $('#wvFilter').onchange=e=>{rule=e.target.value;update()}
 $('#wvMore').onclick=()=>{if(n<6)resize(n+1)}
 $('#wvRaw').onclick=()=>{
   const area=$('#wvTrace')
   area.hidden=!area.hidden
   $('#wvRaw').textContent=area.hidden?'对照原始行':'收起原始行'
 }
 $('#wvPlot').onclick=e=>{
   const b=e.target.closest('[data-wv-pos]')
   if(!b)return
   const i=Number(b.dataset.wvPos)
   bits=bits.slice(0,i)+(bits[i]==='0'?'1':'0')+bits.slice(i+1)
   update()
   $('[data-wv-pos="'+i+'"]').focus({preventScroll:true})
 }
 $('#wvMatrix').onclick=e=>{
   const b=e.target.closest('[data-wv-bits]')
   if(!b)return
   bits=b.dataset.wvBits
   update()
   if($('#wvAll').open){
     if($('#wvChosen').getBoundingClientRect().top<90)$('#wvChosen').scrollIntoView({block:'start'})
     $('#wvChosen').focus({preventScroll:true})
   }else $('[data-wv-bits="'+bits+'"]').focus({preventScroll:true})
 }
 $('#wvReset').onclick=()=>{rule='apart';bits='10';resize(2)}
 $('#wvJudge').onclick=()=>{task=result();$('#wvVerdict').textContent=task}
 $('#wvExport').onclick=()=>download(exportText(),'fifo-'+bits+'.md')
 $('#wvAttach').onclick=()=>{
   const md=exportText(),prev=state.works[9]??db.weeks[9].template
   if(prev.includes(md))return toast('本次输入记录已经加入作品。')
   if(prev.length+md.length+2>50000)return toast('作品篇幅过长，请单独下载。')
   state.works[9]=prev+'\n\n'+md;active();toast('已加入第 10 周作品。')
 }
 show()
 root.dataset.state='ready'
}
export function witnessWidget(project,entry,env){
 const id=++serial
 requestAnimationFrame(async()=>{
   const root=document.querySelector('#witnessLab[data-view="'+id+'"]')
   if(!root)return
   try{
     const rows=await load(project,env.text)
     if(root.isConnected)mount(root,project,rows,entry,env)
   }catch{
     root.dataset.state='error'
     root.innerHTML='<p role="alert">无法核对两份完整的 FIFO 轨迹。请检查 logs/witness.log，已暂停判题。</p>'
   }
 })
 return `<section id="witnessLab" data-state="loading" data-view="${id}">正在核对 1,280 个实测采样沿…</section>`
}

const lessons={
 'sv-full-witness':['full-witness','WITNESS 与 CAUGHT','先找 bits=1110 的两行，再看 0111。下面的 RTL 回放从 111 开始，补一拍 0 就得到 1110。','f5bc52e8a8d4f201fb0050f55cf079edd01b2f9de66f0efb4048f71000e16fd2'],
 'sv-env-filter':['env-filter','PATH 与 ENV','allow 从右往左依次是允许全部、禁止连续写、首拍不写、末拍不写。比如 1001 表示只有第一种和第四种限制允许该串。','04eb42305ad5e4d0124e8f5210bfc81c54d0a7c780a07557a895547a1b592b13'],
 'sv-past-valid':['past-valid','复位前后的 HIST','先看第 4 拍的 blocked 和第 5 拍的 past_valid。比较第 7、8 拍，找出两次检查资格的区别。','7dec066d34ca5e3f938dfb333841b321f07acd9e296027172607c34329713e2b']
}
export function modelEvidence(entry,{db,text,esc,link,ic}){
 if(!Object.hasOwn(lessons,entry))return ''
 const [id,topic,hint,hash]=lessons[entry]
 const ex=db.exercises.find(v=>v.id===id)
 const view=++serial
 requestAnimationFrame(async()=>{
   const root=document.querySelector('#wvClass[data-view="'+view+'"]')
   if(!root)return
   try{
     const body=(await text(ex.logKey)).replaceAll('\r\n','\n')
     const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(body))
     verify([...new Uint8Array(bytes)].map(x=>x.toString(16).padStart(2,'0')).join('')===hash)
     const lines=body.trimEnd().split('\n').flatMap((s,i)=>['HIST','CAUGHT','WITNESS','BOUND','PATH','RESULT','ENV'].includes(s.split(' ')[0])?['L'+(i+1)+'  '+s]:[])
     verify(lines.length>3)
     root.innerHTML=`<details><summary>查看课堂 XSim 日志 · ${topic}</summary>
       <p>${hint}</p><pre>${esc(lines.join('\n'))}</pre></details>
       ${link('practice/'+id,'打开预测题与完整代码 '+ic('ArrowRight',14),'more')}`
     root.dataset.state='ready'
   }catch{
     root.innerHTML='<p role="alert">课堂日志未能核对，请检查本版实验归档。</p>'
     root.dataset.state='error'
   }
 })
 return `<section id="wvClass" data-view="${view}" data-state="loading">正在核对课堂 XSim 记录…</section>`
}
