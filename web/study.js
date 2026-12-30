import {calendar,defaults,mergeStudy,met,mistakes,newStudy,reading,recallQueue,remember,syllabus,validPrefs,weekday} from './syllabus.js'

const names=['一','二','三','四','五','六','日']
const stamp=s=>s.slice(5).replace('-','/')+' 周'+names[weekday(s)]
const $=s=>document.querySelector(s)
const btn=(cmd,label,cls='more',extra='')=>`<button class="${cls}" data-study="${cmd}" ${extra}>${label}</button>`
const sum=list=>list.reduce((n,t)=>n+t.min,0)
export function makeStudy({db,state,core,lessons,projects,exercises,esc,ic,pad,heading,link,active,download,toast,view,weekComplete,today,duration,bar}){
 const rows=syllabus(db,lessons,projects,exercises)
 const items=[...lessons,...projects],byId=new Map(items.map(x=>[x.id,x]))
 const quizIds=[...byId.keys()]
 const traffic=byId.get('traffic').commit
 const work=n=>weekComplete(db.weeks[n],n)
 const details=x=>(x.lab?x.lab:x.repo?'project':'lesson')+'/'+x.id
 const plan=()=>state.study.prefs||defaults(db.xsim)
 const complete=u=>!!met(u,state,plan(),work,traffic)
 const visible=u=>!u.run||plan().live
 const queue=()=>recallQueue(state,[...items,...exercises])
 const nowDue=()=>queue().filter(q=>q.date<=today())
 const schedule=()=>calendar(today(),plan(),rows,complete,state.study,queue())
 const keyOf=u=>u.route.includes('/')?u.route+'/study-'+u.key:u.route
 let baseline,selected='',draft=null,opened='',result=null,choice=null
 function reset(){
   state.study={...newStudy(),...state.study}
   if(!validPrefs(state.study.prefs))state.study.prefs=null
   baseline=new Set(rows.filter(complete).map(u=>u.key))
 }
 reset()
 function merge(incoming){
   mergeStudy(state,incoming,rows,quizIds,today())
   // A merged backup may also contain an older copy of the original-quiz flag.
   for(const id of quizIds){
     const base=state.study.memory[id]?.misses?.base
     if(base?.pending)state.wrong[id]=(base.choice??0)+1
     else if(base)delete state.wrong[id]
   }
   reset()
 }
 function track(){
   if(!state.study.prefs)return
   const old=baseline
   baseline=new Set()
   for(const u of rows){
     if(!complete(u))continue
     baseline.add(u.key)
     if(!old.has(u.key)&&visible(u))state.study.credits[u.key]??=today()
   }
   queueMicrotask(decorate)
 }
 function last(){
   const n=state.study.lastWork
   return n===null?'':link('weeks/'+(n+1),'第 '+(n+1)+' 周作品 · '+(work(n)?'已自评':'继续写')+ic('ChevronRight',15),'more')
 }
 function hero(){
   if(!state.study.prefs)return null
   const {sessions,spent}=schedule(),s=sessions[0]
   const next=s.date!==today()?s:sessions[1]
   if(s.date!==today()||!s.minutes){
     const upcoming=next?.pairs[0]?.x||next?.slots[0]
     return {route:'study',label:spent?'今天已做约 '+spent+' 分钟':'我的日程',
       title:s.date!==today()?'今天是休息日':upcoming?'今天的任务已完成':'当前安排已完成',
       sub:upcoming?(next.pairs.length?'预计复习':'下个新任务')+' · '+stamp(next.date)+'　'+upcoming.title:'可以回顾作品，或调整学习计划。',
       cta:upcoming?'查看日程':'回顾计划'}
   }
   const q=s.pairs[0]
   if(q)return {route:'study/review/'+q.x.id,minutes:3,cta:q.pending?'继续订正':'开始复习',
     label:q.pending?'今日订正':'间隔复习',title:q.pending?'再试一次这道题':'还记得这里的判断吗？',
     sub:q.x.title+(q.pending?'':' · '+(task(q).variant?'换题回忆':'原题回忆')+'，不重复计课时')}
   const u=s.slots[0]
   return {route:keyOf(u),minutes:u.min,cta:spent?'继续学习':'开始学习',
     label:'今日下一步 · '+(u.sim&&!plan().live?'预读':u.type),title:u.title,sub:format(u)}
 }
 function ribbon(){
   const enabled=state.study.prefs,wait=nowDue().length
   const cal=enabled?schedule():null,s=cal?.sessions[0]
   const saved=s?.date===today()&&cal.used.length?'日程已做 '+cal.used.length+' 项'+(cal.used.some(u=>u.first)?' · 找错记录已保存':''):'已完成当前安排'
   const msg=!s?'按空闲时间拆分 12 周任务，随时从上次进度继续。':
      (s.date===today()?'今天':stamp(s.date))+' · '+(s.minutes?'剩余 '+(s.slots.length+s.pairs.length)+' 项，共约 '+s.minutes+' 分钟':saved)
   return `<section class="stBanner card"><div class="stSign">${ic('CalendarDays',21)}</div>
    <div><b>${enabled?'我的日程':'每天学多久？'}</b><p>${esc(msg)}</p></div>
    <div class="row wrap">${core.point()}${last()}${wait?link('study/review','复习 '+wait+' 项','more'):''}
    ${link('study',(enabled?'看计划':'定个计划')+ic('ArrowRight',15),'more')}</div></section>`
 }
 function reviewLink(){
   const memory=Object.values(state.study.memory).map(mistakes)
   return `<div class="stHint">${ic('Clock',18)}<span>今天可复习 ${nowDue().length} 项。换场景待订正 ${memory.filter(m=>m.variant?.pending).length} 题。已订正 ${memory.flatMap(Object.values).filter(m=>!m.pending).length} 题（含原题）。</span>${link('study/review','去复习 '+ic('ArrowRight',15),'more')}</div>`
 }
 function shell(section){
   return heading('每日计划','把 12 周当作 12 个学习主题。每次做完一个小任务，没学完的部分随下次安排继续。')+
    '<div class="tabs stTabs">'+[['','我的日程'],['review','间隔复习 · '+nowDue().length],['outline','12 个主题'],['core','入门作品']].map(([k,v])=>link(k==='core'?'core':'study'+(k?'/'+k:''),v,k===(section||'')?'active':'')).join('')+'</div>'
 }
 function prefs(){
   const p=draft||plan(),on=state.study.prefs
   const preview=calendar(today(),p,rows,u=>met(u,state,p,work,traffic),state.study,queue())
   const remaining=preview.visible.length-preview.done.length
   const days=preview.sessions.filter(s=>s.minutes).length
   const chosen=(v,cmd,txt)=>btn(cmd,txt,'stChoice',`aria-pressed="${!!v}"`)
   return `<section class="card stPlan" id="studyStart">
    <div class="titleline"><h2>${on?'调整节奏':'每次能留出多长时间？'}</h2>${on?btn('cancel','取消'):ic('CalendarDays',23)}</div>
    <fieldset><legend>每个学习日的预算</legend><div class="stChoices">${[15,30,45,60,90].map(m=>chosen(m===p.minutes,'budget:'+m,m+' 分钟')).join('')}</div></fieldset>
    <fieldset><legend>通常哪几天有空？</legend><div class="stChoices stDays">${names.map((n,i)=>chosen(p.days.includes(i),'day:'+i,'周'+n)).join('')}</div></fieldset>
    <fieldset><legend>实验条件</legend><div class="stChoices">${chosen(!p.live,'mode:read','读源码与实测日志')}${chosen(p.live,'mode:live','加入本机复跑')}</div></fieldset>
    <p>${p.live?(db.xsim?'已检测到 XSim。部分项目还需要 WSL 和独立工具链，编译等待时间另计。':'此环境未检测到 XSim。可以先读实测记录，待工具可用时再加入复跑。'):'保留动手预测与实测日志，暂缓项目复跑。需要仿真的编程题可自记已读，切回复跑时仍需实测。'}</p>
    <div class="stEstimate"><b>完整计划还剩 ${remaining} 步 · <span style="white-space:nowrap">约 ${days} 个学习日</span></b>
      <p>按每周 ${p.days.length} 天估算，未计后续复习和仿真等待。想先做一件作品？${link('core','入门主线共 30 小时','more')}</p></div>
    <div class="stFoot"><b>每周约 ${duration(p.minutes*p.days.length)}</b>
    <div class="row wrap">${on?btn('pause','暂停计划'):''}${btn('enable',(on?'保存调整':'启用计划')+ic('ArrowRight',16),'primary')}</div></div></section>`
 }
 const marked=u=>state.study.marks[u.key]
 function personal(u){
   if(!state.study.prefs||!reading(u,plan())||complete(u)&&!marked(u))return ''
   return btn('mark:'+u.key,marked(u)?'撤销自记':u.sim?'自记已读':'我已完成','sub')
 }
 function format(u){
   if(u.sim&&!plan().live)return '阅读实测代码与示例，写出你会如何检查结果。保留问题，等工具可用后再复跑。'
   return u.what
 }
 function step(u,i,done=false){
   return `<div class="stRow${done?' stDone':''}" data-step="${u.key}"><span class="stNum">${done?ic('Check',16):pad(i+1)}</span>
    <div><small>主题 ${pad(u.topic)}　/　${u.sim&&!plan().live?'预读':u.type}　·　${u.min} 分钟${marked(u)&&reading(u,plan())?'　·　个人自记':''}</small>
    ${link(keyOf(u),esc(u.title)+ic('ChevronRight',16),'stTitle')}
    <p>${u.context?esc(u.context)+' · ':''}${esc(format(u))}</p></div>
    <div class="stActions">${personal(u)}${!done?link(keyOf(u),i===0?'开始'+ic('ArrowRight',15):'打开',i===0?'primary':'more'):''}</div></div>`
 }
 function subject(topic,all){
   const list=all.filter(u=>u.topic===topic)
   const done=list.filter(complete).length
   return `<div class="stProgress"><small>主题 ${pad(topic)}　·　${done} / ${list.length} 步</small>
     <h2>${esc(db.study[topic-1].title)}</h2>${bar(done,list.length)}<p>${esc(db.study[topic-1].goal)}</p></div>`
 }
 function summary(s){
   const topic=s.sessions[0].slots[0]?.topic||s.visible.find(u=>!complete(u))?.topic||12
   const wait=projects.filter(x=>state.ran[x.id]!==x.commit)
   return `<aside class="stAside"><section class="card stPlan">${subject(topic,s.visible)}
   <div class="stInfo"><span>已完成 <b>${s.done.length} / ${s.visible.length} 步</b></span>
    <span>预计还需 <b>${duration(s.left)}</b></span>
    <span>按当前安排 <b>约 ${s.left?s.sessions.length:0} 个学习日</b></span></div>
   <small>按任务估时计算，不统计网页停留时间。后续复习、仿真等待和返工会改变日程。</small>
   ${link('study/outline','查看全部主题 '+ic('ChevronRight',15),'more')}</section>
   <section class="card stPlan"><h3>复跑与通关</h3><p>项目需要固定版本在本机重跑成功，且答对自测。个人自记只影响日程。</p>
    <details><summary>${wait.length} 个项目待本机复跑</summary>${wait.map(x=>link('project/'+x.id,esc(x.title),'more')).join('')}</details>
    ${last()}</section></aside>`
 }
 function agenda(){
   const s=schedule(),p=plan()
   if(draft||!state.study.prefs)return `<div class="stGrid">${prefs()}<aside class="stAside"><section class="card stPlan"><small>从这里开始</small>
     <h2>${esc(s.sessions.flatMap(v=>v.slots)[0]?.title||'回看已学内容')}</h2>
     <p>第一次接触验证，也可以先做 12 件入门小作品。每件只选少量课程和证据。</p>
    ${core.point()}
    <p>先读当天的目标，再打开对应的课程、项目文件或实验。第二天开始，答对的自测会分次出现。</p>
     ${link('study/outline','先看完整路线 '+ic('ArrowRight',15),'more')}</section><section class="card stPlan"><h3>跟着自己的节奏走</h3>
     <p>日程只保存在当前浏览器。随时调整天数，暂停几天不会累加任务。换电脑前可以在学习记录中导出备份。</p>${last()}</section></aside></div>`
   const at=Math.max(0,s.sessions.findIndex(d=>d.date===selected))
   const a=s.sessions[at],offset=Math.floor(at/5)*5
   const slots=a.slots,pairs=a.pairs
   return `<div class="stGrid"><div id="studyStart">
    <section class="card stPlan"><div class="titleline wrap"><h2>每次 ${p.minutes} 分钟 · 每周 ${p.days.length} 天</h2>
    <div class="row">${btn('edit',ic('Settings',15)+'调整节奏')}${btn('export',ic('Download',15)+'导出日程')}</div></div>
    <div class="stCalendar">${s.sessions.slice(offset,offset+5).map((d,i)=>btn('date:'+d.date,
      '<span>'+(today()===d.date?'今天':stamp(d.date))+'</span><b>'+(d.minutes?d.minutes+' 分钟':'已完成')+'</b>',
      'stDate','aria-pressed="'+(at===i+offset)+'"')).join('')}</div>
    <div class="titleline"><small>${a.date}　·　${p.live?'含本机复跑':'读源码与实测日志'}</small><div class="row">
    ${offset?btn('date:'+s.sessions[offset-1].date,'前五天'):''}${at?btn('date:'+s.sessions[0].date,'回到最近'):''}${s.sessions[offset+5]?btn('date:'+s.sessions[offset+5].date,'后五天'):''}</div></div>
    </section>
    <section class="card stPlan stAgenda"><div class="titleline wrap"><h2>${a.date===today()?'今天':stamp(a.date)}的任务</h2><span class="pass">${a.taken?'已做约 '+a.taken+' 分钟　':''}待做 ${a.minutes} 分钟</span></div>
    ${!at&&a.date!==today()?'<p>今天是休息日。可以提前学习，进度会自动保留。</p>':''}
    ${!at&&a.taken&&a.minutes?'<p>提前做完的任务也计入今天的用时。剩余任务会按可用时间重新安排。</p>':''}
    ${pairs.map(q=>link('study/review/'+q.x.id,ic('Clock',17)+'<b>'+(q.pending?'订正':'回忆')+'</b> '+esc(q.x.title)+' · 3 分钟 '+(q.repairs?' · 订正后同时完成自测 ':'')+ic('ArrowRight',15),'stReviewLine')).join('')}
    ${slots.map((u,i)=>step(u,i)).join('')||(!pairs.length?'<p class="stEmpty">'+(s.left?'本次可以收工了。下一步已排到下个学习日。':'当前模式下的日程已完成。可以回顾错题，或补做本机实验。')+'</p>':'')}
    </section>
    ${s.used.length?'<details class="card stPlan"><summary>今天做完的 '+s.used.length+' 步</summary>'+s.used.map((u,i)=>step(u,i,true)).join('')+'</details>':''}
    </div>${summary(s)}</div>`
 }
 function outline(){
   const list=rows.filter(visible)
   return `<section class="stOutline" id="studyOutline"><p>每个主题对应一份周作品。展开任意主题，查看具体动作，或撤销自己标记的阅读步骤。</p>
     ${db.study.map((x,i)=>{
       const group=list.filter(u=>u.topic===i+1),todo=group.filter(u=>!complete(u))
       return `<details class="card stPlan" data-unit="${i+1}"><summary><span>${pad(i+1)}　${esc(x.title)}</span>
         <small>剩余 ${duration(sum(todo))}　·　已做 ${group.length-todo.length} / ${group.length} 步</small></summary>
         <p>${esc(x.goal)}</p>${group.map((u,j)=>step(u,j,complete(u))).join('')}</details>`
     }).join('')}</section>`
 }
 function paired(m){
   const {base,variant}=mistakes(m)
   return base?.pending&&variant?.pending
 }
 function task(q){
   const {x,pending,m}=q
   const override=choice?.id===x.id&&paired(m)?choice.variant:null
   const variant=!!db.revisit[x.id]&&(override??(pending?!!m?.variant:m?.stage%2===1))
   return {quiz:variant?db.revisit[x.id]:x.quiz,variant}
 }
 function prompt(q){
   const {quiz,variant}=task(q),id=q.x.id
   const rotation=((q.m?.attempts||0)%quiz.options.length)
   const indices=quiz.options.map((_,i)=>(i+rotation)%quiz.options.length)
   const both=paired(q.m)&&db.revisit[id]
   return `<section class="card stPlan stPrompt" data-recall="${id}">
     ${both?`<p>原题和换场景题都待订正。同一天合计记 3 分钟。</p>
       <div class="row wrap">${['原题','换场景题'].map((label,i)=>btn('switch:'+id+':'+i,label,variant===!!i?'primary':'sub','aria-pressed="'+(variant===!!i)+'"')).join('')}</div>`:''}
     <small>${variant?'换个场景':'原题回忆'}　·　${esc(q.x.title)}</small>
     <h2>${esc(quiz.q)}</h2>
     <div class="stAnswers">${indices.map((k,i)=>btn('answer:'+id+':'+k,'<b>'+String.fromCharCode(65+i)+'</b>'+esc(quiz.options[k]),'stOption')).join('')}</div>
     ${link(details(q.x)+'/recall','回到原文 '+ic('ChevronRight',15),'more')}</section>`
 }
 function feedback(){
   const {x,correct,pick,quiz,variant}=result
   const m=state.study.memory[x.id]
   const other=correct&&m.pending?(m.variant?'换场景题':'原题'):''
   return `<section class="card stPlan stFeedback" data-correct="${correct}"><small>${variant?'换个场景':'原题回忆'}　·　${esc(x.title)}</small>
     <h2>${other?'这题答对了，'+other+'还需订正':correct?(m.due?'已答对，下次复习 '+m.due:'已完成四次间隔复习'):'这一步还需要订正'}</h2>
     <p>你的选择　${esc(quiz.options[pick])}</p>${correct?'':'<p>正确选择　'+esc(quiz.options[quiz.answer])+'</p>'}
     <p>${esc(quiz.why)}</p>
     <div class="row wrap">${btn('next',other?'订正'+other:correct?'下一项':'再做一次','primary')}${link(details(x)+'/recall','查看原文','more')}</div></section>`
 }
 function history(){
   const history=items.flatMap(x=>Object.entries(mistakes(state.study.memory[x.id])).map(([key,m])=>({x,key,m})))
     .sort((a,b)=>(b.m.lastMiss||'').localeCompare(a.m.lastMiss||''))
   const errors=items.reduce((sum,x)=>sum+(state.study.memory[x.id]?.errors||0),0)
   return `<section class="card stPlan" id="stHistory"><h2>错因回看 · ${history.length} 题</h2>
    <p>累计错答 ${errors} 次。原题和换场景题分别保留最近一次错答和订正时间。旧版记录只显示当时保存的内容。</p>
    ${history.map(({x,key,m})=>{
      const variant=key==='variant'&&db.revisit[x.id],quiz=variant||x.quiz
      return `<details data-miss="${x.id}-${key}"><summary>${esc(x.title)}　<small>${variant?'换场景题':'原题'} · ${m.pending?'待订正':(m.fixed||'已')+' 订正'}</small></summary>
       <p>${m.lastMiss||''}　${esc(quiz.q)}</p><p>当时选了　${esc(quiz.options[m.choice]||'未记录')}</p>
       <p>核对　${esc(quiz.options[quiz.answer])}。${esc(quiz.why)}</p>${link(details(x),'回到原文','more')}</details>`
    }).join('')}</section>`
 }
 function reviews(){
   const list=queue(),day=today()
   const current=list.filter(q=>q.date<=day)
   const future=list.filter(q=>q.date>day)
   const q=current.find(q=>q.x.id===opened&&!q.x.lab)||current.find(q=>!q.x.lab)
   const count=Object.values(state.study.memory).filter(m=>m.stage===5).length
   const line=({x,m,date,pending})=>{
     const label=paired(m)?'待订正 2 题':pending?'待订正':date>day?date:'已到期'
     const action=x.lab||date>day?link(details(x),x.lab?'去实验':'看原文','more'):btn('pick:'+x.id,'回忆')
     return `<div class="stLine"><small>${label}</small><b>${esc(x.title)}</b>${action}</div>`
   }
   return `<div class="stGrid" id="studyReview"><div>${result?feedback():q?prompt(q):
     `<section class="card stPlan"><h2>${current.length?'回到实验台完成订正':'今天没有待答的复习题'}</h2>
      <p>${future.length?'下一次复习从 '+future[0].date+' 开始。':'先在课程或项目中完成一次自测，从明天起再回想。'}</p>
      ${link('study','回到日程 '+ic('ArrowRight',15),'more')}</section>`}
     ${current.length?`<section class="card stPlan"><h2>现在可以做 · ${current.length}</h2>${current.map(line).join('')}</section>`:''}
     ${history()}</div>
     <aside class="stAside"><section class="card stPlan"><h2>回忆的节奏</h2>
      <div class="stIntervals">${[1,3,7,14].map(v=>'<span>+'+v+' 天</span>').join('')}</div>
      <p>答对后依次间隔 1、3、7、14 天再做。每天最多推进一轮，答错后从订正重来。时间紧时先做日程里的两题。</p>
      <p>实验错题回原台处理。这里的回忆题不会代替本机仿真。</p><small>完成全部四轮　${count} 题</small></section>
      <section class="card stPlan"><h3>接下来 · ${future.length} 题</h3>
       ${future.map(line).join('')||'<p>还没有预定复习。</p>'}</section></aside></div>`
 }
 function body(tab){
   return shell(tab)+(tab==='review'?reviews():tab==='outline'?outline():agenda())
 }
 function page(tab){
   selected='';result=null;choice=null;draft=null;opened=location.hash.split('/')[3]||''
   return body(tab)
 }
 function render(focus){
   const main=$('#main')
   const unit=$('.stOutline details[open]')
   const group=focus?.closest('details[data-unit]')?.dataset.unit||unit?.dataset.unit
   const before=focus?.getBoundingClientRect().top
   const old=[...document.querySelectorAll('#main details[open]')].map(d=>d.dataset.unit)
   main.innerHTML=body(location.hash.split('/')[2])
   if(group)for(const d of document.querySelectorAll('.stOutline details'))d.open=old.includes(d.dataset.unit)
   if(focus){
     const target=[...main.querySelectorAll('[data-study]')].find(b=>b.dataset.study===focus.dataset.study)
     if(target){
       window.scrollBy(0,target.getBoundingClientRect().top-before)
       target.focus({preventScroll:true})
     }
   }
 }
 function file(u){
   const s=$('#selectFile')
   if(s&&u.file!==undefined&&s.selectedIndex!==u.file){
     s.value=String(u.file)
     s.dispatchEvent(new Event('change',{bubbles:true}))
   }
 }
 function locate(u){
   file(u)
   if(u.log){$('[data-action=log]')?.click();return}
   const sections=[...document.querySelectorAll('.article > h2')]
   const el=({source:$('#selectFile'),quiz:$('#quiz'),work:document.querySelectorAll('#workSteps li')[u.step-1]||$('#work'),run:$('[data-action=run]'),
     exercise:sections.find(e=>e.textContent==='动手练习'),section:sections[u.section]})[u.anchor]
   if(el)el.scrollIntoView({block:u.anchor==='work'?'start':'center'})
 }
 function accepts(route,tag){
   return !!state.study.prefs&&typeof tag==='string'&&tag.startsWith('study-')&&
     rows.some(u=>u.route===route&&tag==='study-'+u.key&&visible(u))
 }
 function decorate(){
   const old=$('#studyDock')
   if(!state.study.prefs){old?.remove();return}
   const [,section,id,tag]=location.hash.split('/')
   if(tag==='peek'||tag?.startsWith('week-')||tag?.startsWith('core-')||tag?.startsWith('plan-')||tag?.startsWith('from-')){old?.remove();return}
   const route=id?section+'/'+id:section
   const choices=rows.filter(u=>u.route===route&&visible(u))
   const pin=choices.find(u=>tag==='study-'+u.key)
   const u=pin||choices.find(u=>!complete(u))||choices.at(-1)
   if(!u){old?.remove();return}
   const done=complete(u)
   const next=choices.slice(choices.indexOf(u)+1).find(v=>!complete(v))
   const html=`<section id="studyDock" class="stDock" data-key="${u.key}">
     <div><small>主题 ${pad(u.topic)}　·　${u.type}　·　${u.min} 分钟${done?'　✓ 此步已完成':''}</small>
     <p>${esc(format(u))}</p></div>
     <div class="row wrap">${u.anchor?btn('locate:'+u.key,u.log?'打开日志':'定位本步'):''}
       ${personal(u)}${done&&next?link(keyOf(next),'下一步','sub'):''}${link('study','回到日程','more')}</div></section>`
   if(old)old.outerHTML=html
   else $('#main').insertAdjacentHTML('afterbegin',html)
   if(pin&&!old)file(u)
 }
 function output(){
   const p=plan(),s=schedule(),url=location.origin+location.pathname+'#/'
   const file=s.sessions.slice(0,10).map(d=>{
     const cards=d.pairs.map(q=>'- [ ] 复习 · ['+q.x.title+']('+url+'study/review/'+q.x.id+') · 3 分钟')
     const tasks=d.slots.map(u=>'- [ ] '+u.type+' · ['+u.title+']('+url+keyOf(u)+') · '+u.min+' 分钟\n  - '+format(u))
     return ['## '+d.date+'　'+stamp(d.date)+'　'+d.minutes+' 分钟',...cards,...tasks].join('\n')
   })
   download(['# 芯验学堂 · 近期日程',today()+' 导出　'+p.minutes+' 分钟 × 每周 '+p.days.length+' 天　'+(p.live?'含本机复跑':'读源码与实测日志'),
     '链接需要本地课程服务。导出最多十个学习日，复习按实际答题更新。个人自记不会授予实验或项目通关。',...file].join('\n\n'),'学习日程-'+today()+'.md')
 }
 document.addEventListener('click',e=>{
   const b=e.target.closest('[data-study]')
   if(!b)return
   const [action,value,a]=b.dataset.study.split(':')
   const row=rows.find(u=>u.key===value)
   if(action==='locate')return locate(row)
   if(action==='export')return output()
   if(action==='mark'){
     if(!row||!state.study.prefs||!reading(row,plan()))return
     const marks=state.study.marks
     if(marks[value]){delete marks[value];delete state.study.credits[value]}
     else marks[value]=today()
     active()
     if($('#studyDock')){decorate();return}
     selected=''
     render(b);return
   }
   if(['edit','budget','day','mode'].includes(action)){
     draft??={...plan(),days:[...plan().days]}
     if(action==='budget')draft.minutes=Number(value)
     if(action==='mode')draft.live=value==='live'
     if(action==='day'){
       if(draft.days.includes(Number(value))){
         if(draft.days.length===1){toast('请至少选择一个学习日');return}
         draft.days=draft.days.filter(i=>i!==Number(value))
       }else draft.days.push(Number(value))
       draft.days.sort()
     }
     render(b);return
   }
   if(action==='date')selected=value
   if(action==='cancel')draft=null
   if(action==='enable'||action==='pause'){
     state.study.prefs=action==='pause'?null:draft||plan()
     draft=null;selected=''
     reset();active()
     toast(state.study.prefs?'日程已保存':'计划已暂停，已有记录会保留')
   }
   if(action==='answer'){
     const q=nowDue().find(q=>q.x.id===value&&!q.x.lab)
     if(!q)return render()
     const {x}=q,{quiz,variant}=task(q),pick=Number(a)
     const correct=pick===quiz.answer
     remember(state,x.id,correct,pick,today(),variant,true)
     if(!variant){
       if(correct){
         // The three review minutes were already charged by remember().
         if(!state.done[x.id])for(const u of rows){
           if(u.quiz===x.id||u.lesson===x.id)baseline.add(u.key)
         }
         state.done[x.id]=true;delete state.wrong[x.id]
       }
       else state.wrong[x.id]=pick+1
     }
     result={x,quiz,correct,pick,variant};opened=x.id
     active();view()
   }
   if(action==='switch'){
     choice={id:value,variant:a==='1'}
     opened=value;result=null
   }
   if(action==='next'||action==='pick'){
     opened=value||(result&&state.study.memory[result.x.id]?.pending?result.x.id:'')
     choice=null
     result=null
   }
   render()
   if(['next','pick','answer','switch'].includes(action))$('#studyReview').scrollIntoView({block:'start'})
 })
 return {reset,merge,track,page,ribbon,reviewLink,decorate,hero,accepts}
}
