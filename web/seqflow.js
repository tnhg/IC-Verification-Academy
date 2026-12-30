// Timestamps, fields and source references come from the paired XSim archives.
// POLICY is configuration, not a timed event. Compare behavior at matching ns.
const cases = {
  'seq-arb': {
    title:'仲裁与取件', lead:'先预测驱动器会取走哪一笔，再对照两组请求的授权顺序。',
    labels:['申请','申请','取件','取件','报告'], error:'ARB_ORDER',
    source:'if ($test$plusargs("FAULT")) sqr.set_arbitration'
  },
  'seq-done': {
    title:'驱动与完成', lead:'先推算接口接收和序列返回的时刻，再核对两组记录。',
    labels:['驱动','采样','采样','采样','报告'], error:'EARLY_DONE',
    source:'if (early) seq_item_port.item_done()'
  },
  'seq-id': {
    title:'响应与读取', lead:'先写下两次读取的编号，再对照响应到达和取出的顺序。',
    labels:['取件','取件','响应','响应','报告'], error:'RESPONSE_ID',
    source:'if ($test$plusargs("FAULT")) get_response'
  }
}
let instance = 0
function check(condition) {
  if (!condition) throw new Error('Incomplete sequence evidence')
}
const fields = s => Object.fromEntries([...s.matchAll(/(\w+)=([a-f0-9/]+)/g)].map(m=>[m[1],m[2]]))
const pair = row => row.id+'/'+row.data
const ranks = rows => rows.map(r=>r.rank).join(' → ') || '无'
const ids = rows => rows.map(r=>r.id).join(' → ') || '无'
const hex = data => '0x'+data.toUpperCase()

function parse(id, log, fault) {
  const lines=log.split(/\r?\n/).map((s,i)=>({s,line:i+1}))
  const one = re => {
    const matches=lines.filter(r=>re.test(r.s))
    check(matches.length===1)
    return matches[0]
  }
  check(lines[0].s===`CASE ${id} ${fault?'NEGATIVE_CONTROL':'NORMAL'}`)
  const source=one(/^SHA256 /).s
  check(/^SHA256 [a-f0-9]{64} /.test(source) && source.endsWith(' src/'+id+'.sv'))
  const result=one(/^RESULT /)
  const summary=one(/^--- UVM Report Summary ---$/)
  const errors=one(/^UVM_ERROR\s*:\s*\d+$/)
  const finish=one(/^\$finish called at time /)
  const end=Number(finish.s.match(/time : (\d+) ns /)?.[1])
  const total=Number(errors.s.split(':')[1])
  const reports=lines.filter(r=>/^UVM_ERROR (?! *:)/.test(r.s))
  check(result.line<summary.line && summary.line<errors.line && errors.line<finish.line &&
    end>0 && total===Number(fault) && total===reports.length &&
    one(/^UVM_WARNING\s*:/).s.endsWith(' 0') && one(/^UVM_FATAL\s*:/).s.endsWith(' 0') &&
    !/^(?:UVM_(?:WARNING|FATAL) (?! *:)|ERROR:|FATAL:)/m.test(log))
  const records=[result,...reports,errors,finish]
  let reportLine
  if (fault) {
    const report=reports[0]
    const match=report.s.match(/exercise\.sv\((\d+)\) @ (\d+): uvm_test_top \[(\w+)\]/)
    check(result.line<report.line && report.line<summary.line && match &&
      Number(match[2])===end*1000 && match[3]===cases[id].error)
    reportLine=Number(match[1])
  }
  const events=lines.filter(({s})=>/^(?:REQUEST|GRANT|TAKE|DRIVE|STALL|RETURN|ACCEPT|SEND|READ) /.test(s))
    .map(r=>{
      const data=fields(r.s)
      return {...r,...data,time:Number(data.ns),kind:r.s.split(' ')[0]}
    })
  check(events.every((r,i)=>r.line<result.line && r.time>=(events[i-1]?.time??0) && r.time<=end))
  const order=events.map(r=>r.kind).join(' ')
  const v=fields(result.s)
  let policy
  if (id==='seq-arb') {
    policy=one(/^POLICY /)
    check(policy.s===(fault?'POLICY FIFO':'POLICY STRICT_FIFO') &&
      order==='REQUEST REQUEST GRANT TAKE GRANT TAKE')
    const [a,b,c,d,e,f]=events
    check(Number(a.rank)<Number(b.rank) && a.time<b.time && b.time<c.time &&
      c.rank===d.rank && c.time===d.time && e.rank===f.rank && e.time===f.time &&
      d.rank===(fault?a:b).rank && f.rank===(fault?b:a).rank &&
      v.first===d.rank && v.second===f.rank && Number(v.end_ns)===end)
  } else if (id==='seq-done') {
    check(order===(fault?'DRIVE RETURN STALL STALL ACCEPT':'DRIVE STALL STALL ACCEPT RETURN'))
    const accept=events.find(r=>r.kind==='ACCEPT')
    const returned=events.find(r=>r.kind==='RETURN')
    check(/^[a-f0-9]{2}$/.test(accept.data) && accept.data===events[0].data &&
      v.finish_ns===returned.ns && v.accept_ns===accept.ns && v.seen_at_return===returned.accepted &&
      returned.time===(fault?events[0].time:end) && (returned.time<accept.time)===fault &&
      returned.accepted===String(Number(!fault)))
  } else {
    check(order===(fault?'TAKE TAKE SEND READ SEND READ':'TAKE TAKE SEND SEND READ READ'))
    const [a,b]=events
    const [x,y]=events.filter(r=>r.kind==='SEND')
    const [p,q]=events.filter(r=>r.kind==='READ')
    check(a.id && b.id && a.id!==b.id && x.id===b.id && y.id===a.id && x.data && y.data &&
      p.time===(fault?x.time:y.time) && q.time===y.time &&
      pair(p)===pair(fault?x:y) && pair(q)===pair(fault?y:x) &&
      v.first===pair(p) && v.second===pair(q) && Number(v.end_ns)===end)
  }
  return {id,fault,source,policy,events,records,v,total,reportLine,end}
}

