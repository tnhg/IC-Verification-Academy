const allId='score-all'
const path=id=>'scorecode/'+id
const labels={starter:'示例归档',solution:'参考归档',judge:'我的实测'}
const grouped=r=>r.rows.filter(row=>row.closing)
const stage=['认准成交','保存期望','配对核对','检查收尾','四段合跑']
const wires={
 cmd:['收请求','accept → cmd_ap.write → cmd_in → write_cmd','只有复位释放、有效、就绪同时成立时才登记。把 8 位加数变成 9 位期望，为每笔单独建对象，放到队尾。','mon.cmd_ap.connect(sb.cmd_in);','uvm-analysis'],
 rsp:['核对响应','rsp_ap.write → rsp_in → write_rsp → same','先处理旧响应，再看同拍能否接收新请求。没有期望时只记多余，有期望时取出最早一笔。两位标记可以复用，用来核对身份，不用作下标。','mon.rsp_ap.connect(sb.rsp_in);','uvm-fifo'],
 close:['收尾判定','tick → clean → OBS → check_phase','本组最后一拍才调用 clean。框架先读出本组是否合格，所有输入跑完后才在 check_phase 汇总记分板与参考值的差异。','if (closing) begin\n  windows++;\n  verdict = sb.clean();\nend','uvm-report']
}
// The simulator emits only the queue head. Reconstruct the entire reference
// queue from sampled pins so the diagram never suggests extra HDL observations.
function referenceQueue(rows,n){
 let first=n-1
 while(first>0&&!rows[first-1].closing)first--
 const q=[]
 for(let i=first;i<n;i++){
   const p=rows[i].pin.split(' '),prior=q.slice()
   const reply=p[10]==='1'
   const old=reply?q.shift():undefined
   const add=p[6]==='111'
   if(add)q.push(p[7]+'/'+(Number(p[8])+Number(p[9])))
   if(i===n-1)return {prior,q,reply,old,add}
 }
}
function evidence(c,r){
 const ends=grouped(r)
 return ['### 记分板实训 · '+c.title,r.tool+'　'+r.simulatedAt,
  '逐拍一致 '+r.passed+' / '+r.total+'，收尾结论一致 '+ends.filter(t=>t.actual[7]===t.expected[7]).length+' / '+ends.length+'。'+(r.first?'首次差异在全程第 '+r.first+' 拍。':'给定输入均符合约定。'),
  '输入来自课堂预设，覆盖正常与注错的响应。本次只检查记分板行为，不代表关联项目回归通过。'+(c.id===allId?'四个方法均取自当次草稿。':'本次只替换 '+c.slot+'，其余采用参考方法。'),
  '完整测试台 SHA-256　'+r.sha,
  '下列代码从实际编译文件提取。','```systemverilog\n'+bodies(r.source)+'\n```',
  '字段顺序　'+r.fields.join('、')+'。最后一列填 FAIL 也可能完全符合预期。',
  '| 全程拍号 | 观测 ns | 窗口及输入 | 预期 | 实测 | 逐拍核对 |\n|---|---|---|---|---|---|\n'+r.rows.map(row=>
    '| '+[row.n,row.ns,row.input.replaceAll('\n',' / '),row.expected.join(' · '),row.actual.join(' · '),row.ok?'一致':'不同'].join(' | ')+' |').join('\n'),
  '将下载的 work.sv 保存在独立目录，配置 Vivado 后复跑。',
  '```text\nxvlog -sv -L uvm work.sv\nxelab -timescale 1ns/1ps -mt 4 -L uvm classroom -s sim\nxsim sim -sv_seed 1 -runall\n```'].join('\n\n')
}
function bodies(source){
 return [...source.matchAll(/\/\/ BEGIN STUDENT([^\n]*)\n([\s\S]*?)\/\/ END STUDENT/g)]
  .map(m=>(m[1]?'//'+m[1]+'\n':'')+m[2].trimEnd().replace(/^\x20{6}/gm,'')).join('\n\n')
}
async function post(suffix,data){
 let res,body
 try{
   res=await fetch('/api/scorecode'+suffix,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})
   body=await res.json()
 }catch{throw Error('未收到完整记录。请检查本机课程服务是否仍在运行。')}
 if(!res.ok)throw Error(body.error||'本次操作没有完成。')
 return body
}
function explain(t){
 const [a,c,b,u,q]=t.expected.map(Number)
 if(!t.ok){
   const mismatch=i=>t.expected[i]!==t.actual[i]
   if(mismatch(0))return '接收次数已经出现差异。按复位释放、有效、就绪的顺序读本拍三位输入，检查是否只在 111 时入队。'
   if(mismatch(1)||mismatch(3)||mismatch(4))return '先看上拍末尾有没有待配对的期望。旧响应优先，不能用本拍刚收到的请求消掉多余响应。'
   if(mismatch(2))return '核对上拍的队首，再查响应的标记和 9 位和。取错一端或只比其中一个字段，都可能改变比较错数。'
   if(mismatch(5)||mismatch(6))return '队列长度相同，队首内容却不同。先查是否创建了独立对象、保留了进位，再查入队方向。'
   return '检查收尾的四个条件。至少比过一笔，未发生比较错误或多余响应，而且队列已清空。'
 }
 if(!t.closing)return `本拍结束，收到 ${a} 笔，配对 ${c} 笔，剩余 ${q} 笔。窗口还开着，先不判漏回。`
 if(t.expected[7]==='PASS')return '已比较过，队列清空，未发生比较错误或多余响应。本组应通过。'
 const reasons=[!c&&'没有比较过',b&&'有 '+b+' 次比较错',u&&'有 '+u+' 个多余响应',q&&'还有 '+q+' 笔未回'].filter(Boolean)
 return '本组'+reasons.join('，')+'。主动报出 FAIL 符合预期。'
}
export function makeScorecode({db,state,esc,ic,pad,link,download,active,view,modal,toast,tabs,heading}){
 const list=db.scorecode,parts=list.filter(c=>c.id!==allId)
 const draft=c=>state.scoreDrafts[c.id]??c.starter
 const current=()=>Object.fromEntries(parts.map(c=>[c.id,draft(c)]))
 const pending=new Map()
 let live
 const nav=c=>list.map((l,i)=>link(path(l.id),`<span>${pad(i+1)}</span>${stage[i]}${state.predict[l.id]?ic('CircleCheck',16):''}`,c===l?'here':'')).join('')
 function traceBoard(rows,n){
   const {prior,q,reply,old,add}=referenceQueue(rows,n)
   const track=(key,name,values)=>`<div data-queue="${key}"><small>${name}</small>${values.length?values.map(v=>`<span data-item="${esc(v)}">${esc(v)}</span>`).join(''):'<em>空</em>'}</div>`
   return `<div id="scLedger"><b>按输入推算的正确队列</b><small>左边最早 · 标记 / 和</small>
     ${track('before','拍前',prior)}
     <p>${reply?old?'取出 '+esc(old)+' 比较':'无期望，记一次多余':'无响应'} · ${add?'队尾加入 '+esc(q.at(-1)):'没有新请求成交'}</p>
     ${track('after','拍后',q)}
     <small>完整队列由 PIN 推算，OBS 只记录长度和队首。</small></div>`
 }
 const wireBox=()=>`<details class="scFlow"><summary>这段代码由谁调用</summary><div id="scWires">${Object.entries(wires).map(([k,v])=>`<button class="sub" data-wire="${k}">${v[0]}</button>`).join('')}</div><div id="scPath" aria-live="polite"></div></details>`
 const intro=(c,g)=>`<div class="scThink">
   <b>先算一拍</b><p>${esc(g.ask)}</p>
   <div class="row wrap"><input aria-label="本拍的手算结果" id="scAnswer" inputmode="numeric" maxlength="6" placeholder="填整数">
   <button class="sub" id="scCheck">核对手算</button>${link(g.rescue,'补一下基础','more')}</div>
   <div id="scFeedback" role="status"></div>
   <details><summary>给我一点提示</summary>${esc(g.hint)}</details></div>
   <h3>动手修改 ${esc(c.slot)}</h3><p>${esc(c.task)}</p>
   <div class="mFrame">
    <div class="titleline"><label for="scCode">方法主体</label><small id="scSaved">自动保存草稿</small></div>
    <pre>${esc(c.context)}</pre>
    <textarea id="scCode" rows="${c.id==='score-predict'?5:3}" maxlength="640" spellcheck="false" autocomplete="off" autocapitalize="off" aria-describedby="scRules">${esc(draft(c))}</textarea>
    <pre>endfunction</pre>
    <div class="titleline"><small>选中要替换的代码，再点下面的片段</small><div class="row"><button id="scUndo" disabled>撤销</button><button id="scStarter">恢复示例</button></div></div>
    <div class="mKeys">${c.keys.map((s,i)=>`<button data-snippet="${i}">${esc(s)}</button>`).join('')}</div>
   </div>
   <details id="scRules"><summary>支持的写法与限制</summary>${esc(c.rules)}每题最多 640 个字符，可用 // 写行注释。检查后由模板重建语句，其他三个方法用参考实现。</details>`
 const combined=()=>parts.map((x,i)=>`<div class="scPart"><div class="titleline">${link(path(x.id),stage[i]+' · '+x.slot+' '+ic('ArrowRight',15),'more')}
   <small>${draft(x)===x.starter?'仍是带错示例':state.scoreRuns[x.id]?.submitted===draft(x)&&!state.scoreRuns[x.id].first&&state.scoreRuns[x.id].version===x.version?'当前草稿单项通过':'使用当前草稿'}</small></div><pre>${esc(draft(x)||'（还未填写）')}</pre></div>`).join('')
 function page(id){
   const c=list.find(t=>t.id===id)||list[0],all=c.id===allId,i=list.indexOf(c)
   const g=db.scoreGuide.find(x=>x.id===c.id)
   requestAnimationFrame(()=>{
     const root=document.querySelector('#scoreLab')
     if(root?.dataset.id===c.id&&!root.dataset.state)mount(root,c,g)
   })
   return heading('SV 实验台','从一笔加法请求开始，亲手写出有序响应记分板。先分步排错，再合跑四段草稿。')+tabs('scorecode')+
    `<div class="reading scLayout"><div class="readMain">
      <section class="card article" id="scoreLab" data-id="${c.id}">
       <div class="titleline"><small>记分板实训　${pad(i+1)} / ${pad(list.length)}</small><small>UVM 1.2　·　${c.windows} 组　·　${c.total} 拍</small></div>
       <h2>${esc(c.title)}</h2>
       ${wireBox()}
       ${all?`<p>四段代码将编入同一个测试台。没有修改的题目会保留带错示例。点方法名返回修改，合跑只记录这一项的成绩。</p><div id="scCombined">${combined()}</div>`:intro(c,g)}
       <div class="row wrap mActions">
         <button id="scRun" class="primary">${ic('Play',16)}${all?'四段合跑':'编译并仿真'}</button>
         <button id="scPreview" class="sub">检查写法与预览</button>
         <button id="scArchive" class="more">${all?'看两处改动抵消的实测':'看带错示例实测'}</button>
       </div>
       <small>XSim 2023.2${all?'':'　·　Ctrl + Enter'}　·　归档可离线读，只有本机实跑才计分。</small>
       <div id="scStatus" role="status"></div><div id="scError" role="alert"></div>
       <div id="scResult"></div>
       <div class="mGuides">
         <details><summary>为什么正确答案也能是 FAIL</summary>这些请求和响应由测试台预先给定，有些响应故意丢失、重复或算错。窗口是独立的一组输入，每组开始时清空记录。判坏一组有问题的输入，正好说明记分板发现了它。关联的 ALU 项目需另行运行。</details>
         <details><summary>怎样定位到源码与日志</summary>在完整文件里找 BEGIN STUDENT。输入 PIN 在上升沿记录，先比较旧响应再登记新请求，1 ns 后读 OBS。收尾标志 1 为通过，0 为失败，−1 表示尚未结算。SUMMARY 统计的是和课堂标准不同的拍数。</details>
         ${g?`<details><summary>调试提示</summary><p>${esc(c.hint)}</p>${esc(g.risk)}</details>`:''}
         <details><summary>参考写法与实测记录</summary>${(all?parts:[c]).map(x=>`<pre>${esc(x.solution)}</pre><p>${esc(x.explain)}</p>`).join('')}<button class="more" id="scSolutionLog">查看参考实测</button></details>
       </div>
       <div class="row wrap">${link('lesson/'+c.lesson,'配套课','inline')}${link('project/'+c.project,'真实 ALU 项目','inline')}${link('practice/'+(all||i===3?'due-cycle':'opposite-ends'),all||i===3?'固定一拍响应':'队列两端实验','inline')}${link('weeks/'+c.week,'第 '+c.week+' 周作品','inline')}</div>
      </section>
      <div class="nextrow">${link('review/wrong','回看错题','more')}${all?link('lesson/job-score-review','做一次代码评审 '+ic('ArrowRight',16),'primary'):link(path(list[i+1].id),'下一步 · '+stage[i+1]+' '+ic('ArrowRight',16),'primary')}</div>
     </div>
     <aside class="card related judgeNav"><h2>记分板实训</h2><div id="scParts">${nav(c)}</div></aside></div>`
 }

 function mount(root,c,guide){
   const id=c.id,all=id===allId,$=s=>root.querySelector(s),err=$('#scError'),out=$('#scResult'),input=$('#scCode')
   const snapshot=()=>all?current():input.value
   const same=data=>all?parts.every(t=>data?.[t.id]===draft(t)):data===input.value
   const saved=state.scoreRuns[id]
   let latest=saved?.version===c.version?saved:null,r=latest,cursor=1,ticket=0
   function versions(){
     if(!r||!$('#scVersion'))return
     const stale=!same(r.submitted)
     $('#scVersion').textContent=r.mode?'归档对照，不计分':stale?'草稿已改，显示上次实测':'本次实测与草稿一致'
     $('#scVersion').classList.toggle('stale',stale||!!r.mode)
     for(const b of out.querySelectorAll('[data-evidence]'))b.disabled=stale
   }
   function wire(k){
     const [,route,note,code,lesson]=wires[k]
     for(const b of root.querySelectorAll('[data-wire]'))b.setAttribute('aria-pressed',String(k===b.dataset.wire))
     $('#scPath').innerHTML=`<b>${esc(route)}</b><p>${esc(note)}</p><pre>${esc(code)}</pre>${link('lesson/'+lesson,'追到配套源码课 '+ic('ArrowRight',14),'more')}`
   }
   $('#scWires').onclick=e=>{
     const b=e.target.closest('[data-wire]')
     if(b)wire(b.dataset.wire)
   }
   wire(id==='score-match'?'rsp':id==='score-close'?'close':'cmd')
   if(input){
     const box=$('#scAnswer'),response=$('#scFeedback')
     $('#scCheck').onclick=()=>{
       const n=box.value.trim()
       const valid=/^[0-9]+$/.test(n),ok=valid&&Number(n)===guide.result
       response.classList.toggle('right',ok)
       response.textContent=!valid?'请输入一个非负整数。':ok?'算对了。'+guide.why:'再试一次。'+guide.hint
     }
     box.oninput=()=>response.textContent=''
     box.onkeydown=e=>{if(e.key==='Enter')$('#scCheck').click()}
     const undo=$('#scUndo'),history=[]
     function remember(){
       history.push([input.value,input.selectionStart,input.selectionEnd])
       if(history.length>80)history.shift()
       undo.disabled=false
     }
     function save(){
       ++ticket
       err.textContent=''
       state.scoreDrafts[id]=input.value
       $('#scSaved').textContent='草稿已保存'
       active();versions()
     }
     input.onbeforeinput=remember
     input.oninput=save
     input.onkeydown=e=>{
       if(!e.ctrlKey&&!e.metaKey)return
       if(e.key==='Enter'){e.preventDefault();$('#scRun').click()}
       if(e.key.toLowerCase()==='z'&&!e.shiftKey){e.preventDefault();undo.click()}
     }
     undo.onclick=()=>{
       if(!history.length)return
       const [text,a,b]=history.pop()
       input.value=text;input.focus();input.setSelectionRange(a,b)
       undo.disabled=!history.length;save()
     }
     $('#scStarter').onclick=()=>{remember();input.value=c.starter;save();input.focus()}
     for(const key of root.querySelectorAll('[data-snippet]'))key.onclick=()=>{
       const s=c.keys[Number(key.dataset.snippet)]
       const a=input.selectionStart,b=input.selectionEnd
       const insert=b===input.value.length&&s.endsWith(';')&&!['score-fire','score-close'].includes(id)?s+'\n':s
       if(input.value.length+a-b+insert.length>640){err.textContent='不能超过 640 个字符。';return}
       remember();input.setRangeText(insert,a,b,'end');save();input.focus()
     }
   }
   function source(data,title){
     modal(`<h2>${title}</h2><p>搜索 BEGIN STUDENT 定位方法。下载内容和本页预览一致。</p>
       <button class="sub" id="scDownload">${ic('Download',16)}下载 work.sv</button>
       <pre class="log">${esc(data.source)}</pre><small class="mHash">SHA-256　${esc(data.sha)}</small>`,true)
     document.querySelector('#scDownload').onclick=()=>download(data.source,'work.sv')
   }
   const submit=(code,mode)=>all?post('/combined',{parts:code,mode}):post(mode==='judge'?'':'/preview',{id,code})
   async function inspect(mode){
     const version=++ticket,submitted=snapshot()
     err.textContent=''
     const valid=()=>root.isConnected&&version===ticket&&same(submitted)
     try{
       const preview=mode==='preview'
       const data=await (preview?submit(submitted,mode):post('/archive',{id,mode}))
       if(!valid())return
       if(preview)return source(data,'写法检查通过 · 尚未编译')
       r=data
       show(true)
     }catch(e){if(valid())err.textContent=e.message}
   }
   $('#scPreview').onclick=()=>inspect('preview')
   $('#scArchive').onclick=()=>inspect('starter')
   $('#scSolutionLog').onclick=()=>inspect('solution')
   function select(n){
     const row=r.rows[n-1]
     if(!row)return
     cursor=n
     const prev=r.rows[n-2]
     const inGroup=prev&&!prev.closing
     const focused=$('[data-beat="'+n+'"]'),strip=$('.scStrip')
     out.querySelector('[aria-pressed=true]')?.setAttribute('aria-pressed','false')
     focused.setAttribute('aria-pressed','true')
     strip.scrollLeft=focused.offsetLeft-(strip.clientWidth-focused.clientWidth)/2
     $('#scSuite').value=row.suite
     $('#scPrev').disabled=n===1
     $('#scNext').disabled=n===r.total
     const detail=$('#scDetail')
     detail.dataset.n=n
     const fields=r.fields.map((f,i)=>{
       const bad=row.expected[i]!==row.actual[i]
       return `<div class="${bad?'scDiff':''}"><span>${esc(f)}</span><code>${inGroup?esc(prev.actual[i]):'—'}</code><code>${esc(row.expected[i])}</code><code>${esc(row.actual[i])}${bad?' ≠':''}</code></div>`
     }).join('')
     detail.innerHTML=`<div class="titleline"><b>全程第 ${n} 拍 · ${row.ok?'一致':'有差异'}</b><small>PIN ${row.ns-1} ns → OBS ${row.ns} ns</small></div>
       <pre>${esc(row.input)}</pre>
       ${traceBoard(r.rows,n)}
       <div class="scValues"><div><small>字段</small><small>${inGroup?'上拍实测':'新窗口'}</small><small>应得到</small><small>本拍实测</small></div>${fields}</div>
       <p>${esc(explain(row))}</p>
       ${guide&&guide.pick===n?`<div class="scTip">${esc(guide.next)}</div>`:''}`
   }
   function show(scroll=false){
     if(!r)return
     const ends=grouped(r),equal=ends.filter(t=>t.actual[7]===t.expected[7]).length
     const fail=ends.filter(t=>t.expected[7]==='FAIL').length
     const mismatch=r.rows.filter(row=>!row.ok).length
     let start=1
     const groups=ends.map((t,i)=>{
       const option=`<option value="${esc(t.suite)}" data-start="${start}">${pad(i+1)}　${esc(t.suite)} · ${start}–${t.n}</option>`
       start=t.n+1
       return option
     }).join('')
     out.dataset.origin=r.mode||'judge'
     out.innerHTML=`<div class="mBox">
      <div class="titleline"><h3>${labels[out.dataset.origin]} · ${r.passed} / ${r.total} 拍一致</h3><small id="scVersion"></small></div>
      <p>收尾判对 ${equal} / ${ends.length} 组，其中应判 FAIL 的有 ${fail} 组。${equal===ends.length&&mismatch?'结论都对，仍有 '+mismatch+' 拍中间状态不同。':''}</p>
      <div class="titleline"><select id="scSuite" aria-label="跳到一组输入">${groups}</select>
       ${r.first?`<button id="scFirst" class="more">首处差异 · 第 ${r.first} 拍</button>`:'<small>仅限本次给定输入</small>'}</div>
      <div class="scStrip">${r.rows.map(row=>`<button data-beat="${row.n}" class="${row.ok?'scOk':'scBad'}" aria-pressed="false" aria-label="第 ${row.n} 拍${row.ok?'一致':'有差异'}">${row.n}${row.ok?'':' ×'}</button>`).join('')}</div>
      <div class="titleline"><button id="scPrev" class="more">${ic('ChevronLeft',16)}上一拍</button>
      <small>× 表示有差异</small><button class="more" id="scNext">下一拍${ic('ChevronRight',16)}</button></div>
      <div id="scDetail" aria-live="polite"></div>
      <details><summary>本次编译的方法主体</summary><pre>${esc(bodies(r.source))}</pre></details>
      <div class="row wrap">
       <button id="scLog" class="sub">实测日志</button><button id="scSource" class="sub">完整测试台</button>
       ${r.mode?(latest?'<button class="more" id="scBack">回到我的实测</button>':''):'<button class="more" id="scReport" data-evidence>下载报告</button><button class="more" id="scAttach" data-evidence>加入第 '+c.week+' 周作品</button>'}</div>
       <small>${esc(r.tool)}　${esc(r.simulatedAt||'归档实测')}</small>
     </div>`
     $('#scSuite').onchange=e=>select(Number(e.target.selectedOptions[0].dataset.start))
     select(r.first||1)
     versions()
     if(scroll)out.scrollIntoView({block:'start'})
   }

   out.onclick=e=>{
     const b=e.target.closest('button')
     if(!b||b.disabled||!r)return
     if(b.dataset.beat)select(Number(b.dataset.beat))
     if(b.id==='scPrev'||b.id==='scNext')select(cursor+(b.id==='scNext'?1:-1))
     if(b.id==='scFirst')select(r.first)
     if(b.id==='scSource')source(r,'本次仿真测试台')
     if(b.id==='scBack'){r=latest;show()}
     if(b.id==='scLog'){
       const {log}=r
       modal(`<h2>编译与仿真记录</h2><button class="sub" id="scSaveLog">下载日志</button><pre class="log">${esc(log)}</pre>`,true)
       document.querySelector('#scSaveLog').onclick=()=>download(log,id+'.log')
     }
     if(!b.hasAttribute('data-evidence')||r.mode||!same(r.submitted))return
     const md=evidence(c,r)
     if(b.id==='scReport')return download(md,id+'.md')
     const k=c.week-1,old=state.works[k]??db.weeks[k].template
     if(old.includes(md))return toast('这份报告已加入作品。')
     if(old.length+2+md.length>50000)return toast('周作品空间不足，请单独下载。')
     state.works[k]=old+'\n\n'+md;active();toast('已加入第 '+c.week+' 周作品。')
   }
   function status(){
     const start=pending.get(id)
     $('#scRun').disabled=!!start
     root.dataset.state=start?'running':'ready'
     $('#scStatus').textContent=start?`正在本机编译和仿真，已等待 ${Math.floor((Date.now()-start)/1000)} 秒。可以先到其他课程，保留本标签页即可。`:''
   }
   function finish(result,error){
     status()
     if(error){err.textContent=error;return}
     latest=r=result
     document.querySelector('#scParts').innerHTML=nav(c)
     show(same(r.submitted))
   }
   live={root,id,finish}
   $('#scRun').onclick=async()=>{
     if(pending.has(id))return
     const submitted=snapshot()
     ++ticket
     pending.set(id,Date.now());status();err.textContent=''
     let result,error
     try{
       const data=await submit(submitted,'judge')
       result={...data,submitted,version:c.version}
       state.scoreRuns[id]=result
       if(!result.first){state.predict[id]=true;delete state.wrong[id]}
       else if(!state.predict[id])state.wrong[id]=true
       active();view()
     }catch(e){error=e.message}
     finally{pending.delete(id)}
     if(live?.id===id&&live.root.isConnected)live.finish(result,error)
     else toast(c.title+' · '+(error?'仿真未完成':result.passed+'/'+result.total+' 拍一致，已保存结果。'))
   }
   const clock=setInterval(()=>{if(root.isConnected)status();else clearInterval(clock)},1000)
   status();show()
   live.sync=()=>{
     if(!root.isConnected)return
     ++ticket
     if(all)$('#scCombined').innerHTML=combined()
     else if(input.value!==draft(c)){
       input.value=draft(c)
       $('#scSaved').textContent='已同步其他标签的草稿'
     }
     versions()
   }
 }
 return {page,sync:()=>live?.sync?.()}
}
