// Independent from the browser and the server. Node 18+, no package.json needed.
import assert from 'node:assert/strict'
import test from 'node:test'
import {readFile} from 'node:fs/promises'
const src=await readFile(new URL('../web/syllabus.js',import.meta.url))
const {newStudy,remember,mistakes,calendar,defaults,mergeStudy,recallQueue,plus}=
  await import('data:text/javascript;base64,'+src.toString('base64'))
const today='2027-01-05',tomorrow=plus(today,1)
const fresh=()=>({study:newStudy(),wrong:{},done:{}})
const item={id:'edge'}
const record=(s,variant,ok,day=today,review=true,pick=variant?0:2)=>
  remember(s,item.id,ok,ok?(variant?2:1):pick,day,variant,review)
function both(){
  const s=fresh()
  record(s,false,true,plus(today,-1),false)
  record(s,true,false)
  record(s,false,false,today,false)
  return s
}
function restore(data,day=today,s=fresh()){
  mergeStudy(s,structuredClone(data),[],[item.id],day)
  return s
}
for(const variant of [false,true]){
  test((variant?'transfer':'original')+' first, second miss persists until its own correction',()=>{
    const s=both()
    const slots=mistakes(s.study.memory.edge)
    assert.equal(slots.base.choice,2)
    assert.equal(slots.variant.choice,0)
    assert(slots.base.pending&&slots.variant.pending)
    const x=record(s,variant,true)
    assert(x.pending&&x.stage===0&&x.variant===!variant)
    assert.equal(x.choice,variant?2:0)
    assert.equal(x.due,today)
    const key=variant?'variant':'base',other=variant?'base':'variant'
    assert.equal(mistakes(x)[key].fixed,today)
    assert(mistakes(x)[other].pending)
    const r=restore(s.study)
    assert.deepEqual(r.study,s.study)
    assert(record(r,variant,true).pending,'a second correct answer to the same question cannot clear the other')
    const m=record(r,!variant,true)
    assert(!m.pending&&m.stage===1&&m.errors===2)
    assert.equal(m.due,tomorrow)
    assert.equal(mistakes(m)[key].fixed,today)
    assert.equal(mistakes(m)[other].fixed,today)
    assert.deepEqual(r.study.reviews,{[today]:1})
    assert.equal(record(r,!variant,true).stage,1)
    assert.equal(record(r,true,true,tomorrow).stage,2)
    assert.equal(r.study.memory.edge.due,'2027-01-09')
    assert.deepEqual(r.study.reviews,{[today]:1,[tomorrow]:1})
  })
}
test('only the matching branch changes on a new miss or a correction on a later day',()=>{
  const s=both()
  let m=record(s,true,false,tomorrow,true,1)
  assert.equal(mistakes(m).variant.choice,1)
  assert.equal(mistakes(m).base.choice,2)
  assert.equal(mistakes(m).base.lastMiss,today)
  assert.equal(m.errors,3)
  m=record(s,true,true,tomorrow)
  assert.equal(m.lastMiss,today)
  assert.equal(recallQueue(s,[item])[0].date,today)
  m=record(s,false,true,plus(today,2))
  assert.equal(m.due,plus(today,3))
  assert.equal(mistakes(m).variant.fixed,tomorrow)
  assert.equal(mistakes(m).base.fixed,plus(today,2))
  assert.deepEqual(restore(s.study,plus(today,2)).study,s.study)
})
test('single review slot, no extra daily allowance consumed and no change in planned minutes',()=>{
  const s=both()
  for(const phase of [0,1,2]){
    const a=s.study
    const q=recallQueue(s,[item,{id:'binary'}])
    assert.equal(q.length,1)
    const {spent,sessions}=calendar(today,defaults(false),[],()=>false,a,q)
    assert.equal(spent,3)
    assert.equal(sessions[0].pairs.length,phase===2?0:1)
    assert.equal(sessions[0].minutes,phase===2?0:3)
    if(phase!==2)record(s,phase===0,true)
  }
  assert.deepEqual(s.study.reviews,{[today]:1})
  assert.deepEqual(s.done,{})
})
test('old backups: active transfer survives direct original answer and original miss/repair',()=>{
  const old={stage:0,last:today,due:today,attempts:2,errors:1,lastMiss:today,firstMiss:today,
             lastReview:today,pending:true,variant:true,choice:0}
  const archive={memory:{edge:old},reviews:{[today]:1}}
  const s=restore(archive)
  assert.deepEqual(mistakes(s.study.memory.edge).variant,{choice:0,lastMiss:today,pending:true})
  assert(record(s,false,true,today,false).pending)
  record(s,false,false,today,false)
  const m=record(s,false,true,today,false)
  assert(m.pending&&m.variant&&m.choice===0)
  assert(mistakes(m).variant.pending&&!mistakes(m).base.pending)
  assert.deepEqual(restore(s.study).study,s.study)
  record(s,true,true)
  const once=structuredClone(s.study)
  restore(archive,today,s)
  assert.deepEqual(s.study,once)
})
test('old fixed, missing legacy option and date, malformed nested entries',()=>{
  const item={stage:1,last:today,due:tomorrow,attempts:2,errors:1,fixed:today,pending:false}
  const s=restore({memory:{edge:item}})
  assert.equal(mistakes(s.study.memory.edge).base.fixed,today)
  record(s,true,false)
  const copy=restore(JSON.parse(JSON.stringify(s.study)))
  assert.equal(mistakes(copy.study.memory.edge).base.fixed,today)
  assert(mistakes(copy.study.memory.edge).variant.pending)
  for(const patch of [{choice:-1},{choice:3},{choice:'0'},{lastMiss:tomorrow},{lastMiss:'<b>'},
                      {fixed:today},{pending:'yes'}]){
    const bad=both().study
    Object.assign(bad.memory.edge.misses.variant,patch)
    const m=restore(bad).study.memory.edge
    assert.equal(mistakes(m).variant,undefined)
    assert(mistakes(m).base.pending)
  }
  const bad=both().study
  bad.memory.edge.misses.base.pending=false
  bad.memory.edge.misses.irrelevant={pending:true}
  const m=restore(bad).study.memory.edge
  assert.deepEqual(Object.keys(mistakes(m)),['base'])
  assert(mistakes(m).base.pending)
})
test('all 4,096 six-answer histories round-trip without crossing corrections or adding minutes',()=>{
  for(let n=0;n<4096;n++){
    const s=fresh(),pending=[false,false]
    for(let i=0;i<6;i++){
      const t=(n>>(i*2))&3,variant=(t>>1),ok=!!(t&1)
      pending[variant]=!ok
      const m=record(s,!!variant,ok)
      const slots=mistakes(m)
      assert.equal(!!slots.base?.pending,pending[0])
      assert.equal(!!slots.variant?.pending,pending[1])
      assert.equal(m.pending,pending.includes(true))
      assert.equal(m.stage,m.pending?0:1)
    }
    assert.deepEqual(s.study.reviews,{[today]:1})
    // A never-missed quiz has no variant field until the v1 importer adds false.
    s.study.memory.edge.variant??=false
    assert.deepEqual(restore(s.study).study,s.study)
  }
})
