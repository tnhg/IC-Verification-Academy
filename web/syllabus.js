// Calendar arithmetic uses local civil dates represented as YYYY-MM-DD strings.
// UTC is used only for adding days, so daylight-saving changes don't skew intervals.
const intervals=[1,3,7,14]
const oneDay=86400000
export const plus=(day,n)=>new Date(Date.parse(day+'T00:00:00Z')+oneDay*n).toISOString().slice(0,10)
export const weekday=day=>(new Date(day+'T00:00:00Z').getUTCDay()+6)%7
export const dateOK=s=>typeof s==='string'&&/^\d{4}-\d\d-\d\d$/.test(s)&&isFinite(Date.parse(s))&&plus(s,0)===s
export const defaults=live=>({minutes:30,days:[0,1,2,3,4],live:!!live})
export const newStudy=()=>({prefs:null,marks:{},credits:{},memory:{},reviews:{},lastWork:null})
export const validPrefs=p=>p&&[15,30,45,60,90].includes(p.minutes)&&typeof p.live==='boolean'&&
  Array.isArray(p.days)&&p.days.length>0&&p.days.length<=7&&new Set(p.days).size===p.days.length&&
  p.days.every(v=>Number.isInteger(v)&&v>=0&&v<7)
export function nextDate(s,days){
 do{s=plus(s,1)}while(!days.includes(weekday(s)))
 return s
}
// Both questions share one spaced-review slot. Older backups contain one miss only.
export function mistakes(m){
 if(!m?.errors)return {}
 if(m.misses)return m.misses
 const {choice,lastMiss,pending}=m
 return {[m.variant?'variant':'base']:{choice,lastMiss,pending,...(!pending&&m.fixed?{fixed:m.fixed}:{})}}
}
export function remember(state,id,correct,pick,day,variant=false,review=false){
 const a=state.study
 const old=a.memory[id]||{stage:0,attempts:0,errors:0}
 const m={...old,last:day,attempts:old.attempts+1}
 if(review&&old.lastReview!==day){
   m.lastReview=day
   a.reviews[day]=(a.reviews[day]||0)+1
 }
 const key=variant?'variant':'base',misses={...mistakes(old)}
 if(!correct){
   misses[key]={choice:pick,lastMiss:day,pending:true}
   m.misses=misses
   Object.assign(m,{stage:0,firstMiss:old.firstMiss||day,lastMiss:day,choice:pick,variant,
                    errors:old.errors+1,pending:true,due:day})
 }else{
   if(misses[key]?.pending){
     misses[key]={...misses[key],pending:false,fixed:day}
     m.misses=misses
   }
   const other=variant?misses.base:misses.variant
   if(other?.pending){
     // Leave the other question due. Advance only after both have been corrected.
     Object.assign(m,{variant:!variant,choice:other.choice,lastMiss:other.lastMiss})
     a.memory[id]=m
     return m
   }
   // An immediately repeated click can't substitute for a later retrieval session.
   if(old.pending)m.fixed=day
   if(!old.attempts||old.pending||!old.stage){m.stage=1;m.due=plus(day,intervals[0])}
   else if(old.due&&old.due<=day&&review){
     m.stage=Math.min(5,old.stage+1)
     m.due=m.stage===5?'':plus(day,intervals[m.stage-1])
   }
   m.pending=false
 }
 a.memory[id]=m
 return m
}
export function mergeStudy(state,incoming,all,quizIds,day){
 if(!incoming||typeof incoming!=='object')return
 const a=state.study,real=s=>dateOK(s)&&s<=day
 if(!a.prefs&&validPrefs(incoming.prefs)){
   const {minutes,live,days}=incoming.prefs
   a.prefs={minutes,live,days:days.slice().sort()}
 }
 for(const u of all){
   for(const k of ['marks','credits']){
     const d=incoming[k]?.[u.key]
     if((k==='credits'||u.manual||(u.sim&&!u.run))&&real(d)&&!a[k][u.key])a[k][u.key]=d
   }
 }
 for(const id of quizIds){
   const item=incoming.memory?.[id]
   if(!item||!real(item.last)||item.last<=(a.memory[id]?.last||'')||
      !Number.isInteger(item.stage)||item.stage<0||item.stage>5||
      !Number.isInteger(item.errors)||item.errors<0||!Number.isInteger(item.attempts)||
      item.attempts<1||item.attempts>1000000||item.errors>item.attempts||
      (item.stage===5?item.due!=='':(!dateOK(item.due)||item.due>plus(day,14)))||
      item.stage>item.attempts-item.errors||(item.pending&&!item.errors)||
      (item.stage!==5&&item.due>plus(item.last,intervals[Math.max(0,item.stage-1)]))||
      item.pending!==(item.stage===0))continue
   const {last,due,stage,errors,attempts,pending}=item
   const m={last,due,stage,errors,attempts,pending,variant:item.variant===true}
   if([0,1,2].includes(item.choice))m.choice=item.choice
   for(const k of ['firstMiss','lastMiss','fixed','lastReview'])if(real(item[k]))m[k]=item[k]
   if(errors&&item.misses){
     // The flat summary remains the fallback for older or malformed records.
     const misses={}
     for(const key of ['base','variant']){
       const row=item.misses[key]
       if(!row||typeof row.pending!=='boolean'||
          (row.choice!==undefined&&![0,1,2].includes(row.choice))||
          (row.lastMiss!==undefined&&(!real(row.lastMiss)||row.lastMiss>last))||
          (row.fixed!==undefined&&(row.pending||!real(row.fixed)||row.fixed>last||row.fixed<row.lastMiss)))continue
       const {pending,choice,lastMiss,fixed}=row
       misses[key]={pending,choice,lastMiss,...(fixed?{fixed}:{})}
     }
     const current=misses[m.variant?'variant':'base']
     if(current?.pending===pending&&current.choice===m.choice&&current.lastMiss===m.lastMiss&&
        Object.keys(misses).length<=errors&&(pending||!Object.values(misses).some(row=>row.pending)))m.misses=misses
   }
   a.memory[id]=m
 }
 for(const [k,v] of Object.entries(incoming.reviews||{})){
   if(real(k)&&Number.isInteger(v)&&v>=1&&v<=quizIds.length)a.reviews[k]=Math.max(v,a.reviews[k]||0)
 }
 if(a.lastWork===null&&Number.isInteger(incoming.lastWork)&&incoming.lastWork>=0&&incoming.lastWork<12)a.lastWork=incoming.lastWork
}
const anchors={'same-cycle':'sva-timing','next-cycle':'sva-timing',backpressure:'sva','reset-guard':'sva-reset',
 'cross-id':'id-order','same-id':'id-order',unexpected:'id-order',duplicate:'id-drain',missing:'id-drain','bad-data':'id-drain'}
