// A field policy only controls one operation. Replay the same isolated edit on two runs.
let serial=0
const cases={
 'fld-compare':{title:'地址变了，比较有反应吗？',metric:'compare()',diff:3,answer:1,
  context:'故障组给地址加了 UVM_NOCOMPARE。检查器采用 compare() 返回的相等性，另用三个命令字段核对。',
  detail:'第 3 组地址改为 5。故障组自动比较仍判相同。文本和位串都反映了变化，先查 address 的比较排除项。',
  ask:'如果回归只改数据，漏掉地址比较的问题容易被掩盖。再补哪种输入能单独暴露它？',
  options:['只改方向','只改地址','同时改地址和数据'],decision:'只改地址能隔离它的比较策略。同时改数据时，数据的差异也可能让 compare 返回不同。'},
 'fld-print':{title:'两行相同的打印，能用来签字吗？',metric:'打印文本',diff:3,answer:2,
  context:'故障组给地址加了 UVM_NOPRINT。这里故意拿两份 sprint() 文本判等，看看哪些差异仍能被 compare() 发现。',
  detail:'第 3 组的两条故障打印都没有地址。文本相同，compare 却正确判出地址不同。按字段规则检查，别把调试文本当作判据。',
  ask:'如果要隐藏调试文本里的地址，又不漏掉本例的地址错误，应依据什么判定？',
  options:['文本长度','打印内容','核实过字段规则的 compare()'],decision:'自动打印排除项只影响这条打印路径。第 3 组的 compare 正确检测到了地址变化。'},
 'fld-pack':{title:'标记多占了几位，又在哪次误判？',metric:'打包位串',diff:2,answer:0,
  context:'故障组去掉了 stamp 的 UVM_NOPACK。这里按内部命令位串判等。先查宽度，再找首次相等性错误。',
  detail:'第 2 组只改标记，两条命令本该相同。故障组末尾 8 位发生变化，按整串判等就会误报。compare 仍忽略这个标记。',
  ask:'怎样抓住第 1 组已经多出的调试字节，即使两边的标记相同？',
  options:['另查内部位宽','只看两个位串是否相等','只看 compare()'],decision:'本课规定 XSim 1.2 内部命令占 12 位。第 1 组已成 20 位，首次判等错误要等到第 2 组。'}
}
const norm=s=>s.replaceAll('\r\n','\n')
const assert=ok=>{if(!ok)throw Error('field evidence mismatch')}
async function digest(s){
 const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(norm(s)))
 return Array.from(new Uint8Array(hash),n=>n.toString(16).padStart(2,'0')).join('')
}
const edits=['原样','改标记','改地址','改数据','改方向']
function parse(log,ex,index,plan){
 const rows=norm(log).split('\n')
 const result=index?ex.faultResult:ex.result
 const events=rows.flatMap((line,i)=>{
   if(!line.startsWith('FLD_')&&!line.startsWith('RESULT '))return []
   return [{line,no:i+1,...Object.fromEntries([...line.matchAll(/ (\w+)=(\S+)/g)].map(m=>[m[1],m[2]]))}]
 })
 assert(events.length===25&&events[24].line===result)
 const [start,legacy,base,header]=events
 assert(start.line==='FLD_BEGIN ns=0 case='+ex.id+' fault='+index)
 assert(legacy.line==='FLD_LEGACY ns=0 source=5a copied=5a equal=1 bits=8')
 assert(base.line==='FLD_BASE ns=0 write=1 addr=2 value=a5 stamp=11')
 const getText=(e,n)=>{
   const prefix='FLD_PRINT ns='+n+' n='+n+' text='
   assert(e.line.startsWith(prefix))
   return e.line.slice(prefix.length)
 }
 const original=getText(header,0)
 const track=edits.map((label,i)=>{
   const n=i+1
   const part=events.slice(n*4,n*4+4)
   const [input,printed,view,check]=part
   part.forEach((e,j)=>assert(e.line.startsWith('FLD_'+['INPUT','PRINT','VIEW','CHECK'][j]+' ns='+n+' n='+n+' ')))
   assert(input.edit===['none','stamp','address','value','write'][i])
   const text=getText(printed,n)
   assert(view.text_equal===String(Number(text===original)))
   assert(view.bits===String(view.stream.length)&&/^[01]+$/.test(view.stream))
   const want=Number(['write','addr','value'].every(k=>base[k]===input[k]))
   const got=view[{'fld-compare':'equal','fld-print':'text_equal','fld-pack':'packed_equal'}[ex.id]]
   assert(check.want===String(want)&&got===check.got&&check.bad===String(Number(check.want!==got)))
   assert(check.bad===String(Number(index===1&&n===plan.diff)))
   return {label,n,base,input,original,text,view,check,records:[...events.slice(0,4),...part,...(n===5?[events[24]]:[])]}
 })
 for(const f of track)assert(f.view.packed_equal===String(Number(f.view.stream===track[0].view.stream)))
 return track
}
function guide(ex,plan,f){
 if(f.n===plan.diff)return plan.detail
 if(f.n===1){
   if(ex.id==='fld-pack')return '两份对象完全相同，故障组的基准与候选都多出相同的 8 位。先记下宽度，再试着只改标记。'
   if(ex.id==='fld-print')return '两个对象都叫 tx。故障组在打印时已经隐藏了地址。先看两组的文本里还剩哪些字段。'
   return '两个独立对象的四个字段都相同。只能说明相同输入能通过，接下来还要试着改动每个字段。'
 }
 if(f.n===2)return '标记只用于调试。两条命令都写地址 2，数据均为 A5，判断为相同符合预期。'
 return '这一组只改'+({3:'地址',4:'数据',5:'方向'})[f.n]+'。应该判为不同。当前组判断正确，也不能抹掉其他组出现过的错误。'
}
function show(root,ex,plan,tracks,fixture,{esc,ic,lines,modal}){
 const q=s=>root.querySelector(s)
 let at=1
 root.innerHTML=`<div class="titleline"><h3>${esc(plan.title)}</h3><small>字段操作实测 · UVM 1.2</small></div>
  <p>${esc(plan.context)} 同一命令要求方向、地址和数据一致，允许本地标记不同。</p>
  <div class="fldKeys"><button class="sub" id="fldDiff">定位首次判等错误</button><button class="more" id="fldFixture">${ic('FileText',16)}共用测试台</button></div>
  <div class="fldNav"><button id="fldPrev" aria-label="上一组">${ic('ChevronLeft',16)}</button>
   <div class="fldTimes">${edits.map((s,i)=>`<button data-fld-step="${i+1}">${i+1} · ${s}</button>`).join('')}</div>
   <button id="fldNext" aria-label="下一组">${ic('ChevronRight',16)}</button></div>
  <small>五组输入互相独立，每次先恢复基准值。数据和标记按十六进制显示。</small>
  <div id="fldCompare" aria-live="polite"></div>
  <p id="fldWhy"></p>
  <details id="fldEvidence"><summary>核对基准和本组日志行</summary><pre id="fldRaw"></pre></details>
  <details id="fldProbe"><summary>旧代码只写 UVM_NOCOMPARE 会怎样</summary>
   <p>独立探针先比较 5A 和 CC，再打包 5A，最后复制。XSim 1.2 的 FLD_LEGACY 记录比较相同、打包 8 位、复制得到 5A。精读版默认要求显式启用正向操作，不能套用这个结果。</p>
   <button id="fldLegacy" class="sub">看探针源码</button></details>
  <div id="fldQuestion"><b>换个角度想一想</b><p>${esc(plan.ask)}</p>
    <div class="fldKeys">${plan.options.map((s,i)=>`<button class="sub" data-fld-answer="${i}">${esc(s)}</button>`).join('')}</div>
    <p id="fldFeedback" role="status"></p></div>
  <small>课堂对象借用 <a href="#/project/uvm-spi">SPI 工程</a> 的三个命令字段，另加本地标记。内部 write 直接打包，真实驱动器会在 MOSI 上取反。本课未驱动硬件。</small>`
 function select(n){
   if(!Number.isInteger(n)||n<1||n>5)return
   at=n
   root.dataset.step=String(n)
   q('#fldPrev').disabled=n===1
   q('#fldNext').disabled=n===5
   for(const b of root.querySelectorAll('[data-fld-step]'))b.setAttribute('aria-pressed',String(+b.dataset.fldStep===n))
   const both=tracks.map(g=>g[n-1]),f=both[0]
   const detail=(label,fn)=>{
     const [a,b]=both.map(fn).map(String)
     return `<div class="${a===b?'':'fldDiff'}"><small>${esc(label)}</small><b>${esc(a)}</b><b>${esc(b)}</b></div>`
   }
   const equal=b=>b==='1'?'相同':'不同'
   const chip=(key,label)=>`<span class="${f.base[key]===f.input[key]?'':'fldEdit'}"><small>${label}</small><b>${esc(f.base[key].toUpperCase())} → ${esc(f.input[key].toUpperCase())}</b></span>`
   q('#fldCompare').innerHTML=`<div class="titleline"><b>第 ${n} 组 · 基准 → 候选</b><small>按${esc(plan.metric)}判等</small></div>
    <div class="fldFlow">${chip('write','方向 write')}${chip('addr','地址 address')}${chip('value','数据 value')}${chip('stamp','标记 stamp')}</div>
    <div class="fldTable"><div><small>观察点</small><small>正常组</small><small>故障组</small></div>
      ${detail('规则要求',g=>equal(g.check.want))}
      ${detail('compare()',g=>equal(g.view.equal))}
      ${detail('打印文本',g=>equal(g.view.text_equal))}
      ${detail('打包位串',g=>equal(g.view.packed_equal))}
      ${detail('位宽',g=>g.view.bits+' 位')}
      ${detail('本题判定',g=>g.check.bad==='1'?g.check.got==='1'?'漏判不同':'误报不同':'符合规则')}
    </div>
    <div class="fldSamples">${both.map((g,i)=>`<div><b>${i?'故障组':'正常组'} · 候选对象</b>
      <code>${esc(g.text)}</code><code>${esc(g.view.stream.slice(0,12))}<mark>${esc(g.view.stream.slice(12))}</mark></code>
    </div>`).join('')}</div>`
   q('#fldWhy').textContent=guide(ex,plan,f)
   q('#fldRaw').textContent=both.map((g,i)=>[i?'故障组':'正常组',...g.records.map(e=>'L'+e.no+'  '+e.line)].join('\n')).join('\n\n')
 }
 root.onclick=e=>{
   const b=e.target.closest('button')
   if(!b||b.disabled)return
   if(b.id==='fldFixture'||b.id==='fldLegacy'){
     const [a,z]=b.id==='fldLegacy'?[69,82]:at===1?[19,29]:[120,138]
     modal(`<h2>fixture.sv · 对照字段策略</h2><p>第 19–29 行定义正常组，第 35–43、69–82 行验证旧版标志，第 120–138 行按题目选择判据。</p><div class="codebody full">${lines(fixture,a,z,true)}</div>`,true)
     const first=document.querySelector('#dialog .lit')
     if(first)document.querySelector('#dialog .codebody').scrollTop=first.offsetTop-55
     return
   }
   if(b.hasAttribute('data-fld-answer')){
     select(ex.id==='fld-pack'?1:plan.diff)
     const ok=+b.dataset.fldAnswer===plan.answer
     q('#fldFeedback').dataset.ok=String(ok)
     q('#fldFeedback').textContent=ok?'判断正确。'+plan.decision:'再看一次。把独立规则和实际采用的判据分开核对。'
     return
   }
   select(({fldPrev:at-1,fldNext:at+1,fldDiff:plan.diff})[b.id]??Number(b.dataset.fldStep))
 }
 select(1)
 root.dataset.state='ready'
}
export function fieldWidget(ex,env){
 const stamp=++serial
 requestAnimationFrame(async()=>{
   const root=document.querySelector('#fieldLab[data-token="'+stamp+'"]')
   if(!root)return
   try{
     const plan=cases[ex.id]
     const raw=await Promise.all([ex.logKey,ex.faultLogKey,ex.fixtureKey,ex.key].map(k=>env.text(k)))
     const hashes=await Promise.all(raw.map(digest))
     const tracks=raw.slice(0,2).map((log,i)=>{
       assert(hashes[i]===ex.logDigests[i])
       assert(norm(log).startsWith('SOURCE src/fixture.sv SHA256 '+hashes[2]+'\n')&&norm(log).includes('\nSOURCE '+ex.file+' SHA256 '+hashes[3]+'\n'))
       return parse(log,ex,i,plan)
     })
     tracks[0].forEach((f,i)=>{
       const peer=tracks[1][i]
       assert(f.input.line===peer.input.line&&f.check.want===peer.check.want)
     })
     if(root.isConnected)show(root,ex,plan,tracks,raw[2],env)
   }catch{
     if(!root.isConnected)return
     root.dataset.state='error'
     root.innerHTML='<p role="alert">实测日志与源码无法核对。已停止展示，请检查归档版本。</p>'
   }
 })
 return '<section id="fieldLab" data-state="loading" data-token="'+stamp+'">正在核对两组字段操作记录…</section>'
}
