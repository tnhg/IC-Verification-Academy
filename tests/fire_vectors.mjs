import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
const {cases,bad}=JSON.parse(readFileSync(0,'utf8'))
const src=readFileSync(new URL('../web/firePreview.js',import.meta.url))
const {fireVectors}=await import('data:text/javascript;base64,'+src.toString('base64'))
for(const [expr,bits] of cases){
  const rows=fireVectors(expr)
  assert.equal(rows.length,8)
  assert.equal(rows.map(r=>r.actual).join(''),bits,expr)
  assert.equal(rows.map(r=>r.expected).join(''),'00000001')
  rows.forEach(({num,bits,actual,expected,verdict},j)=>{
    assert.equal(num,j+1)
    assert.equal(bits,j.toString(2).padStart(3,'0'))
    assert.equal(verdict,actual===expected?'一致':expected?'漏计':'误放行')
  })
}
for(const expr of bad)assert.throws(()=>fireVectors(expr),undefined,expr)
console.log('PASS fire browser logic',cases.length,'drafts and',bad.length,'out-of-subset inputs')