const liveLabs=['workshop','stimulus','methods','scorecode','constraints','properties','bins']
const specials={
 'assemble-1':['assemble/1','组装 RAM · 启动','找到传给 run_test 的类名，再填入实际配置路径。',12],
 'assemble-2':['assemble/2','组装 RAM · 连接','接好请求和观测两条路径，对照漏连组的比较次数。',12],
 'assemble-3':['assemble/3','组装 RAM · 采样','用独立探针和监视记录核查第三笔的取值时间。',12],
 'assemble-4':['assemble/4','组装 RAM · 收尾','找出最后一次驱动之后还要等待的事件。',12],
 first:['first','第一次找错','对照正常和故障记录，选出三种错误各自违反的规则。',8],
 wave:['wave','画一条同步 FIFO 波形','先记下预测，再改变一次满时写请求，对照沿前与沿后占用量。可以只用页面参考模型。',12],
 map:['map','走读 UVM 结构图','从一个写请求跟到计分板。指出哪一项是激励，哪一项来自真实观测。',12],
 runs:['runs','规划一次小回归','对照正常任务和故障任务，写下成功的判据。未执行时明确标注为计划。',15],
 closure:['runs/closure','核查四笔定向补测','找出一笔重复和一笔新命中，核对原始日志里的等待次数。',15],
 signoff:['runs/signoff','评审六份 ALU 日志','分别判断错误计数、剩余交易和退出状态。在作品中保留证据。',15]
}
const split=(n,parts=Math.ceil(n/15))=>Array.from({length:parts},(_,i)=>Math.floor(n/parts)+(i<n%parts?1:0))
const titleFor=(x,s,n)=>n===1?x.title:x.title+' · '+(s+1)+'/'+n
// Keep identifiers stable when material is added to earlier topics.
export function syllabus(db,lessons,projects,exercises){
 const list=[],seen=new Set()
 const attached=new Map()
 for(const x of exercises){
   const id=x.lesson||anchors[x.id]
   if(!attached.has(id))attached.set(id,[])
   attached.get(id).push(x)
 }
 const all=[...lessons,...projects]
 for(const [j,unit] of db.study.entries()){
   const w=db.weeks[j],topic=j+1
   const add=(key,type,route,title,what,min,opts={})=>list.push({key,type,route,title,what,min,topic,...opts})
   function experiment(x){
     if(seen.has('lab:'+x.id))return
     seen.add('lab:'+x.id)
     const route=x.lab+'/'+x.id,actual=liveLabs.includes(x.lab)
     if(actual)add('try.'+x.id,'试做',route,x.title,'先用题内示例做一次预测，记录一个反例或待验证的输入。',12,{manual:true,ex:x.id,prep:true})
     add('lab.'+x.id,actual?'实验':'练习',route,x.title,x.question,actual?15:x.lab==='practice'?9:12,
         {ex:x.id,lab:x.lab,sim:actual,manual:false})
   }
   function project(x){
     const route='project/'+x.id,ver=x.commit.slice(0,10),key='p.'+x.id+'.'+ver
     const times=split(x.minutes,Math.min(x.files.length+4,Math.max(5,Math.ceil(x.minutes/15))))
     for(let i=0;i<times.length;i++){
       const n=times.length-i,info={project:x.id,version:x.commit,part:i}
       if(n===1)add(key+'.run','复跑',route,x.title,'在本机运行正常版本，核对输出、固定提交和通过判据。',times[i],{...info,sim:true,run:true,anchor:'run'})
       else if(n===2)add(key+'.quiz','自测',route,x.title,'根据日志和自己记录的期望值完成项目自测。',times[i],{...info,quiz:x.id,anchor:'quiz'})
       else if(n===3)add(key+'.log','查日志',route,x.title,'打开实测日志，找一行有明确输入、结果或比较数的记录。先写预测，再核对结果。',times[i],{...info,manual:true,log:true,anchor:'log'})
       else if(!i)add(key+'.intro','读规格',route,x.title,x.steps[0].title+'。'+x.steps[0].text,times[i],{...info,manual:true})
       else{
         const at=(i-1)%x.files.length
         const file=x.files[at]
         add(key+'.file.'+at,'读源码',route,file.path.split('/').pop(),file.note||'定位这个文件的输入、输出和检查点。',times[i],{...info,manual:true,file:at,context:x.title,anchor:'source'})
       }
     }
     if(x.canInject){
       const f=db.faults.find(f=>f.project===x.id)
       if(f)add('debug.'+x.id,'定位故障','debug/'+x.id,f.title,f.prompt,12,{debug:x.id})
     }
   }
   function insert(id){
     if(seen.has(id))return
     if(specials[id]){
       seen.add(id)
       const [route,title,what,min]=specials[id]
       add('task.'+id,id==='first'?'入门':'动手',route,title,what,min,id.startsWith('assemble-')?
         {assembly:Number(id.at(-1))-1,version:db.assembly.version}:{manual:id!=='first',first:id==='first'})
       return
     }
     const x=all.find(t=>t.id===id)
     if(!x)return
     seen.add(id)
     if(x.repo){project(x);return}
     const spans=split(x.minutes)
     for(const [i,min] of spans.entries()){
       const last=i===spans.length-1
       const part=x.body[Math.floor(i*x.body.length/spans.length)]
       const action=last?x.exercise:('从「'+part.title+'」开始，记下一条下一步能检验的预期。')
       add('l.'+id+'.'+i,last?'课程自测':'阅读','lesson/'+id,titleFor(x,i,spans.length),action,min,
         {lesson:id,manual:!last,quiz:last?id:null,section:Math.floor(i*x.body.length/spans.length),anchor:i?(last?'exercise':'section'):''})
     }
     for(const ex of attached.get(id)||[])experiment(ex)
   }
   for(const id of unit.order)insert(id)
   // New curriculum entries remain visible while an instructor refines their placement.
   for(const id of [...w.lessons,...w.projects])if(!db.study.some(a=>a.order.includes(id)))insert(id)
   for(const id of w.labs||[]){
     const ex=exercises.find(e=>e.id===id)
     if(ex&&!all.some(x=>x.id===(ex.lesson||anchors[id])))experiment(ex)
   }
   const total=Math.ceil(w.tasks.length/2)
   for(let n=0;n<total;n++){
     const last=n===total-1
     const lo=2*n+1,hi=Math.min(lo+1,w.tasks.length)
     add('week.'+topic+'.'+(last?'submit':n),last?'作品自评':'写作品','weeks/'+topic,
       '第 '+topic+' 周 · '+(lo===hi?'任务 '+lo:'任务 '+lo+'–'+hi),
       w.tasks.slice(lo-1,hi).map((t,i)=>(lo+i)+'. '+t).join('　')+(last?' 完成模板后逐项自评。':''),15,{work:j,manual:!last,step:lo,anchor:'work'})
   }
 }
 return list
}

