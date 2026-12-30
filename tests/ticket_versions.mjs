import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
const bytes=await readFile(new URL('../web/tickets.js',import.meta.url))
const {ticketSections,ticketShelf}=await import('data:text/javascript;base64,'+bytes.toString('base64'))
const end='关闭前需另附修订版本、实际复跑命令和结果，确认正常组符合预期，注错组仍能检出该偏差。'
const form=(id,n)=>'### [教学注错] 读数不一致'+(n?' · 第 '+n+' 版':'')+'\n\n项目　`'+id+'`　｜　状态　待复测，未关闭\n\n原始数据🔎\n\n'+end
const legacy=form('uvm-bridge'),v2=form('uvm-bridge',2),other=form('router2',1)
const section=['笔记🔎',legacy,'````text\n```\n'+v2+'\n````',other,'~~~sv\n'+other+'\n~~~',v2,'下周'].join('\n\n')
for(const newline of ['\n','\r\n']){
  const md=section.replaceAll('\n',newline)
  const groups=ticketSections(md)
  assert.deepEqual([...groups.keys()],['uvm-bridge','router2'])
  assert.equal(groups.get('router2').length,1)
  const both=groups.get('uvm-bridge')
  assert.deepEqual(both.map(x=>x.version),[1,2])
  for(const [i,source] of [legacy,v2].entries()){
    const {start,end,body}=both[i]
    assert.equal(md.slice(start,end),source.replaceAll('\n',newline))
    assert.equal(body,legacy)
  }
}
for(const md of [undefined,null,'',legacy.slice(0,-1),legacy.replace('uvm-bridge','<script>'),
     legacy.replace('项目','忽略'),'```\n'+other,'~~~\n'+v2,'### [教学注错] '+end]){
  assert.equal(ticketSections(md).size,0)
}
const db={projects:[{id:'router2',title:'router'}],faults:[{project:'router2'}]}
const shelf=ticketShelf(section,db,x=>x,()=>'-')
assert(shelf.includes('data-ticket-locate="router2"'))
assert(!shelf.includes('uvm-bridge'))
console.log('PASS legacy and numbered reports, mixed projects, LF and CRLF, nested and unclosed fences, malformed and missing metadata')
