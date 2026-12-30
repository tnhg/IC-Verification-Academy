// Keep section and note bookmarks separate from study credits and quiz progress.
const here=x=>(x.repo?'project/':'lesson/')+x.id
const tracks={
 fir4:{normal:15,fault:15,lessons:['fir4-window','fir4-stall']},
 apbsram:{normal:48,fault:48,lessons:['apbsram-counts','apbsram-mutations']},
 spislave:{normal:845,fault:845,lessons:['spi-edge','spi-commit']},
 nec:{normal:432038,fault:432038,lessons:['nec-envelope','nec-snapshot']},
 apbi2s:{normal:25,fault:25,lessons:['apbi2s-stream','apbi2s-irq']},
 secded:{normal:20,fault:14,lessons:['secded-map','secded-flags']},
 vga:{normal:28,fault:5,lessons:['vga-raster','vga-tear']},
 banks:{normal:13,fault:6,lessons:['banks-contend','banks-response']},
 memuvm:{normal:12,fault:11,lessons:['memuvm-path','memuvm-reset']},
 mesi:{normal:14,fault:3,lessons:['mesi-state','mesi-proof']},
 cdcbus:{normal:47,fault:19,lessons:['cdc-sample','cdc-return']},
 credit:{normal:20,fault:10,lessons:['credit-queue','credit-return']},
 apbscore:{normal:30,fault:10,lessons:['apb-scoreboard','apb-merge','sv-hit-union']},
 cachewb:{normal:40,fault:18,lessons:['cache-lines','cache-victim','sv-mask-expand']},
 manchester:{normal:30,fault:6,lessons:['manchester-pairs','manchester-phase','sv-enable-delay']},
 vending:{normal:26,fault:23,lessons:['vending-buttons','vending-sale','sv-coin-cap','sv-bcd-read']}
}
const replay=Object.keys(tracks)
export const hasTrack=(id,x)=>id===x.id||tracks[id].lessons.includes(x.id)
const names={code:'代码示例',quiz:'随堂自测',work:'动手练习',source:'对照源码',trap:'容易踩的坑',top:'开头'}
const sectionName=(x,id)=>names[id]||x.body?.[+id]?.title||x.steps?.[+id]?.title
const safePart=(x,n)=>typeof n==='string'&&(/^\d+$/.test(n)||Object.hasOwn(names,n))&&!!sectionName(x,n)
const findSection=(x,n)=>safePart(x,n)?n:'top'
const words=s=>s.toLowerCase().split(/\s+\/\s+/)
export function matching(terms,q,full=false){
 q=q.trim().toLowerCase()
 const rank=t=>[t[0],t[1]].some(w=>words(w).includes(q))?0:
      t.slice(0,2).some(w=>w.toLowerCase().startsWith(q))?1:2
 const matches=terms.filter(t=>t.slice(0,full?3:2).some(w=>w.toLowerCase().includes(q)))
 return q?matches.sort((a,b)=>rank(a)-rank(b)):matches
}
export function makeReader({db,state,items,esc,ic,link,modal,save,scheduled}){
 const all=new Map(items.map(x=>[x.id,x]))
 const glossary=new Map(db.terms.map(t=>[t[0],t]))
 const app=()=>document.querySelector('.article')
 const note=()=>document.getElementById('note')
 const current=()=>all.get(location.hash.split('/')[2])
 const segments=()=>location.hash.split('/').slice(3)
 const route=()=>{
   const parts=segments()
   return parts[0]?.startsWith('study-')&&parts[1]==='at'?parts.slice(1):parts
 }
 const data=()=>state.reader??={points:{},notes:{},show:true}
 const marked=(x,id)=>app()?.querySelector('[data-section="'+findSection(x,id)+'"]')
 let section='top',last=null,cleanUp=()=>{}
 function format(id,part){
   const x=all.get(id),path=here(x)
   const tag=acceptable(x,data().points[id])?.task
   return path+(scheduled(path,tag)?'/'+tag:'')+'/at/'+findSection(x,part)
 }
 function resumeTask(path){
   const x=all.get(state.last)
   if(!x||state.done[x.id])return path
   const p=acceptable(x,data().points[x.id])
   if(!p||p.part==='top'||!scheduled(here(x),p.task)||path!==here(x)+'/'+p.task)return path
   return format(x.id,p.part)
 }
 function mapWords(x){
   const marks=new Map()
   const texts=(x.body||x.steps||[]).map(p=>p.text)
   if(data().show!==false){
     for(const [index,entry] of (db.anchors[x.id]||[]).entries()){
       for(const word of entry.match){
         const label=entry.scope==='code'?'code':texts.findIndex(s=>s.includes(word))
         const s=label==='code'?x.code:texts[label]
         if(!s?.includes(word))continue
         if(!marks.has(label))marks.set(label,[])
         marks.get(label).push({start:s.indexOf(word),word,index,entry})
       }
     }
   }
   return (label,s)=>{
     if(!marks.has(label))return esc(s)
     let offset=0,out=''
     for(const {start,word,index,entry} of marks.get(label).sort((a,b)=>a.start-b.start)){
       if(start<offset)continue
       out+=esc(s.slice(offset,start))+`<button type="button" class="rdWord" data-meaning="${index}" title="解释${esc(entry.term)}" aria-haspopup="dialog">${esc(word)}</button>`
       offset=start+word.length
     }
     return out+esc(s.slice(offset))
   }
 }
 function record(){
   const id=replay.find(k=>document.querySelector('#'+k+'Lab[data-state=ready]'))
   if(!id)return null
   const root=document.querySelector('#'+id+'Lab')
   return {id,tick:+root.dataset.tick,mode:root.dataset.mode}
 }
 function revive(item){
   if(!item||!replay.includes(item.id))return false
   const parent=document.getElementById(item.id+'Lab')
   if(!parent||parent.dataset.state!=='ready')return false
   const input=parent.querySelector('input[type=range]')
   if(!input)return false
   parent.querySelector('#'+item.id+(item.mode==='fault'?'Fault':'Normal')).click()
   if(item.tick>Number(input.max))return false
   input.value=item.tick
   input.dispatchEvent(new Event('input',{bubbles:true}))
   return true
 }
 function acceptable(x,point){
   if(!x||!point||!safePart(x,point.part)||point.version!==(x.commit||x.title))return null
   const item=point.play
   const ok=item&&replay.includes(item.id)&&hasTrack(item.id,x)&&Number.isInteger(item.tick)&&item.tick>=0&&
     ['normal','fault'].includes(item.mode)&&item.tick<tracks[item.id][item.mode]
   return {part:point.part,version:point.version,task:scheduled(here(x),point.task)?point.task:undefined,play:ok?{id:item.id,tick:item.tick,mode:item.mode}:null}
 }
 function currentPoint(x){
   return {part:section,version:x.commit||x.title,task:last?.task,play:record()}
 }
 function remember(x){
   if(!x||!app()||!last||last.id!==x.id||last.peek)return
   data().points[x.id]=currentPoint(x)
   save()
 }
 function merge(incoming){
   if(!incoming||typeof incoming!=='object')return
   for(const item of items){
     for(const k of ['points','notes']){
       if(k==='notes'&&!state.notes[item.id])continue
       const point=acceptable(item,incoming[k]?.[item.id])
       if(point&&!data()[k][item.id])data()[k][item.id]=point
     }
   }
 }
 function label(x,point){
   return esc(sectionName(x,point.part))+(point.part==='work'&&point.play?' · '+(point.play.mode==='fault'?'注错':'原版')+'第 '+(point.play.id==='apbi2s'?(point.play.tick+1)+' 笔':point.play.tick+' 拍'):'')
 }

 function peekTarget(x){
   const [mode,id,part]=route()
   const o=all.get(id)
   if(mode==='recall')return 'study/review/'+x.id
   if(mode==='peek'&&o)return format(o.id,part)
   return ''
 }
 function peek(to,part){
   const x=current()
   if(!x||!app()||x.id===to.id)return here(to)
   const [mode,id,parent]=route()
   if(mode==='peek'&&all.has(id))return to.id===id?format(id,parent):here(to)+'/peek/'+id+'/'+findSection(all.get(id),parent)
   return here(to)+'/peek/'+x.id+'/'+findSection(x,part||section)
 }
 function header(x){
   const focus=peekTarget(x)
   const count=db.anchors[x.id]?.length
   let back=''
   if(focus){
     const origin=all.get(route()[1])
     const hint=origin?esc(origin.title)+' · '+esc(sectionName(origin,findSection(origin,route()[2]))):'继续间隔复习'
     back=link(focus,ic('ArrowLeft',16)+'<span>回到'+(origin?'原课':'复习题')+'　'+hint+'</span>','rdReturn')
   }
   const control=count?`<button id="rdShow" aria-pressed="${data().show!==false}">${ic('BookOpen',15)}${data().show===false?'显示 '+count+' 处讲解':'点虚线词看讲解 · '+count+' 处'}</button>`:''
   const saved=acceptable(x,data().points[x.id])
   const resume=!focus&&saved&&saved.part!=='top'&&!route()[0]?link(format(x.id,saved.part),'上次读到 '+label(x,saved),'rdPart'):''
   return back+`<div class="rdTools">${control}${resume}<button id="rdToNote">${ic('PenLine',14)}${state.notes[x.id]?'查看笔记':'写笔记'}</button></div>`
 }
 function resume(primary){
   const x=all.get(state.last)
   if(!x||state.done[x.id])return ''
   const p=acceptable(x,data().points[x.id])
   if(!p||p.part==='top'){
     if(!p||primary===here(x)||primary?.startsWith(here(x)+'/'))return ''
     return link(here(x),ic('BookOpen',17)+'<span><b>最近打开</b>　'+esc(x.title)+'</span>'+ic('ArrowRight',16),'rdResume card')
   }
   return link(format(x.id,p.part),ic('BookOpen',17)+'<span><b>接着读</b>　'+esc(x.title)+' · '+label(x,p)+'</span>'+ic('ArrowRight',16),'rdResume card')
 }
 function notes(q){
   if(!q)return ''
   const hits=[]
   for(const x of items){
     const original=state.notes[x.id]||''
     const i=original.toLowerCase().indexOf(q)
     if(i<0)continue
     const text=(i>12?'…':'')+original.slice(Math.max(0,i-12),i+q.length+24)+(i+q.length+24<original.length?'…':'')
     hits.push(link(here(x)+'/note',ic('PenLine',16)+'<div><b>'+esc(x.title)+'</b><p>'+esc(text)+'</p></div><small>笔记</small>','rdHit'))
   }
   return hits.length?'<details class="rdMatches" open><summary>学习笔记 · '+hits.length+'</summary>'+hits.join('')+'</details>':''
 }
 function describe(x,b){
   const entry=db.anchors[x.id][+b.dataset.meaning]
   const t=glossary.get(entry.term)
   const key=b.closest('[data-section]')?.dataset.section||'top'
   const to=all.get(entry.to)
   section=key
   remember(x)
   modal(`<div id="rdDefinition">
     <small>${esc(t[3])}</small><h2>${esc(t[0])}</h2><h3>${esc(t[1])}</h3>
     <p>${esc(t[2])}</p>
     <div class="rdExample"><code>${esc(b.textContent)}</code><p>${esc(entry.tip)}</p></div>
     <button class="sub" id="rdSaveWord">${ic('PenLine',16)}记到本课笔记</button>
     ${link(peek(to,key),'补读 · '+esc(to.title)+' '+ic('ArrowRight',15),'rdMore')}
     <button class="primary" data-action="close">继续读本课</button>
   </div>`)
   const store=document.getElementById('rdSaveWord')
   const phrase=t[0]+'（'+t[1]+'）　'+entry.tip
   function update(){
     if(note().value.includes(phrase)){
       store.textContent='已记入本课笔记'
       store.disabled=true
     }
   }
   update()
   store.onclick=()=>{
     const field=note()
     const next=(field.value?field.value+'\n':'')+phrase
     if(next.length>field.maxLength){store.textContent='笔记空间已满';return}
     section=key
     field.value=next
     field.dispatchEvent(new Event('input',{bubbles:true}))
     update()
   }
 }
 function bookmark(x){
   const n=note()
   if(!n)return
   if(n.value.trim())data().notes[x.id]=currentPoint(x)
   else delete data().notes[x.id]
   const p=acceptable(x,data().notes[x.id])
   const btn=document.getElementById('rdNoteMark')
   if(btn){
     btn.hidden=!p
     if(p)btn.innerHTML=ic('ArrowLeft',14)+'写笔记时 · '+label(x,p)
   }
 }
 function before(){
   cleanUp()
   cleanUp=()=>{}
   if(last)remember(all.get(last.id))
   last=null
 }
 function isAside(x){
   return !!peekTarget(x)||route()[0]==='note'
 }

 function attach(x){
   if(!x||!app())return
   const article=app()
   const [mode,id]=route()
   section=mode==='at'?findSection(x,id):'top'
   const tag=segments()[0]
   last={id:x.id,peek:isAside(x),task:scheduled(here(x),tag)?tag:undefined}
   let suspended=false,wait,saveTimer,observer,frame=0
   const btn=document.getElementById('rdNoteMark')
   const saved=acceptable(x,data().notes[x.id])
   const point=acceptable(x,data().points[x.id])
   function goto(part,replayPoint){
     const target=marked(x,part)
     if(!target)return
     const box=replayPoint&&part==='work'?document.getElementById(replayPoint.id+'Lab'):null
     section=part
     if(replayPoint)revive(replayPoint)
     ;(box||target).scrollIntoView({block:'start'})
     target.classList.remove('rdFlash')
     requestAnimationFrame(()=>target.classList.add('rdFlash'))
   }
   function viewNote(){
     suspended=true
     note().scrollIntoView({block:'center'})
     note().focus({preventScroll:true})
   }
   document.getElementById('rdToNote').onclick=viewNote
   if(saved){
     btn.hidden=false
     btn.innerHTML=ic('ArrowLeft',14)+'写笔记时 · '+label(x,saved)
   }
   btn.onclick=()=>{
     const p=acceptable(x,data().notes[x.id])
     if(p){suspended=false;goto(p.part,p.play)}
   }
   const show=document.getElementById('rdShow')
   if(show)show.onclick=()=>{
     data().show=data().show===false
     save()
     const render=mapWords(x)
     for(const n of article.querySelectorAll('p[data-section]')){
       const k=+n.dataset.section
       n.innerHTML=render(k,x.body[k].text)
     }
     const code=article.querySelector('.snippet pre')
     if(code)code.innerHTML=render('code',x.code)
     show.setAttribute('aria-pressed',data().show)
     const quantity=db.anchors[x.id].length
     show.innerHTML=ic('BookOpen',15)+(data().show?'点虚线词看讲解 · '+quantity+' 处':'显示 '+quantity+' 处讲解')
   }
   article.addEventListener('click',e=>{
     if(e.target.closest('#edge [data-action]')&&x.id==='edge'){
       clearTimeout(saveTimer)
       section='work'
       remember(x)
     }
     if(e.target.closest('[data-rd-work-note]')){
       clearTimeout(saveTimer)
       section='work'
       remember(x)
       viewNote()
       return
     }
     const b=e.target.closest('[data-meaning]')
     if(b)describe(x,b)
   })
   function scroll(){
     if(frame||!article.isConnected)return
     frame=requestAnimationFrame(()=>{
       frame=0
       if(!article.isConnected||suspended||document.querySelector('dialog[open]'))return
       const max=Math.max(125,Math.min(230,innerHeight*.33))
       let key='top'
       for(const el of article.querySelectorAll('[data-section]')){
         if(el.getBoundingClientRect().top>max)break
         key=el.dataset.section
       }
       if(key!==section){
         section=key
         clearTimeout(saveTimer)
         saveTimer=setTimeout(()=>remember(x),350)
       }
     })
   }
   const manual=()=>{suspended=false}
   const hold=()=>{if(innerWidth<=800&&note().getBoundingClientRect().top<innerHeight)suspended=true}
   note().addEventListener('focus',hold)
   const refresh=()=>remember(x)
   const reset=()=>{
     observer?.disconnect()
     clearTimeout(wait)
   }
   function start(){
     if(!article.isConnected)return
     const p=mode==='note'?saved:mode==='at'?point:null
     if(mode==='note'&&p)section=p.part
     const widget=p?.play&&article.querySelector('#'+p.play.id+'Lab')
     const showTarget=()=>{
       reset()
       if(!article.isConnected)return
       if(mode==='note'){
         revive(p?.play)
         viewNote()
       }else if(mode==='at')goto(findSection(x,id),p?.play)
     }
     if(widget?.dataset.state==='loading'){
       observer=new MutationObserver(()=>{if(widget.dataset.state!=='loading')showTarget()})
       observer.observe(widget,{attributes:true,attributeFilter:['data-state']})
       wait=setTimeout(showTarget,3000)
     }else showTarget()
   }
   if(mode==='note'||mode==='at')requestAnimationFrame(start)
   window.addEventListener('scroll',scroll,{passive:true})
   window.addEventListener('wheel',manual,{passive:true})
   window.addEventListener('touchstart',manual,{passive:true})
   window.addEventListener('pagehide',refresh)
   cleanUp=()=>{
     reset()
     if(frame)cancelAnimationFrame(frame)
     clearTimeout(saveTimer)
     window.removeEventListener('scroll',scroll)
     window.removeEventListener('wheel',manual)
     window.removeEventListener('touchstart',manual)
     window.removeEventListener('pagehide',refresh)
   }
 }
 return {attach,before,bookmark,header,isAside,mapWords,merge,notes,peek,resume,resumeTask}
}