// A read-through can only satisfy a reading step. Do not write to ran, predict or done.
export const reading=(u,p)=>u.manual||!!(u.sim&&!u.run&&!p.live)
export function met(u,s,p,weekOK,traffic){
 if(u.assembly!==undefined)return s.assembly?.version===u.version&&!!s.assembly?.passed?.[u.assembly]
 if(u.first)return s.first?.commit===traffic&&s.first.solved
 if(u.debug)return !!s.diagnosed[u.debug]
 if(u.run)return s.ran[u.project]===u.version
 if(u.quiz)return !!s.done[u.quiz]
 if(u.ex&&s.predict[u.ex]||u.lesson&&s.done[u.lesson])return true
 if(u.project&&s.done[u.project]&&s.ran[u.project]===u.version)return true
 if(u.work!==undefined&&weekOK(u.work))return true
 return !!(reading(u,p)&&s.study.marks[u.key])
}
export function recallQueue(state,items){
 return items.flatMap(x=>{
   const m=state.study.memory[x.id]
   const pending=!!(m?.pending||state.wrong[x.id])
   return (pending||m?.due)?[{x,m,pending,date:pending?m?.lastMiss||'':m.due}]:[]
 }).sort((a,b)=>Number(b.pending)-Number(a.pending)||a.date.localeCompare(b.date))
}
export function calendar(day,p,rows,complete,a,queue){
 const visible=rows.filter(u=>p.live||!u.run)
 const done=visible.filter(complete)
 let next=visible.filter(u=>!complete(u))
 const used=done.filter(u=>a.credits[u.key]===day)
 const total=list=>list.reduce((n,u)=>n+u.min,0)
 const spent=total(used)+3*(a.reviews[day]||0)
 const sessions=[]
 let date=p.days.includes(weekday(day))?day:nextDate(day,p.days)
 let i=0,r=0
 do{
   const now=date===day
   const taken=now?spent:0
   const slots=[],pairs=[]
   let free=p.minutes-taken
   // Today's queue is intentionally small. Future answers can change tomorrow's queue.
   if(!sessions.length){
     const cap=2-(now?a.reviews[day]||0:0)
     for(const q of queue){
       if(r>=cap||free<3)break
       if(q.x.lab||q.date>day)continue
       // A successful first correction also completes the original quiz.
       // The forecast assumes success. A miss keeps the quiz on the next plan.
       const repairs=q.pending&&!q.m?.variant&&next.some(u=>u.quiz===q.x.id)
       if(repairs)next=next.filter(u=>u.quiz!==q.x.id&&u.lesson!==q.x.id)
       pairs.push({...q,repairs})
       free-=3
       r++
     }
   }
   while(i<next.length&&free>=next[i].min){
     slots.push(next[i])
     free-=next[i].min
     i++
   }
   sessions.push({date,taken,slots,pairs,minutes:total(slots)+3*pairs.length})
   date=nextDate(date,p.days)
 }while(i<next.length)
 return {sessions,used,visible,done,spent,left:total(next)}
}
