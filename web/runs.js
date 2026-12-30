import {makeCoverage, countMatrix, cell} from './coverage.js'
import {makeTriage,mergeTriage} from './triage.js'
import {createReview} from './signoff.js'
const labels={running:'进行中',stopping:'准备停止',complete:'全部符合预期',failed:'运行失败',skipped:'未执行',passed:'通过',detected:'检出故障',queued:'待执行',interrupted:'中断',stopped:'已停止'}
const activeStatus=s=>['running','stopping'].includes(s)
const terminal=s=>!activeStatus(s)&&s!=='queued'
const modes={regression:'项目回归',closure:'覆盖率收敛'}
const timeText=stamp=>stamp?stamp.slice(0,19).replace('T',' '):''
const statusBadge=s=>`<span class="batchStatus b-${s}">${labels[s]}</span>`
const commandBody=async (route,body)=>{
 const res=await fetch('/api/'+route,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
 const r=await res.json()
 if(!res.ok)throw Error(r.error||'回归服务返回错误')
 return r
}

function createRuns(ui){
 const {db,projects,state,esc,ic,pad,link,button,get,text,modal,active,heading,toast,lines,download,refreshProgress}=ui
 const cov=makeCoverage(ui)
 const review=createReview(ui)
 const triage=makeTriage(ui)
 const marked=new Set(['pwm','pwm!'])
 const chosen=new Set()
 let token=0,timer,report=null,tab,submitPending=false,planMode='smoke',busyBatch=null
 const presets=[['smoke','快速自检'],['core','UVM 工程'],['all','全部正常组'],['negative','全部注错组'],['clear','清空']]
 function preset(id){
   marked.clear()
   planMode=id
   for(const p of projects){
     if(id==='smoke'&&p.id==='pwm'){marked.add(p.id);marked.add(p.id+'!')}
     if(id==='core'&&p.tags.includes('UVM')||id==='all')marked.add(p.id)
     if(id==='negative'&&p.canInject)marked.add(p.id+'!')
   }
 }
 function rows(){
   return projects.map(p=>{
     const option=fault=>{
       const id=p.id+(fault?'!':'')
       return `<label><input type="checkbox" data-job="${id}" ${marked.has(id)?'checked':''}>${fault?'注错':'正常'}</label>`
     }
     return `<div class="runRow"><div>${link('project/'+p.id,esc(p.title)+ic('ArrowUpRight',13))}
       <small>${esc(p.tool)} · ${p.passed} 项${p.id==='mesi'?'形式验证任务':'正常测试'}</small></div><div>${option(false)}${p.canInject?option(true):'<small>无注错</small>'}</div></div>`
   }).join('')
 }
 function summary(){
   const normal=projects.filter(p=>marked.has(p.id))
   const total=normal.reduce((n,p)=>n+p.passed,0)
   return `<div class="titleline"><h2>本次安排</h2><small>${marked.size} 项任务</small></div>
     <div class="runCounts"><div><strong>${normal.length}</strong>个正常组</div><div><strong>${marked.size-normal.length}</strong>个注错组</div></div>
     <p class="runSub">正常组包含 ${total} 个入口${normal.some(p=>p.id==='mesi')?'，其中 4 项为形式验证任务':''}。每个注错组只计一次检查器检验。</p>
     <button data-action="batchStart:regression" class="primary" ${marked.size?'':'disabled'}>${ic('Play',17)}开始本机回归</button>
     <div class="runHelp">${ic('Info',16)}<p>按左侧顺序逐项运行，可以离开页面。关闭本地服务会中断批次。完整回归可能需要数分钟。</p></div>`
 }
 function builder(){
   return `<div class="runGrid"><section class="card runCard">
     <div class="titleline"><h2>选择项目与测试组</h2><small>${projects.length} 个项目</small></div>
     <div class="row wrap miniTabs">${presets.map(([id,name])=>button('batchPreset:'+id,name,planMode===id?'chosen':'')).join('')}</div>
     <div class="planInfo"><small>预设会替换现有选择</small>${button('batchJump','已选 '+marked.size+' 项 · 查看安排 '+ic('ArrowDown',14),'more')}</div>
     <div class="runRows">${rows()}</div></section>
     <div class="runAside"><section class="card runCard" id="planTotals">${summary()}</section>
      <section class="card runCard runGuide"><h3>${ic('BookOpen',17)} 第一次做回归</h3>
       <p>先用 PWM 跑一组正常测试和一次相移注错。前者应通过，后者应在第 0 拍发现异常。注错被检出才说明负例有效。</p>
       ${link('lesson/job-runbook','读懂回归记录 '+ic('ChevronRight',15),'more')}
       ${link('debug/pwm','练习找第一处错误 '+ic('ChevronRight',15),'more')}</section>
     </div></div>`
 }
 function page(arg){
   token++;clearTimeout(timer)
   report=null
   tab=arg||'plan'
   const sub=tab==='triage'?'按目标检查七份独立运行的日志，区分编译中断、预期注错、真实偏差和漏检。':
       tab==='signoff'?'用六份 XSim 实测记录练习审核。先检查覆盖、交易和报告，再决定本轮结果能否接受。':
       tab==='closure'?'用桥接项目的交易记录找出覆盖空缺。先选择定向测试，再重跑确认。':
       tab==='plan'?'将若干项目组成一个批次。正常回归验证功能，故障注入检验检查器。':'查看本机批次的命令、版本、耗时和实际结果。最多保留最近 20 批。'
   const section=['plan','closure','signoff','triage'].includes(tab)?tab:'history'
   const visible=tab==='triage'?triage.page():tab==='plan'?builder():tab==='closure'?cov.board(chosen):tab==='signoff'?review.page():'<p>读取本机记录…</p>'
   const id=token
   if(!['signoff','triage'].includes(tab))requestAnimationFrame(()=>{if(alive(id))sync(id)})
   return heading('回归与覆盖',sub)+`<div class="tabs runTabs">`+
      [['plan','项目回归'],['closure','覆盖率收敛'],['triage','回归分诊'],['signoff','签核实训'],['history','运行记录']].map(([k,n])=>link(k==='plan'?'runs':'runs/'+k,n,k===section?'active':'')).join('')+
     `</div><div id="batchAlert" aria-live="polite"></div><div class="workbench" id="runArea">${visible}</div>`
 }
 function alive(id){return id===token&&!!document.querySelector('#runArea')}
 function updateButtons(){
   const jump=document.querySelector('[data-action="batchJump"]')
   if(jump)jump.innerHTML='已选 '+marked.size+' 项 · 查看安排 '+ic('ArrowDown',14)
   const start=document.querySelector('#runArea [data-action^="batchStart:"]')
   if(!start)return
   start.disabled=!!busyBatch||submitPending||!(tab==='closure'?chosen:marked).size
   start.parentNode.querySelector('.busyLink')?.remove()
   if(busyBatch)start.insertAdjacentHTML('afterend',link('runs/'+busyBatch.id,'查看进行中的回归 '+ic('ArrowRight',15),'more busyLink'))
 }
 function list(records){
   if(!records.length)return `<div class="empty card">${ic('ListChecks',34)}<h2>暂无本机回归记录</h2>${link('runs','选择项目开始','primary')}</div>`
   return `<section class="card runCard"><h2>最近的批次</h2><p class="runSub">记录保存在本机服务目录。这里的数量按任务分组，注错单列。</p>
    ${records.map(r=>link('runs/'+r.id,`<div><b>${modes[r.purpose]} · ${r.id.slice(0,6)}</b><small>${timeText(r.started)} · ${r.total} 项任务</small></div>
     <div class="historyStats">通过 ${r.passed}　检出 ${r.detected}　失败 ${r.failed}　未执行 ${r.skipped}　中断 ${r.interrupted}</div>${statusBadge(r.status)}${ic('ChevronRight',15)}`,'runRecord')).join('')}</section>`
 }
 function detail(b){
   const isLive=activeStatus(b.status)
   const finished=b.jobs.filter(j=>terminal(j.status)).length
   const count=s=>b.jobs.filter(j=>j.status===s).length
   const bad=count('failed')+count('interrupted')+count('skipped')
   return `<section class="card runCard receipt"><div class="titleline"><div class="row wrap"><h2>${modes[b.purpose]} · ${b.id.slice(0,6)}</h2>${statusBadge(b.status)}</div>
    <div class="row wrap">${isLive?b.status==='running'?button('batchStop','当前项完成后停止'):'<small>等待当前项结束</small>':
       (bad&&b.purpose==='regression'?button('batchRetry','选中未通过项'):'')+button('batchDownload',ic('Download',16)+'导出报告')}</div></div>
     <p class="runSub">开始于 ${timeText(b.started)} · 共 ${b.jobs.length} 项${b.ended?' · 结束于 '+timeText(b.ended):''}</p>
     ${b.purpose==='closure'?'<p class="runSub">读错误和写错误是预期的总线响应。正确转发表示检查通过，屏蔽错误响应才是本实验注入的故障。</p>':''}
     <div class="batchBar">${b.jobs.map(j=>`<i class="b-${j.status}"></i>`).join('')}</div>
     <div class="runMiniSummary">通过 ${count('passed')}　检出故障 ${count('detected')}　失败 ${count('failed')}　未执行 ${count('skipped')}　中断 ${count('interrupted')}${isLive?'　剩余 '+(b.jobs.length-finished):''}</div>
     ${b.error?`<p class="feedback bad">${esc(b.error)}</p>`:''}
     <div class="runRows">${b.jobs.map((j,i)=>`<button class="reportRow" data-action="batchLog:${i}">
       <span class="runNum">${pad(i+1)}</span><div><b>${esc(j.title)} · ${j.fault?'注错':'正常'}</b><small>${esc(j.command)}</small></div>
       <small>${j.ended?j.seconds.toFixed(1)+' 秒':'—'}</small>${statusBadge(j.status)}${ic('ChevronRight',15)}</button>`).join('')}</div>
       <div class="inlineLinks">${link('runs/history','所有记录','more')}${link(b.purpose==='closure'?'runs/closure':'runs','重新选任务 '+ic('ArrowRight',15),'more')}</div></section>
       ${b.purpose==='closure'&&!isLive?`<div class="measured" id="coverageLeft">${cov.report(b)}</div>`:''}`
 }
 function takeCredit(b){
   if(!state.batches[b.id])return
   let changed=false
   for(const j of b.jobs){
     if(!j.fault&&j.status==='passed'&&projects.some(p=>p.id===j.id&&p.commit===j.commit)&&state.ran[j.id]!==j.commit){
       state.ran[j.id]=j.commit;changed=true
     }
   }
   if(terminal(b.status)){delete state.batches[b.id];changed=true}
   if(changed){active();refreshProgress()}
 }
 async function sync(id){
   clearTimeout(timer)
   try{
     const isDetail=/^[0-9a-f]{16}$/.test(tab)
     const data=await get('/api/batches'+(isDetail?'/'+tab:''))
     if(!alive(id))return
     const live=isDetail?activeStatus(data.status):data.some(r=>activeStatus(r.status))
     const area=document.querySelector('#runArea')
     const alert=document.querySelector('#batchAlert')
     if(isDetail){
       report=data
       takeCredit(data)
       const focused=document.activeElement?.dataset.action
       area.innerHTML=detail(data)
       if(focused?.startsWith('batch'))area.querySelector(`[data-action="${focused}"]`)?.focus({preventScroll:true})
     }else if(tab==='history')area.innerHTML=list(data)
     else if(live){
       const b=data.find(r=>activeStatus(r.status))
       alert.innerHTML=link('runs/'+b.id,ic('Activity',17)+'已有批次在运行，查看实时进度 '+ic('ArrowRight',15),'mapentry')
     }else alert.innerHTML=''
     if(!isDetail){
       busyBatch=data.find(r=>activeStatus(r.status))
       updateButtons()
     }
     if(live)timer=setTimeout(()=>sync(id),document.hidden?3000:1100)
   }catch{
     if(!alive(id))return
     report=null
     document.querySelector('#batchAlert').innerHTML='<p class="feedback bad">记录不可用。请检查服务，或从运行记录选择最近的批次。</p>'
     if(!['plan','closure'].includes(tab))document.querySelector('#runArea').innerHTML=link('runs/history','打开运行记录','more')
   }
 }
 let pendingTimer,checking=false
 function watch(){
   clearTimeout(pendingTimer)
   if(Object.keys(state.batches).length)pendingTimer=setTimeout(settle,document.hidden?5000:2000)
 }
 async function settle(){
   if(checking)return
   clearTimeout(pendingTimer)
   const own=Object.keys(state.batches)
   if(!own.length)return
   checking=true
   try{
     if(own.length===1&&own[0]===report?.id&&alive(token)&&activeStatus(report.status))return
     const records=await get('/api/batches')
     for(const id of own){
       const b=records.find(r=>r.id===id)
       if(!b){delete state.batches[id];active();continue}
       takeCredit(await get('/api/batches/'+id))
     }
   }catch{ /* Retry when the local service is reachable again. */ }
   finally{checking=false;watch()}
 }
 async function start(purpose,b){
   if(submitPending||busyBatch)return
   submitPending=true;b.disabled=true
   const entries=purpose==='closure'?['uvm-bridge',...chosen].map(id=>({id,fault:false})):
     projects.flatMap(p=>[false,true].filter(f=>marked.has(p.id+(f?'!':''))).map(fault=>({id:p.id,fault})))
   try{
     const r=await commandBody('batches',{purpose,entries})
     state.batches[r.id]=true;active();watch()
     if(b.isConnected)location.hash='#/runs/'+r.id
     else toast('回归已启动，可从运行记录查看。')
   }catch(err){toast(err.message);if(b.isConnected)sync(token)}
   finally{submitPending=false;updateButtons()}
 }
 function downloadReport(b){
   let parts=[`# 芯验学堂 · ${modes[b.purpose]} ${b.id}`,`开始 ${b.started}　结束 ${b.ended||'待定'}　${labels[b.status]}`]
   b.jobs.forEach((j,i)=>{
     parts.push(`## ${i+1}. ${j.title} · ${j.fault?'注错':'正常'} · ${labels[j.status]}`,
        `上游提交 \`${j.commit}\`　工具 ${j.tool}　耗时 ${j.seconds} 秒`,
        '```text\n'+j.command+'\n'+(j.output||'没有结果')+'\n```')
     if(j.trace)parts.push('```text\n'+j.trace.map(t=>`n=${t.n} write=${t.write} addr=${t.addr} wait=${t.wait} err=${t.err}`).join('\n')+'\n```')
   })
   if(b.purpose==='closure'&&b.jobs[0].status==='passed'){
     const extra=b.jobs.slice(1).flatMap(j=>j.status==='passed'?j.trace:[])
     const m=countMatrix(b.jobs[0].trace,extra)
     parts.push(`## 实测覆盖 ${m.hit}/12`, '行依次为读成功、读错误、写成功、写错误。列为等待 0、1–3、4–8 拍。',
       '```text\n'+Array.from({length:4},(_,i)=>m.cells.slice(i*3,i*3+3).map(c=>c.base.length+c.add.length).join('  ')).join('\n')+'\n```')
   }
   download(parts.join('\n\n'),'回归报告-'+b.id+'.md')
 }
 function check(t){
   if(t.dataset.job){
     if(t.checked)marked.add(t.dataset.job);else marked.delete(t.dataset.job)
     planMode=''
     document.querySelectorAll('.miniTabs button').forEach(b=>b.classList.remove('chosen'))
     document.querySelector('#planTotals').innerHTML=summary()
   }
   if(t.dataset.cover){
     if(t.checked)chosen.add(t.dataset.cover);else chosen.delete(t.dataset.cover)
     cov.choose(cell(db.closure.find(c=>c.id===t.dataset.cover)),chosen,null)
   }
   updateButtons()
 }
 async function action(b,k,s){
   const area=document.querySelector('#runArea')
   if(k==='batchPreset'){preset(s);area.innerHTML=builder()}
   if(k==='batchJump')document.querySelector('#planTotals').scrollIntoView({block:'center'})
   if(k==='batchCell'){cov.choose(+s,chosen,report);area.querySelector(`[data-action="batchCell:${s}"]`)?.focus({preventScroll:true})}
   if(k==='batchClear'){chosen.clear();area.innerHTML=cov.board(chosen)}
   if(['batchCell','batchPreset','batchClear'].includes(k))updateButtons()
   if(k==='batchStart')return start(s,b)
   if(k==='batchStop'&&report){
     try{await commandBody('batches/'+report.id+'/stop',{});toast('已请求在当前任务结束后停止')}
     catch(err){toast(err.message)}
   }
   if(k==='batchDownload'&&report)downloadReport(report)
   if(k==='batchRetry'&&report){
     marked.clear();planMode=''
     for(const j of report.jobs)if(['failed','interrupted','skipped'].includes(j.status))marked.add(j.id+(j.fault?'!':''))
     location.hash='#/runs'
   }
   if(k==='batchLog'&&report){
     const j=report.jobs[+s]
     modal(`<h2>${esc(j.title)} · ${labels[j.status]}</h2><p>${esc(j.tool)} · ${j.seconds} 秒</p><small>上游提交 ${esc(j.commit)}</small>
       <pre class="log">${esc(j.command)}\n\n${esc(j.output||'暂无完成记录。')}</pre>
       ${j.trace?`<h3>实际采样</h3><pre class="log">${esc(j.trace.map(r=>`第 ${r.n} 笔 · 0x${r.addr} · ${r.write?'写':'读'}${r.err?'错误':'成功'} · 等待 ${r.wait} 拍`).join('\n'))}</pre>`:''}
       ${projects.some(p=>p.id===j.id)?link('project/'+j.id,'回到项目页 '+ic('ArrowUpRight',16),'inline'):link('runs/closure','回到补测方案','inline')}`,true)
   }
   if(k==='batchCase'||k==='batchFile'){
     const [cid,field]=s.split('.')
     const x=db.closure.find(c=>c.id===cid)
     if(k==='batchCase')modal(`<h2>${esc(x.title)}</h2><p>${esc(x.summary)}</p><p>${esc(x.tip)}</p>
       <div class="feedback"><b>核对思路</b><p>${esc(x.explanation)}</p></div>
       <div class="row wrap">${[['source','测试源码'],['log','实测日志'],['faultLog','故障日志']].map(([f,n])=>button('batchFile:'+cid+'.'+f,n)).join('')}</div>
       <hr><p>在临时副本中屏蔽错误响应，验证协议检查器是否能识别它。该结果单独记录，不计入覆盖率。</p>
       ${button('batchFault:'+cid,ic('Bug',15)+'本机注错','primary')}<div id="caseResult"></div>`)
     else{
       const at=location.hash
       try{
         const content=await text(x[field+'Key'])
         if(at!==location.hash||!b.isConnected)return
         modal(`<h2>${esc(x.title)}</h2>${button('batchCase:'+cid,'返回场景','more')}`+
             (field==='source'?'<div class="codebody full">'+lines(content,0,0,true)+'</div>':'<pre class="log">'+esc(content)+'</pre>'),true)
       }catch{toast('无法读取记录')}
     }
   }
   if(k==='batchFault'){
     const out=document.querySelector('#caseResult')
     b.disabled=true;out.textContent='正在编译并运行故障组…'
     try{
       const r=await commandBody('run',{id:s,fault:true})
       out.innerHTML='<div class="feedback right"><b>捕获响应映射错误</b><pre>'+esc(r.output)+'</pre></div>'
       active()
     }catch(e){out.textContent=e.message}finally{b.disabled=false}
   }
 }
 document.addEventListener('visibilitychange',()=>{if(!document.hidden&&alive(token)&&!['signoff','triage'].includes(tab))sync(token)})
 function previewClosure(ids){
   if(!ids.length||ids.some(id=>!db.closure.some(c=>c.id===id)))return
   chosen.clear()
   ids.forEach(id=>chosen.add(id))
   location.hash='#/runs/closure'
   toast('已勾选 '+chosen.size+' 项补测，尚未启动回归。')
 }
 return {page,action,check,settle,watch,previewClosure,merge:input=>mergeTriage(db,state,input)}
}

export { createRuns }
