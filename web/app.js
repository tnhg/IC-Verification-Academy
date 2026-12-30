import {createStimulus,validPlan} from './stimulus.js'
import {catalog} from './catalog.js'
import {makeSearch} from './search.js'
import {projectOrigin} from './projectOrigin.js'
import {makeReader,matching,hasTrack} from './reader.js'
import {makePlans} from './plans.js'
import {makeCore,freshCore} from './core.js'
import {makeStudy} from './study.js'
import {newStudy,remember} from './syllabus.js'
import {firstPage,firstDraft,firstNext} from './first.js'
import {trafficWidget} from './traffic.js'
import {tttWidget} from './ttt.js'
import {holdWidget} from './hold.js'
import {seedView} from './seeds.js'
import {mutationPanel} from './mutations.js'
import {axisWidget} from './axis.js'
import {gpioWidget} from './gpio.js'
import {configWidget} from './config.js'
import {timerWidget} from './apbtimer.js'
import {sequenceWidget} from './seqflow.js'
import {arbiterWidget} from './arbiter.js'
import {dividerWidget} from './divider.js'
import {reportWidget} from './report.js'
import {makeBins,validBins} from './bins.js'
import {makeAssembly} from './assembly.js'
import {bankMap} from './bankMap.js'
import {aluProbe} from './aluProbe.js'
import {bridgeWidget} from './bridge.js'
import {identityWidget} from './identity.js'
import {modelEvidence,witnessWidget} from './witness.js'
import {cdcReview} from './cdcReview.js'
import {selectionWidget} from './selection.js'
import {wordScope} from './wordScope.js'
import {scrubWidget} from './scrub.js'
import {branchCase} from './branchCase.js'
import {firReview} from './firReview.js'
import {firButtonWidget} from './firButton.js'
import {fir4Widget} from './fir4.js'
import {spiByte} from './spiByte.js'
import {predScope} from './predScope.js'
import {bashScope} from './bashScope.js'
import {edgeScope} from './edgeScope.js'
import {apbsramWidget} from './apbsram.js'
import {firFixedWidget} from './firfixed.js'
import {misoWidget} from './miso.js'
import {spislaveWidget} from './spislave.js'
import {necWidget} from './nec.js'
import {apbi2sWidget} from './apbi2s.js'
import {secdedWidget} from './secded.js'
import {vgaWidget} from './vga.js'
import {pulseWin} from './pulseWin.js'
import {bankStudy} from './bankStudy.js'
import {banksWidget} from './banks.js'
import {memuvmWidget} from './memuvm.js'
import {mesiWidget} from './mesi.js'
import {cdcbusWidget} from './cdcbus.js'
import {creditWidget} from './credit.js'
import {apbscoreWidget} from './apbscore.js'
import {vendingWidget} from './vending.js'
import {cachewbWidget} from './cachewb.js'
import {manchesterWidget} from './manchester.js'
import {uartvoteWidget} from './uartvote.js'
import {irqWidget} from './irq.js'
import {factoryDesk} from './factoryDesk.js'
import {objectMap} from './objectMap.js'
import {flagBridgeWidget} from './flagbridge.js'
import {handlePass,handleFeedback} from './handlePass.js'
import {vseqWidget} from './vseq.js'
import {fieldWidget} from './field.js'
import {barrierWidget} from './barrier.js'
import {tapWidget} from './tap.js'
import {packWidget} from './pack.js'
import {lockWidget} from './lock.js'
import {byteWidget} from './byte.js'
import {drainWidget} from './drain.js'
import {factoryWidget} from './factory.js'
import {tlmWidget} from './tlm.js'
import {syncfifoWidget} from './syncfifo.js'
import {lineageWidget} from './lineage.js'
import {makeProperties} from './properties.js'
import {ticketWidget,ticketShelf,locateTicket} from './tickets.js'
import {powerWidget} from './power.js'
import {rleWidget} from './rle.js'
import {routerWidget} from './router2.js'
import {eventWidget} from './event.js'
import {randomWidget} from './random.js'
import {makeConstraints} from './constraints.js'
import {makeScorecode} from './scorecode.js'
import {makeMethods} from './methods.js'
import {makeWorkshop} from './workshop.js'
import {retireWidget} from './retire.js'
import {ramWidget} from './ram.js'
import {createRuns} from './runs.js'
import {numericWidget} from './numeric.js'
import {createBench} from './bench.js'
import icons from './icons.js'
import {graph} from './map.js'
import {chip,art} from './art.js'
import {wavePage,edgeWidget,waveAction,validEdge} from './wave.js'

const $=s=>document.querySelector(s)
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const ic=(name,size=19)=>'<svg class="ic" width="'+size+'" height="'+size+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+icons[name]+'</svg>'
const pad=i=>String(i).padStart(2,'0')
const sum=xs=>xs.reduce((s,x)=>s+x.minutes,0)
const duration=n=>n<60?n+' 分钟':Math.floor(n/60)+' 小时'+(n%60?' '+n%60+' 分钟':'')
const pct=(a,b)=>Math.round(a*100/(b||1))
const bar=(a,b)=>'<div class="track"><div style="width:'+pct(a,b)+'%"></div></div>'
const iconButton=(action,name,label)=>'<button class="icon" data-action="'+action+'" aria-label="'+label+'" title="'+label+'">'+ic(name)+'</button>'
const link=(path,label,style='')=>'<a class="'+style+'" href="#/'+path+'">'+label+'</a>'
const groupTitle=(title,action='')=>'<div class="groupTitle"><h2>'+title+'</h2>'+action+'</div>'
const button=(act,label,style='sub')=>'<button data-action="'+act+'" class="'+style+'">'+label+'</button>'
const get=async path=>{const res=await fetch(path);if(!res.ok)throw Error('无法加载资料 '+res.status);return res.json()}
const text=async k=>{
 const path='/api/text/'+k
 try{return (await get(path)).text}
 catch(error){
   if(!(error instanceof TypeError))throw error
   await new Promise(resolve=>setTimeout(resolve,250))
   return (await get(path)).text
 }
}
const db=await catalog
const chapters=[...db.chapters,{title:'UVM 源码精读',subtitle:'从环境搭建到寄存器模型',lessons:db.source},...(db.jobs.lessons?[db.jobs]:[])]
const groups=['SquareActivity','Braces','Blocks','BookOpen','BriefcaseBusiness']
const projects=db.projects.sort((a,b)=>rank(a)-rank(b))
function rank(x){let i=['traffic','pwm','ram','vga','vending','syncfifo','cachewb','secded','seqdet','rr','uart','uartvote','manchester','nec','spi-master','spislave','divider','wishbone','i2c','memuvm','banks','uvm-alu','ttt','axigpio','apbtimer','apbscore','apbsram','apbi2s','credit','router2','rle','power','axiswide','nmea','cordic','lfsr','systolic','fir4','rv32i','uvm-bridge','uvm-async','uvm-spi'].indexOf(x.id);return i<0?100:i}
const lessons=chapters.flatMap((ch,i)=>ch.lessons.map(l=>Object.assign(l,{chapter:i})))
const labTitles={practice:'代码预测',workshop:'检查器工坊',stimulus:'激励设计',constraints:'约束练习',methods:'UVM 编程',scorecode:'记分板实训',assertions:'SVA 找错',properties:'SVA 编程',bins:'功能覆盖',reorder:'乱序计分板'}
const exercises=Object.entries({practice:db.exercises,workshop:db.workshop,stimulus:db.stimulus,constraints:db.constraints||[],methods:db.methods,scorecode:db.scorecode,assertions:db.assertions||[],properties:db.properties||[],bins:db.bins||[],reorder:db.reorder||[]}).flatMap(([lab,rows])=>
 rows.map(x=>({...x,lab,subtitle:x.summary||x.question||x.task,question:x.question||x.summary||x.task,code:x.property||x.file||''})))
