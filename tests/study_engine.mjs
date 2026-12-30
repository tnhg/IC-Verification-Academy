// Run with Node 18+ against the local course server: node tests/study_engine.mjs [port]
// Only GET /api/library. Progress, dates and imported backups stay in memory.
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import test from 'node:test'

const port=Number(process.argv[2]??38180)
assert(Number.isInteger(port)&&port>0&&port<65536,'Expected a local server port')
const res=await fetch('http://127.0.0.1:'+port+'/api/library',{signal:AbortSignal.timeout(15000)})
assert.equal(res.status,200,'GET /api/library')
const db=await res.json()
// The web app treats .js as ES modules. Load the same bytes without package.json.
const source=await readFile(new URL('../web/syllabus.js',import.meta.url))
const {syllabus,calendar,reading,met,newStudy,remember,mergeStudy,recallQueue,
       defaults,validPrefs,weekday,nextDate,plus,dateOK}=
  await import('data:text/javascript;base64,'+source.toString('base64'))

const lessons=[...db.chapters.flatMap(c=>c.lessons),...db.source,...db.jobs.lessons]
const groups=['practice','workshop','stimulus','constraints','methods','scorecode','assertions','properties','bins','reorder']
const exercises=groups.flatMap(lab=>db[lab==='practice'?'exercises':lab].map(x=>
  ({...x,lab,question:x.question||x.summary||x.task})))
const quizItems=[...lessons,...db.projects]
const quizIds=quizItems.map(x=>x.id)
const traffic=db.projects.find(x=>x.id==='traffic').commit
const rows=syllabus(db,lessons,db.projects,exercises)
const tasks=rows.filter(u=>u.work!==undefined)
const keys=xs=>xs.map(x=>x.key)
const sum=xs=>xs.reduce((n,x)=>n+x.min,0)
const today='2026-12-31'
const fresh=()=>({study:newStudy(),done:{},ran:{},predict:{},diagnosed:{},wrong:{}})
const complete=(s,p,work=()=>false)=>u=>!!met(u,s,p,work,traffic)
const offline=defaults(false),live=defaults(true)
const marks=Object.fromEntries(rows.map(u=>[u.key,today]))
// A non-fitting unit would make a full calendar impossible at the minimum budget.
assert(rows.length>0)
for(const u of rows)assert(Number.isInteger(u.min)&&u.min>0&&u.min<=15,u.key+' needs '+u.min+' min')

test('All library items have stable, distinct steps and declared time budgets',()=>{
  assert.equal(db.study.length,12)
  assert.equal(db.weeks.length,12)
  assert.equal(new Set(keys(rows)).size,rows.length)
  const ids=quizIds.concat(exercises.map(x=>x.id))
  assert.equal(new Set(ids).size,ids.length)
  assert.deepEqual(keys(syllabus(db,lessons.slice().reverse(),db.projects.slice().reverse(),exercises)),keys(rows))
  for(const u of rows){
    assert([u.key,u.route,u.title,u.what].every(s=>typeof s==='string'&&s.trim()),u.key)
    assert(u.topic>=1&&u.topic<=12,u.key)
  }
  assert.deepEqual(rows.filter(u=>u.key.startsWith('task.')).map(u=>u.route),
    ['first','wave','map','assemble/1','assemble/2','assemble/3','assemble/4','runs','runs/closure','runs/signoff'])
  assert.deepEqual(rows.filter(u=>u.quiz).map(u=>u.quiz).sort(),quizIds.slice().sort())
  for(const lesson of lessons){
    const units=rows.filter(u=>u.lesson===lesson.id)
    assert.equal(sum(units),lesson.minutes,lesson.id)
    assert.equal(units.at(-1).quiz,lesson.id)
    assert(units.every(u=>u.route==='lesson/'+lesson.id&&lesson.body[u.section]),lesson.id)
  }
  for(const project of db.projects){
    const units=rows.filter(u=>u.project===project.id)
    assert.equal(sum(units),project.minutes,project.id)
    assert(units.every((u,i)=>u.route==='project/'+project.id&&u.version===project.commit&&u.part===i),project.id)
    assert(units.some(u=>u.file!==undefined)&&units.every(u=>u.file===undefined||project.files[u.file]),project.id)
    assert.equal(units.at(-3).log,true)
    assert.equal(units.at(-2).quiz,project.id)
    assert.equal(units.at(-1).run,true)
  }
  assert.deepEqual(rows.filter(u=>u.debug).map(u=>u.route).sort(),db.faults.map(f=>'debug/'+f.project).sort())
  for(const x of exercises){
    const units=rows.filter(u=>u.ex===x.id)
    const real=['workshop','stimulus','methods','scorecode','constraints','properties','bins'].includes(x.lab)
    assert.equal(units.length,real?2:1,x.id)
    assert(units.every(u=>u.route===x.lab+'/'+x.id),x.id)
    if(real)assert(units[0].prep&&units[0].manual,x.id)
    assert.equal(units.at(-1).sim,real,x.id)
    assert.equal(units.at(-1).lab,x.lab)
  }
  for(const [i,w] of db.weeks.entries()){
    const work=tasks.filter(u=>u.work===i)
    const indices=work.flatMap(u=>[u.step,u.step+1].filter(n=>n<=w.tasks.length))
    assert.deepEqual(indices,w.tasks.map((_,n)=>n+1),w.title)
    assert(work.every(u=>u.route==='weeks/'+(i+1)&&u.topic===i+1))
    assert.equal(work.filter(u=>!u.manual).length,1,w.title)
    assert(!work.at(-1).manual)
    assert(w.lessons.filter(id=>Object.hasOwn(db.revisit,id)).length>=2,w.title)
  }
  console.log(lessons.length,'lessons,',db.projects.length,'projects,',exercises.length,
              'exercises,',db.faults.length,'debug cases,',tasks.length,'work steps,',rows.length,'total steps')
})

