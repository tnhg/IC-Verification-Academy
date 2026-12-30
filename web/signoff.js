// Student judgments do not alter the simulator's pass/fail status or project credit.
const reasons={
  accept:'接受 · 本轮符合全部条件',
  fatal:'退回 · 仿真提前中止',
  gap:'退回 · 缺少一种操作',
  missing:'退回 · 有交易没有比较',
  diff:'退回 · 比较数据不一致',
  duplicate:'退回 · 重复比较掩盖漏检'
}
const cases=[
  ['fatal',5,'第 4 笔后四个操作分箱已经命中。第 5 笔结束时出现 [ABORT]，没有 CLOSE，后面三笔根本没跑。先查中止点，再完整复跑。'],
  ['accept',8,'八笔观测各有且只有一次比较，结果相符，四种操作都出现过，CLOSE 无积压且报告无误。可以接受这八笔记录。其他输入组合、复位与时序仍需单独验证。'],
  ['missing',7,'第 7 笔端口结果是 00CB，却没有 COMPARE。比较序号 7 对应交易 8。要检查评分路径为何跳过这笔，再逐个 ID 复核。'],
  ['gap',8,'第 4 和第 8 笔都是 XOR。最终掩码 0111 的最高位为 0，整个用例没有 MUL。把第 4 或第 8 笔换成乘法，保留 8 笔复跑，检查延迟和返回值。'],
  ['diff',7,'ED 与 26 逐位异或得到 CB。端口值 00CB 正确，传给比较函数的副本却变成 00CA。先查从监视器到比较函数的传递路径，再对 RTL 下结论。'],
  ['duplicate',6,'第 6 笔有两次 COMPARE，序号分别是 6 和 7。交易 7 没有比较，交易 8 正常。应按 ID 核对次数，并在收尾时报告重复与缺失。']
]