function replay(normal,fault) {
  check(normal.source===fault.source && normal.end===fault.end)
  // RETURN at the final edge in seq-done shares a step with its report.
  // In seq-id the two reads at the same time are kept in log order.
  const isEvent = r => normal.id!=='seq-done' || r.time<normal.end
  const times=[...new Set([...normal.events,...fault.events].filter(isEvent).map(r=>r.time))].sort((a,b)=>a-b)
  check(times.length===4)
  const signature=(run,t)=>run.events.filter(r=>r.time===t).map(r=>r.s).join('\n')
  const diff=times.findIndex(t=>signature(normal,t)!==signature(fault,t))
  check(diff>=0)
  return {times:[...times,normal.end],diff}
}

function describe(run,index,t) {
  const {id,fault,events,policy,v}=run
  const final=index===4
  const now=events.filter(r=>r.time===t && (!final || id==='seq-done'))
  const seen=kind=>events.filter(r=>r.kind===kind && r.time<=t)
  const records=final?[...now,...run.records]:policy?[policy,...now]:now
  let note, stats
  if (id==='seq-arb') {
    const taken=seen('TAKE')
    const waiting=seen('REQUEST').filter(r=>!taken.some(item=>item.rank===r.rank))
    stats=[['策略',policy.s.split(' ')[1]], ['等待授权',ranks(waiting)], ['已取顺序',ranks(taken)]]
    note=[
      '序列调用 start_item 请求授权。驱动器还没有取件，请求暂时等待。',
      '第二条序列也已申请。两组的排队规则不同，此时都还没有发出授权。',
      fault?'普通 FIFO 让先申请的序列获准。本题要求优先级高的先走，因此取件顺序已偏离要求。':
        '严格优先级模式先比较数值，数值相同时才看先后。GRANT 表示获得授权，TAKE 表示驱动器取到事务。',
      '驱动器用 item_done 确认上一笔完成，再取走剩下的一笔。两条日志在同一时刻，先授权再取件。',
      fault?'两笔都已取走，检查器核对顺序时才报错。普通 FIFO 适用于按先后排队的场景，本题用错了策略。':
        '核对 RESULT 的 first 和 second。先取优先级高的一笔，两条序列都已完成。'
    ][index]
  } else if (id==='seq-done') {
    const done=seen('RETURN')[0]
    const accepted=seen('ACCEPT')[0]
    stats=[['接口接收',accepted?accepted.ns+' ns':'未接收'],['序列返回',done?done.ns+' ns':'等待中'],
      ['返回时接收数',done?.accepted??'—']]
    note=[
      done?'驱动器刚拉高 valid 就发出 item_done。序列已从 finish_item 返回，接口还没接收。':
        '下降沿送出数据并拉高 valid。驱动器仍在等待接口接收，序列也在等完成通知。',
      '这是送出数据后的第一个上升沿。STALL 表示 valid 为 1，ready 为 0，接口还不能接收。',
      '又一次上升沿仍在等待。源码设定 ready 在 30 ns 拉高，要等下一个上升沿才能判断是否接收。',
      '这个上升沿同时采到 valid 和 ready，接口收到数据。'+(done?'序列早已返回，返回时的接收数仍记为 0。':'驱动器还要等下降沿才通知序列。'),
      fault?'检查器等驱动器收尾后才报错。接口最终接收了数据，但完成通知违反了本题约定。':
        '握手后的下降沿，驱动器撤销 valid 并调用 item_done。序列返回时已观察到一次接收。'
    ][index]
  } else {
    const reads=seen('READ')
    const pending=seen('SEND').filter(s=>!reads.some(r=>r.id===s.id))
    stats=[['请求顺序',ids(seen('TAKE'))],['待取响应',ids(pending)],['已读顺序',ids(reads)]]
    note=[
      '驱动器收到请求，用 set_id_info 把序列编号和事务编号复制到响应对象。这里显示十进制事务编号。',
      '驱动器已收到两个请求。这里的 item_done 表示请求已保存，响应可以稍后再发。',
      fault?'第一次 get_response 没有指定事务编号，直接取走先到的响应。这和消费者要求的请求顺序不符。':
        '第一笔读取指定了事务编号 '+events[0].id+'。先到的响应不匹配，保留在队列中，调用继续等待。',
      fault?'另一笔响应到达后被第二次读取取走。响应都在，但编号和请求顺序对不上。':
        '目标响应到达，先取出匹配项。第二次读取没有指定编号，在同一时刻取出了留在队列里的响应。',
      fault?'检查器同时核对事务编号和数据。按到达顺序取走响应后，仍须按编号配回各自的请求。':
        'RESULT 中斜杠前是十进制事务编号，后面是十六进制数据。两次读取都与请求对应。'
    ][index]
    if (final) stats=[['请求顺序',ids(seen('TAKE'))],['首次读取',v.first],['再次读取',v.second]]
  }
  return {stats,note,records,now}
}