const items=[...lessons,...projects],reviewItems=[...items,...exercises],find=id=>items.find(x=>x.id===id)
const toItem=x=>(x.lab?x.lab+'/':x.repo?'project/':'lesson/')+x.id
const nav=[['home','LayoutDashboard','学习总览'],['path','Route','学习路线'],['study','CalendarDays','每日计划'],['projects','Blocks','项目实战'],['wave','SquareActivity','波形实验室'],['practice','SquareTerminal','SV 实验台'],['runs','ChartNoAxesColumn','回归与覆盖'],['weeks','CalendarDays','12 周任务'], ['source','BookOpen','UVM 源码'],['jobs','BriefcaseBusiness','岗位训练'],['terms','BookType','术语词典'],['review','NotebookPen','错题与笔记']]
const navName=k=>nav.find(a=>a[0]===k)?.[2]
const key='ic-academy.v1'
const fresh=()=>({projectRetries:{},edgeDraft:null,assembly:{},triage:{},plans:{},core:freshCore(),study:newStudy(),first:null,ruleDrafts:{},ticketDrafts:{},propDrafts:{},binDrafts:{},done:{},ran:{},batches:{},drafts:{},judged:{},drives:{},measured:{},methodDrafts:{},methodRuns:{},scoreDrafts:{},scoreRuns:{},analysis:{},diagnosed:{},predict:{},works:{},checks:{},wrong:{},notes:{},saved:{},days:{},last:'edge',dark:false})
let state={...fresh(),...JSON.parse(localStorage.getItem(key)||'{}')}
const save=()=>localStorage.setItem(key,JSON.stringify(state))
const today=()=>new Date().toLocaleDateString('sv-SE')
const active=()=>{state.days[today()]=true;study.track();save()}
const finished=x=>x.lab?state.predict[x.id]:state.done[x.id]&&(!x.repo||state.ran[x.id]===x.commit)
const count=xs=>xs.filter(finished).length
let page,arg,current,filter='',search='',tab='',timeout,focusFile=0
const main=$('#main'),dialog=$('#dialog')
function toast(msg){$('#toast').textContent=msg;$('#toast').classList.add('on');clearTimeout(timeout);timeout=setTimeout(()=>$('#toast').classList.remove('on'),2300)}
function modal(html,wide=false){
 dialog.className=wide?'wide':''
 dialog.innerHTML='<div class="modal-close">'+iconButton('close','X','关闭')+'</div>'+html
 if(!dialog.open)dialog.showModal()
 dialog.scrollTop=0
}
const projectTrail=projectOrigin(db,(path,tag)=>study.accepts(path,tag))
const reader=makeReader({db,state,items,esc,ic,link,modal,save,scheduled:(route,tag)=>study.accepts(route,tag)})
const bench=createBench({db,state,esc,ic,link,button,heading:(...a)=>heading(...a),pad,text,modal,lines,view,active})
const workshop=makeWorkshop({db,state,esc,ic,link,button,heading:(...a)=>heading(...a),pad,modal,lines,active,download,view,tabs:bench.tabs})
const bins=makeBins({previewClosure:ids=>runs.previewClosure(ids),db,state,esc,ic,pad,heading:(...a)=>heading(...a),link,download,active,view,modal,lines,toast,tabs:bench.tabs})
const properties=makeProperties({db,state,esc,ic,pad,heading:(...a)=>heading(...a),link,download,active,view,modal,lines,toast,tabs:bench.tabs})
const constraints=makeConstraints({db,state,esc,ic,pad,heading:(...a)=>heading(...a),link,download,active,view,modal,lines,toast,tabs:bench.tabs})
const scorecode=makeScorecode({db,state,esc,ic,pad,heading:(...a)=>heading(...a),link,download,active,view,modal,toast,tabs:bench.tabs})
const methods=makeMethods({db,state,esc,ic,pad,heading:(...a)=>heading(...a),link,download,active,view,modal,toast,tabs:bench.tabs})
const stimulus=createStimulus({db,state,esc,ic,pad,heading:(...a)=>heading(...a),link,download,active,view,modal,toast,tabs:bench.tabs})
const runs=createRuns({db,state,projects,esc,ic,link,button,heading:(...a)=>heading(...a),pad,text,modal,lines,active,toast,download,get,refreshProgress})
const plans=makePlans({db,state,items:reviewItems,ic,esc,link,bar,pad,heading:(...a)=>heading(...a),toast,text,download,active})
const core=makeCore({db,state,items:reviewItems,esc,ic,pad,link,heading:(...a)=>heading(...a),bar,active,save,toast,download,text})
const assembly=makeAssembly({db,state,active,esc,ic,link,text,pad,download,toast})
const study=makeStudy({db,state,core,lessons,projects,exercises,esc,ic,pad,heading:(...a)=>heading(...a),link,active,download,toast,view,weekComplete,today,duration,bar})
function refreshProgress(){
 if(current?.repo&&$('#gate')){
   $('#gate').innerHTML=gate(current)+archiveAdvice(current)
   if(finished(current)){
     if($('#quiz .correct'))$('#quiz .feedback b').textContent='回答正确，已记录完成'
     $('#quiz [data-action=jumpRun]')?.remove()
     $('#runStatus [data-action=jumpQuiz]')?.remove()
   }
 }
 if(page==='home'&&$('.progress'))$('.progress').outerHTML=progress()
 for(const card of document.querySelectorAll('.projectCard')){
   const project=find(card.hash.split('/').pop())
   if(project)card.querySelector('.pass').lastChild.textContent=finished(project)?'已通关':'实测通过'
 }
}
window.addEventListener('storage',event=>{
 if(event.key!==key||!event.newValue)return
 Object.assign(state,fresh(),JSON.parse(localStorage.getItem(key)||'{}'))
 assembly.clean()
 study.reset()
 scorecode.sync()
 if(['study','home'].includes(page))render()
 else study.decorate()
 refreshProgress()
 runs.watch()
})
function view(){
 let section=page==='plans'?'jobs':page==='core'?'study':(labTitles[page]||page==='assemble')?'practice':page==='first'?'path':page==='map'?'source':page==='lesson'?(current?.chapter===3?'source':current?.chapter===4?'jobs':'path'):['project','debug'].includes(page)?'projects':page
 document.documentElement.classList.toggle('dark',state.dark)
 $('#side').innerHTML=link('home','<img src="/mark.svg" width="35" height="35" alt="">芯验学堂','brand')+
 '<nav>'+nav.map(([k,i,n],j)=>(j===0?'<small>学习空间</small>':k==='source'?'<small>知识与训练</small>':'')+link(k,ic(i,20)+n+(k==='review'&&Object.keys(state.wrong).length?'<b class="counter">'+Object.keys(state.wrong).length+'</b>':''),k===section?'selected':'')).join('')+'</nav>'+
 '<div class="bottom">'+button('help',ic('CircleHelp')+'使用指南','help')+button('storage','<span class="avatar">'+ic('GraduationCap',22)+'</span><span>本地学员<small>管理学习记录</small></span>'+ic('Settings',17),'profile')+'</div>'
 let title=page==='assemble'?'UVM 组装':page==='plans'?'测试计划实训':page==='core'?'入门主线':navName(section)||'学习总览'
 document.title=(page==='core'?'入门主线':page==='first'?'第一次找错':current?.title||title)+' · 芯验学堂'
 $('#header').innerHTML='<div class="crumb">'+iconButton('menu','Menu','打开菜单')+(current?link(section,title)+ic('ChevronRight',16)+'<b>'+esc(current.title)+'</b>':'<b>'+title+'</b>')+'</div><div class="toptools">'+button('search',ic('Search',17)+'<span>搜索课程、项目、术语</span><kbd>Ctrl K</kbd>','searchBtn')+iconButton('theme',state.dark?'Sun':'Moon',state.dark?'浅色模式':'深色模式')+'</div>'
}
function route(){
 reader.before()
 const prev=page
 ;[page,arg]=location.hash.slice(2).split('/')
 if(!page)page='home'
 current=['project','lesson'].includes(page)?find(arg):null
 if(current&&((page==='project')!==!!current.repo))current=null
 if(!navName(page)&&!current&&!['assemble','plans','core','first','debug','map','assertions','reorder','workshop','stimulus','constraints','properties','bins','methods','scorecode'].includes(page)){location.replace('#/home');return}
 if(prev!==page){filter='';search=''}
 tab='';focusFile=0;dialog.close()
 document.body.classList.remove('menu')
 if(current){
   if(!current.repo&&!reader.isAside(current))state.last=current.id
   active()
 }
 view();render();study.decorate();core.back();plans.backLink();weekReturn();assembly.back();lessonReturn();main.dataset.route=page+(arg?'/'+arg:'');window.scrollTo(0,0);reader.attach(current)
}
function render(){
 if(current){details(current);return}
 const pages={home,assemble:()=>bench.tabs('assemble')+assembly.page(arg),plans:()=>plans.page(arg),core:()=>core.page(arg),study:()=>study.page(arg),first:()=>firstPage(find('traffic'),{ic,text,esc,state,link,heading,active,download}),practice,workshop:()=>workshop.page(arg),stimulus:()=>stimulus.page(arg),constraints:()=>constraints.page(arg),properties:()=>properties.page(arg),bins:()=>bins.page(arg),methods:()=>methods.page(arg),scorecode:()=>scorecode.page(arg),runs:()=>runs.page(arg),assertions:()=>bench.page('assertions',arg),reorder:()=>bench.page('reorder',arg),weeks,debug:diagnose,map:architecture,path:road,projects:allProjects,wave:()=>wavePage(ic,db.xsim),review,terms,source:()=>special(3),jobs:()=>special(4)}
 main.innerHTML=pages[page]()
}
function progress(){
 const done=count(lessons),all=lessons.length,p=pct(done,all),days=Object.keys(state.days).length
 const percent=done&&done*100<all?'&lt;1':done<all&&p===100?'&gt;99':p
 return '<section class="progress card">'+groupTitle('学习进度',link('review/done','<span aria-label="已完成内容">'+ic('ChevronRight',18)+'</span>','more'))+
 '<div class="stats"><div class="dial" style="--done:'+(all?100*done/all:0)+'%"><div><strong>'+percent+'<small>%</small></strong><span>课程完成度</span></div></div>'+
 '<div class="numbers">'+[[done,all,'全站课时','blue'],[count(projects),projects.length,'实战通关','green'],[days,null,'学习天数','orange']].map(([v,t,n,c])=>'<div><i class="'+c+'"></i>'+n+'<b>'+v+(t?'<em> / '+t+'</em>':'<em> 天</em>')+'</b></div>').join('')+'</div></div>'+
 '<div class="progressfoot">'+ic('Bookmark',16)+'我的收藏 <strong>'+Object.keys(state.saved).length+'</strong>'+link('review/saved','查看收藏 '+ic('ChevronRight',14),'more')+'</div></section>'
}
function firstLink(){
 const t=find('traffic'),d=firstDraft(state.first,t.commit)
 if(d.solved)return link('first','我的找错记录','firstLink')
 return link('first',(state.first?'继续找错':'第一次找错')+ic('ArrowRight',15),'firstLink')
}
function firstHero(){
 const t=find('traffic'),d=firstDraft(state.first,t.commit)
 if(finished(t)||(!state.first&&!state.done.edge)||count(lessons)>1)return null
 const [route,cta]=firstNext(t,state)
 return d.solved?{route,cta,title:'完成交通灯实战',sub:'已完成找错练习。保留记录，继续自测和本机重跑。'}:
 {route:'first',cta:d.stage?'继续找错':'开始找错',title:'找出交通灯的第一处错误',sub:'先猜灯色，再对照记录。只用浏览器就能动手。',minutes:8}
}
function home(){
 const x=lessons.find(y=>!state.done[y.id])||lessons[0]
 const guide=study.hero()||core.hero()||firstHero()
 const starting=guide&&reader.resumeTask(guide.route)
 const recommended=[...projects.filter(p=>!finished(p)),...projects.filter(finished)].slice(0,3)
 return '<div class="lead"><section class="hero">'+chip()+'<div class="heroText">'+(guide?'<span class="eyebrow">'+ic(guide.label?'Clock':'FlaskConical',16)+esc(guide.label||'新手实战 · 交通灯')+'</span><h1>'+esc(guide.title)+'</h1><p>'+esc(guide.sub)+'</p><div class="row">'+link(starting,(starting===guide.route?guide.cta:'继续学习')+ic('ArrowRight',17),'primary')+(guide.minutes?'<span class="time">'+ic('Clock',15)+guide.minutes+' 分钟</span>':'')+'</div>':'<span class="eyebrow">'+ic('BookOpen',16)+'第 '+pad(x.chapter+1)+' 章 <span>·</span> '+esc(chapters[x.chapter].title)+'</span><h1>'+esc(x.title)+'</h1><p>'+esc(x.subtitle)+'</p><div class="row">'+link(toItem(x),(count(lessons)||Object.keys(state.days).length?'继续学习':'开始学习')+ic('ArrowRight',17),'primary')+'<span class="time">'+ic('Clock',15)+x.minutes+' 分钟</span></div>')+'</div></section>'+progress()+'</div>'+
 reader.resume(guide?.route||toItem(x))+study.ribbon()+'<section class="overview">'+groupTitle('学习路线','<div class="fcUnder">'+firstLink()+link('path','完整路线 '+ic('ArrowRight',15),'more')+'</div>')+'<div class="journey card">'+chapters.map((c,i)=>{
 let n=count(c.lessons)
 return link('path/'+(i+1),'<div class="pathicon tone'+i+'">'+ic(groups[i],23)+'</div><div><small>阶段 '+pad(i+1)+'</small><h3>'+esc(c.title)+'</h3><span>'+n+' / '+c.lessons.length+' 课时</span></div>','stage')}).join('')+'</div></section>'+
 '<section class="overview">'+groupTitle('推荐实战',link('projects','全部项目 '+ic('ArrowRight',15),'more'))+'<div class="deck">'+recommended.map(card).join('')+'</div></section>'
}
function card(x){
 let kind={'spi-master':0,'uvm-alu':1,'uvm-async':2,'uvm-bridge':3,'wishbone':3,uart:0,i2c:2,lfsr:1,pwm:0,systolic:3,ram:1,rv32i:2,rr:0,divider:3,seqdet:2,axigpio:1,axiswide:2,traffic:3,ttt:1,nmea:2,apbtimer:0,router2:2,rle:1,power:0,syncfifo:2,uartvote:1,manchester:0,cachewb:3,vending:1,apbscore:2,credit:1,cdcbus:3,mesi:0,memuvm:1,banks:1,vga:0,secded:1,apbi2s:2,nec:0,spislave:2,apbsram:1,fir4:3}[x.id]??2
 return link(toItem(x),'<div class="cover">'+art(kind,x.id)+'<span>'+esc(x.level)+'</span></div><div class="info"><div class="badges">'+x.tags.slice(0,2).map(s=>'<span>'+esc(s)+'</span>').join('')+'</div><h3>'+esc(x.title)+'</h3><p>'+esc(x.subtitle)+'</p><div class="meta"><span>'+ic('Clock',15)+x.minutes+' 分钟</span><span class="pass">'+ic('CircleCheck',15)+(finished(x)?'已通关':'实测通过')+'</span></div></div>','card projectCard')
}
const heading=(title,sub)=>'<div class="heading"><h1>'+esc(title)+'</h1><p>'+esc(sub)+'</p></div>'
function binRoute(){
 const steps=[['sv-sample','采样','bin-gate'],['sv-iff','分箱与排除','bin-space'],['sv-at-least','重复命中','bin-twice'],['sv-cross-plan','定向补测','bin-waits']]
 return '<section id="binRoute" class="card"><div class="titleline"><b>会写 SV，想学功能覆盖</b>'+link('lesson/sv-funnel','先看一次完整写入 '+ic('ArrowRight',14),'more')+'</div><div class="bnRouteSteps">'+steps.map(([course,label,id],i)=>{
  const x=find(course)
  return '<div>'+link('lesson/'+course,'<small>'+pad(i+1)+' · '+x.minutes+' 分钟课程</small><strong>'+label+'</strong>')+
    link('bins/'+id,(state.predict[id]?ic('CircleCheck',15):ic('Play',14))+(i===0?'APB':i===3?'桥接器':'FIFO')+' 实验','more')+'</div>'
 }).join('')+'</div></section>'
}
function road(){
 const index=Number(arg||1)-1
 return heading('学习路线',chapters.length+' 个阶段 · '+lessons.length+' 节课 · 预计 '+duration(sum(lessons))+'，可按自己的节奏穿插项目练习。')+
 '<div class="fcIntro">'+firstLink()+'<span>8 分钟 · 在交通灯项目里练习预测、比对和记录</span></div>'+
 chapters.map((c,i)=>'<details class="card chapter" '+(index===i?'open':'')+'><summary><span class="pathicon tone'+i+'">'+ic(groups[i],22)+'</span><div><small>阶段 '+pad(i+1)+'</small><h2>'+esc(c.title)+'</h2></div><div class="chProgress"><span>'+count(c.lessons)+' / '+c.lessons.length+' 课时</span>'+bar(count(c.lessons),c.lessons.length)+'</div>'+ic('ChevronDown')+'</summary><div class="lessonList">'+c.lessons.map(row).join('')+'</div></details>').join('')+binRoute()
}
function row(x,i=0){
 return link(x.retryRoute||toItem(x)+(x.noteRoute?'/note':''),'<span class="number '+(finished(x)?'pass':'')+'">'+(finished(x)?ic('CircleCheck'):pad(i+1))+'</span><div><h3>'+esc(x.title)+'</h3><p>'+esc(x.subtitle)+'</p></div><span class="time">'+(x.minutes?x.minutes+' 分钟':labTitles[x.lab]||'SV 实验')+'</span>'+ic('ChevronRight',16),'lessonrow')
}
let step=0,mapId=null
function architecture(){
 const data=db.architecture
 if(!data?.nodes)return heading('UVM 结构图','暂时无法读取项目源码。')
 const id=mapId||data.trace[step].node
 const node=data.nodes.find(n=>n.id===id)
 requestAnimationFrame(()=>{if($('#mapFrame')&&$('#mapFrame .node.chosen')?.dataset.action==='node:'+node.id)loadCode(node.key,node.path,node.line,node.end)})
 return heading('一笔数据怎样通过 UVM 环境','点击节点查看代码，或按顺序追踪一笔异步 FIFO 读写。箭头表示激励、接口采样和事务传递。写入与读出使用独立的时钟。')+
 '<section class="card mapcard"><div class="titleline">'+link('source',ic('ChevronLeft',16)+'UVM 源码','more')+link('project/'+data.project,'打开异步 FIFO 实战 '+ic('ArrowUpRight',16),'more')+'</div>'+
 '<div id="mapFrame">'+graph(data,step,id,esc)+'</div></section>'
}
function mapAction(k,s){
 const obj=db.architecture
 if(k==='node'){step=-1;mapId=s}
 else {mapId=null;step=k==='mapBack'?Math.max(0,step-1):(step+1)%obj.trace.length}
 const scroll=$('.mapwrap').scrollLeft
 render()
 const panel=$('.mapwrap')
 panel.scrollLeft=scroll
 const box=panel.getBoundingClientRect(),el=$('.node.chosen').getBoundingClientRect()
 if(el.left<box.left||el.right>box.right)panel.scrollLeft+=(el.left+el.right-box.left-box.right)/2
 active()
}
function special(i){
 let c=chapters[i]
 if(!c)return heading('岗位训练','正在准备课程')
 return heading(c.title,i===3?'基于 Accellera UVM 2020.3.1 源码。项目仿真使用各自标注的版本，请留意版本差异。':c.subtitle)+
 (i===4?link('plans',ic('ClipboardCheck',19)+'测试计划实训 · 从验收约定到关闭评审 '+ic('ArrowRight',16),'mapentry'):'')+
 (i===3?link('map',ic('Workflow',19)+'交互式 UVM 结构图 · 跟踪一次 FIFO 读写 '+ic('ArrowRight',16),'mapentry')+'<div class="tabs">'+['全部','环境与配置','激励与响应','分析与比对','寄存器模型','报告与收尾'].map((x,j)=>button('topic:'+j,x,(Number(tab||0)===j?'active':''))).join('')+'</div>':'')+
 '<div class="card lessonList">'+c.lessons.map((x,j)=>!Number(tab)||Number(tab)===(j<10||x.id.startsWith('uvm-config-')||x.id.startsWith('uvm-fac-')?1:j<16||x.id.startsWith('uvm-vseq-')||x.id.startsWith('uvm-seq-')||x.id.startsWith('uvm-lock-')||x.id.startsWith('uvm-rnd-')||x.id.startsWith('uvm-event-')||x.id.startsWith('uvm-bar-')?2:j<21||x.id.startsWith('uvm-analysis-')||x.id.startsWith('uvm-object-')||x.id.startsWith('uvm-tap-')||x.id.startsWith('uvm-pack-')||x.id.startsWith('uvm-field-')||x.id.startsWith('uvm-tlm-')?3:x.id.startsWith('uvm-ral-')||x.id.startsWith('uvm-byte-')||x.id.startsWith('uvm-bash-')||x.id.startsWith('uvm-pred-')?4:5)?row(x,j):'').join('')+'</div>'
}
function allProjects(){
 const xs=projects.filter(x=>!filter||x.level===filter||x.tags.includes(filter)||x.tool.includes(filter))
 return heading('项目实战',projects.length+' 个项目 · 每个项目都附有本机实测日志、版本信息、源码和复现步骤。')+
 '<div class="tabs">'+link('plans',ic('ClipboardCheck',16)+' 测试计划','training')+link('debug',ic('Bug',16)+' 故障定位训练','train')+link('runs',ic('ListChecks',16)+' 批量回归','train')+['','入门','进阶','挑战','UVM','形式验证','CDC','MyHDL','SPI','AXI4-Lite','AXI4-Stream','cocotb','Icarus'].filter(t=>!t||projects.some(x=>x.level===t||x.tags.includes(t)||x.tool.includes(t))).map(t=>button('category:'+t,t||'全部项目',filter===t?'active':'')).join('')+'</div><div class="deck">'+xs.map(card).join('')+'</div>'
}
const outside=(url,label)=>'<a href="'+esc(url)+'" target="_blank" rel="noopener noreferrer" class="more">'+esc(label)+ic('ExternalLink',15)+'</a>'
function propertyOrigin(x,c){
 const tag=location.hash.split('/')[3]||''
 const context=/^(?:core-\d+-\d+|plan-[a-z0-9-]+-\d+|study-[a-z0-9.-]+)$/.test(tag)?'/'+tag:''
 return !context&&c.lesson===x.id?'':'/from-'+(x.repo?'project':'lesson')+'-'+x.id+context
}
function details(x){
 const rich=reader.mapWords(x)
 const repo=!!x.repo, ch=chapters[x.chapter],order=ch?ch.lessons.indexOf(x)+1:0
 const next=(repo?projects:lessons)[(repo?projects:lessons).indexOf(x)+1]
 let origin=repo?'projects':x.chapter===3?'source':x.chapter===4?'jobs':'path/'+(x.chapter+1)
 let nextHref=next?toItem(next):repo?'projects':'home'
 let related=repo?lessons.filter(l=>l.project===x.id):[find(x.project)].filter(Boolean)
 main.innerHTML='<div class="reading"><div class="readMain"><section class="card article"><div class="titleline">'+link(origin,ic('ChevronLeft',16)+(repo?'项目实战':esc(ch.title)+' · 第 '+pad(order)+' 课'),'more')+iconButton('bookmark',state.saved[x.id]?'BookmarkCheck':'Bookmark',state.saved[x.id]?'取消收藏':'收藏')+'</div>'+
 '<h1 data-section="top">'+esc(x.title)+'</h1><p class="intro">'+esc(x.subtitle)+'</p><div class="metarow"><span class="time">'+ic('Clock',15)+x.minutes+' 分钟</span>'+(repo?'<span class="pass">'+ic('CircleCheck',15)+x.passed+' 项实测通过</span>':state.done[x.id]?'<span class="pass">'+ic('Check')+'已完成</span>':'')+'</div>'+reader.header(x)+'<hr>'+
 (x.id==='traffic'?'<div class="fcIntro">'+firstLink()+button('trafficSeek','跳到灯色回放 '+ic('ArrowDown',15),'more')+button('jumpQuiz','去自测','more')+'</div>':'')+
 (x.id==='spi-master'?button('goSpiByte','改一位，预测收到的字节 '+ic('ArrowDown',15),'sub'):'')+
 (repo?labIntro(x):'')+
 (x.body||x.steps).map((b,i)=>'<h2>'+(repo?'<span class="step">'+pad(i+1)+'</span>':'')+esc(b.title)+'</h2><p data-section="'+i+'">'+rich(i,b.text)+'</p>').join('')+
 (x.code?'<div class="snippet" data-section="code">'+button('copy',ic('Copy',16)+'复制','')+'<pre>'+rich('code',x.code)+'</pre></div>':'')+
 (x.file?'<h2 data-section="source">对照源码</h2><div id="sourceCode" class="sourceCode">读取中…</div>'+outside(x.url,'查看上游固定版本'):'')+
 (x.pitfall?'<div class="callout" data-section="trap"><b>'+ic('Lightbulb',18)+'容易踩的坑</b><p>'+esc(x.pitfall)+'</p></div>':'')+
 '<h2 data-section="work">动手练习</h2><p>'+esc(x.exercise||x.challenge)+'</p>'+
 (['objects','uvm-clone','uvm-object-copy','uvm-object-create','uvm-field-compare','job-field-review'].includes(x.id)?objectMap(db,{text,esc,ic,link},x.id):'')+
 (x.id==='sv-handle-pass'?handlePass(db.handlePass,{link,text,esc,modal}):'')+
 (['objects','sv-value-ref','uvm-analysis-alias'].includes(x.id)?link('lesson/sv-handle-pass','追踪类参数 · 对照两台模拟器 '+ic('ArrowRight',16),'inline'):'')+
 (['uvm-analysis','sv-handle-pass'].includes(x.id)?link('lesson/uvm-analysis-alias','追踪一次广播的两个订阅者 '+ic('ArrowRight',16),'inline'):'')+
 (['uvm-field-compare','job-field-review'].includes(x.id)?link('lesson/job-field-migrate','升级 UVM 后，时间戳复制了吗 '+ic('ArrowRight',16),'inline'):'')+
 (x.id==='job-field-migrate'?flagBridgeWidget(db.flagBridge,{text,ic,esc,lines,modal})+link('lesson/job-field-review','回看原始中断包的时间容差 '+ic('ArrowRight',16),'inline'):'')+
 (x.id==='uvm-factory'?factoryDesk(db,{text,esc,ic,link}):'')+
 (x.id==='edge'?edgeWidget(ic,true,state.edgeDraft)+edgeScope(db.edgeScope,state.edgeDraft,{text,link}):'')+numericWidget(x.id,projects,text,esc)+
 (['traffic','light-count','light-reset'].includes(x.id)?trafficWidget(find('traffic'),{ic,text,esc,replay:location.hash==='#/project/traffic/replay'}):'')+
 (['ttt','ttt-bits','ttt-monitor'].includes(x.id)?tttWidget(find('ttt'),{ic,text,esc}):'')+
 (['nmea','nmea-commit','nmea-hold'].includes(x.id)?holdWidget(find('nmea'),{ic,text,esc}):'')+
 (['nmea','job-seed-evidence'].includes(x.id)?seedView(find('nmea'),{text,esc}):'')+
 (['ttt','ttt-monitor','job-mutations'].includes(x.id)?mutationPanel(find('ttt'),{text,esc}):'')+
 (['axiswide','stream-bytes','stream-score','sv-slice'].includes(x.id)?axisWidget(find('axiswide'),{ic,text,esc}):'')+
 (['apbtimer','sv-funnel','sv-implication'].includes(x.id)?lineageWidget(find('apbtimer'),{text,esc,ic,link}):'')+
 (['apbtimer','timer-reload','timer-w1c'].includes(x.id)?timerWidget(find('apbtimer'),{text,esc,ic}):'')+
 (['axigpio','w1c-priority'].includes(x.id)?gpioWidget(find('axigpio'),{ic,text,esc}):'')+
 (['rr','rr-rotate'].includes(x.id)?arbiterWidget(find('rr'),{esc,ic,text,button}):'')+
 (['divider','div-steps'].includes(x.id)?dividerWidget(find('divider'),{esc,ic,text,button}):'')+
 (x.id==='job-ticket'?link('debug/uvm-alu','第一张缺陷单 · 核对 206 加 198 的结果 '+ic('ArrowRight',17),'inline')+link('debug/uvm-bridge','按练习查桥接器响应和失败时间 '+ic('ArrowRight',17),'inline'):'')+
 (['job-ticket','job-sva-review'].includes(x.id)?link('debug/router2','练习写路由器缺陷单 '+ic('ArrowRight',17),'inline'):'')+
 (['firstuvm-route','firstuvm-clock','uvm-driver','uvm-component','uvm-run-test'].includes(x.id)?assembleInvite():'')+
 (x.id==='uvm-async'?identityWidget(x,{text,esc,ic,link}):'')+
 (modelEvidence(x.id,{db,text,esc,link,ic}))+
 (['sv-full-witness','sv-env-filter','job-bound'].includes(x.id)?witnessWidget(find('syncfifo'),x.id,{text,ic,esc,link,db,state,download,active,toast}):'')+
 (['syncfifo','sv-full-witness','sv-env-filter'].includes(x.id)?link('lesson/job-bound','岗位实训 · 找到最短满写反例 '+ic('ArrowRight',15),'inline'):'')+
 (x.id==='sv-time-precision'?link('lesson/job-field-review','核对中断时间差 · 2 μs 边界 '+ic('ArrowRight',16),'inline'):'')+
 (x.id==='job-field-review'?link('lesson/sv-time-precision','复习时间单位、精度与取整 '+ic('ArrowRight',16),'inline'):'')+
 (x.id==='job-field-review'?irqWidget(db.irq,{text,ic,esc,lines,modal}):'')+
 (['sv-pulse-window','job-first-pixel'].includes(x.id)?pulseWin(db.pulseWin,x.id==='job-first-pixel',{text,link,ic,esc,modal}):'')+
 (x.id==='vga'?link('lesson/sv-pulse-window','行同步的两处差异 '+ic('ArrowRight',16),'inline')+link('lesson/job-first-pixel','启动第一格 · 四组编译对照 '+ic('ArrowRight',16),'inline'):'')+
 (x.id==='job-bank-study'?bankStudy(db.bankStudy,{text,ic,link,download}):'')+
 (x.id==='sv-bank-map'?bankMap(db.bankMap,{text,esc,ic,modal}):'')+
 (x.id==='job-alu-probe'?aluProbe(db,{esc,ic,link,text,download,active,state,toast}):'')+
 (['uvm-alu','job-ticket','job-reproducer','job-seed-evidence'].includes(x.id)?link('lesson/job-alu-probe','ALU 首差 · 同一个种子能复现同一笔吗？ '+ic('ArrowRight',16),'inline'):'')+
 (x.id==='job-cdc-tools'?cdcReview(find('cdcbus'),{text,ic,esc,state,db,download,active,toast}):'')+
 (x.id==='cdcbus'?link('lesson/job-cdc-tools','岗位实训 · 两种工具检出相同数量的故障，逐项结论呢？'+ic('ArrowRight',17),'inline'):'')+
 (x.id==='job-credit-selection'?selectionWidget(find('credit'),{text,ic,esc,state,db,download,active,toast}):'')+
 (x.id==='credit'?link('lesson/job-credit-selection','岗位实训 · 精简 19 份回归并审核两个异常 '+ic('ArrowRight',17),'inline'):'')+
 (['sv-bank-map','banks','banks-contend','banks-response'].includes(x.id)?link('lesson/job-bank-study','32 路实测 · 步长从 32 变到 33，哪种映射更快？ '+ic('ArrowRight',16),'inline'):'')+
 (['sv-word-start','sv-cast-order'].includes(x.id)?wordScope(db.exercises,x.id==='sv-cast-order',{text,esc,link}):'')+
 (x.id==='signed-load'?link('lesson/sv-cast-order','低字节移位前要先转换符号吗 '+ic('ArrowRight',16),'inline'):'')+
 (x.id==='secded-scrub'?scrubWidget(db.scrub,{ic,text,esc}):'')+
 (['secded','secded-flags'].includes(x.id)?link('lesson/secded-scrub','读后修复会覆盖新数据吗 '+ic('ArrowRight',16),'inline'):'')+
 (['uvm-pred-hook','uvm-pred-check','job-pred-review'].includes(x.id)?predScope(db.predScope,{text,ic,esc,link},x.id):'')+
 (['uvm-bash-flip','uvm-bash-mask','job-bash-review'].includes(x.id)?bashScope(db.bashScope,{text,ic,esc,link}):'')+
 (['apbi2s','apbi2s-irq','uvm-ral-hw-reset'].includes(x.id)?link('lesson/uvm-bash-flip','用 UVM 核对 IRQ_EN 的六个使能位 '+ic('ArrowRight',16),'inline'):'')+
 (x.id==='job-apbi2s-coverage'?branchCase(db.branchKey,find('apbi2s'),{link,esc,text}):'')+
 (['apbi2s','apbi2s-irq','job-coverage'].includes(x.id)?link('lesson/job-apbi2s-coverage','覆盖率评审 · 拆开第 314 行的四份实现 '+ic('ArrowRight',16),'inline'):'')+
 (['apbsram','apbsram-counts','uvm-ral-predictor'].includes(x.id)?link('lesson/uvm-pred-hook','用同一个外设观察 UVM 镜像 '+ic('ArrowRight',16),'inline'):'')+
 (x.id==='uvm-pred-check'?link('lesson/job-pred-review','交接实训 · 三份寄存器报错该派给谁 '+ic('ArrowRight',16),'inline'):'')+
 (['spi-master','spi-echo'].includes(x.id)?spiByte(db.spiByte,{text}):'')+
 (x.id==='spi-master'?link('lesson/spi-edge','从另一端观察 SPI 采样 '+ic('ArrowRight',16),'inline'):'')+
 (['sv-fir-floor','sv-fir-rails'].includes(x.id)?firFixedWidget(x,{text,ic,esc},db.exercises.find(e=>e.lesson===x.id)):'')+
 (['sv-miso-release','sv-miso-share'].includes(x.id)?misoWidget(x,{text,ic,esc},db.exercises.find(e=>e.lesson===x.id)):'')+
 (['spislave','spi-commit'].includes(x.id)?link('lesson/sv-miso-release','撤选后的 Z，监视器记对了吗 '+ic('ArrowRight',16),'inline'):'')+
 (x.id==='sv-miso-release'?link('lesson/sv-miso-share','检查同一条线上两个驱动源的交接 '+ic('ArrowRight',16),'inline'):'')+
 (x.id==='apbsram'?link('lesson/apbsram-counts','核算 200 个种子的启动、完成与复位 '+ic('ArrowRight',16),'inline')+link('lesson/apbsram-mutations','变异测试 · 追踪两份看起来一样的错值 '+ic('ArrowRight',16),'inline'):'')+
 (x.id==='job-fir-signoff'?firReview(db.exercises,{text,esc})+'<div class="row wrap">'+link('lesson/sv-fir-floor','复算负数右移','inline')+link('lesson/sv-fir-rails','复算两倍增益','inline')+'</div>':'')+
 (x.id==='fir4-button'?firButtonWidget(find('fir4'),{text,ic,esc}):'')+
 (hasTrack('fir4',x)?fir4Widget(find('fir4'),{text,ic,esc},x.id):'')+
 (hasTrack('apbsram',x)?apbsramWidget(find('apbsram'),{text},x.id):'')+
 (hasTrack('spislave',x)?spislaveWidget(find('spislave'),{text,ic,esc}):'')+
 (hasTrack('nec',x)?necWidget(find('nec'),{text,ic,esc}):'')+
 (hasTrack('apbi2s',x)?apbi2sWidget(find('apbi2s'),{ic,text,esc,modal,link},x.id==='apbi2s-irq'):'')+
 (['sv-word-start','sv-time-label'].includes(x.id)?link('project/apbi2s','追踪实际的 16 位 I²S 发送与欠载 '+ic('ArrowRight',16),'inline'):'')+
 (hasTrack('secded',x)?secdedWidget(find('secded'),{ic,text,esc}):'')+
 (hasTrack('vga',x)?vgaWidget(find('vga'),{text,ic,esc}):'')+
 (hasTrack('banks',x)?banksWidget(find('banks'),{text,ic,esc}):'')+
 (hasTrack('memuvm',x)?memuvmWidget(find('memuvm'),{text,ic,esc}):'')+
 (hasTrack('mesi',x)?mesiWidget(find('mesi'),{text,ic,esc}):'')+
 (hasTrack('cdcbus',x)?cdcbusWidget(find('cdcbus'),{text,ic,esc}):'')+
 (hasTrack('credit',x)?creditWidget(find('credit'),{text,ic,esc}):'')+
 (hasTrack('apbscore',x)?apbscoreWidget(find('apbscore'),{text,ic,esc}):'')+
 (hasTrack('vending',x)?vendingWidget(find('vending'),{text,ic,esc}):'')+
 (hasTrack('cachewb',x)?cachewbWidget(find('cachewb'),{text,ic,esc}):'')+
 (hasTrack('manchester',x)?manchesterWidget(find('manchester'),{text,ic,esc}):'')+
 (['uartvote','uart-bits','uart-noise','sv-parity-fold'].includes(x.id)?uartvoteWidget(find('uartvote'),{text,ic,esc}):'')+
 (['syncfifo','fifo-edge','fifo-wrap'].includes(x.id)?syncfifoWidget(find('syncfifo'),{text,esc,ic}):'')+
 (['power','power-count','power-fault'].includes(x.id)?powerWidget(find('power'),{text,esc,ic}):'')+
 (['rle','rle-count','rle-last'].includes(x.id)?rleWidget(find('rle'),{text,esc,ic}):'')+
 (['router2','router-slots','router-hold'].includes(x.id)?routerWidget(find('router2'),{text,esc,ic}):'')+
 (x.id==='coverage'?link('wave','去同步 FIFO 改第 7 拍 '+ic('ArrowRight',16),'inline')+link('practice/cross-bins','看 4 次手动采样 '+ic('ArrowRight',16),'inline'):'')+
 ((db.bins||[]).filter(c=>c.lesson===x.id||c.project===x.id||['job-bins-review','job-coverage'].includes(x.id)||
   (['coverage','sv-point-weight','sv-iff','ttt','fifo-edge'].includes(x.id)&&c.id==='bin-space')||
   (['sv-funnel','monitor','handshake','apbtimer'].includes(x.id)&&c.id==='bin-gate')||
   (['job-closure','job-plan'].includes(x.id)&&c.id==='bin-waits')).map(c=>link('bins/'+c.id,'功能覆盖 · '+esc(c.title)+' '+ic('ChartNoAxesColumn',17),'inline')).join(' '))+
 ((db.properties||[]).filter(c=>c.lesson===x.id||c.project===x.id||['job-assertions','job-sva-review'].includes(x.id)||
   (['sva','handshake','router-hold','job-ticket'].includes(x.id)&&c.id==='keep-word')||(x.id==='power-fault'&&c.id==='no-entry')||(x.id==='rle-last'&&c.id==='flush-run'))
   .map(c=>link('properties/'+c.id+propertyOrigin(x,c),'SVA 编程 · '+esc(c.title)+' '+ic('SquareTerminal',17),'inline')).join(' '))+
 ((db.constraints||[]).filter(c=>c.lesson===x.id||c.project===x.id||['job-constraints','job-random-review'].includes(x.id)||(x.id==='uvm-item'&&c.id==='byte-range')||(x.id==='uvm-rnd-guard'&&c.id==='fifo-legal')).map(c=>link('constraints/'+c.id,'约束练习 · '+esc(c.title)+' '+ic('SquareTerminal',17),'inline')).join(' '))+
 plans.related(x.id)+
 (db.scorecode.filter(c=>c.lesson===x.id||((c.project===x.id||x.id==='sv-queue-ends')&&c.id==='score-fire')||(['sv-due-cycle','job-score-review'].includes(x.id)&&c.id==='score-all')).map(c=>link('scorecode/'+c.id,'记分板实训 · '+esc(c.title)+' '+ic('SquareTerminal',17),'inline')).join(' '))+
 (db.methods.filter(c=>c.lesson===x.id||c.project===x.id||(x.id==='uvm-object-mismatch'&&c.id==='write-compare')||(['uvm-clone','sv-value-ref'].includes(x.id)&&c.id==='write-keep')||x.id==='job-review-method').map(c=>link('methods/'+c.id,'UVM 编程 · '+esc(c.title)+' '+ic('SquareTerminal',17),'inline')).join(' '))+
 (db.stimulus.filter(c=>c.lesson===x.id||c.project===x.id||['mutation','job-reproducer','stim-vectors'].includes(x.id)).map(c=>link('stimulus/'+c.id,'设计激励 · '+esc(c.title)+' '+ic('FlaskConical',17),'inline')).join(' '))+
 (db.workshop.filter(c=>c.lesson===x.id||c.project===x.id).map(c=>link('workshop/'+c.id+(c.id==='fire'&&location.hash==='#/lesson/handshake/core-1-5'?'/core-1-5':''),'写检查条件 · '+esc(c.title)+' '+ic('SquareTerminal',17),'inline')).join(' '))+
 (['ram','ram-ports'].includes(x.id)?ramWidget(find('ram'),{esc,ic,text}):'')+
 (['rv32i','retire-trace','signed-load'].includes(x.id)?retireWidget(find('rv32i'),{esc,ic,text,button}):'')+
 (['plan','coverage','job-closure','job-coverage','uvm-bridge','job-review'].includes(x.id)?link('runs/closure','进阶 · 桥接器 12 格补测 '+ic('ChartNoAxesColumn',17),'inline'):'')+
 (['uvm-alu','uvm-check-tail','uvm-ready-end','uvm-pre-abort','uvm-finish-status','job-signoff','job-verdict','job-regression','job-coverage'].includes(x.id)?link('runs/signoff','签核实训 · 核对六份 ALU 日志 '+ic('ClipboardCheck',16),'inline'):'')+
 (['job-regression','job-runbook','job-triage','job-ticket','job-reproducer','job-verdict','monitor','handshake'].includes(x.id)?link('runs/triage','回归分诊 · 七条日志怎样交接 '+ic('ListChecks',17),'inline'):'')+
 (['job-regression','job-runbook','job-triage','job-signoff','uvm-report','uvm-report-action','uvm-report-catcher','uvm-report-filter'].includes(x.id)?link('runs','创建一批本机回归 '+ic('ListChecks',17),'inline'):'')+
 (['sva','sva-timing','sva-reset','handshake','job-assertions','uvm-async','systolic'].includes(x.id)?link('assertions/'+({sva:'backpressure','sva-reset':'reset-guard',handshake:'backpressure',systolic:'backpressure'}[x.id]||'same-cycle'),'在采样图中找出首个断言违例 '+ic('SquareActivity',17),'inline'):'')+
 (['arrays','score','id-order','id-drain','uvm-response','uvm-response-queue','uvm-comparator','uvm-bridge'].includes(x.id)?link('reorder/'+(x.id==='id-drain'?'missing':'cross-id'),'练习按 ID 匹配响应 '+ic('Workflow',17),'inline'):'')+
 (['uvm-async','uvm-driver','uvm-agent','uvm-analysis'].includes(x.id)?link('map','打开交互式 UVM 结构图 '+ic('Workflow',17),'inline'):'')+ 
 (x.id==='sv-typed-slot'?link('practice/cfg-type','去看真实的虚接口读取 '+ic('ArrowRight',15),'inline'):'')+
 (['uvm-config','uvm-config-route','uvm-config-type'].includes(x.id)?link('lesson/sv-typed-slot','先拆解类型参数与 ::get '+ic('ArrowRight',15),'inline'):'')+
 (db.exercises.filter(e=>(e.lesson===x.id&&!(x.id==='coverage'&&e.id==='cross-bins'))||(x.id==='job-event-review'&&e.runner==='eventlab')||(x.id==='sv-toggle-write'&&e.id==='byt-repeat')||(x.id==='sv-mask-expand'&&e.id==='byt-mask')||(x.id==='sv-frame-tail'&&e.id==='pck-align')||(['job-vseq-review','uvm-async'].includes(x.id)&&e.runner==='vseqlab')||(['job-field-review','uvm-spi'].includes(x.id)&&e.runner==='fieldlab')||(['job-bar-review','cdcbus'].includes(x.id)&&e.runner==='barrierlab')||(['job-tap-review','credit'].includes(x.id)&&e.runner==='taplab')||(x.id==='job-pack-review'&&e.runner==='packlab')||(x.id==='job-lock-review'&&e.runner==='locklab')||(x.id==='job-byte-review'&&e.runner==='bytelab')||(x.id==='job-drain-review'&&e.runner==='drainlab')||(x.id==='job-fac-review'&&e.runner==='factorylab')||(x.id==='job-tlm-review'&&e.runner==='tlmlab')||(['uvm-fifo','uvm-event-data','uvm-analysis'].includes(x.id)&&e.id==='tlm-snapshot')||(['uvm-event-slice','uvm-tlm'].includes(x.id)&&e.id==='tlm-peek')||(x.id==='job-random-review'&&e.runner==='randomlab')||(['uvm-sequence','uvm-item','random'].includes(x.id)&&e.id==='rnd-guard')||(x.id==='job-config-review'&&['cfg-route','cfg-type'].includes(e.id))||(x.id==='uvm-config'&&e.id==='cfg-route')||(x.id==='sv-value-ref'&&e.id==='object-snapshot')).map(e=>link('practice/'+e.id,'预测并运行 · '+esc(e.title)+' '+ic('SquareTerminal',17),'inline')).join(' '))+
 (['fifo','plan'].includes(x.id)?link('wave','打开波形实验室 '+ic('ArrowRight',16),'inline'):'')+
 (!repo&&x.url&&!x.file?outside(x.url,'参考资料'):'')+
 '<hr><h2 data-section="quiz">随堂自测</h2><div id="quiz">'+quiz(x)+'</div></section>'+
 '<div class="nextrow">'+link(origin,ic('ArrowLeft',16)+'返回目录','more')+link(nextHref,(next?(repo?'下一个项目':'下一课'):'返回')+ic('ArrowRight',16),'primary')+'</div></div>'+
 '<div class="readingSide"><section class="card notes">'+groupTitle('学习笔记',ic('PenLine',17))+'<textarea id="note" aria-label="学习笔记" rows="6" maxlength="30000" placeholder="记下你的预测、疑问或调试结论…">'+esc(state.notes[x.id])+'</textarea><small id="noteStatus">自动保存在本机浏览器</small><button class="more" id="rdNoteMark" hidden></button></section>'+
 (related.length?'<section class="card related"><h2>'+(repo?'关联课程':'关联实战')+'</h2>'+related.map(r=>link(toItem(r),esc(r.title)+ic('ChevronRight',14))).join('')+'</section>':'')+
 (ch?'<section class="card related"><h2>本章目录</h2>'+ch.lessons.map((l,i)=>link(toItem(l),'<span>'+pad(i+1)+'</span>'+esc(l.title)+(state.done[l.id]?ic('Check',15):''),x.id===l.id?'here':'')).join('')+'</section>':'')+
 '</div></div>'
 if(x.file)loadCode(x.key,x.file,x.line,x.end)
 const code=repo?chooseFile(projectTrail.current(x).index):null
 if(repo&&/\/file-\d+$/.test(location.hash)){
   const select=$('#selectFile')
   code.then(()=>{if(select?.isConnected)select.scrollIntoView({block:'center'})})
 }
 if(x.id==='traffic'&&['quiz','run'].includes(location.hash.split('/')[3])){
   const target=$(location.hash.endsWith('/run')?'[data-action=run]':'#quiz .answers button')
   const host=$('#trafficLab')
   const loaded=new Promise(resolve=>host.addEventListener('traffic-ready',resolve,{once:true}))
   Promise.allSettled([code,loaded]).then(()=>{
     if(target?.isConnected){target.focus({preventScroll:true});target.scrollIntoView({block:'center'})}
   })
 }
}
function backToProject(p){
 const origin=projectTrail.current(p)
 return projectTrail.path(p,'project',origin.tag,origin.index)
}
function diagnose(){
 const cases=db.faults
 const f=cases.find(c=>c.project===arg)||cases[0]
 const project=find(f.project)
 const next=cases[cases.indexOf(f)+1]
 return heading('故障定位训练','从真实故障日志中选出最有用的证据，再核对注入位置和回归方法。已完成 '+cases.filter(c=>state.diagnosed[c.project]).length+' / '+cases.length+' 个案例。')+
 '<div class="reading"><div class="readMain"><section class="card article">'+link(backToProject(project),ic('ChevronLeft',16)+esc(project.title),'more')+
 '<h1>'+esc(f.title)+'</h1><p>'+esc(f.prompt)+'</p><h2>选择一行日志</h2><div class="evidence">'+f.lines.map((line,i)=>button('evidence:'+i,'<b>'+pad(i+1)+'</b><code>'+esc(line)+'</code>','')).join('')+'</div>'+
 '<div id="finding"><p class="intro">以上片段来自一次有意注错的实验。先做判断，稍后可查看完整记录。</p></div>'+
 ((db.properties||[]).filter(c=>c.project===f.project&&c.id!=='idle-count').map(c=>link('properties/'+c.id,'用 SVA 复现 · '+esc(c.title)+' '+ic('SquareTerminal',17),'inline')).join(' '))+
 (f.project==='uvm-alu'?link('lesson/job-alu-probe','从原检查器追到首差输入 '+ic('ArrowRight',16),'inline'):'')+
 '<h2>记录你的判断</h2><textarea aria-label="故障排查记录" id="diagnosis" maxlength="6000" rows="5" placeholder="第一处异常、可排除的原因、下一步要抓的信号…">'+esc(state.analysis[f.project])+'</textarea><div class="titleline"><small>记录保存在本机</small>'+button('debugLog',ic('FileText',15)+'查看完整故障日志','more')+'</div>'+ticketWidget(project,f,{state,db,esc,ic,link,download,modal,toast,active,get})+'</section>'+
 '<div class="nextrow">'+link('projects','返回项目库','more')+(next?link('debug/'+next.project,'下一个案例 '+ic('ArrowRight',16),'primary'):link('weeks/7','写一份缺陷单 '+ic('ArrowRight',16),'primary'))+'</div></div>'+
 '<section class="card related"><h2>故障案例</h2>'+cases.map((x,i)=>link('debug/'+x.project,'<span>'+pad(i+1)+'</span>'+esc(x.title)+(state.diagnosed[x.project]?ic('Check',15):''),f===x?'here':'')).join('')+'</section></div>'
}
function evidence(n){
 const f=db.faults.find(c=>c.project===arg)||db.faults[0]
 const ok=n===f.answer
 if(ok){
   state.diagnosed[f.project]=true
   render();weekReturn()
 }
 active()
 document.querySelectorAll('.evidence button').forEach((b,i)=>b.className=i===n?(ok?'correct':'incorrect'):'')
 const tip=f.project==='traffic'&&f.lines[n].startsWith('FATAL')?'FATAL 也指出了同一处错误。这是检查器随后发出的报错。再往上找最先读到差异的 STEP 采样行。':f.hint
 $('#finding').innerHTML=ok?'<div class="feedback right"><b>找到了关键证据</b><p>'+esc(f.why)+'</p></div><h2>如何确认修复</h2><p>'+esc(f.fix)+'</p>'+link(backToProject(find(f.project)),'进入项目复现 '+ic('ArrowRight',16),'inline'):'<div class="feedback bad"><b>再对照一下</b><p>'+esc(tip)+'</p></div>'
 const back=$('#weekBack a')
 if(back){const n=Number(back.hash.split('/')[2]);keepWeek($('#finding'),db.weeks[n-1],n)}
 $('#finding .feedback').scrollIntoView({block:'nearest'})
}
function labIntro(x){
 const intro=x.id==='fir4'?'<div class="row wrap" id="firIntro">'+link('lesson/fir4-window','先学四格样本','inline')+link('lesson/fir4-button','对照按键复位','inline')+'</div>':''
 const record=x.id==='traffic'?'<details><summary>实测记录 · 展开查看结果和故障原因</summary><p>'+esc(x.summary)+'</p></details>':'<strong>'+ic('ClipboardCheck',18)+'实测记录</strong><p>'+esc(x.summary)+'</p>'
 return intro+'<div class="report">'+record+'<div class="reportLinks">'+outside(x.repo+'/tree/'+x.commit,x.repo.split('/').slice(-2).join('/'))+'<span>'+esc(x.commit.slice(0,8))+' · '+esc(x.license)+'</span></div></div>'+
 '<div id="gate">'+gate(x)+archiveAdvice(x)+'</div><h2>复现实验</h2><p>'+esc(x.tool)+' · 从平台根目录执行</p><div class="snippet">'+button('copy',ic('Copy',16)+'复制','')+'<pre>'+esc(x.command)+'</pre></div>'+
 '<div class="row wrap">'+button('run',ic('Play',15)+'本机重跑','primary')+button('log',ic('FileText',16)+'查看实测日志')+(x.canInject?button('fault',ic('Bug',16)+'注入故障'):'')+'</div><div id="runStatus"></div>'+
 (db.faults.some(f=>f.project===x.id)?link('debug/'+x.id,'先练习从真实日志中定位故障 '+ic('ArrowRight',15),'inline debugProject'):'')+
 '<h2>源码导航</h2><select aria-label="选择项目文件" id="selectFile">'+x.files.map((s,i)=>'<option value="'+i+'">'+esc(s.path)+'</option>').join('')+'</select><p class="fileHint" id="fileNote"></p><div id="sourceCode" class="sourceCode">读取中…</div><hr>'
}
function chooseFile(n,manual=false){
 if(!current?.files?.[n])return
 focusFile=n
 const f=current.files[n],tag=projectTrail.current(current).tag
 $('#selectFile').value=String(n)
 const jump=$('.debugProject')
 if(jump)jump.href='#/'+projectTrail.path(current,'debug',tag,n)
 const tail=location.hash.split('/').slice(3)
 if(manual&&(!tail.length||tail.length===1&&tag||tail.length<=2&&/^file-\d+$/.test(tail.at(-1)))){
   history.replaceState(history.state,'','#/'+projectTrail.path(current,'project',tag,n))
 }
 $('#fileNote').textContent=f.note
 return loadCode(f.key,f.path)
}
function highlight(s){
 return esc(s).replace(/(\/\/.*|\b(?:if|else|function|module|class|case|interface|task|virtual|input|output|wire|logic|reg|begin|end|endclass|endfunction|always_ff|always|initial|extends|import|package|return|def|for|while|assert|endtask|localparam|parameter|typedef|void|int|new|static|protected|bit)\b)/g,t=>'<span class="'+(t.startsWith('//')?'comment':'kw')+'">'+t+'</span>')
}
function lines(data,a,b,full){
 const code=data.split('\n')
 let start=a&&!full?Math.max(a-4,1):1
 return code.slice(start-1,b&&!full?b+3:undefined).map((l,i)=>'<div'+(i+start>=a&&i+start<=b?' class="lit"':'')+'><i>'+(i+start)+'</i>'+highlight(l)+'</div>').join('')
}
let loaded
async function loadCode(k,name,a=0,b=0){
 const target=$('#sourceCode'),at=focusFile
 target.textContent='正在读取代码…'
 let data=await text(k)
 if(!target.isConnected||at!==focusFile)return
 loaded={data,name,a,b}
 target.innerHTML='<div class="codebar"><b>'+esc(name.split('/').pop())+(a?' · L'+a+'–'+b:'')+'</b>'+iconButton('expand','Expand','打开完整源码')+'</div><div class="codebody">'+lines(data,a,b,false)+'</div>'
}
function fullCode(){
 const {name,a,b,data}=loaded
 modal('<h2>'+esc(name)+'</h2><div class="codebody full">'+lines(data,a,b,true)+'</div>',true)
 const lit=dialog.querySelector('.lit')
 if(lit)dialog.querySelector('.codebody').scrollTop=lit.offsetTop-60
}
function inWeek(w,category,id){
 if(category==='lesson')return w.lessons.includes(id)
 if(category==='project')return w.projects.includes(id)
 if(category==='debug')return (w===db.weeks[6]||w.projects.includes(id))&&db.faults.some(f=>f.project===id)
 if(category==='practice')return w.labs?.includes(id)&&db.exercises.some(e=>e.id===id)
 return false
}
function keepWeek(container,w,n){
 for(const a of container.querySelectorAll('a[href^="#/"]')){
   const [,category,id,extra]=a.hash.split('/')
   if(extra===undefined&&inWeek(w,category,id))a.setAttribute('href',a.hash+'/week-'+n)
 }
}
function weekReturn(){
 const [,category,id,tag,extra]=location.hash.split('/')
 const n=Number(/^week-([1-9]|1[012])$/.exec(tag)?.[1]), w=db.weeks[n-1]
 if(!w||extra!==undefined&&(!['project','debug'].includes(category)||!/^file-\d+$/.test(extra)||location.hash.split('/').length!==5))return
 const allowed=category==='assemble'?n===5&&['1','2','3','4'].includes(id):
   inWeek(w,category,id)
 if(!allowed)return
 keepWeek(main,w,n)
 const back=link('weeks/'+n,ic('ArrowLeft',16)+'回到第 '+n+' 周作品','inline')
 main.insertAdjacentHTML('afterbegin','<div id="weekBack">'+back+'</div>')
 if(category==='debug')$('#ticketLab')?.insertAdjacentHTML('afterend','<div class="weekAgain">'+back+'</div>')
 if(category==='practice')$('#prediction')?.insertAdjacentHTML('afterend','<div class="weekAgain">'+back+'</div>')
}
function assembleInvite(weekly=false){
 const done=state.assembly?.passed||{}
 const step=[1,2,3,4].find(k=>!done[k-1])||1
 return '<div class="asInvite"><div><b>从零组装一个 RAM 测试台</b><br>跟踪四笔请求，修复漏连、早采样与提前结束。已通过 '+Object.keys(done).length+' / 4 步。</div>'+
   link('assemble/'+step+(weekly?'/week-5':''),'进入 UVM 组装 '+ic('ArrowRight',16),'primary')+'</div>'
}
function lessonReturn(){
 const quiz=$('#quiz')
 if(!quiz||!current)return
 const tag=location.hash.split('/')[3]||''
 // Use the validated return link of the active task. Hashes never become raw HTML.
 const plan=state.study.prefs
 const scheduled=plan&&(study.accepts(toItem(current),tag)||!plan.live&&current.repo)
 const target=$('#asBack a, #weekBack a, #coBack a, #plReturn a, .rdReturn')||(scheduled&&$('#studyDock a[href="#/study"]'))
 if(!target)return
 const label=target.closest('#studyDock')?'回到日程':target.textContent.trim()
 const back=target.cloneNode(false)
 back.className='inline quizReturn'
 back.innerHTML=ic('ArrowLeft',16)+esc(label)
 const answer=quiz.querySelector('.feedback')
 if(answer?.classList.contains('bad'))answer.append(back)
 else if(quiz.querySelector('.quizFollow'))quiz.querySelector('.quizFollow').replaceChildren(back)
}
function quiz(x,pick){
 const q=x.quiz, answered=Number.isInteger(pick),ok=pick===q.answer
 const project=!x.repo&&find(x.project)
 const suggestion=x.id==='edge'?link('first','用 8 分钟找出交通灯的第一处错误 '+ic('ArrowRight',15),'inline'):project?link(toItem(project),'关联实战 · '+esc(project.title)+ic('ArrowRight',16),'inline'):
   x.repo&&!finished(x)?archiveAdvice(x)||button('jumpRun',ic('ArrowUp',16)+'回到本机重跑','inline'):''
 const follow='<div class="quizFollow">'+suggestion+'</div>'
 const pass=state.study.prefs?.live===false?'自测答对了。日程已记录，实战通关还需本机重跑。':'自测答对了。完成一次本机重跑即可通关。'
 return '<div class="question">'+esc(q.q)+'</div><div class="answers">'+q.options.map((o,i)=>button('answer:'+i,'<b>'+String.fromCharCode(i+65)+'</b>'+esc(o),answered&&i===pick?(ok?'correct':'incorrect'):'')).join('')+'</div>'+
 (answered?'<div class="feedback '+(ok?'right':'bad')+'"><b>'+(ok?(x.repo&&!finished(x)?pass:'回答正确，已记录完成'):'再想一想，已加入错题')+'</b><p>'+esc(q.why)+'</p>'+(ok?follow:'')+'</div>':state.done[x.id]?'<span class="pass">'+ic('CheckCheck')+'已通过自测，可再次练习</span>'+follow:'<small>答对后自动记录学习进度</small>')
}
function answer(n){
 let id=current.id
 remember(state,id,current.quiz.answer===n,n,today())
 if(current.quiz.answer===n){
   state.done[id]=true;delete state.wrong[id];delete state.projectRetries[id]
 }else{
   state.wrong[id]=n+1
   if(current.repo)state.projectRetries[id]=projectTrail.remember(current,focusFile)
 }
 active()
 $('#quiz').innerHTML=quiz(current,n)
 lessonReturn()
 if(current.repo)refreshProgress()
 view()
}
function practice(){
 const ex=db.exercises.find(x=>x.id===arg)||db.exercises[0]
 if(!ex)return heading('SV 实验台','正在加载实验…')
 const i=db.exercises.indexOf(ex),paired=!!ex.faultLogKey
 requestAnimationFrame(async()=>{
   const area=$('#predictCode')
   if(!area||area.dataset.case!==ex.id)return
   try{
     const code=await text(ex.key)
     area.innerHTML=lines(code,0,0,true)
   }catch{
     area.textContent='未能打开示例源码，请刷新重试。'
   }
 })
 return heading('SV 实验台','先读代码并预测结果，再核对仿真输出。已答对 '+db.exercises.filter(e=>state.predict[e.id]).length+' / '+db.exercises.length+' 个实验。')+bench.tabs('practice')+
 (i===0?'<div id="firstCodeEntry"><span>这里的示例只读。想自己动手？</span>'+link('workshop/fire','改一行 SV，跑 8 组输入 '+ic('ArrowRight',15),'more')+'</div>':'')+
 '<div class="reading"><div class="readMain"><div class="card article"><div class="titleline"><h2>'+pad(i+1)+'　'+esc(ex.title)+'</h2>'+link('lesson/'+ex.lesson+(['handle-input','handle-inout'].includes(ex.id)?'/'+ex.id:''),'回到关联课程 '+ic('ArrowRight',15),'more')+'</div>'+
 (ex.id==='aligned-addr'?link('constraints/addr-set','回到课内条件，亲手改写地址约束 '+ic('ArrowRight',15),'inline'):'')+
 (ex.runner==='randomlab'?link('lesson/random','从 randomize() 与解集开始 '+ic('ArrowRight',15),'inline'):'')+
 (ex.runner==='configlab'?link('lesson/sv-typed-slot','读不懂 lane_db::get？从 SV 类型参数开始 '+ic('ArrowRight',15),'inline'):'')+
 (paired?'<p>这个实验使用 UVM 1.2。先看没有注错时的行为，再对照同一快照的故障组，确认检查器能识别差异。</p>':'')+
 '<div class="sourceCode"><div class="codebar"><b>'+esc(ex.file)+'</b><small>XSim 2023.2</small></div><div class="codebody" id="predictCode" data-case="'+esc(ex.id)+'"></div></div>'+
 (ex.runner==='vseqlab'?vseqWidget(ex,{esc,ic,text,lines,modal}):'')+
 (ex.runner==='fieldlab'?fieldWidget(ex,{esc,ic,text,lines,modal}):'')+
 (ex.runner==='barrierlab'?barrierWidget(ex,{esc,ic,text,lines,modal}):'')+
 (ex.runner==='taplab'?tapWidget(ex,{esc,ic,text,lines,modal}):'')+
 (ex.runner==='packlab'?packWidget(ex,{esc,ic,text,lines,modal}):'')+
 (ex.runner==='locklab'?lockWidget(ex,{esc,ic,text,lines,modal}):'')+
 (ex.runner==='bytelab'?byteWidget(ex,{esc,ic,text,lines,modal}):'')+
 (ex.runner==='drainlab'?drainWidget(ex,{esc,ic,text,lines,modal}):'')+
 (ex.runner==='factorylab'?factoryWidget(ex,{esc,ic,text,lines,modal}):'')+
 (ex.runner==='tlmlab'?tlmWidget(ex,{esc,ic,text,lines,modal}):'')+
 (ex.runner==='eventlab'?eventWidget(ex,{esc,ic,text,lines,modal}):'')+
 (ex.runner==='randomlab'?randomWidget(ex,{esc,ic,text,lines,modal}):'')+
 (ex.runner==='configlab'?configWidget(ex,{esc,ic,text,lines,modal}):'')+
 (ex.runner==='seqflow'?sequenceWidget(ex,{esc,ic,text}):'')+
 (ex.runner==='reporting'?reportWidget(ex,{esc,ic,text}):'')+
 '<div id="prediction">'+predict(ex)+'</div><div class="row wrap">'+button('svRun:'+ex.id,ic('Play',16)+(paired?'运行两组':'本机运行'),'primary')+button('svLog:'+ex.id,ic('FileText',16)+(paired?'正常日志':'查看已存日志'))+(paired?button('svFaultLog:'+ex.id,'故障日志'):'')+'</div><div id="svResult"></div></div>'+
 '<div class="nextrow">'+link('path','课程目录','more')+(db.exercises[i+1]?link('practice/'+db.exercises[i+1].id,'下一个实验 '+ic('ArrowRight',16),'primary'):link('projects','进入项目实战 '+ic('ArrowRight',16),'primary'))+'</div></div>'+
 '<section class="card related"><h2>实验目录</h2>'+db.exercises.map((e,n)=>link('practice/'+e.id,'<span>'+pad(n+1)+'</span>'+esc(e.title)+(state.predict[e.id]?ic('Check',15):''),ex===e?'here':'')).join('')+'</section></div>'
}
function predict(ex,pick){
 const ok=ex.answer===pick
 const proof=pick!==undefined&&['handle-input','handle-inout'].includes(ex.id)?handleFeedback(ex.id,pick,db.handlePass,{text,esc,link}):''
 return '<h2>预测输出</h2><p>'+esc(ex.question)+'</p><div class="answers">'+ex.options.map((o,i)=>button('predict:'+i,'<b>'+String.fromCharCode(65+i)+'</b>'+esc(o),pick===i?(ok?'correct':'incorrect'):'')).join('')+'</div>'+
 (pick===undefined?'':'<div class="feedback '+(ok?'right':'bad')+'"><b>'+(ok?'预测正确':'预测有差异，已加入错题')+' · 已存实测输出</b>'+(proof||'<pre>'+esc(['configlab','randomlab','eventlab','tlmlab','factorylab','drainlab','bytelab','locklab','packlab','taplab','barrierlab','fieldlab','vseqlab','broadcast'].includes(ex.runner)?'正常组  '+ex.result+'\n故障组  '+ex.faultResult:ex.result)+'</pre>')+'<p>'+esc(ex.why)+'</p></div>')
}
async function runExperiment(b,action,value){
 const ex=db.exercises.find(e=>e.id===arg)||db.exercises[0]
 if(action==='predict'){
   if(Number(value)===ex.answer){
     state.predict[ex.id]=true
     delete state.wrong[ex.id]
     const selected=$('.related .here')
     if(!selected.querySelector('svg'))selected.insertAdjacentHTML('beforeend',ic('Check',15))
     $('.heading p').textContent='先读代码并预测结果，再核对仿真输出。已答对 '+db.exercises.filter(e=>state.predict[e.id]).length+' / '+db.exercises.length+' 个实验。'
   }else state.wrong[ex.id]=Number(value)+1
   $('#prediction').innerHTML=predict(ex,Number(value))
   active();view()
  }else if(action==='svLog'||action==='svFaultLog'){
   const path=location.hash,fault=action==='svFaultLog'
   modal('<h2>正在读取…</h2>',true)
   const log=await text(fault?ex.faultLogKey:ex.logKey)
   if(path===location.hash&&dialog.open)modal('<h2>'+esc(ex.title)+(fault?' · 故障日志':' · 实测日志')+'</h2><pre class="log">'+esc(log)+'</pre>',true)
 }else{
   const target=$('#svResult')
   b.disabled=true;target.innerHTML='<p class="running">正在编译程序并核对仿真输出…</p>'
   try{
     const r=await fetch('/api/run',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:ex.id,fault:false})})
     const reply=await r.json()
     target.innerHTML='<div class="feedback '+(r.ok?'right':'bad')+'"><b>'+(r.ok?'本次实测通过':'本次运行未完成')+'</b><pre>'+esc(reply.output||reply.error)+'</pre></div>'
     if(r.ok)active()
   }catch{target.textContent='未能连接仿真服务。'}
   finally{b.disabled=false}
 }
}
function weekComplete(w,n){
 return !!state.works[n]?.trim()&&state.works[n]!==w.template&&w.criteria.every((_,i)=>state.checks[n+'-'+i])
}
function weeks(){
 const n=db.weeks[Number(arg)-1]?Number(arg)-1:(arg?0:state.study.lastWork??0)
 const w=db.weeks[n]
 if(!w)return heading('12 周任务','正在加载任务…')
 const section=(kind,title)=>'<h2>'+title+'</h2><div class="weekrefs">'+w[kind].map(id=>{
  let x=find(id);return x?link(toItem(x)+'/week-'+(n+1),ic(finished(x)?'CircleCheck':x.repo?'Blocks':'BookOpen',16)+esc(x.title)):''
 }).join('')+'</div>'
 return heading('12 周任务','每个主题完成一份作品，填写模板后逐项自评。可分多个学习日完成，菜单会记住上次编辑的周次。')+
 '<div class="reading"><div class="readMain"><section class="card article"><div class="titleline"><small>第 '+pad(n+1)+' 周</small><span class="pass" id="weekStatus">'+(weekComplete(w,n)?'已完成自评':'')+'</span></div><h1>'+esc(w.title)+'</h1><p>'+esc(w.goal)+'</p>'+
 (n===6?ticketShelf(state.works[6],db,esc,ic):'')+
 (n===5?bridgeWidget(db,{text,esc,ic,link}):'')+
 (n===4?assembleInvite(true):'')+
 (n===4?identityWidget(find('uvm-async'),{text,esc,ic,link}):'')+
 section('lessons','本周课程')+section('projects','关联项目')+(w.labRoute?link(w.labRoute,(w.labRoute==='runs'?'创建回归批次':w.labRoute==='runs/signoff'?'签核实训 · 判读六份真实记录':'预演并验证补测方案')+' '+ic('ArrowRight',16),'inline'):'')+(w.labs?'<h2>配套实验</h2><div class="weekrefs">'+w.labs.map(id=>exercises.find(x=>x.id===id)).filter(Boolean).map(x=>link(toItem(x)+(x.lab==='practice'?'/week-'+(n+1):''),ic(finished(x)?'CircleCheck':'SquareTerminal',16)+esc(x.title))).join('')+'</div>':'')+'<h2>操作步骤</h2><ol id="workSteps">'+w.tasks.map(t=>'<li>'+esc(t)+'</li>').join('')+'</ol>'+
 '<h2>我的作品</h2><textarea class="work" aria-label="本周作品" id="work" data-week="'+n+'" rows="12" maxlength="50000">'+esc(state.works[n]??w.template)+'</textarea><div class="titleline"><small id="workStatus">可直接编辑模板，自动保存在本机</small>'+button('workDownload:'+n,ic('Download',15)+'导出作品','more')+'</div>'+
 '<h2>验收自评</h2>'+w.criteria.map((c,i)=>'<label class="criterion"><input type="checkbox" data-check="'+n+'-'+i+'" '+(state.checks[n+'-'+i]?'checked':'')+'>'+esc(c)+'</label>').join('')+'</section>'+
 '<div class="nextrow">'+(n?link('weeks/'+n,ic('ChevronLeft',16)+'上一周','more'):'<span></span>')+(n+1<db.weeks.length?link('weeks/'+(n+2),'下一周 '+ic('ChevronRight',16),'primary'):button('portfolio',ic('Download',16)+'导出作品集','primary'))+'</div></div>'+
 '<section class="card related"><h2>每周安排</h2>'+db.weeks.map((week,i)=>link('weeks/'+(i+1),'<span>'+pad(i+1)+'</span>'+esc(week.title)+'<i id="status'+i+'">'+(weekComplete(week,i)?ic('Check',15):'')+'</i>',i===n?'here':'')).join('')+button('portfolio',ic('Download',16)+'导出作品集','sub')+'</section></div>'
}
function refreshWeek(n){
 state.study.lastWork=n
 const ok=weekComplete(db.weeks[n],n)
 $('#weekStatus').textContent=ok?'已完成自评':''
 $('#status'+n).innerHTML=ok?ic('Check',15):''
 $('#workStatus').textContent='已自动保存'
 active()
}
function portfolio(n){
 const output=db.weeks.map((w,i)=>{
   if(n!==undefined&&n!==i)return ''
   if(n===undefined&&!state.works[i]?.trim())return ''
   return '## 第 '+(i+1)+' 周 · '+w.title+'\n\n'+(state.works[i]??w.template)+'\n\n### 验收自评\n\n'+w.criteria.map((c,j)=>'- ['+(state.checks[i+'-'+j]?'x':' ')+'] '+c).join('\n')
 }).filter(Boolean)
 if(!output.length)return toast('先在模板中填写一份作品')
 download('# 芯验学堂 · 实战作品\n\n'+output.join('\n\n'),'验证作品-'+(n===undefined?'合集':n+1)+'.md')
}
function review(){
 const kind=['wrong','notes','saved','done'].includes(arg)?arg:'wrong'
 const keys=[['wrong','原题待订正'],['notes','学习笔记'],['saved','我的收藏'],['done','已完成']]
 const list=reviewItems.filter(x=>kind==='done'?finished(x):state[kind][x.id])
 return heading('错题与笔记','已完成保留曾经答对的记录。原题和实验答错后在下方订正，换场景的问题请到间隔复习中处理。')+study.reviewLink()+
 '<div class="tabs">'+keys.map(([k,s])=>link('review/'+k,s+' '+reviewItems.filter(x=>k==='done'?finished(x):state[k][x.id]).length,k===kind?'active':'')).join('')+'</div>'+
 (list.length?'<section class="card lessonList">'+list.map((x,i)=>row({...x,retryRoute:kind==='wrong'&&x.repo?projectTrail.retry(x,state.projectRetries[x.id]):'',noteRoute:kind==='notes',subtitle:kind==='notes'?state.notes[x.id]:kind==='wrong'?(x.quiz?.q||x.question):x.subtitle},i)).join('')+'</section>':'<section class="empty card">'+ic('BookOpenCheck',38)+'<h2>暂无'+({wrong:'需要订正的原题',saved:'收藏',notes:'学习笔记',done:'已完成内容'})[kind]+'</h2>'+link('path','进入学习路线 '+ic('ArrowRight',16),'primary')+'</section>')
}
function term(t){return '<article class="card term"><div class="titleline"><h3>'+esc(t[0])+'</h3><small>'+esc(t[3])+'</small></div><b>'+esc(t[1])+'</b><p>'+esc(t[2])+'</p></article>'}
function termList(){
 let terms=matching(db.terms.filter(t=>!filter||t[3]===filter),search,true)
 return terms.length?terms.map(term).join(''):'<p>没有匹配的术语，试试缩写或中文名。</p>'
}
function terms(){
 return heading('术语词典','按中文、缩写或关键词检索 '+db.terms.length+' 个验证术语。')+'<input type="search" id="terms" aria-label="查找术语" placeholder="查找术语，如 DUT" value="'+esc(search)+'"><div class="tabs">'+['',...new Set(db.terms.map(t=>t[3]))].map(c=>button('category:'+c,c||'全部',c===filter?'active':'')).join('')+'</div><div class="deck" id="termlist">'+termList()+'</div>'
}
function searchEntry(x,term){
 const file=x.repo&&projectTrail.search(x,term)
 const route=file?file.path:x.lab?toItem(x):reader.peek(x)
 const label=file?file.label:x.lab?labTitles[x.lab]:x.repo?'项目实战':chapters[x.chapter].title
 return link(route,ic(x.lab?'SquareTerminal':x.repo?'Blocks':'BookOpen',17)+'<b>'+esc(x.title)+'</b><small>'+esc(label)+'</small>')
}
const findCourses=makeSearch(reviewItems,labTitles)
function searchResults(value){
 let q=value.trim().toLowerCase()
 const results=findCourses(q)
 $('#matches').scrollTop=0
 let ts=q?matching(db.terms,q).slice(0,4):[]
 $('#matches').innerHTML=((q&&'新手入门第一次找错交通灯'.includes(q)?link('first',ic('FlaskConical',17)+'<b>第一次找错</b><small>新手实战</small>'):'')+reader.notes(q)+ts.map(term).join('')+results.map(x=>searchEntry(x,q)).join(''))||'<p>没有找到匹配内容。</p>'
}
function lookup(){
 modal('<h2>搜索学习内容</h2><input type="search" id="query" placeholder="搜索课程、笔记、术语或代码" aria-label="全站搜索"><div id="matches"></div>')
 searchResults('');$('#query').focus()
}
function download(data,name){
 const a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob([data],{type:'text/plain;charset=utf-8'}))
 a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)
}
function archiveAdvice(x){
 if(!x.repo||db.xsim||!x.tool.includes('XSim')||finished(x))return ''
 const n=db.weeks.findIndex(w=>w.projects.includes(x.id))
 return '<div class="stArchive"><p>当前未检测到 XSim。可先读实测日志，答自测并记下证据。安装好工具再补本机重跑。</p>'+
   (n<0?'':link('weeks/'+(n+1),'去第 '+(n+1)+' 周记录'+(x.id==='spi-master'?'首条 Sent out 和接收值':'实测结果')+ic('ArrowRight',15),'inline'))+'</div>'
}
function gate(x){
 const ran=state.ran[x.id]===x.commit
 return '<div class="passrules"><b>'+(finished(x)?'实战已通关':'通关条件')+'</b><span class="'+(ran?'pass':'')+'">'+ic(ran?'CircleCheck':'Circle',16)+'本机重跑成功</span><span class="'+(state.done[x.id]?'pass':'')+'">'+ic(state.done[x.id]?'CircleCheck':'Circle',16)+'答对随堂自测</span></div>'
}
let logData=''
async function showLog(){
 const x=current
 modal('<h2>实测日志</h2><p>正在读取…</p>',true)
 logData=await text(x.logKey)
 if(!dialog.open||x!==current)return
 modal('<h2>'+esc(x.title)+' · 实测日志</h2><div class="row">'+button('dlLog',ic('Download',16)+'下载完整日志')+'<small>'+(logData.length>24000?'预览最后 24,000 个字符':'完整记录')+'</small></div><pre class="log">'+esc(logData.slice(-24000))+'</pre>',true)
}
async function simulate(fault){
 const x=current,status=$('#runStatus')
 const btns=[...status.previousElementSibling.querySelectorAll('button[data-action=run],button[data-action=fault]')]
 btns.forEach(b=>b.disabled=true)
 status.innerHTML='<p class="running">'+(fault?'在临时副本注入故障，等待检查器捕获…':'正在编译并执行本地回归，请稍候…')+'</p>'
 try{
   const r=await fetch('/api/run',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:x.id,fault})})
   const result=await r.json()
   status.innerHTML='<div class="feedback '+(r.ok?'right':'bad')+'"><b>'+(r.ok?fault?'成功捕获预期故障':'本次重跑通过':'本次未通过')+'</b><pre>'+esc(result.output||result.error)+'</pre></div>'
   if(r.ok){
     if(!fault)state.ran[x.id]=x.commit
     if(current===x&&$('#gate')){
       refreshProgress()
       if(x.id==='traffic'&&!fault&&finished(x))status.querySelector('pre').insertAdjacentHTML('beforebegin','<div class="fcUnder">'+link('project/traffic/replay','回看第 7、8 步','inline')+link('first','保存找错记录','inline')+'</div>')
       if(!fault&&!state.done[x.id])status.querySelector('pre').insertAdjacentHTML('beforebegin',button('jumpQuiz','去做随堂自测'+ic('ArrowDown',16),'inline'))
     }
     active()
     if(!status.isConnected)toast(x.title+(fault?' · 已识别故障':' · 重跑成功'))
   }
 }catch{status.innerHTML='<p>连接中断。请检查本地服务。</p>'}
 finally{btns.forEach(b=>b.disabled=false)}
}
function help(){modal('<h2>从哪里开始</h2><p>第一次学习，先从「数字电路与波形」开始。读完示例，动手做练习，再回答自测。答对后会自动记录进度，答错可以回到错题列表再练。</p><h3>做一次真实验证</h3><p>进入波形实验室，修改 12 拍的读写请求，再点击 XSim 仿真。在 SV 实验台尝试代码预测、SVA 找错和乱序计分板。在检查器工坊写判断条件，在激励设计中逐拍修改输入，比较原版和三个故障副本的输出。答对故障定位题后，可填写该项目的缺陷单并导出到本地。SVA 编程支持编辑一条时序规则，在原版和注错版中分别运行。在约束练习中输入条件，先列举解集，再用 XSim 抽样和定向补测。在 UVM 编程中补全方法，预览生成的 SV 文件后点编译并仿真。查看归档不会计分。项目实战页可以看见已保存的实测日志，也能在本机重新运行。UVM 故障练习只修改临时副本。</p><h3>复习与备份</h3><p>按 Ctrl K 查术语和课程。学习记录保存在当前浏览器和地址，清理数据或更换访问地址前，请从左下角「本地学员」导出记录。</p>'+link('lesson/edge','进入第一课 '+ic('ArrowRight',16),'primary'))}
function storage(){
 modal('<h2>本地学习记录</h2><p>已学习 '+Object.keys(state.days).length+' 天，完成 '+count(lessons)+' 节课、通关 '+count(projects)+' 个项目。笔记和进度保存在本浏览器，可用 JSON 文件备份。</p><div class="row wrap">'+button('export',ic('Download',16)+'导出备份','primary')+'<label class="sub">'+ic('Upload',16)+'导入并合并<input type="file" id="restore" accept=".json" hidden></label></div>')
}
async function restore(file){
 if(!file)return
 try{
   if(file.size>5000000)throw Error()
   const doc=JSON.parse(await file.text())
   if(doc.version!==1||!doc.data?.done||!doc.data?.notes)throw Error()
   const data=doc.data
   if(data.first?.commit===find('traffic').commit){
     const old=firstDraft(state.first,data.first.commit),incoming=firstDraft(data.first,data.first.commit)
     const best=(!state.first||(!old.solved&&(incoming.solved||incoming.stage>old.stage)))?incoming:old
     state.first={...best,note:old.note||incoming.note}
   }
   for(let {id,commit} of items){
     if(commit&&data.ran?.[id]===commit)state.ran[id]=commit
     if(commit&&data.wrong?.[id]&&!state.wrong[id]){
       const retry=projectTrail.restore(find(id),data.projectRetries?.[id])
       if(retry)state.projectRetries[id]=retry
     }
     for(let k of ['done','saved','wrong'])if(data[k]?.[id])state[k][id]=true
     const n=data.notes[id]
     if(typeof n==='string'&&n.trim()&&n!==state.notes[id])state.notes[id]=[state.notes[id],n].filter(Boolean).join('\n').slice(0,30000)
   }
   for(let f of db.faults){
     const id=f.project
     if(data.diagnosed?.[id])state.diagnosed[id]=true
     if(!state.analysis[id]&&typeof data.analysis?.[id]==='string')state.analysis[id]=data.analysis[id].slice(0,6000)
   }
   for(let n=1;n<=6;n++){
     const revision=find('uvm-alu').commit
     if(data.verdicts?.[n]===revision)(state.verdicts??={})[n]=revision
   }
   for(const c of db.stimulus){
     const prior=data.drives?.[c.id]
     if(prior){
       const local=state.drives[c.id]??={}
       if(!local.vectors&&validPlan(c,prior.vectors)){
         local.vectors=prior.vectors
         if(Number.isInteger(prior.seed)&&prior.seed>0&&prior.seed<4294967296)local.seed=prior.seed
       }
       if(!local.note&&typeof prior.note==='string')local.note=prior.note.slice(0,2000)
     }
   }
   for(const f of db.faults){
     const draft=data.ticketDrafts?.[f.project]
     if(!draft)continue
     for(const k of ['expect','actual','close']){
       if(typeof draft[k]==='string'&&!state.ticketDrafts[f.project]?.[k])(state.ticketDrafts[f.project]??={})[k]=draft[k].slice(0,1200)
     }
   }
   for(const c of db.bins||[]){
     const draft=data.binDrafts?.[c.id]
     if(!(c.id in state.binDrafts)&&validBins(c,draft))state.binDrafts[c.id]=draft
   }
   for(const c of db.properties||[]){
     const draft=data.propDrafts?.[c.id]
     if(!(c.id in state.propDrafts)&&typeof draft==='string'&&draft.length<=320)state.propDrafts[c.id]=draft
   }
   for(const c of db.constraints||[]){
     const draft=data.ruleDrafts?.[c.id]
     if(!(c.id in state.ruleDrafts)&&typeof draft?.code==='string'&&draft.code.length<=720&&Number.isInteger(draft.seed)&&draft.seed>=1&&draft.seed<=999999)state.ruleDrafts[c.id]={code:draft.code,seed:draft.seed}
   }
   for(const c of db.scorecode){
     const draft=data.scoreDrafts?.[c.id]
     if(c.starter&&!(c.id in state.scoreDrafts)&&typeof draft==='string')state.scoreDrafts[c.id]=draft.slice(0,640)
   }
   for(const c of db.methods){
     const draft=data.methodDrafts?.[c.id]
     if(!(c.id in state.methodDrafts)&&typeof draft==='string')state.methodDrafts[c.id]=draft.slice(0,640)
   }
   for(let c of db.workshop){
     if(!(c.id in state.drafts)&&typeof data.drafts?.[c.id]==='string')state.drafts[c.id]=data.drafts[c.id].slice(0,240)
   }
   for(let e of exercises){
     if(data.predict?.[e.id]===true)state.predict[e.id]=true
     if(data.wrong?.[e.id])state.wrong[e.id]=true
   }
   for(let i=0;i<db.weeks.length;i++){
     if(typeof data.works?.[i]==='string'&&!state.works[i])state.works[i]=data.works[i].slice(0,50000)
     db.weeks[i].criteria.forEach((_,n)=>{const key=i+'-'+n;if(data.checks?.[key])state.checks[key]=true})
   }
   for(let d of Object.keys(data.days||{}))if(/^\d{4}-\d{2}-\d{2}$/.test(d))state.days[d]=true
   study.merge(data.study)
   reader.merge(data.reader)
   runs.merge(data.triage)
   plans.merge(data.plans)
   core.merge(data.core)
   assembly.merge(data.assembly)
   if(!validEdge(state.edgeDraft)&&validEdge(data.edgeDraft)){
     state.edgeDraft={d:data.edgeDraft.d,pos:data.edgeDraft.pos}
   }
   save();route();toast('已合并学习记录')
 }catch{toast('无法导入，请选择平台导出的 JSON 备份')}
}
document.addEventListener('click',async e=>{
 if(locateTicket(e.target))return
 const b=e.target.closest('[data-action]')
 if(e.target.closest('a[href^="#"]')){dialog.close();document.body.classList.remove('menu')}
 if(!b)return
 const [k,s]=b.dataset.action.split(':')
 if(k.startsWith('bench'))return bench.action(k,s)
 if(k.startsWith('batch'))return runs.action(b,k,s)
 if(['predict','svRun','svLog','svFaultLog'].includes(k))runExperiment(b,k,s)
 if(k==='workDownload')portfolio(Number(s))
 if(k==='portfolio')portfolio()
 if(['node','mapBack','mapNext'].includes(k))mapAction(k,s)
 if(k==='goSpiByte')$('#spiByte')?.scrollIntoView({block:'start'})
 if(k==='evidence')evidence(Number(s))
 if(k==='debugLog'){
    const f=db.faults.find(c=>c.project===arg)||db.faults[0]
    const path=location.hash
    modal('<h2>读取故障日志…</h2>',true)
    const body=await text(f.key)
    if(path===location.hash&&dialog.open)modal('<h2>'+esc(f.title)+' · 注错日志</h2><pre class="log">'+esc(body)+'</pre>',true)
 }
 if(k==='theme'){state.dark=!state.dark;save();view()}
 if(k==='menu')document.body.classList.toggle('menu')
 if(k==='category'){filter=s;render()}
 if(k==='topic'){tab=s;render()}
 if(k==='bookmark'){
   if(state.saved[arg])delete state.saved[arg];else state.saved[arg]=true
   b.innerHTML=ic(state.saved[arg]?'BookmarkCheck':'Bookmark')
   b.title=state.saved[arg]?'取消收藏':'收藏';b.setAttribute('aria-label',b.title)
   save();toast(state.saved[arg]?'已加入收藏':'已取消收藏')
 }
 if(k==='copy'){
   try{await navigator.clipboard.writeText(b.nextElementSibling.textContent);toast('已复制')}
   catch{toast('请选中内容手动复制')}
 }
 if(k==='close')dialog.close()
 if(k==='answer')answer(Number(s))
 if(k==='trafficSeek'){
   const host=$('#trafficLab')
   if(host?.dataset.state==='ready'){
     const target=host.querySelector('[data-traffic-step="6"]')
     target.click();target.focus({preventScroll:true});host.scrollIntoView({block:'start'})
   }else host?.scrollIntoView({block:'start'})
 }
 if(k==='jumpRun'||k==='jumpQuiz'){
   const dest=$(k==='jumpRun'?'[data-action=run]':'#quiz .answers button')
   dest?.focus({preventScroll:true})
   dest?.scrollIntoView({block:'center'})
 }
 if(k==='log')showLog()
 if(k==='dlLog')download(logData,current.id+'.log')
 if(k==='expand')fullCode()
 if(k==='run'||k==='fault')simulate(k==='fault')
 if(k==='search')lookup()
 if(k==='storage')storage()
 if(k==='export'){
   const {judged,batches,measured,methodRuns,scoreRuns,...data}=state
   download(JSON.stringify({version:1,data},null,2),'芯验学堂-'+today()+'.json')
 }
 if(k==='help')help()
 if(k.startsWith('wave')||k.startsWith('edge')){
   active()
   const snapshot=await waveAction(k,s,ic,db.xsim,text,esc,modal)
   if(validEdge(snapshot)){
     state.edgeDraft=snapshot
     save()
     $('#edgeScope')?.dispatchEvent(new CustomEvent('edge-input',{detail:snapshot}))
   }
   study.decorate()
 }
})
document.addEventListener('input',e=>{
 const t=e.target
 if(t.id==='diagnosis'){
   const f=db.faults.find(c=>c.project===arg)||db.faults[0]
   state.analysis[f.project]=t.value;save()
   $('#ticketLab')?.dispatchEvent(new Event('ticket-notes'))
 }
 if(t.id==='work'){
   state.works[t.dataset.week]=t.value
   if(t.dataset.week==='6'&&$('#ticketVersions'))$('#ticketVersions').outerHTML=ticketShelf(t.value,db,esc,ic)
   refreshWeek(Number(t.dataset.week))
 }
 if(t.id==='note'){
   if(t.value.trim())state.notes[current.id]=t.value;else delete state.notes[current.id]
   reader.bookmark(current)
   save();$('#noteStatus').textContent='已自动保存'
 }
 if(t.id==='query')searchResults(t.value)
 if(t.id==='terms'){search=t.value;$('#termlist').innerHTML=termList()}
})
document.addEventListener('change',e=>{
 if(e.target.dataset.job||e.target.dataset.cover)return runs.check(e.target)
 if(e.target.dataset.check){const key=e.target.dataset.check;state.checks[key]=e.target.checked;refreshWeek(Number(key.split('-')[0]))}
 if(e.target.id==='selectFile')chooseFile(Number(e.target.value),true)
 if(e.target.id==='restore')restore(e.target.files[0])
})
window.addEventListener('keydown',e=>{
 if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();lookup()}
 if(e.key==='Escape')document.body.classList.remove('menu')
 if(e.key==='Enter'&&e.target.id==='query'&&!e.isComposing)$('#matches a')?.click()
})
window.addEventListener('hashchange',route)
dialog.addEventListener('close',()=>{if(!dialog.open)dialog.replaceChildren()})
await runs.settle()
route()