export function createReview({db,state,esc,ic,link,pad,active,modal,download,toast,lines}){
  let generation=0, bundle=null, running=false, source='归档实测', current=1, tag=1, notice=''
  const root=()=>document.querySelector('#signoff')
  const solved=n=>state.verdicts?.[n]===bundle.revision
  const finishCount=()=>bundle.runs.filter(r=>solved(r.number)).length
  const selected=()=>bundle.runs[current-1]
  const lookup=()=>selected().rows[tag-1]
  function supportingLines(result,row){
    const context=result.number===3&&row.tag===7?1:result.number===6&&row.tag===6?2:0
    const ids=result.rows.slice(row.tag-1,row.tag+context).flatMap(r=>r.lines)
    if(context){
      const close=result.log.split('\n').findIndex(s=>s.startsWith('CLOSE '))
      if(close>=0)ids.push(close+1)
    }
    return ids
  }
  function stamp(result) {
    const item=cases[result.number-1]
    const row=result.rows[item[1]-1], tail=result.rows.at(-1)
    return `### 案例 ${pad(result.number)} · ${reasons[item[0]]}\n\n${source}，ALU ${bundle.revision}，种子 1。\n\n核对 ${result.rows.reduce((s,x)=>s+x.checks.length,0)} 次，观测 ${result.rows.length} 笔，操作覆盖 ${tail.coverage}%。XSim 退出码 ${result.exit}，UVM_ERROR ${result.severity.ERROR}，UVM_FATAL ${result.severity.FATAL}。\n\n第 ${row.tag} 笔见 run-${result.number}.log 第 ${supportingLines(result,row).join('、')} 行，报告摘要始于第 ${result.summaryLine} 行。\n\n${item[2]}`
  }
  function evidence(){
    const row=lookup(), log=selected().log.split('\n')
    return `<div class="sgCaption"><b>交易 ${row.tag} · ${row.ns} ns</b><small>原始日志行号</small></div>
      <pre>${supportingLines(selected(),row).map(i=>esc(i+'  '+log[i-1])).join('\n')}</pre>
      <p>${row.checks.length?'COMPARE 中的 index 是第几次比较，id 才是交易编号。':'这一笔有 OBS，下一次观测前没有对应的 COMPARE。'}</p>`
  }
  function switchRow(n){
    tag=n
    const node=root()
    for(const btn of node.querySelectorAll('[data-sg-id]'))btn.setAttribute('aria-pressed',String(+btn.dataset.sgId===tag))
    node.querySelector('.sgEvidence').innerHTML=evidence()
    node.querySelector('#sgChosen').textContent='已选交易 '+tag
    node.querySelector('#sgFeedback').replaceChildren()
  }
  function draw(){
    const node=root()
    if(!node||!bundle)return
    const r=selected(), end=r.rows.at(-1)
    const comparisons=r.rows.reduce((sum,x)=>sum+x.checks.length,0)
    const stats=[['操作覆盖',end.coverage+'%'],['观测 / 计划',r.rows.length+' / 8'],['比较次数',comparisons],['错误 / 致命',r.severity.ERROR+' / '+r.severity.FATAL],['XSim 退出码',r.exit]]
    node.dataset.state='ready'
    node.dataset.case=current
    node.innerHTML=`<section class="card sgPanel">
      <div class="sgCaption"><h2>这批 ALU 结果可以接受吗？</h2><span class="pass">已判对 ${finishCount()} / 6</span></div>
      <p>本次约定执行 8 笔交易。加、与、异或、乘至少各出现一次。每笔必须比较一次且数值相符，结束时无积压、无错误或致命报告。</p>
      <div class="sgCases" role="group" aria-label="挑选实测日志">${bundle.runs.map(({number:n})=>`<button data-sg-case="${n}" aria-pressed="${n===current}">案例 ${pad(n)}${solved(n)?'<span aria-label="已判对">✓</span>':''}</button>`).join('')}</div>
      <div class="sgCaption"><small>${source} · XSim · UVM 1.2 · 种子 1</small><button class="more" id="sgRun" ${running?'disabled':''}>${ic('Play',15)}${running?'正在复跑六组…':'本机复跑六组'}</button></div>
      <div id="sgNotice" role="status">${esc(notice)}</div>
      <div class="sgStats">${stats.map(([k,v])=>`<div><small>${k}</small><strong>${v}</strong></div>`).join('')}</div>
      <div class="sgBins" aria-label="四种操作的覆盖情况">${['ADD 加','AND 与','XOR 异或','MUL 乘'].map((op,i)=>`<span class="${end.mask[3-i]==='1'?'hit':''}">${op} · ${r.rows.filter(row=>row.op===op.split(' ')[0]).length} 笔</span>`).join('')}</div>
      <p class="sgSummary">${r.closed?'CLOSE 中的 pending=0 只表示两个监视队列都已取空。数据出队后还要走到 COMPARE 才算查过。':'未读到 CLOSE。'}这里的百分比只统计四种操作。${link('lesson/uvm-finish-status','怎样看退出码？','more')}</p>
    </section>
    <section class="card sgPanel">
      <h2>逐笔核对</h2>
      <p>点选交易，检查十六进制输入、端口值和比较器实际收到的数据。找最早需要复查的一笔。若只有覆盖缺口或全部符合，选择最后一笔。</p>
      <div class="sgHead" aria-hidden="true"><span>交易</span><span>运算</span><span>端口</span><span>比较序号</span><span>比较值</span></div>
      <div class="sgRows" role="group" aria-label="选择判定依据">${r.rows.map(row=>`<button data-sg-id="${row.tag}" aria-pressed="${row.tag===tag}"><strong>${row.tag}</strong><span>${row.op}<small>${row.a} · ${row.b}</small></span><span>${row.pin}</span><span>${row.checks.map(c=>c.index).join('、')||'—'}</span><span>${row.checks.map(c=>c.actual).join(' ')||'—'}</span></button>`).join('')}</div>
      <div class="sgEvidence">${evidence()}</div>
      <div class="row wrap"><button id="sgLog" class="more">${ic('FileText',16)}完整日志</button><button id="sgSource" class="more">${ic('BookOpen',16)}查看实验代码</button>${link('project/uvm-alu','ALU 工程','more')}</div>
    </section>
    <section class="card sgPanel">
      <div class="sgCaption"><h2>提交判定</h2><small id="sgChosen">已选交易 ${tag}</small></div>
      <div class="sgJudgment"><select id="sgReason" aria-label="验收意见"><option value="">选择结论与理由</option>${Object.entries(reasons).map(([k,v])=>`<option value="${k}">${v}</option>`).join('')}</select>
      <button class="primary" id="sgSubmit">核对证据</button></div>
      <div id="sgFeedback" aria-live="polite"></div>
      <div class="row wrap"><button class="sub" id="sgDownload">${ic('Download',15)}导出判读记录</button><button class="sub" id="sgAdd">写入第 12 周作品</button>${link('weeks/12','查看作品 '+ic('ArrowRight',15),'more')}</div>
    </section>`
    if(solved(current))showAnswer()
  }
  function showAnswer(){
    const [reason,id,why]=cases[current-1]
    root().querySelector('#sgFeedback').innerHTML=`<div class="feedback right"><b>${reasons[reason]} · 证据在第 ${id} 笔</b><p>${why}</p>
      <button class="inline" id="sgNext">${finishCount()===6?'回到第一组':'下一份未完成记录'} ${ic('ArrowRight',16)}</button></div>`
  }
  function grade(){
    const node=root(), reason=node.querySelector('#sgReason').value
    const [wanted,id]=cases[current-1]
    if(reason===wanted&&tag===id){
      state.verdicts??={}
      state.verdicts[current]=bundle.revision
      active()
      draw()
      node.querySelector('#sgFeedback').scrollIntoView({block:'nearest'})
    }else{
      const hint=!reason?'先选择结论。':reason===wanted?'结论对了，再核对最早的异常交易编号。仅缺覆盖或全通过时选最后一笔。':
        '先看有没有提前中止，再把每个交易 ID 与比较次数一一配对，最后核对结果和四种操作。请再试一次。'
      node.querySelector('#sgFeedback').innerHTML=`<div class="feedback bad">${hint}</div>`
    }
  }
  function saveNotes(toWeek){
    const completed=bundle.runs.filter(row=>solved(row.number))
    if(!completed.length)return toast('先完成一个案例的判读。')
    const header='## ALU 签核实训'
    const report=completed.map(stamp)
    if(!toWeek)return download(header+'\n\n'+report.join('\n\n'),'ALU-签核实训.md')
    const base=state.works[11]??db.weeks[11].template
    const fresh=report.filter(note=>!base.includes(note.split('\n')[0]))
    if(!fresh.length)return toast('这些案例已写入第 12 周作品。')
    const next=base+'\n\n'+(base.includes(header)?'':header+'\n\n')+fresh.join('\n\n')
    if(next.length>50000)return toast('本周作品已接近长度上限，请单独导出记录。')
    state.works[11]=next
    active()
    toast('已追加 '+fresh.length+' 个判读案例。')
  }
  function click(e){
    const b=e.target.closest('button')
    if(!b||b.disabled||!root()?.contains(b))return
    if(b.id==='sgRetry')return init(root())
    if(!bundle)return
    if(b.dataset.sgCase){current=Number(b.dataset.sgCase); tag=1; draw()}
    if(b.dataset.sgId)switchRow(Number(b.dataset.sgId))
    if(b.id==='sgSubmit')grade()
    if(b.id==='sgLog'){
      const r=selected()
      modal(`<h2>案例 ${pad(current)} · ${source}</h2><div class="row wrap"><button class="more" id="sgSaveLog">下载本组日志</button><small>第 ${r.summaryLine} 行为报告摘要</small></div><pre class="log">${esc(r.log.split('\n').map((s,i)=>(i+1)+'  '+s).join('\n'))}</pre>`,true)
      document.querySelector('#sgSaveLog').onclick=()=>download(r.log,'run-'+r.number+'.log')
    }
    if(b.id==='sgSource')modal('<h2>签核测试台 · review.sv</h2><div class="sourceCode"><div class="codebody full">'+lines(bundle.source,0,0,true)+'</div></div>',true)
    if(b.id==='sgRun')runLive()
    if(b.id==='sgAdd'||b.id==='sgDownload')saveNotes(b.id==='sgAdd')
    if(b.id==='sgNext'){
      current=bundle.runs.find(r=>!solved(r.number))?.number||1
      tag=1
      draw()
      root().querySelector('.sgCases [aria-pressed=true]').focus({preventScroll:true})
      root().scrollIntoView({block:'start'})
    }
  }
  let pending=null
  async function init(node){
    if(bundle){draw();return}
    node.dataset.state='loading'
    node.textContent='正在核对六份日志…'
    try{
      pending??=fetch('/api/signoff').then(async r=>{
        if(!r.ok)throw Error('归档读取失败。请检查本地服务和日志文件。')
        return r.json()
      }).finally(()=>{pending=null})
      bundle=await pending
      if(node.isConnected)draw()
    }catch(error){
      if(!node.isConnected)return
      node.dataset.state='error'
      node.innerHTML='<p role="alert">'+esc(error.message)+'</p><button id="sgRetry" class="sub">重试</button>'
    }
  }
  async function runLive(){
    if(running)return
    running=true
    notice='正在编译同一份 ALU 并运行六个场景，期间可继续阅读。'
    const button=root().querySelector('#sgRun')
    button.disabled=true
    root().querySelector('#sgNotice').textContent=notice
    try{
      const r=await fetch('/api/signoff',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'})
      const out=await r.json()
      if(!r.ok)throw Error(out.error||'复跑失败')
      if(out.revision!==bundle.revision)throw Error('实验版本已变更，请刷新。')
      bundle=out
      source='本次复跑'
      notice='六组日志均符合实验设计。五组带有故意设置的异常，请逐份判断。'
    }catch(error){
      notice='复跑未完成，继续展示'+source+'。'+error.message
    }finally{
      running=false
      const node=root()
      if(node){
        const why=node.querySelector('#sgReason')?.value
        draw()
        if(why)node.querySelector('#sgReason').value=why
      }else toast(notice)
    }
  }
  function page(){
    const id=++generation
    requestAnimationFrame(()=>{
      const node=root()
      if(!node||id!==generation)return
      node.addEventListener('click',click)
      init(node)
    })
    return '<div id="signoff" data-state="loading"></div>'
  }
  return {page}
}
