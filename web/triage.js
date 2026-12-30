import {verifyTextRange} from './core.js'

const url=t=>'runs/triage/'+t.id
const escNumber=v=>typeof v==='string'?v.slice(0,14):''
const validValue=v=>/^\d{1,12}$/.test(v.trim())
const blank=t=>({rev:t.rev,line:null,value:'',action:'',group:'',note:'',tries:0,checked:false})
const clean=(t,w)=>w?.rev===t.rev?w:blank(t)
const used=w=>!!(w.line||w.value||w.action||w.note?.trim()||w.tries)
export function triageMarks(t,w){
 const line=(t.log.select||[t.log.line]).includes(w.line)
 const number=validValue(w.value)&&Number(w.value)===Number(t.number.answer)
 const action=w.action===t.action
 const group=t.action!=='merge'||w.group===t.group
 return {line,number,action,group,pass:w.checked&&w.rev===t.rev&&line&&number&&action&&group}
}
export function mergeTriage(db,state,incoming){
 if(!incoming||typeof incoming!=='object')return
 const {cases,actions}=db.triage
 cases.forEach((t,i)=>{
   const old=incoming[t.id]
   if(!old||old.rev!==t.rev||used(clean(t,state.triage[t.id])))return
   const w=blank(t)
   if(Number.isInteger(old.line)&&old.line>=t.log.start&&old.line<=t.log.end)w.line=old.line
   if(actions.some(a=>a.id===old.action))w.action=old.action
   if(w.action==='merge'&&cases.slice(0,i).some(c=>c.id===old.group))w.group=old.group
   w.value=escNumber(old.value)
   w.note=typeof old.note==='string'?old.note.slice(0,1400):''
   w.tries=Number.isInteger(old.tries)?Math.min(99,Math.max(0,old.tries)):0
   w.checked=old.checked===true&&w.tries>0
   state.triage[t.id]=w
 })
}
export function makeTriage({db,state,text,esc,link,active,ic,download,pad,toast}){
 const {cases,actions}=db.triage
 const project=t=>db.projects.find(p=>p.id===t.project)
 const action=id=>actions.find(a=>a.id===id)
 const find=id=>cases.find(t=>t.id===id)
 const number=t=>pad(cases.indexOf(t)+1)
 const get=t=>clean(t,state.triage[t.id])
 const passed=t=>triageMarks(t,get(t)).pass
 const count=()=>cases.filter(passed).length
 const status=t=>passed(t)?'已核对':used(get(t))?'待复核':'未处理'
 const source=async t=>{
   if(t.project&&project(t)?.commit!==t.commit)throw Error('项目版本已变化')
   return Promise.all([t.log,t.code,...(t.controls||[])].map(s=>verifyTextRange(s.key,s,text)))
 }
 function board(t){
   const total=cases.length
   return `<div class="trHead"><h3>交接清单</h3><b>${count()} / ${total}</b></div>
     <progress aria-label="已核对记录" value="${count()}" max="${total}"></progress>
     <div class="trList">${cases.map(x=>link(url(x),
       `<span>${number(x)}</span><div><b>${esc(x.title)}</b><small>${status(x)} · ${x.minutes} 分钟</small></div>${passed(x)?ic('CircleCheck',17):''}`,
       x===t?'trCase trActive':'trCase')).join('')}</div>
     <label class="trMobile">切换记录<select id="trSelect">${cases.map(x=>
      `<option value="${x.id}" ${x===t?'selected':''}>${number(x)} · ${esc(x.title)} · ${status(x)}</option>`).join('')}</select></label>
     <button id="trExport" class="sub">${ic('Download',16)}导出交接稿</button>
     <small>自动保存。仅统计本练习，项目通关需另行复跑。</small>`
 }
 function page(){
   const t=find(location.hash.split('/')[3])||cases.find(x=>!passed(x))||cases[0]
   const i=cases.indexOf(t)
   const w=get(t)
   const lessons=db.chapters.flatMap(c=>c.lessons).concat(db.jobs.lessons,db.source)
   const selected=(a,b)=>a===b?'selected':''
   requestAnimationFrame(()=>mount(t,w,i))
   return `<div id="triage" data-id="${t.id}" data-state="loading">
    <aside id="trQueue" class="card">${board(t)}</aside>
    <div class="trMain"><section class="card trIntro">
      <div class="trHead"><span>交接 ${number(t)} · ${t.minutes} 分钟</span>
        <div>${i?link(url(cases[i-1]),'上一条','more'):''} ${i+1<cases.length?link(url(cases[i+1]),'下一条','more'):''}</div></div>
      <h2>${esc(t.title)}</h2><p>${esc(t.goal)}</p>
      <div class="trSpec"><b>这次要验证什么</b><p>${esc(t.spec)}</p></div>
      <details><summary>运行来源与复现命令</summary><p>${t.project?link('project/'+t.project,esc(project(t).title))+' · '+esc(t.commit):esc(t.fixture)}</p>
         <code>${esc(t.command)}</code><p>本页只读取归档。验证记录由不同的独立运行组成。</p></details>
    </section>
    <section class="card trTrace">
      <div class="trHead"><h3>1　找出首条直接证据</h3><span id="trPick" role="status"></span></div>
      <p>按行号顺序读日志。点选第一条足以支持处置的记录，再点一次可撤销。</p>
      <div class="trSearch"><input id="trSearch" type="search" maxlength="80" placeholder="筛选日志关键词" aria-label="筛选日志关键词"><button class="sub" id="trClear">看全部</button></div>
      <div class="trFile">${esc(t.log.path)} · L${t.log.start}–${t.log.end}</div>
      <div id="trLog" class="trRows">正在核对原始记录…</div>
      <details id="trSource"><summary>对照源码 · ${esc(t.code.path)}</summary><div id="trCode" class="trRows"></div></details>
    </section>
    <section class="card trForm"><h3>2　核对数值，决定处理方式</h3>
      <label class="trValue" for="trNumber">${esc(t.number.label)}<input inputmode="numeric" id="trNumber" value="${esc(w.value)}" maxlength="14" placeholder="十进制"><small>${esc(t.number.unit||'')}</small></label>
      <div id="trActions">${actions.map(a=>`<button data-decide="${a.id}" aria-pressed="${a.id===w.action}">${esc(a.label)}</button>`).join('')}</div>
      <p id="trHint"></p>
      <label id="trMatch" hidden>应关联哪条较早的记录
        <select id="trGroup"><option value="">请选择原单</option>${cases.slice(0,i).map(r=>`<option value="${r.id}" ${selected(w.group,r.id)}>${number(r)} · ${esc(r.title)}</option>`).join('')}</select>
      </label>
      <div id="trPair"></div>
      <div class="trButtons"><button id="trCheck" class="primary" disabled>核对处置 ${ic('ArrowRight',16)}</button><button id="trReset" class="sub">重做本条</button></div>
      <div id="trFeedback" role="status" tabindex="-1"></div>
    </section>
    <section class="card trNote">
      <h3><label for="trNote">3　给下一班留一句话</label></h3>
      <p>写清发生了什么、哪一行能证明、下一步怎么复查。文字自评，可稍后再写。</p>
      <textarea id="trNote" rows="4" maxlength="1400" placeholder="例如，注明运行目标、最早偏差、影响范围和复测条件。">${esc(w.note)}</textarea>
      <div class="trFoot">${t.lessonIds.map(id=>link('lesson/'+id,esc(lessons.find(l=>l.id===id).title),'more')).join('')}</div>
    </section></div></div>`
 }
 function rows(meta,lines,selected,button=false){
   return lines.map((line,k)=>{
     const n=meta.start+k
     const tag=button?'button':'div'
     return `<${tag} data-row="${n}" ${button?'aria-pressed="'+(n===selected)+'"'+(!line.trim()?' disabled':''):n===selected?'class="trFocus"':''}><span>${n}</span><code>${esc(line)||' '}</code></${tag}>`
   }).join('')
 }
 async function mount(t,w,i){
   const host=document.querySelector('#triage')
   if(!host||host.dataset.id!==t.id||host.dataset.bound)return
   host.dataset.bound='1'
   const q=s=>host.querySelector(s)
   function queue(){
     q('#trQueue').innerHTML=board(t)
     q('#trSelect').onchange=e=>{location.hash='#/'+url(find(e.target.value))}
     q('#trExport').onclick=exportNotes
   }
   queue()
   let log,code,controls
   try{
     ;[log,code,...controls]=await source(t)
   }catch{
     if(!host.isConnected)return
     host.dataset.state='invalid'
     q('#trLog').innerHTML='<p class="feedback bad">记录不完整或与归档版本不符。已暂停评分，请重新加载原始课程包。</p>'
     host.querySelectorAll('.trForm button,.trForm input,.trSearch button,.trSearch input,.trNote textarea').forEach(b=>b.disabled=true)
     return
   }
   if(!host.isConnected)return
   host.dataset.state='ready'
   const fb=q('#trFeedback')
   function center(container){
     for(const mark of container.querySelectorAll('.trRows .trFocus')){
       const box=mark.parentElement
       if(!box.clientHeight)continue
       box.scrollTop+=mark.getBoundingClientRect().top-box.getBoundingClientRect().top+
         (mark.clientHeight-box.clientHeight)/2
     }
   }
   host.addEventListener('toggle',e=>{if(e.target.open)center(e.target)},true)
   q('#trLog').innerHTML=rows(t.log,log,w.line,true)
   function pick(){
     for(const b of q('#trLog').children)b.setAttribute('aria-pressed',+b.dataset.row===w.line)
     q('#trPick').textContent=w.line?'已选 L'+w.line:'未选行'
   }
   function filter(){
     const query=q('#trSearch').value.trim().toLowerCase()
     let hits=0
     for(const b of q('#trLog').children){
       b.hidden=!b.textContent.toLowerCase().includes(query)
       if(!b.hidden)hits++
     }
     q('#trLog').classList.toggle('trNone',!hits)
   }
   q('#trSearch').oninput=filter
   q('#trClear').onclick=()=>{q('#trSearch').value='';filter()}
   function remember(){
     state.triage[t.id]=w
     active()
     queue()
   }
   function change(){
     w.checked=false
     remember()
     feedback()
   }
   q('#trLog').onclick=e=>{
     const b=e.target.closest('button')
     if(!b||b.disabled)return
     w.line=w.line===+b.dataset.row?null:+b.dataset.row
     pick()
     change()
   }
   let version=0
   async function match(){
     const token=++version
     const group=find(w.group)
     const area=q('#trPair')
     area.innerHTML=''
     if(!group||w.action!=='merge')return
     try{
       const [otherLog]=await source(group)
       if(!host.isConnected||token!==version)return
       const line=get(group).line
       area.innerHTML=`<details open><summary>对照原单 · ${esc(group.title)}</summary>
       <p>${esc(group.spec)}</p><div class="trFile">${esc(group.log.path)} · ${line?'之前选了 L'+line:'还没选证据'}</div>
       <div class="trRows">${rows(group.log,otherLog,line)}</div></details>`
     }catch{if(token===version)area.textContent='无法核对原单，请先恢复记录。'}
   }
   function decide(){
     host.querySelectorAll('[data-decide]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.decide===w.action))
     q('#trHint').textContent=action(w.action)?.hint||'对照本次目标选择一项操作。'
     q('#trMatch').hidden=w.action!=='merge'||i===0
     q('#trGroup').value=w.group
     match()
   }
   q('#trNumber').oninput=e=>{w.value=e.target.value;change()}
   q('#trActions').onclick=e=>{
     const a=e.target.closest('button')?.dataset.decide
     if(!a)return
     w.action=w.action===a?'':a
     if(w.action!=='merge')w.group=''
     decide()
     change()
   }
   q('#trGroup').onchange=e=>{w.group=e.target.value;match();change()}
   q('#trNote').oninput=e=>{w.note=e.target.value;remember()}
   function explanation(){
     const p=t.number
     const group=t.action==='merge'?' · 关联 '+number(find(t.group)):''
     const control=(t.controls||[]).map((s,k)=>`<details class="trControl"><summary>${esc(s.label)}</summary>
       <div class="trFile">${esc(s.path)}</div><div class="trRows">${rows(s,controls[k],s.line)}</div></details>`).join('')
     return `<div class="trAnswer"><b>L${t.log.line} · ${esc(action(t.action).label)}${group}</b>
       <p>${esc(t.why)}</p><p>${esc(p.label)}　<strong>${esc(p.answer)}</strong>。${esc(p.why)}</p>
       <p>再查源码 L${t.code.line}</p><div class="trRows">${rows(t.code,code,t.code.line)}</div>
       <p><b>接下来</b>　${esc(t.next)}</p>${control}
       <details><summary>参考交接用语</summary><p>${esc(t.example)}</p></details></div>`
   }
   function feedback(){
     fb.innerHTML=''
     q('#trCode').innerHTML=rows(t.code,code,null)
     const m=triageMarks(t,w)
     host.dataset.passed=String(m.pass)
     if(!w.checked)return
     if(m.pass){
       const next=cases.slice(i+1).concat(cases.slice(0,i)).find(c=>!passed(c))
       fb.innerHTML=`<div class="feedback right"><b>${next?'处置与原始证据一致':'本批全部核对完毕'}</b></div>`+
        explanation()+`<div class="trButtons">${next?link(url(next),'继续处理 '+number(next)+' '+ic('ArrowRight',16),'primary'):'<button class="primary" id="trFinish">导出交接稿</button>'}</div>`
       center(fb)
       if(!next)q('#trFinish').onclick=exportNotes
       return
     }
     const problems=[]
     if(!m.line)problems.push('证据行还不够准确。比较前后两行，找最早能直接证明结论的位置。')
     if(!m.number)problems.push('再算一次，留意题目问的是哪一列、哪一个时刻。')
     if(!m.action)problems.push('处置需要复核。先查运行目标，再区分计划内、计划外和没有完成检查的情况。')
     else if(!m.group)problems.push('再核对两项偏差发生的位置。数值相同也可能来自不同的组件。')
     fb.innerHTML=`<div class="feedback bad"><b>还有 ${problems.length} 处待核对</b>${problems.map(s=>`<p>${s}</p>`).join('')}</div>`+
       (w.tries>=2?`<details><summary>展开推导和复跑证据</summary>${explanation()}</details>`:'')
   }
   const submit=q('#trCheck')
   submit.disabled=false
   function prompt(label,selector){
     fb.innerHTML=`<div class="feedback bad">${label}</div>`
     q(selector)?.focus()
   }
   submit.onclick=async()=>{
     if(!w.line)return prompt('先在原文点选一行依据。','#trLog button:not([hidden]):not([disabled])')
     if(!validValue(w.value))return prompt('请填非负十进制整数，最多 12 位。','#trNumber')
     if(!w.action)return prompt('请选择处理方式。','[data-decide]')
     if(w.action==='merge'&&i>0&&!w.group)return prompt('先选择一条较早的原单。','#trGroup')
     const key=JSON.stringify(w)
     submit.disabled=true
     try{
       await Promise.all([source(t),...(w.group?[source(find(w.group))]:[])])
       if(!host.isConnected||key!==JSON.stringify(w))return
       w.tries=Math.min(w.tries+1,99)
       w.checked=true
       remember()
       feedback()
       fb.focus({preventScroll:true})
       fb.scrollIntoView({block:'nearest'})
     }catch{
       fb.innerHTML='<p class="feedback bad">记录已变化，未计本次处置。请重新加载归档。</p>'
     }finally{submit.disabled=false}
   }
   q('#trReset').onclick=()=>{
     const note=w.note
     Object.assign(w,blank(t),{note})
     q('#trNumber').value=''
     q('#trClear').click()
     pick()
     decide()
     change()
     toast('已清空本条判断，保留交接文字')
   }
   pick()
   decide()
   feedback()
 }
 async function exportNotes(){
   const out=['# 回归分诊交接稿','课堂实测归档，文字自评。独立运行，结论只适用于各自的计划。']
   const saved=cases.map(t=>({...get(t)}))
   try{
     for(const [i,t] of cases.entries()){
       const w=saved[i]
       out.push('## '+number(t)+' · '+t.title)
       if(!used(w)){out.push('未处理');continue}
       const [log]=await source(t)
       out.push(triageMarks(t,w).pass?'已核对':'草稿，尚未核对通过',t.goal,
        t.project?project(t).repo+' @ '+t.commit:t.fixture,'    '+t.command)
       if(w.line){
         const raw=log[w.line-t.log.start]
         if(!raw?.trim())throw Error()
         out.push(t.log.path+' L'+w.line+' · SHA-256 '+t.log.digest,'    '+raw)
       }
       const g=find(w.group)
       if(g)await source(g)
       out.push(t.number.label+'　'+(w.value||'未填'),(action(w.action)?.label||'未选择处置')+(g?' · 关联 '+number(g)+' '+g.title:''),'### 我的交接说明',
         w.note.trim()?w.note.trim().split('\n').map(s=>'    '+s).join('\n'):'尚未填写')
     }
     download(out.join('\n\n')+'\n','回归分诊交接稿.md')
   }catch{toast('记录不完整或版本已变化，未导出。请恢复归档后重试。')}
 }
 return {page}
}