test('Civil dates, leap years, rest days and preferences',()=>{
  assert.equal(plus(today,1),'2027-01-01')
  assert.equal(plus('2028-03-01',-1),'2028-02-29')
  assert.equal(plus('2028-02-28',2),'2028-03-01')
  assert.equal(weekday(today),3)
  assert.equal(weekday('2027-01-03'),6)
  assert.equal(nextDate(today,[0,2]),'2027-01-04')
  assert.equal(nextDate(today,[3]),'2027-01-07')
  assert(dateOK('2028-02-29'))
  for(const day of [null,1,'','2026-2-01','2026-02-29','2026-12-32','2027-01-01T00:00:00Z'])assert(!dateOK(day))
  for(const change of [{minutes:0},{minutes:'30'},{minutes:31},{live:1},{days:[]},{days:[1,1]},
                       {days:[0,7]},{days:[-1]},{days:[1.5]},{days:['3']},{days:null}]){
    assert(!validPrefs({...live,...change}),JSON.stringify(change))
  }
})

test('Every remaining step fits once, in order, in all 30 calendar configurations',()=>{
  for(const enabled of [true,false])for(const minutes of [15,30,45,60,90]){
    for(const days of [[3],[0,2,4],[0,1,2,3,4,5,6]]){
      const p={live:enabled,minutes,days}
      assert(validPrefs(p))
      const s=fresh(),expected=rows.filter(u=>enabled||!u.run)
      const plan=calendar(today,p,rows,complete(s,p),s.study,[])
      assert.equal(plan.sessions[0].date,days.includes(3)?today:'2027-01-01')
      assert.deepEqual(keys(plan.visible),keys(expected))
      assert.deepEqual(keys(plan.sessions.flatMap(day=>day.slots)),keys(expected))
      assert.equal(plan.left,sum(expected))
      assert.equal(plan.spent,0)
      assert.equal(plan.done.length,0)
      let previous=''
      for(const day of plan.sessions){
        assert(day.slots.length>0)
        assert(days.includes(weekday(day.date))&&day.date>previous)
        if(previous)assert.equal(day.date,nextDate(previous,days))
        assert.equal(day.minutes,sum(day.slots))
        assert(day.minutes+day.taken<=minutes)
        previous=day.date
      }
      assert.deepEqual(s,fresh())
    }
  }
})

