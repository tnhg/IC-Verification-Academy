// Validate all curated course routes against a live, read-only copy of the course catalog.
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
const port=Number(process.argv[2]??38180)
assert(Number.isInteger(port)&&port>0&&port<65536)
const res=await fetch('http://127.0.0.1:'+port+'/api/library')
assert.equal(res.status,200)
const db=await res.json()
const source=await readFile(new URL('../web/search.js',import.meta.url),'utf8')
const {makeSearch}=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'))
const lessons=[...db.chapters.flatMap(c=>c.lessons),...db.source,...db.jobs.lessons]
const drills=['exercises','workshop','stimulus','constraints','methods','scorecode','assertions','properties','bins','reorder']
const items=[...lessons,...db.projects,...drills.flatMap(lab=>db[lab].map(x=>({...x,lab,
  subtitle:x.summary||x.question||x.task,code:x.property||x.file||''})))]
const before=JSON.stringify(items)
const search=makeSearch(items,{constraints:'约束练习',scorecode:'记分板实训'})
const hits=q=>search(q).map(x=>x.id)
let seen=new Set()
for(const [,labels,ids] of source.matchAll(/group\('([^']+)',\s*'([^']+)'\)/g)){
  const expected=ids.split(' ')
  for(const key of labels.split('|')){
    const normalized=key.normalize('NFKC').toLowerCase().replace(/\s+/g,'')
    assert(!seen.has(normalized),'duplicate '+key)
    seen.add(normalized)
    assert.deepEqual(hits(key).slice(0,expected.length),expected,key)
  }
}
assert(seen.size>=75)
console.log('PASS',seen.size,'named searches and ordered content links')
for(const q of ['工 厂 覆 盖','UVM　工厂 覆盖','类型覆盖','ＦＡＣＴＯＲＹ　ＯＶＥＲＲＩＤＥ']){
  assert.equal(hits(q)[0],'uvm-factory')
}
assert.equal(hits('  ＵＶＭ＿ＮＯＣＯＭＰＡＲＥ  ')[0],'uvm-field-compare')
assert.equal(hits('时间 精度')[0],'sv-time-precision')
assert.equal(hits('T12')[0],'job-bank-study')
assert.equal(hits('job-alu-probe')[0],'job-alu-probe')
assert(hits('ram 复位').includes('memuvm-reset'))
assert(hits('bank_mapper.sv').includes('banks'))
assert.deepEqual(hits('记分板').slice(0,4),hits('计分板').slice(0,4))
assert.deepEqual(hits(''),items.slice(0,12).map(x=>x.id))
assert.deepEqual(hits('没有这个术语 xyzzy 7521537'),[])
assert.deepEqual(hits('constructor.prototype.xyzzy'),[])
assert.equal(before,JSON.stringify(items))
console.log('PASS Unicode, spaces, filenames, IDs, synonyms, empty input, no result and immutable catalog')