const eventNames={REQUEST:'申请',GRANT:'授权',TAKE:'取件',DRIVE:'送出',STALL:'等待',ACCEPT:'接收',RETURN:'返回',SEND:'发响应',READ:'取响应'}
function detail(r) {
  if (r.rank) return '优先级 '+r.rank
  if (r.id) return '编号 '+r.id+(r.data?' · '+hex(r.data):'')
  if (r.data) return hex(r.data)
  return r.accepted!==undefined?'已接收 '+r.accepted+' 次':'ready = 0'
}

function mount(host,normal,fault,{esc,ic}) {
  let index=-1, mode='normal'
  const config=cases[normal.id]
  const {times,diff}=replay(normal,fault)
  const title=`<h3>${ic('Clock3',19)}${config.title} · 实测回放</h3>`
  const code=()=>document.querySelector(`#predictCode[data-case="${normal.id}"]`)
  function clearLine() {
    code()?.querySelector('[data-sq-lit]')?.removeAttribute('data-sq-lit')
  }
  function jumpButton() {
    const area=code()
    if(!area || mode==='normal')return ''
    let line
    if(index===4)line=fault.reportLine
    else if(index===diff)line=[...area.children].findIndex(node=>node.textContent.includes(config.source))+1
    if(!line || !area.children[line-1])return ''
    return `<button type="button" id="sequenceSource" data-line="${line}">${ic('Crosshair',15)}${index===4?'查看检查条件':'查看注错位置'} · 第 ${line} 行</button>`
  }
  function panel(run) {
    const {stats,note,records,now}=describe(run,index,times[index])
    const final=index===4
    const changed=r=>run.fault && !normal.events.some(e=>e.s===r.s)
    const issue=run.fault && (final || now.some(changed))
    return `<section class="sqPanel ${issue?'sqIssue':''}" aria-label="${run.fault?'注错组':'正常组'}">
      <div class="sqTag">${ic(run.fault?'Bug':'CircleCheck',16)}${run.fault?'注错组':'正常组'}
        <small>${final?'检查结束':'事件时刻'} · ${times[index]} ns</small></div>
      <div class="sqEvents">${now.map(r=>`<div class="${changed(r)?'sqDelta':''}"><b>${r.kind}</b>${eventNames[r.kind]}<strong>${esc(detail(r))}</strong></div>`).join('')}
        ${final?`<div class="${run.fault?'sqDelta':''}"><b>UVM_ERROR</b>${run.total} 条<strong>${run.fault?config.error:'检查通过'}</strong></div>`:''}
      </div>
      <div class="sqStats">${stats.map(([k,v])=>`<div><small>${k}</small><strong>${esc(v)}</strong></div>`).join('')}</div>
      <p>${esc(note)}</p>
      <details><summary>查看本步日志 · ${records.length} 行</summary><pre>${esc(records.map(r=>r.line+'  '+r.s).join('\n'))}</pre></details>
    </section>`
  }
  function draw() {
    clearLine()
    host.dataset.step=String(index)
    host.dataset.mode=mode
    host.dataset.time=String(times[index]??'')
    if(index<0) {
      host.innerHTML=`<div class="sqTop">${title}<small>XSim · UVM 1.2</small></div>
        <div class="sqIntro"><p>${config.lead}</p>
          <button id="sequenceReveal" type="button" class="sub">${ic('Eye',16)}查看第 1 步</button></div>`
      return
    }
    const selected=mode==='both'?[normal,fault]:[mode==='fault'?fault:normal]
    const status=mode==='normal'?'正常组':mode==='fault'?'注错组':
      index===diff?'首次行为差异':index<diff?'当前事件相同':'两组对照'
    const report=index===4 && mode!=='normal'
    host.innerHTML=`<div class="sqTop">${title}<button type="button" id="sequenceHide">${ic('EyeOff',15)}收起实测</button></div>
      <div class="sqBar">
        <div role="group" aria-label="选择回放组" class="sqModes">
          ${[['normal','正常'],['fault','注错'],['both','并排对照']].map(([k,v])=>`<button type="button" data-sq-mode="${k}" aria-pressed="${mode===k}">${v}</button>`).join('')}
        </div>
        <button type="button" id="sequenceDiff">${ic('Crosshair',15)}定位首次行为差异</button>
      </div>
      <div class="sqSteps" role="group" aria-label="事件时间线，按左右键切换">
        ${config.labels.map((s,i)=>`<button type="button" data-sq-step="${i}" ${i===index?'aria-current="step"':''}>
          <b>${times[i]} ns</b><span>${s}</span></button>`).join('')}
      </div>
      <div class="sqNav">
        <button type="button" class="sub" id="sequencePrev" ${index===0?'disabled':''}>${ic('ChevronLeft',15)}上一步</button>
        <output aria-live="polite">${times[index]} ns · ${status}</output>
        <button type="button" class="sub" id="sequenceNext" ${index===4?'disabled':''}>${index===3?'看报告':'下一步'}${ic('ChevronRight',15)}</button>
      </div>
      <div class="sqPanels">${selected.map(panel).join('')}</div>
      ${report?`<p class="sqReport">首个行为差异在 <b>${times[diff]} ns</b>，检查器在 <b>${fault.end} ns</b> 报错。日志中的 @ ${fault.end*1000} 以 ps 为单位。</p>`:''}
      ${jumpButton()}`
  }
  const active=()=>host.querySelector('[aria-current="step"]')
  host.addEventListener('click',event=>{
    const b=event.target.closest('button')
    if (!b || b.disabled || !host.contains(b))return
    if(b.dataset.sqMode)mode=b.dataset.sqMode
    else if(b.dataset.sqStep!==undefined)index=Number(b.dataset.sqStep)
    else if(b.id==='sequenceReveal')index=0
    else if(b.id==='sequenceHide'){index=-1;mode='normal'}
    else if(b.id==='sequencePrev')index--
    else if(b.id==='sequenceNext')index++
    else if(b.id==='sequenceDiff'){index=diff;mode='both'}
    else if(b.id==='sequenceSource') {
      const line=code()?.children[Number(b.dataset.line)-1]
      if(line) {
        line.dataset.sqLit=''
        line.scrollIntoView({block:'center',inline:'nearest'})
      }
      return
    } else return
    draw()
    const again=b.id?host.querySelector('#'+b.id):b.dataset.sqMode?host.querySelector('[aria-pressed=true]'):null
    const focus=again&&!again.disabled?again:active()||host.querySelector('#sequenceReveal')
    focus?.focus({preventScroll:true})
  })
  host.addEventListener('keydown',event=>{
    if(!event.target.closest('[data-sq-step]')||event.ctrlKey||event.altKey||event.metaKey)return
    const next={ArrowLeft:Math.max(0,index-1),ArrowRight:Math.min(4,index+1),Home:0,End:4}[event.key]
    if(next===undefined)return
    event.preventDefault()
    index=next
    draw()
    active().focus({preventScroll:true})
  })
  draw()
  host.dataset.state='ready'
}

export function sequenceWidget(ex,{text,ic,esc}) {
  if(!Object.hasOwn(cases,ex?.id))return ''
  const token=String(++instance)
  requestAnimationFrame(async()=>{
    const host=document.querySelector('#sequenceLab')
    if(host?.dataset.instance!==token)return
    try {
      check(ex.logKey && ex.faultLogKey)
      const [a,b]=await Promise.all([text(ex.logKey),text(ex.faultLogKey)])
      if(host.isConnected)mount(host,parse(ex.id,a,false),parse(ex.id,b,true),{esc,ic})
    } catch {
      if(!host.isConnected)return
      host.dataset.state='error'
      host.innerHTML='<p role="alert">无法核对这两份归档。请刷新页面，或打开下方的正常日志和故障日志查看原始记录。</p>'
    }
  })
  return `<section id="sequenceLab" aria-label="UVM 序列实测时间线" data-instance="${token}" data-state="loading">正在核对两组实测记录…</section>`
}