test('Reading and imported marks never earn a quiz, run, diagnosis, prediction or work submission',()=>{
  const s=fresh(),before=fresh()
  mergeStudy(s,{marks,credits:marks,done:marks,ran:marks,predict:marks,diagnosed:marks},rows,quizIds,today)
  for(const u of rows){
    const canMark=!!u.manual||!!(u.sim&&!u.run)
    assert.equal(!!s.study.marks[u.key],canMark,u.key)
    assert.equal(!!reading(u,offline),canMark,u.key)
    assert.equal(complete(s,offline)(u),canMark,u.key)
    assert.equal(complete(s,live)(u),!!u.manual,u.key)
  }
  const plan=calendar(today,offline,rows,complete(s,offline),s.study,[])
  assert(!plan.visible.some(u=>u.run))
  assert.deepEqual({...s,study:before.study},before)
  // Even direct local marks on protected steps cannot satisfy the evidence checks.
  s.study.marks={...marks}
  for(const u of rows.filter(u=>u.run||u.quiz||u.first||u.debug||(!u.manual&&u.work!==undefined))){
    assert(!complete(s,offline)(u),u.key)
  }
  for(const x of db.projects){
    const run=rows.find(u=>u.project===x.id&&u.run)
    const quiz=rows.find(u=>u.quiz===x.id)
    s.done[x.id]=true
    s.ran[x.id]='older revision'
    assert(complete(s,live)(quiz)&&!complete(s,live)(run),x.id)
    s.ran[x.id]=x.commit
    assert(complete(s,live)(run),x.id)
  }
  const first=rows.find(u=>u.first)
  s.first={commit:'older revision',solved:true}
  assert(!complete(s,live)(first))
  const stages=rows.filter(u=>u.assembly!==undefined)
  assert.deepEqual(stages.map(u=>u.assembly),[0,1,2,3])
  s.assembly={version:'stale',passed:{0:[1,0],1:[2,1],2:[1,0],3:[0,1]}}
  assert(stages.every(u=>!complete(s,offline)(u)))
  s.assembly.version=db.assembly.version
  assert(stages.every(u=>complete(s,live)(u)&&complete(s,offline)(u)))
  s.first.commit=traffic
  assert(complete(s,live)(first))
  for(const id of quizIds)s.done[id]=true
  for(const x of exercises)s.predict[x.id]=true
  for(const f of db.faults)s.diagnosed[f.project]=true
  const full=calendar(today,live,rows,complete(s,live,()=>true),s.study,[])
  assert.equal(full.left,0)
  assert.equal(full.done.length,rows.length)
  assert.equal(full.sessions.flatMap(day=>day.slots).length,0)
})

test('A correction, a delayed retrieval, same-day clicks and a missed transfer are distinct',()=>{
  const s=fresh()
  const answer=(date,correct=true,variant=false,review=true)=>
    remember(s,'edge',correct,correct?1:0,date,variant,review)
  const miss=answer(today,false,false,false)
  assert(miss.pending&&miss.stage===0&&miss.firstMiss===today&&miss.choice===0)
  const fixed=answer(today,true,false,false)
  assert(!fixed.pending&&fixed.fixed===today&&fixed.errors===1&&fixed.stage===1)
  assert.equal(fixed.due,'2027-01-01')
  assert.equal(answer(today).stage,1)
  assert.equal(answer(today).stage,1)
  assert.equal(s.study.reviews[today],1)
  assert.equal(answer('2027-01-01',true,false,false).stage,1)
  for(const [date,stage,due] of [['2027-01-01',2,'2027-01-04'],['2027-01-04',3,'2027-01-11'],
                                ['2027-01-11',4,'2027-01-25'],['2027-01-25',5,'']]){
    const record=answer(date)
    assert.equal(record.stage,stage)
    assert.equal(record.due,due)
    assert.equal(answer(date).stage,stage)
    assert.equal(s.study.reviews[date],1)
  }
  assert.equal(recallQueue(s,quizItems).length,0)
  const again=answer('2027-02-01',false,true)
  assert(again.pending&&again.variant&&again.firstMiss===today&&again.errors===2)
  assert(answer('2027-02-01',true,false,false).pending)
  const repaired=answer('2027-02-01',true,true)
  assert(!repaired.pending&&repaired.due==='2027-02-02')
  assert.equal(s.study.reviews['2027-02-01'],1)
  assert.equal(answer('2027-02-11').due,'2027-02-14')
  assert.deepEqual(s.done,{})
})

