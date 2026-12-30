// Directions and settings come from the exercise source. The observations
// and counters come from the two archived runs, never from the quiz answer.
const scenarios = {
  'report-filter': {id:'DETAIL', steps:['默认阈值','提高阈值','关闭动作','核对汇总']},
  'report-action': {id:'EVENT', steps:['仅显示','上限为零','设置上限','核对汇总']},
  'report-catcher': {id:'COMPARE', steps:['降级处理','直接截获','再次比较','核对汇总']}
}
let instance = 0

function requireTrace(ok) {
  if (!ok) throw new Error('Incomplete reporting evidence')
}

function values(line) {
  return Object.fromEntries([...line.matchAll(/(\w+)=([0-9a-f]+)/g)].map(m=>[m[1],m[2]]))
}

function evidence(ex, log, fault) {
  const id = scenarios[ex.id].id
  const lines = log.split(/\r?\n/).map((s,i)=>({s,n:i+1}))
  const one = predicate => {
    const rows = lines.filter(({s})=>predicate(s))
    requireTrace(rows.length===1)
    return rows[0]
  }
  requireTrace(lines[0].s===`CASE ${ex.id} ${fault?'NEGATIVE_CONTROL':'NORMAL'}`)
  const result = one(s=>s.startsWith('RESULT '))
  const summary = one(s=>s==='--- UVM Report Summary ---')
  const end = one(s=>s.startsWith('$finish called at time'))
  const error = one(s=>/^UVM_ERROR\s*:\s*\d+$/.test(s))
  const idRow = one(s=>s.startsWith(`[${id}] `))
  const errors = Number(error.s.split(':')[1])
  const count = Number(idRow.s.split(/\s+/)[1])
  const final = values(result.s)
  requireTrace(result.n < summary.n && summary.n < idRow.n && idRow.n < end.n &&
    errors===Number(fault) && count===Number(final.id_count??final.detail_count))
  const messages = lines.filter(({s})=>/^UVM_(INFO|ERROR) .*: uvm_test_top \[/.test(s))
  const reports = messages.filter(({s})=>s.startsWith('UVM_ERROR '))
  requireTrace(reports.length===errors && !/^UVM_(FATAL|WARNING) [^: ]/m.test(log))
  const samples = lines.filter(({s})=>s.startsWith('SAMPLE '))
  requireTrace(samples.length===3 && samples[2].n < result.n)
  const rows = samples.map((sample,i)=>{
    const v = values(sample.s)
    const prev = i ? samples[i-1].n : 0
    const records = lines.slice(prev,sample.n).filter(({s})=>
      /^(SAMPLE |CATCH |UVM_(?:INFO|ERROR) .*: uvm_test_top \[)/.test(s))
    const visible = records.find(({s})=>s.includes(`[${id}] `))
    const callback = records.find(({s})=>s.startsWith('CATCH '))
    const fields = id==='DETAIL'?['expected','actual','detail_count']:
      id==='EVENT'?['id_count','info_delta','quit','limit']:['expected','actual','id_count','errors']
    requireTrace(v.step===String(i+1) && fields.every(k=>v[k]!==undefined))
    return {v,records,visible,callback}
  })
  requireTrace(Number(rows[2].v.id_count??rows[2].v.detail_count)===count)
  if (id==='COMPARE') {
    for (const k of ['demoted','caught']) {
      const stat = one(s=>s.startsWith(`Number of ${k} UVM_ERROR reports`))
      requireTrace(Number(stat.s.split(':')[1])===Number(final[k]) && final[k]==='1')
    }
    requireTrace(rows[0].callback?.s.startsWith('CATCH demote ') &&
      rows[1].callback?.s.startsWith('CATCH consume ') && final.errors===String(errors))
  }
  if (id!=='DETAIL') {
    const limit = one(s=>s.startsWith('Quit count '))
    requireTrace(Number(limit.s.match(/:\s*(\d+)/)?.[1])===Number(final.quit))
  }
  const records = lines.filter(({s,n})=>n===result.n || n===idRow.n || n===error.n ||
    /^UVM_ERROR .*: uvm_test_top \[|^Quit count |^Number of (demoted|caught) UVM_ERROR |^\[(ACTION|FILTER)_GUARD\]/.test(s))
  rows.push({v:final,records})
  return {rows,fault,count,errors,report:reports[0]?.s.match(/\[(\w+)\] /)?.[1],id}
}

// The instructional labels describe the policy in the SV source. Keep them
// separate from the raw UVM lines, which include absolute paths and timestamps.
function describe(run,index) {
  const {fault,id,count,errors,report,rows} = run
  const {v,visible,callback} = rows[index]
  const final = index===3
  const mismatch = v.expected!==v.actual
  const input = `${v.expected} / ${v.actual}`
  const output = visible ? visible.s.split(' ')[0] : '无明细'
  if (final) {
    const stats = id==='DETAIL' ? [['总比较',v.checked],['失配',v.mismatched],['DETAIL',count]] :
      id==='EVENT' ? [['EVENT',count],['信息增量',v.info_delta],['退出计数',v.quit]] :
      [['降级',v.demoted],['截获',v.caught],['COMPARE',count],['退出计数',v.quit]]
    const note = id==='DETAIL' ?
      (fault?'独立检查读到失配计数，用另一个 ID 上报错误。':'比较次数取自记分变量。ID 汇总只记录进入报告服务器执行阶段的消息。') :
      id==='EVENT' ?
        (fault?'最后一条未进入执行阶段。检查器只打印错误，不改变退出计数。':'第二、三条没有显示，仍进入了 ID 和信息级统计。只有第三条累加退出次数。') :
        (fault?'意外失配保留原始错误级别，捕获器的两项预期次数没有变化。':'捕获器摘要保留了两种处理的证据。ID 统计只包含继续执行的那条信息。')
    return {stats,note,flow:[['报告 ID',id],['错误数',errors],['错误来源',report||'无']],alert:!!errors}
  }
  if (id==='DETAIL') {
    const rule = ['HIGH > MEDIUM','HIGH = HIGH','NO_ACTION'][index]
    const note = ['消息要求的详细程度超过阈值。宏外的比较照常执行。','只提高 DETAIL 的阈值。此时相等也能通过详细程度检查。',
      mismatch?'实际值与期望值不同。关闭整个 ID 后，错误也被挡住了。去汇总找独立检查。':'整个 ID 的动作已关闭，成功明细不再出现。'][index]
    const seen = rows.slice(0,index+1)
    return {flow:[['期望 / 实测',input],['处理条件',rule],['终端',output]],
      stats:[['已比较',seen.length],['失配',seen.filter(r=>r.v.expected!==r.v.actual).length],['DETAIL',v.detail_count]],
      note,alert:mismatch}
  }
  if (id==='EVENT') {
    const action = index===0?'DISPLAY':index===2 && fault?'NO_ACTION':'COUNT'
    const note = ['只显示这一条。ID 和信息级计数先于动作处理。','只保留计数动作。退出上限为零时，退出计数不增加。',
      fault?'第三步关闭了该 ID。同样看不到明细，但这次消息不再进入服务器统计。':'当前退出上限为 4。只有计数动作也能改变退出计数，终端仍然没有明细。'][index]
    return {flow:[['退出上限',v.limit],['动作',action],['终端',output]],
      stats:[['EVENT',v.id_count],['信息增量',v.info_delta],['退出计数',v.quit]],note,alert:index===2 && fault}
  }
  const action = callback?.s.startsWith('CATCH demote')?'降级 · THROW':
    callback?'CAUGHT':mismatch?'THROW':'无需报告'
  const note = ['第一笔符合预期失配规则。捕获器改为 INFO 再放行，原 ID 仍然计数。','第二笔符合截获规则。捕获器记录证据后结束传递，服务器没有收到这条报告。',
    mismatch?'第三笔沿用相同的 ID，数值却不在预期规则中。捕获器让原始错误继续上报。':'第三笔比较相等，没有触发错误。与上一笔同样没有明细，原因不同。'][index]
  return {flow:[['期望 / 实测',input],['回调处理',action],['终端',output]],
    stats:[['COMPARE',v.id_count],['错误数',v.errors],['回调命中',rows.slice(0,index+1).filter(r=>r.callback).length]],
    note,alert:Number(v.errors)>0}
}

function mount(host,ex,normal,fault,{esc,ic}) {
  let index = -1, mode = 'normal'
  const scenario = scenarios[ex.id]
  const diff = normal.rows.findIndex((r,i)=>r.records.map(t=>t.s.replace(/^UVM_(INFO|ERROR) .*: uvm_test_top /,'$1 ')).join('\n')
    !==fault.rows[i].records.map(t=>t.s.replace(/^UVM_(INFO|ERROR) .*: uvm_test_top /,'$1 ')).join('\n'))
  requireTrace(diff>=0)
  const title = `<h3>${ic('Workflow',19)}报告追踪</h3>`
  function panel(run) {
    const {flow,stats,note,alert} = describe(run,index)
    const records = run.rows[index].records
    return `<section class="rpPanel ${alert?'rpAlert':''}">
      <div class="rpTag">${ic(run.fault?'Bug':'CircleCheck',16)}${run.fault?'注错组':'正常组'}<small>${index===3?'运行汇总':'第 '+(index+1)+' 步'}</small></div>
      <div class="rpFlow">${flow.map(([k,v])=>`<div><small>${esc(k)}</small><strong>${esc(v)}</strong></div>`).join(ic('ArrowRight',14))}</div>
      <div class="rpStats">${stats.map(([k,v])=>`<div><small>${esc(k)}</small><b>${esc(v)}</b></div>`).join('')}</div>
      <p>${esc(note)}</p>
      <details><summary>查看本步日志 · ${records.length} 行</summary><pre>${esc(records.map(r=>r.n+'  '+r.s).join('\n'))}</pre></details>
    </section>`
  }
  function draw() {
    host.dataset.step=String(index)
    host.dataset.mode=mode
    if (index<0) {
      host.innerHTML=`<div class="rpTop">${title}<small>XSim · UVM 1.2</small></div>
        <div class="rpIntro"><p>先预测，再逐步查看 ${scenario.id} 的处理过程，对照两组实测日志。</p>
        <button id="reportReveal" type="button" class="sub">${ic('Eye',16)}查看第 1 步</button></div>`
      return
    }
    const selected = mode==='both'?[normal,fault]:[mode==='fault'?fault:normal]
    host.innerHTML=`<div class="rpTop">${title}<button type="button" id="reportHide">${ic('EyeOff',15)}收起实测</button></div>
      <div class="rpBar">
        <div role="group" aria-label="选择回放组" class="rpModes">
          ${[['normal','正常'],['fault','注错'],['both','并排对照']].map(([k,v])=>`<button type="button" data-rp-mode="${k}" aria-pressed="${mode===k}">${v}</button>`).join('')}
        </div>
        <button type="button" id="reportDiff">${ic('Crosshair',15)}定位首次差异</button>
      </div>
      <div class="rpSteps" role="group" aria-label="报告处理步骤">${scenario.steps.map((label,i)=>`<button type="button" data-rp-step="${i}" ${index===i?'aria-current="step"':''}><span>${i===3?'Σ':'0'+(i+1)}</span>${label}</button>`).join('')}</div>
      <div class="rpNav">
        <button type="button" class="sub" id="reportPrev" ${index===0?'disabled':''}>${ic('ChevronLeft',15)}上一步</button>
        <output aria-live="polite">${index===3?'核对汇总':'步骤 '+(index+1)+' / 3'}${mode==='both'?(index===diff?' · 首次差异':index<diff?' · 两组一致':' · 两组对照'):mode==='normal'?' · 正常':' · 注错'}</output>
        <button type="button" class="sub" id="reportNext" ${index===3?'disabled':''}>${index===2?'看汇总':'下一步'}${ic('ChevronRight',15)}</button>
      </div>
      <div class="rpPanels">${selected.map(panel).join('')}</div>`
  }
  const active = () => host.querySelector('[aria-current="step"]')
  host.addEventListener('click',event=>{
    const button=event.target.closest('button')
    if(!button||button.disabled||!host.contains(button))return
    if (button.dataset.rpMode) mode=button.dataset.rpMode
    else if (button.dataset.rpStep!==undefined) index=Number(button.dataset.rpStep)
    else if (button.id==='reportReveal') index=0
    else if (button.id==='reportHide') {index=-1; mode='normal'}
    else if (button.id==='reportPrev') index--
    else if (button.id==='reportNext') index++
    else if (button.id==='reportDiff') {index=diff; mode='both'}
    else return
    draw()
    const next = button.id ? host.querySelector('#'+button.id) : button.dataset.rpMode?host.querySelector('[aria-pressed="true"]'):null
    const focus = next && !next.disabled ? next : active()||host.querySelector('#reportReveal')
    focus?.focus({preventScroll:true})
  })
  host.addEventListener('keydown',event=>{
    if (!event.target.closest('[data-rp-step]')||event.altKey||event.ctrlKey||event.metaKey) return
    const next={ArrowLeft:Math.max(0,index-1),ArrowRight:Math.min(3,index+1),Home:0,End:3}[event.key]
    if(next===undefined)return
    event.preventDefault()
    index=next
    draw()
    active().focus({preventScroll:true})
  })
  draw()
  host.dataset.state='ready'
}

export function reportWidget(ex,{text,ic,esc}) {
  if(!Object.hasOwn(scenarios,ex?.id))return ''
  const token = String(++instance)
  requestAnimationFrame(async()=>{
    const host=document.querySelector('#reportLab')
    if(host?.dataset.instance!==token)return
    try {
      requireTrace(ex.logKey && ex.faultLogKey)
      const logs=await Promise.all([text(ex.logKey),text(ex.faultLogKey)])
      if(host.isConnected)mount(host,ex,evidence(ex,logs[0],false),evidence(ex,logs[1],true),{esc,ic})
    } catch {
      if(!host.isConnected)return
      host.dataset.state='error'
      host.innerHTML='<p role="alert">无法核对这组归档。请刷新页面，或用正常日志、故障日志按钮查看原始记录。</p>'
    }
  })
  return `<section id="reportLab" aria-label="UVM 报告追踪" data-instance="${token}" data-state="loading">正在核对两组实测记录…</section>`
}
