// The portfolio is independent from course, simulation and weekly assessment credit.
export const freshCore=()=>({last:null,work:{}})
const record=()=>({draft:'',defense:'',checks:[],days:[],pins:[],answer:null})
const valid=(v,limit)=>Number.isInteger(v)&&v>=0&&v<limit
const tidy=(v,limit)=>typeof v==='string'?v.slice(0,limit):''
const setOf=(a,n)=>Array.isArray(a)?[...new Set(a.filter(v=>valid(v,n)))]:[]
const samePin=(a,b)=>a.day===b.day&&a.line===b.line&&a.digest===b.digest
const union=(a,b)=>[...new Set([...a,...b])]
const toggle=(a,b)=>a.includes(b)?a.filter(x=>x!==b):[...a,b]
const $=s=>document.querySelector(s)
const btn=(key,txt,cls='more',attrs='')=>`<button class="${cls}" data-core="${key}" ${attrs}>${txt}</button>`
export function readCore(units,base,incoming){
 if(!incoming||typeof incoming!=='object')return
 if(!base.last&&valid(incoming.last?.unit,units.length)&&valid(incoming.last.day,5)){
   base.last={unit:incoming.last.unit,day:incoming.last.day}
 }
 for(const [index,u] of units.entries()){
   const data=incoming.work?.[index]
   if(!data||typeof data!=='object')continue
   const x=base.work[index]??=record()
   x.draft||=tidy(data.draft,18000)
   x.defense||=tidy(data.defense,2000)
   x.days=union(x.days,setOf(data.days,5))
   x.checks=union(x.checks,setOf(data.checks,u.criteria.length))
   if(valid(data.answer,3)&&x.answer===null)x.answer=data.answer
   if(!Array.isArray(data.pins))continue
   for(const p of data.pins){
     if(x.pins.length>=10)break
     if(!valid(p?.day,5))continue
     const s=u.days[p.day].source
     if(s&&p.digest===s.digest&&Number.isInteger(p.line)&&p.line>=s.start&&p.line<=s.end&&
       !x.pins.some(a=>samePin(a,p)))x.pins.push({day:p.day,line:p.line,digest:p.digest})
   }
 }
}
export async function verifyExcerpt(p,s,request){
 if(!p||p.commit!==s.commit)throw Error('版本已变化')
 const key=s.path===null?p.logKey:p.files.find(f=>f.path===s.path)?.key
 if(!key)throw Error('无法定位源文件')
 return verifyTextRange(key,s,request)
}
export async function verifyTextRange(key,s,request){
 const body=(await request(key)).replace(/\r\n?/g,'\n')
 const bytes=new TextEncoder().encode(body)
 const hash=await crypto.subtle.digest('SHA-256',bytes)
 const digest=Array.from(new Uint8Array(hash),b=>b.toString(16).padStart(2,'0')).join('')
 if(digest!==s.digest)throw Error('文件内容与审核版本不同')
 const lines=body.split('\n').slice(s.start-1,s.end)
 if(!lines.some(line=>line.trim())||lines.length!==s.end-s.start+1)throw Error('证据行不完整')
 return lines
}
export function makeCore({db,state,items,esc,ic,pad,link,heading,bar,active,save,toast,download,text}){
 const units=db.core,library=new Map(items.map(x=>[x.id,x]))
 const at=n=>units[n]
 const get=n=>state.core.work[n]||record()
 const edit=n=>state.core.work[n]??=record()
 const progress=()=>units.filter((_,i)=>done(i)).length
 const filled=n=>get(n).draft.trim()&&get(n).draft.trim()!==at(n).template.trim()
 function goals(n){
   const w=get(n)
   return [[w.days.length===5,'做完五步'],[!!filled(n),'改写模板'],[w.pins.length>0,'引用原文'],
     [w.checks.length===3,'完成自评'],[w.answer===at(n).quiz.answer,'答对自测'],[!!w.defense.trim(),'回答追问']]
 }
 const done=n=>goals(n).every(([pass])=>pass)
 const route=(n,i)=>'core/'+(n+1)+'/'+(i+1)
 // Explicit step links still open that step for review. Only resume links skip completed work.
 function target(unit){
   const last=state.core.last,start=last?.unit===unit?last.day:0,w=get(unit)
   if(done(unit))return {unit,day:start}
   for(let offset=0;offset<5;offset++){
     const day=(start+offset)%5
     if(!w.days.includes(day))return {unit,day}
   }
   return {unit,day:4,finish:true}
 }
 function started(unit){
   const w=get(unit)
   return !done(unit)&&!!(w.days.length||filled(unit)||w.pins.length||w.checks.length||w.answer!==null||w.defense.trim())
 }
 const landing=r=>route(r.unit,r.day)+(r.finish?'/finish':'')
 const caption=r=>'第 '+(r.unit+1)+' 件作品 · '+(r.finish?'去收尾':'步骤 '+(r.day+1)+'/5')
 function resume(){
   const last=state.core.last
   if(last&&started(last.unit))return target(last.unit)
   const pending=units.findIndex((_,j)=>started(j))
   if(pending>=0)return target(pending)
   if(!last||!done(last.unit))return target(last?.unit??0)
   for(let j=1;j<units.length;j++){
     const unit=(last.unit+j)%units.length
     if(!done(unit))return target(unit)
   }
   return {...last,completed:true}
 }
 const title=(s)=>s.path?s.path.split('/').pop():library.get(s.project).log.split('/').pop()
 const project=s=>library.get(s.project)
 let n=0,i=0,focus=null
 function visited(){
   state.core.last={unit:n,day:i}
   save()
 }
 function hero(){
   if(!units.length)return null
   const r=resume(),w=get(r.unit)
   if(!started(r.unit))return null
   return {route:landing(r),label:'入门主线 · 第 '+(r.unit+1)+' 件作品',
     title:r.finish?'给小作品收尾':at(r.unit).days[r.day].title,
     sub:r.finish?'五步已做。请核对证据，完成自测、追问和自评。':'已做 '+w.days.length+' 步，接着做第 '+(r.day+1)+' 步。',
     cta:r.finish?'去收尾':'继续小作品',minutes:r.finish?null:30}
 }
 function point(){
   if(!units.length)return ''
   const r=resume(),go=!r.completed&&(state.core.last||started(r.unit))
   return link(go?landing(r):'core',(r.completed?'回顾入门作品集':go?'继续'+caption(r):'30 小时入门主线')+ic('ChevronRight',15),'more')
 }
 function intro(){
   const r=resume()
   return `<div class="coHero card"><div><small>每次约 30 分钟 · 共 60 次</small><h2>从读第一帧到面试答辩</h2>
   <p>每个主题做一件小作品。可以直接引用课程的实测记录，标清证据、推断与还不能确定的部分。只看归档也能完成。</p>
   <div class="row wrap">${link(landing(r),(r.completed?'回看最后一份':state.core.last||started(r.unit)?'继续'+caption(r):'开始第一件作品')+ic('ArrowRight',17),'primary')}
   ${btn('exportAll',ic('Download',16)+'导出作品集','sub')}</div></div>
   <aside><b>${progress()} <small>/ 12 件</small></b>${bar(progress(),12)}<small>个人自评，不计入项目通关</small></aside></div>`
 }
 function hub(){
   return heading('入门主线','12 件可导出的面试小作品。按主题挑选一部分材料，想深入时再打开完整日程。')+
   `<div class="coNav">${link('study','完整日程 '+ic('ArrowRight',15),'more')}${link('weeks','12 周完整作品 '+ic('ArrowRight',15),'more')}</div>`+
   intro()+`<section class="coCatalog">${units.map((u,j)=>{
     const w=get(j)
     return link(landing(target(j)),`<div class="titleline"><span>作品 ${pad(j+1)}</span>
        <small>${done(j)?'已自评 '+ic('CircleCheck',16):'已做 '+w.days.length+' / 5 步'}</small></div>
        <h2>${esc(u.title)}</h2><p>${esc(u.goal)}</p>
        <div class="coTicks">${u.days.map((_,l)=>'<i class="'+(w.days.includes(l)?'hit':'')+'"></i>').join('')}</div>`,'card coItem')
   }).join('')}</section>`
 }
 function resources(d){
   return `<div class="coResources">${d.ids.map(id=>{
     const x=library.get(id),kind=x.repo?'项目':x.lab?'练习':'课程'
     const href=(x.repo?'project':x.lab||'lesson')+'/'+id+'/core-'+(n+1)+'-'+(i+1)
     return link(href,ic(x.repo?'Blocks':x.lab?'SquareTerminal':'BookOpen',16)+kind+' · '+esc(x.title)+ic('ChevronRight',15))
   }).join('')}</div>`
 }
 function nav(){
   return at(n).days.map((d,j)=>link(route(n,j),`<small>${get(n).days.includes(j)?ic('CircleCheck',15)+' 已做':'第 '+(j+1)+' 步'}</small><b>${esc(d.title)}</b>`,i===j?'here':'')).join('')
 }
 const pinList=(u,w)=>w.pins.map((pin,j)=>{
   const s=u.days[pin.day].source
   return `<div>${link(route(n,pin.day)+'/L'+pin.line,esc(pinLabel(s,pin.line)),'more')}${btn('unpin:'+j,'移除','more')}</div>`
 }).join('')||'<p>到有实测记录的步骤，点击具体一行，给作品附上一条依据。</p>'
 const pinLabel=(s,line)=>s.project+' · '+title(s)+' · L'+line
 function markBoxes(){
   const w=get(n)
   return at(n).criteria.map((v,k)=>`<label><input type="checkbox" data-core-check="${k}" ${w.checks.includes(k)?'checked':''}>${esc(v)}</label>`).join('')
 }
 function checkup(){
   const u=at(n),w=get(n),a=w.answer,ok=a===u.quiz.answer
   return `<p>${esc(u.quiz.q)}</p><div class="coOptions">${u.quiz.options.map((s,j)=>btn('answer:'+j,
     '<b>'+String.fromCharCode(65+j)+'</b>'+esc(s),j===a?(ok?'right':'miss'):'')).join('')}</div>
     ${a===null?'':`<div class="feedback ${ok?'right':'bad'}"><b>${ok?'自测通过':'再检查一下依据'}</b><p>${esc(u.quiz.why)}</p></div>`}`
 }
 function checklist(){
   const list=goals(n)
   return `<div class="coChecks">${list.map(([on,label])=>'<span class="'+(on?'pass':'')+'">'+ic(on?'CircleCheck':'Circle',14)+label+'</span>').join('')}</div>
    <small>${done(n)?'已完成个人自评，可导出复盘。':'按自己的记录自评。系统只检查填写状态和单选答案。'}</small>`
 }
 function editor(){
   const u=at(n),w=get(n)
   return `<section class="card coBox" id="coEditor"><div class="titleline"><h2>我的小作品</h2>${btn('export',ic('Download',15)+'导出')}</div>
     <p>先写结论，再引用证据。注明使用课堂归档或独立推演，保留仍需复验的条件。</p>
     <textarea aria-label="我的小作品" maxlength="18000" rows="10" id="coDraft">${esc(w.draft||u.template)}</textarea>
     <small id="coSave">自动保存在这个浏览器。五步共用这份草稿。</small>
     <h3>证据摘录</h3><div id="coPins">${pinList(u,w)}</div>
     <h3>作品自评</h3><div class="coCriteria">${markBoxes()}</div>
     <h3>面试追问</h3><p>${esc(u.interview)}</p>
     <textarea aria-label="面试追问" id="coDefense" maxlength="2000" rows="4" placeholder="用自己的话回答。哪些是直接观察到的，哪些仍需验证？">${esc(w.defense)}</textarea>
     <div id="coChecklist">${checklist()}</div>
     <div class="row wrap">${btn('export',ic('Download',16)+'导出这份作品','primary')}${link('core','我的作品集','more')}</div>
   </section>`
 }
 function lesson(){
   const u=at(n),w=get(n),d=u.days[i],s=d.source
   const key=n+'.'+i,doneDay=w.days.includes(i)
   const forward=i<4?route(n,i+1):n<units.length-1?route(n+1,0):'core'
   return `<div class="coNav">${link('core',ic('ChevronLeft',16)+'入门主线','more')}<small>作品 ${pad(n+1)} / 12</small>
    ${link('weeks/'+(n+1),'进阶 · 第 '+(n+1)+' 周完整作品 '+ic('ArrowRight',15),'more')}</div>`+
    heading(u.title,u.goal)+`<div class="coSteps card" id="coSteps">${nav()}</div>
    <div class="coGrid"><div><section class="card coBox" id="coToday" data-co="${key}"><div class="titleline wrap"><small>第 ${i+1} 步　/　约 30 分钟</small>
    ${btn('write',ic('PenLine',15)+'去写作品')}</div>
    <h2>${esc(d.title)}</h2><p class="coTask">${esc(d.task)}</p>
    ${resources(d)}
    ${n===0&&i===4?`<div class="row wrap" id="coWorkshop">${link('workshop/fire/core-1-5','选学 · 写检查条件 '+ic('ArrowRight',15),'inline')}<small>试写一个只返回 0 或 1 的表达式，不计入主线时长。</small></div>`:''}
    ${s?`<section id="coSource" data-status="loading" aria-live="polite">正在核对文件和版本…</section>`:''}
    <div class="titleline wrap coFoot"><span id="coMark">${mark(doneDay)}</span>
    ${link(forward,(i<4?'下一步':n<11?'下一件作品':'查看作品集')+ic('ChevronRight',15),'more')}</div></section>
    <section class="card coBox"><h2>整件作品的收尾自测</h2><small>建议做完第 5 步再答。五步共用这道题。</small><div id="coQuiz">${checkup()}</div>
     <details><summary>完成后对照示范</summary><div class="coExample">${esc(u.example)}</div>
      <p><b>容易忽略的地方　</b>${esc(u.pitfall)}</p></details></section></div>
     ${editor()}</div>`
 }
 const mark=on=>btn('mark',on?ic('CircleCheck',15)+'此步已做 · 撤销':'我已完成这一步',on?'sub':'primary')
 function reveal(ln){
   if(!focus||!Number.isInteger(ln))return
   const source=$('#coSource')
   const b=source?.querySelector('[data-core="pin:'+ln+'"]')
   if(!b)return
   source.querySelectorAll('.coLit').forEach(row=>row.classList.remove('coLit'))
   b.classList.add('coLit')
   const box=source.querySelector('.coLines')
   box.scrollLeft=0
   box.scrollTop+=b.getBoundingClientRect().top-box.getBoundingClientRect().top-(box.clientHeight-b.offsetHeight)/2
   b.focus({preventScroll:true})
   b.scrollIntoView({block:'center',inline:'nearest'})
   setTimeout(()=>b.classList.remove('coLit'),2600)
 }
 document.addEventListener('click',e=>{
   const a=e.target.closest('#coPins a')
   if(!a||a.hash!==location.hash)return
   e.preventDefault()
   reveal(Number(a.hash.split('/L').pop()))
 })
 function paint(){
   const root=$('#coSource')
   if(!root||!focus)return
   const {s,rows}=focus,attached=get(n).pins,commit=project(s).commit
   const list=rows.map((line,k)=>{
     const ln=s.start+k,pinned=attached.some(p=>p.day===i&&p.line===ln&&p.digest===s.digest)
     return btn('pin:'+ln,`<span>${pinned?ic('Check',14):'+'}</span><b>${ln}</b><code>${esc(line)}</code>`,
       'coLine','aria-pressed="'+pinned+'" aria-label="'+(pinned?'取消引用':'引用')+'第 '+ln+' 行"'+(line.trim()?'':' disabled'))
   }).join('')
   const scroll=root.querySelector('.coLines')
   const position=scroll?[scroll.scrollTop,scroll.scrollLeft]:[0,0]
   const folded=scroll?scroll.classList.contains('coWrap'):window.innerWidth<=620
   root.innerHTML=`<div class="titleline wrap"><h3>${s.path?'已核对文件':'归档实测日志'}</h3><span class="pass">${ic('CircleCheck',15)}${commit.slice(0,10)}</span></div>
      <small>${esc(s.path||project(s).log)}　·　L${s.start}–${s.end}</small>
      <div class="coTools">${btn('wrap',folded?'保持单行':'自动折行','more')}</div>
      <div class="coLines ${folded?'coWrap':''}" tabindex="0" aria-label="可引用的原始记录">${list}</div>
      <small>点行号引用这一行，最多十条。导出时会再次核对固定版本的文件内容。</small>`
   root.dataset.status='ready'
   root.querySelector('.coLines').scrollTo(position[1],position[0])
 }
 async function load(){
   const root=$('#coSource')
   if(!root)return
   const s=at(n).days[i].source
   try{
     const rows=await verifyExcerpt(project(s),s,text)
     if(!root.isConnected)return
     focus={s,rows}
     paint()
     const line=location.hash.split('/')[4]
     if(line?.startsWith('L'))reveal(Number(line.slice(1)))
     if(line==='finish'&&i===4&&target(n).finish){
       const part=get(n).answer===at(n).quiz.answer?$('#coEditor'):$('#coQuiz').closest('.coBox')
       part.scrollIntoView({block:'start'})
       window.scrollBy(0,-70)
     }
   }catch{
     if(!root.isConnected)return
     root.dataset.status='error'
     root.textContent='原始文件或版本未通过核对，暂时不能引用。请刷新页面检查本地资料。'
   }
 }
 function refresh(){
   if(!$('#coEditor'))return
   const w=get(n)
   $('#coPins').innerHTML=pinList(at(n),w)
   $('#coChecklist').innerHTML=checklist()
   $('#coSteps').innerHTML=nav()
   $('#coMark').innerHTML=mark(w.days.includes(i))
   $('#coSave').textContent='已自动保存 · 五步共用这份草稿'
 }
 function page(arg){
   const k=Number(arg)-1
   if(!valid(k,units.length))return hub()
   n=k
   const day=Number(location.hash.split('/')[3])-1
   i=valid(day,5)?day:target(k).day
   visited()
   focus=null
   requestAnimationFrame(load)
   return lesson()
 }
 function back(){
   const tag=location.hash.split('/')[3]||''
   if(!tag.startsWith('core-')||$('#coBack'))return
   const [,unit,day]=tag.split('-'),u=Number(unit)-1,d=Number(day)-1
   if(!valid(u,units.length)||!valid(d,5))return
   if(!['#/workshop/fire/core-1-5','#/lesson/handshake/core-1-5'].includes(location.hash)&&!at(u).days[d].ids.includes(location.hash.split('/')[2]))return
   $('#main').insertAdjacentHTML('afterbegin',`<div id="coBack" class="coNav">${link(route(u,d),ic('ChevronLeft',16)+'回到小作品 '+pad(u+1),'more')}<span>${esc(at(u).days[d].title)}</span></div>`)
 }
 async function output(all){
   const list=all?units.map((u,index)=>index).filter(j=>filled(j)||get(j).defense.trim()||get(j).pins.length):[n]
   if(!list.length){toast('先写一份草稿，或引用一条原始记录');return}
   const path=location.hash
   const docs=['# 芯验学堂 · 入门作品','以下为个人练习。附录摘自课程固定版本，不能据此认定已在本人电脑完成复跑。']
   try{
     const cache=new Map()
     for(const j of list){
       const u=at(j),w=structuredClone(get(j))
       docs.push('## '+pad(j+1)+'  '+u.title,'目标　'+u.goal,w.draft||'尚未填写',
         '### 自评',u.criteria.map((c,l)=>'- ['+(w.checks.includes(l)?'x':' ')+'] '+c).join('\n'),
         '### 面试追问',u.interview,w.defense||'尚未回答','### 证据摘录')
       if(!w.pins.length)docs.push('尚未引用材料。')
       for(const p of w.pins){
         const s=u.days[p.day].source
         if(p.digest!==s.digest||p.line<s.start||p.line>s.end)throw Error()
         const key=s.digest+':'+s.start+':'+s.end
         if(!cache.has(key))cache.set(key,await verifyExcerpt(project(s),s,text))
         const line=cache.get(key)[p.line-s.start]
         if(!line?.trim())throw Error()
         docs.push('- '+project(s).title+' · '+(s.path?'项目文件':'课堂归档')+' · '+(s.path||project(s).log)+' L'+p.line+
           '\n  - 固定提交 '+s.commit+'\n  - 上游 '+project(s).repo+'\n\n      '+line)
       }
     }
     if(location.hash===path)download(docs.join('\n\n'),'入门作品'+(all?'集':pad(n+1))+'.md')
   }catch{toast('有摘录无法核实，未导出。请检查原文或移除该条引用。')}
 }
 document.addEventListener('click',e=>{
   const b=e.target.closest('[data-core]')
   if(!b)return
   const [action,v]=b.dataset.core.split(':'),j=Number(v)
   if(action==='export'||action==='exportAll')return output(action==='exportAll')
   if(action==='wrap'){
     const folded=$('.coLines').classList.toggle('coWrap')
     b.textContent=folded?'保持单行':'自动折行'
     return
   }
   if(action==='write'){
     $('#coEditor').scrollIntoView({block:'start'})
     $('#coDraft').focus({preventScroll:true});return
   }
   const w=edit(n)
   if(action==='answer'&&valid(j,3)){
     w.answer=j
     $('#coQuiz').innerHTML=checkup()
   }
   if(action==='mark')w.days=toggle(w.days,i)
   if(action==='unpin'&&valid(j,w.pins.length))w.pins.splice(j,1)
   if(action==='pin'){
     if(!focus||!focus.rows[j-focus.s.start]?.trim())return
     const pin={day:i,line:j,digest:focus.s.digest}
     const found=w.pins.findIndex(x=>samePin(x,pin))
     if(found>=0)w.pins.splice(found,1)
     else if(w.pins.length<10){w.pins.push(pin);toast('已加入作品的证据摘录')}
     else{toast('最多保留十条，请先移除一条摘录');return}
   }
   if(action==='pin'||action==='unpin')paint()
   refresh();active()
 })
 document.addEventListener('input',e=>{
   if(e.target.id!=='coDraft'&&e.target.id!=='coDefense')return
   edit(n)[e.target.id==='coDraft'?'draft':'defense']=e.target.value
   $('#coSave').textContent='已自动保存 · 五步共用这份草稿'
   $('#coChecklist').innerHTML=checklist()
   active()
 })
 document.addEventListener('change',e=>{
   const j=Number(e.target.dataset.coreCheck)
   if(!valid(j,3))return
   const w=edit(n)
   w.checks=toggle(w.checks,j)
   refresh();active()
 })
 return {page,point,hero,back,merge:data=>readCore(units,state.core,data)}
}