test('Review priorities and daily caps account for time already spent',()=>{
  const s=fresh()
  s.wrong.reset=true // Old progress has no dates.
  remember(s,'binary',false,1,today)
  remember(s,'sva',true,1,'2026-12-24')
  remember(s,'job-ticket',true,1,today)
  s.wrong[exercises[0].id]=true
  const queue=recallQueue(s,[...quizItems,...exercises])
  assert.equal(queue.find(q=>q.x.id==='reset').date,'')
  const plan=()=>calendar(today,live,rows,complete(s,live),s.study,queue)
  const first=plan().sessions[0]
  assert.deepEqual(first.pairs.map(q=>q.x.id),['reset','binary'])
  assert.equal(first.minutes,sum(first.slots)+6)
  assert(first.pairs.every(q=>q.repairs))
  assert(!plan().sessions.flatMap(s=>s.slots).some(u=>['binary','reset'].includes(u.quiz)))
  assert(first.minutes<=live.minutes)
  const edge=rows.find(u=>u.quiz==='edge')
  s.done.edge=true
  s.study.credits[edge.key]=today
  s.study.reviews[today]=1
  const next=plan(),day=next.sessions[0]
  assert.deepEqual(keys(next.used),[edge.key])
  assert.equal(day.taken,edge.min+3)
  assert.equal(next.spent,day.taken)
  assert.equal(day.pairs.length,1)
  assert.equal(day.minutes,sum(day.slots)+3)
  assert(day.minutes+day.taken<=live.minutes)
  assert(!next.sessions.slice(1).some(d=>d.pairs.length))
  s.study.reviews[today]=2
  assert.equal(plan().sessions[0].pairs.length,0)
  const short=calendar(today,{...live,minutes:15},rows,complete(s,live),s.study,queue)
  assert.equal(short.sessions[0].minutes,0)
  assert.equal(short.sessions[1].date,'2027-01-01')
  const late=calendar('2027-01-02',live,rows,complete(s,live),s.study,queue)
  assert.equal(late.sessions[0].date,'2027-01-04')
  assert.equal(late.spent,0)
  const dated=queue.filter(q=>!q.pending)
  const reviewsOnly=calendar(today,live,[],()=>false,newStudy(),dated)
  assert.deepEqual(reviewsOnly.sessions[0].pairs.map(q=>q.x.id),['sva'])
})

test('Import accepts genuine progress once, never overwrites a newer result or local preferences',()=>{
  const s=fresh(),archive=fresh()
  const key=rows.find(u=>u.manual).key
  archive.study.prefs={minutes:45,days:[6,0,3],live:false}
  archive.study.lastWork=11
  archive.study.marks[key]=archive.study.credits[key]=today
  remember(archive,'edge',false,2,'2026-12-25',true,true)
  remember(archive,'binary',true,0,'2026-12-28',false,true)
  for(const d of ['2026-11-01','2026-11-02','2026-11-05','2026-11-12','2026-11-26']){
    remember(archive,'reset',true,1,d,false,true)
  }
  const payload=JSON.parse(JSON.stringify(archive.study))
  const restore=()=>mergeStudy(s,payload,rows,quizIds,today)
  restore()
  const once=structuredClone(s.study)
  assert.deepEqual(once.prefs,{minutes:45,days:[0,3,6],live:false})
  assert.equal(once.lastWork,11)
  assert.equal(once.marks[key],today)
  assert.equal(once.credits[key],today)
  assert(once.memory.edge.pending&&once.memory.edge.variant&&once.memory.edge.choice===2)
  assert.equal(once.memory.binary.due,'2026-12-29')
  assert.equal(once.memory.reset.stage,5)
  assert.deepEqual(once.reviews,archive.study.reviews)
  restore()
  assert.deepEqual(s.study,once)
  remember(s,'edge',true,1,today,true,true)
  s.study.prefs=live
  s.study.lastWork=0
  restore()
  assert.equal(s.study.lastWork,0)
  assert.deepEqual(s.study.prefs,live)
  assert(!s.study.memory.edge.pending)
  assert.equal(s.study.memory.edge.last,today)
})

test('Reject invalid, future, unknown and impossible imported records',()=>{
  const base={last:today,due:'2027-01-01',stage:1,errors:0,attempts:1,pending:false}
  const invalid=[
    {last:'2026-02-29'},{last:'2027-01-01'},{due:''},{due:'2027-01-20'},
    {attempts:0},{attempts:1_000_001},{attempts:1.5},{errors:-1},{errors:2},
    {stage:6},{stage:0.5},{stage:1,pending:true},{stage:5,attempts:5},
    {stage:5,due:''},{stage:0,pending:true,due:today},{stage:2,errors:1},
    {last:'2025-01-01',due:'2027-01-08'}
  ]
  const key=rows.find(u=>u.manual).key
  for(const patch of invalid){
    const s=fresh()
    mergeStudy(s,{memory:{edge:{...base,...patch}}},rows,quizIds,today)
    assert.deepEqual(s,fresh(),JSON.stringify(patch))
  }
  for(const incoming of [null,0,'invalid',[],{
    prefs:{...live,days:[0,0]},memory:{unknown:base},marks:{[key]:'2027-01-01',unknown:today},
    credits:{[key]:'2026-02-29'},reviews:{[today]:quizIds.length+1,'2027-01-01':1},lastWork:12
  }]){
    const s=fresh()
    mergeStudy(s,incoming,rows,quizIds,today)
    assert.deepEqual(s,fresh(),JSON.stringify(incoming))
  }
})
