// Verify the exact artifacts before exposing a conclusion. All displayed values
// come from the selected run. The Python audit separately rebuilds the oracle.
let serial=0
const modes={
 x12:['UVM 1.2','XSim 2023.2','UVM-1.2'],
 a31:['2020.3.1 默认','Accellera · Verilator','Accellera:1800.2:UVM:2020.3.1'],
 'a31-readme':['2020.3.1 说明文件写法','Accellera · Verilator','Accellera:1800.2:UVM:2020.3.1'],
 'a31-legacy':['2020.3.1 源码兼容开关','Accellera · Verilator','Accellera:1800.2:UVM:2020.3.1'],
 v32:['2020.3.2 默认','Verilator 适配版 · DPI','Accellera:1800.2:UVM:2020.3.2']
}
const flags={
 legacy_stamp:'UVM_NOCOMPARE',
 explicit_stamp:'UVM_DEFAULT | UVM_NOCOMPARE',
 default_stamp:'UVM_DEFAULT',
 compare_stamp:'UVM_COMPARE',
 copy_stamp:'UVM_COPY',
 zero_stamp:'0'
}
const scenes=['fld-compare','fld-print','fld-pack']
const files=['flags.svh','bridge.sv','explicit_pkg.sv']
const need=v=>{if(!v)throw Error('Invalid migration evidence')}
const one=xs=>{need(xs.length===1);return xs[0]}
const nr=n=>Number(n).toLocaleString('en-US')
const fmt=row=>'L'+row.no+'  '+row.line
const values=row=>Object.fromEntries([...row.line.matchAll(/ (\w+)=(\S+)/g)].map(m=>[m[1],m[2]]))
async function checked(ref,text){
 const data=(await text(ref.key)).replaceAll('\r\n','\n')
 const b=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(data))
 need(Array.from(new Uint8Array(b),v=>v.toString(16).padStart(2,'0')).join('')===ref.sha)
 return data
}
function parse(mode,logs,ex){
 const rows=logs['logs/'+mode+'.log'].split('\n').map((line,i)=>({line,no:i+1}))
 need(rows[0].line==='FLAGBRIDGE '+mode)
 for(const f of files)need(rows.some(r=>r.line==='SOURCE '+f+' '+ex[f].sha))
 const cmd=one(rows.filter(r=>r.line.startsWith(mode==='x12'?'$ xvlog ':'$ verilator --binary ')))
 need(cmd.line.includes('-DUVM_LEGACY_FIELD_MACRO_SEMANTICS')===(mode==='a31-legacy'))
 need(cmd.line.includes('-DUVM_LEGACY_FIELD_SEMANTICS')===(mode==='a31-readme'))
 need(cmd.line.includes('-DUVM_NO_DPI')===mode.startsWith('a31'))
 const bounds=rows.filter(r=>r.line.startsWith('SIM '))
 need(bounds.length===6)
 return bounds.map((start,i)=>{
   const fault=i%2===1,key=scenes[i>>1]
   need(start.line==='SIM '+key+(fault?' fault':' normal'))
   const part=rows.slice(start.no-1,(bounds[i+1]?.no||rows.length+1)-1)
   const pick=prefix=>part.filter(r=>r.line.startsWith(prefix)).map(r=>({...r,...values(r)}))
   const base=one(pick('FB_BASE ')),field=pick('FB_FLAG '),irq=pick('FB_IRQ '),result=one(pick('RESULT '))
   const views=pick('FLD_VIEW '),inputs=pick('FLD_INPUT '),checks=pick('FLD_CHECK ')
   const warnings=pick('UVM_WARNING ').filter(r=>r.line.includes('[UVM/FIELDS/NO_FLAG]'))
   need(base.version===modes[mode][2]&&warnings.length===(mode==='x12'?0:2))
   need(field.length===6&&irq.length===4&&views.length===5&&inputs.length===5&&checks.length===5)
   need(field.every((f,j)=>f.kind===Object.keys(flags)[j]&&+f.bits- +base.bits===+f.delta&&+f.size- +base.size===+f.delta))
   need(irq.every((r,j)=>r.kind===(j<2?'irq_item':'explicit_irq')&&+r.source===2000001+j%2&&+r.tol===2000000&&
     r.asserted==='1'&&+r.after===Number(Math.abs(+r.source- +r.copied)<=+r.tol)))
   const first=fault?(key==='fld-pack'?2:3):0
   need(+result.first===first&&+result.mismatches===+fault&&result.rows==='5')
   need(checks.every((c,j)=>+c.n===j+1&&+c.bad===Number(+c.n===first)&&+c.bad===Number(c.want!==c.got)))
   need(one(pick('EXIT ')).line==='EXIT 0')
   return {mode,start,cmd,base,field,irq,result,views,inputs,checks,warnings}
 })
}
function render(root,logs,runs,{ic,esc,modal,lines}){
 const q=s=>root.querySelector(s)
 const options=map=>Object.entries(map).map(([k,v])=>`<option value="${esc(k)}">${esc(v)}</option>`).join('')
 const buttons=(name,map)=>Object.entries(map).map(([k,v])=>`<button type="button" class="sub" data-fb-${name}="${k}">${esc(v)}</button>`).join('')
 root.innerHTML=`<div class="titleline"><h3>字段迁移对照台</h3><small>5 次构建 · 30 份仿真</small></div>
 <p>左边固定为 XSim 的 UVM 1.2。右边切换库或编译开关，先读复制结果，再用中断时间差做验证。</p>
 <label class="fbLabel">右侧运行环境<select id="fbMode">${options(Object.fromEntries(Object.entries(modes).slice(1).map(([k,[name]])=>[k,name])))}</select></label>
 <div class="fbButtons">${buttons('tab',{field:'1　字段标志',irq:'2　中断快照',replay:'3　回归复核'})}</div>
 <div id="fbFields"><label class="fbLabel">8 位 stamp 的宏参数<select id="fbKind">${options(flags)}</select></label>
 <p>a 初值 5A，b 初值 CC。先调用 a.compare(b) 和 a.pack()，再执行 b.copy(a)。</p></div>
 <div id="fbIrq" hidden><label class="fbLabel">复制前时间差<select id="fbTolerance">${options({'0':'2,000,000 ps · 恰好到界','1':'2,000,001 ps · 超出 1 ps'})}</select></label>
 <label class="fbCheck"><input type="checkbox" id="fbPatch">改用显式标志的教学副本</label>
 <p>b.time_val 初值为 1 ps。先用相同状态比较，再把 b.asserted 清零后执行复制。检查时间和状态是否都正确。</p></div>
 <div id="fbReplay" hidden><label class="fbLabel">V22 原有用例<select id="fbCase">${options({'fld-compare':'漏比地址','fld-print':'地址未打印','fld-pack':'标记混入打包'})}</select></label>
 <label class="fbCheck"><input type="checkbox" id="fbFault" checked>查看受控注错</label>
 <div class="fbButtons">${buttons('pos',{1:'1 原值',2:'2 标记',3:'3 地址',4:'4 数据',5:'5 方向'})}</div></div>
 <div id="fbTable" aria-live="polite"></div>
 <p id="fbWhy"></p>
 <p id="fbModeNote"></p>
 <div class="fbButtons">${buttons('source',{0:'探针',1:'测试台',2:'显式副本'})}</div>
 <details id="fbEvidence"><summary>原始行号与对照日志</summary><pre id="fbRaw"></pre></details>
 <details id="fbPort"><summary>为什么不能直接用旧测试台？</summary><p>两次原件静态检查都在 fixture.sv 第 103 行遇到缺失的 big_endian。下面是预期的移植诊断，未进入仿真。全部 30 份实测都来自同一份 bridge.sv，使用各库默认打包布局，并单独核对数组长度。</p><pre id="fbLint"></pre></details>
 <details id="fbChallenge"><summary>评审练习 · 能否接收这份快照？</summary>
 <p>2020.3.1 默认模式，原件时间正好差 2 μs。复制后 compare 返回 1。现在可以签字确认目标时间已准确复制吗？</p>
 <div class="fbButtons">${buttons('judge',{accept:'可以签字',check:'先查目标值'})}</div>
 <p role="status" id="fbVerdict"></p></details>
 <small>原件来自 <a href="#/project/uvm-spi">SPI 工程</a>。复习 <a href="#/lesson/job-field-review">时间容差</a> · <a href="#/lesson/uvm-field-compare">逐行看字段宏</a> · <a href="#/practice/fld-compare">运行原 V22 用例</a></small>`
 q('#fbLint').textContent=['a31','v32'].map(mode=>{
   const file='logs/'+mode+'-lint.log'
   const rows=logs[file].split('\n').flatMap((line,i)=>line.startsWith('%Error:')||line==='EXIT 1'?['L'+(i+1)+'  '+line]:[])
   need(rows.length===3&&rows[0].includes("fixture.sv:103:14: Member 'big_endian'"))
   return file+'\n'+rows.join('\n')
 }).join('\n\n')
 let tab='field',pos=3
 function paint(){
   const mode=q('#fbMode').value,kind=q('#fbKind').value
   q('#fbFields').hidden=tab!=='field'
   q('#fbIrq').hidden=tab!=='irq'
   q('#fbReplay').hidden=tab!=='replay'
   for(const b of root.querySelectorAll('[data-fb-tab]'))b.setAttribute('aria-pressed',String(b.dataset.fbTab===tab))
   for(const b of root.querySelectorAll('[data-fb-pos]'))b.setAttribute('aria-pressed',String(+b.dataset.fbPos===pos))
   const run=tab==='replay'?2*scenes.indexOf(q('#fbCase').value)+Number(q('#fbFault').checked):0
   const pair=[runs.x12[run],runs[mode][run]],raw=[[],[]]
   let result=`<div><small>实测记录</small>${pair.map(({mode:k})=>`<span><b>${esc(modes[k][0])}</b><small>${esc(modes[k][1])}</small></span>`).join('')}</div>`
   const row=(title,items)=>{
     result+=`<div class="${items[0]===items[1]?'':'fbDiff'}"><span>${esc(title)}</span>${items.map(x=>`<b>${esc(String(x))}</b>`).join('')}</div>`
   }
   let why=''
   if(tab==='field'){
     const records=pair.map((t,i)=>{
       const f=one(t.field.filter(f=>f.kind===kind))
       raw[i]=[t.base,f,...t.warnings]
       return f
     })
     row('比较返回',records.map(f=>f.equal))
     row('复制后 b',records.map(f=>f.copied.toUpperCase()))
     row('空对象位数',pair.map(t=>t.base.bits))
     row('pack 返回值',records.map(f=>f.bits))
     row('字段增量',records.map(f=>f.delta+' 位'))
     row('数组长度',records.map(f=>f.size+' 位'))
     const f=records[1]
     why=`右侧 ${flags[kind]} 让目标${f.copied==='cc'?'保留旧值 CC':'得到源值 5A'}。打包返回 ${f.bits} 位，减去空对象 ${pair[1].base.bits} 位，字段贡献 ${f.delta} 位。${f.equal==='1'?'两个初值不同，比较通过表明这个字段被跳过。':'两个初值不同，比较检测到了差异。'}`
     if(kind==='zero_stamp')why+=' 0 没有设置任何位。在这个库中，NO_FLAG 对 0 也不会单独报警。'
   }else if(tab==='irq'){
     const j=2*Number(q('#fbPatch').checked)+Number(q('#fbTolerance').value)
     const records=pair.map((t,i)=>{
       raw[i]=[t.irq[j],...t.warnings]
       return t.irq[j]
     })
     row('源时间 / ps',records.map(r=>nr(r.source)))
     row('复制前比较',records.map(r=>r.before))
     row('复制后状态',records.map(r=>r.asserted))
     row('复制后 b / ps',records.map(r=>nr(r.copied)))
     row('剩余差 / ps',records.map(r=>nr(Math.abs(+r.source- +r.copied))))
     row('复制后比较',records.map(r=>r.after))
     row('精确复制',records.map(r=>r.copied===r.source?'是':'否'))
     const r=records[1]
     why=`右侧使用${j<2?'原件 UVM_NOCOMPARE':'教学副本 UVM_DEFAULT | UVM_NOCOMPARE'}。${r.copied===r.source?'时间和状态都已经复制。':r.after==='1'?'目标仍为 1 ps。差值恰好等于容差，do_compare 返回 1，漏拷贝被掩盖。':'目标仍为 1 ps。差值比容差大 1 ps，do_compare 返回 0。'}`
   }else{
     const j=pos-1
     pair.forEach((t,i)=>{raw[i]=[t.inputs[j],t.views[j],t.checks[j],t.result]})
     row('期望相同',pair.map(t=>t.checks[j].want))
     row('比较相同',pair.map(t=>t.views[j].equal))
     row('打印相同',pair.map(t=>t.views[j].text_equal))
     row('位串相同',pair.map(t=>t.views[j].packed_equal))
     row('pack 返回值',pair.map(t=>t.views[j].bits))
     row('本次检查',pair.map(t=>+t.checks[j].bad?'失配':'符合'))
     row('全组首错',pair.map(t=>+t.result.first?'第 '+t.result.first+' 次':'无'))
     const r=pair[1].result
     why=`本次选择第 ${pos} 次输入。${+r.first?'注错组在第 '+r.first+' 次被抓到。':'基线 5 次检查均符合预期。'}两边位串布局不同。各库内都将候选值与同库的基准值相比。`
   }
   q('#fbTable').innerHTML=result
   q('#fbWhy').textContent=why
   const note={
    'a31':'默认要求正向操作位已开启，并且对应禁止位未设置。',
    'a31-readme':'按 README 第 195 行定义 UVM_LEGACY_FIELD_SEMANTICS。本提交的宏实现没有读取这个名称。',
    'a31-legacy':'按源码第 829 行定义 UVM_LEGACY_FIELD_MACRO_SEMANTICS。旧字段行为恢复，打包布局仍属于 2020 库。',
    'v32':'credit 使用的 Verilator 适配库，含 DPI。这里运行的是课堂测试台。'
   }
   q('#fbModeNote').textContent=note[mode]+' '+(mode==='v32'?'本次有 2 条字段警告。':'本次有 2 条字段警告及 2 条禁用 DPI 的相关警告。')+'字段警告来自同一测试中的两个原始写法。'
   q('#fbRaw').textContent=pair.map((r,i)=>'logs/'+r.mode+'.log\n'+[r.cmd,r.start,...raw[i].sort((a,b)=>a.no-b.no)].map(fmt).join('\n')).join('\n\n')
   root.dataset.tab=tab
   root.dataset.mode=mode
   root.dataset.pos=String(pos)
 }
 root.onchange=paint
 root.onclick=e=>{
   const b=e.target.closest('button')
   if(!b)return
   if(b.dataset.fbSource!=null){
     const j=+b.dataset.fbSource,name=files[j],[a,z]=[[28,58],[37,45],[15,19]][j]
     modal(`<h2>${name} · 第 ${a}–${z} 行</h2><div class="codebody full">${lines(logs[name],a,z,true)}</div>`,true)
     const first=document.querySelector('#dialog .lit')
     if(first)document.querySelector('#dialog .codebody').scrollTop=first.offsetTop-55
     return
   }
   if(b.dataset.fbJudge){
     const ok=b.dataset.fbJudge==='check'
     q('#fbVerdict').dataset.ok=String(ok)
     q('#fbVerdict').textContent=ok?'正确。原件目标仍是 1 ps，不能按完整快照验收。再打开教学副本核对目标值。':'还缺精确值证据。切换到 2020.3.1 默认模式，在中断快照里查看复制后的目标时间。'
     return
   }
   if(b.dataset.fbTab)tab=b.dataset.fbTab
   if(b.dataset.fbPos)pos=+b.dataset.fbPos
   if(b.id!=='fbFault'&&b.id!=='fbPatch')paint()
 }
 paint()
 root.dataset.state='ready'
}
export function flagBridgeWidget(ex,env){
 const token=++serial
 requestAnimationFrame(async()=>{
   const root=document.querySelector('#flagBridge[data-token="'+token+'"]')
   if(!root)return
   try{
     const paths=[...files,...[...Object.keys(modes),'a31-lint','v32-lint'].map(k=>'logs/'+k+'.log')]
     const logs=Object.fromEntries(await Promise.all(paths.map(async k=>[k,await checked(ex[k],env.text)])))
     const runs=Object.fromEntries(Object.keys(modes).map(k=>[k,parse(k,logs,ex)]))
     if(root.isConnected)render(root,logs,runs,env)
   }catch{
     if(!root.isConnected)return
     root.dataset.state='error'
     root.innerHTML='<p role="alert">源码或日志与实测归档不符，已暂停字段迁移对照。</p>'
   }
 })
 return '<section id="flagBridge" data-state="loading" data-token="'+token+'">正在核对 5 次构建的日志与代码…</section>'
}
