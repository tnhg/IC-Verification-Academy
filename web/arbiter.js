// Steps 5–7 belong to a separate progress test after a reset. Only the
// initial five consecutive arbitration steps can be replayed as one sequence.
export function readArbitration(normal, fault) {
  const rows = log => [...log.matchAll(/^STEP (\d+) req=([01]{3}) accept=([01]) expected=([01]{3}) got=([01]{3})\r?$/gm)]
    .map(([raw,n,req,accept,expected,got]) => ({raw:raw.trim(),n:+n,req,accept:+accept,expected,got}))
  const good = rows(normal), bad = rows(fault)
  if (good.length !== 8 || bad.length !== 2 ||
      !normal.includes('CHECK sparse PASS steps=5') || !normal.includes('PASS rr |') ||
      !fault.includes('DETECTED rr | GRANT_MISMATCH step=1 req=111 accept=0 expected=100 got=010'))
    throw Error('Missing arbitration evidence')
  let start = 0
  const scenario = ['010/1','111/0','011/0','111/1','111/0']
  return good.slice(0,5).map((row,i) => {
    const order = [start,(start+1)%3,(start+2)%3]
    const winner = order.find(lane => row.req[2-lane] === '1')
    const observed = bad[i]
    if (row.n !== i || row.req+'/'+row.accept !== scenario[i] ||
        winner === undefined || row.got !== row.expected ||
        parseInt(row.got,2) !== (1 << winner) ||
        (observed && (observed.n !== i || observed.req !== row.req ||
          observed.accept !== row.accept || observed.expected !== row.expected ||
          observed.got !== (i === 1 ? '010' : row.got))))
      throw Error('Inconsistent arbitration trace')
    const next = row.accept ? (winner+1)%3 : start
    const frame = {...row,order,start,winner,next,fault:observed}
    start = next
    return frame
  })
}

let instance = 0
export function arbiterWidget(project,{text,ic,esc}) {
  if (!project) return ''
  const token = ++instance
  requestAnimationFrame(async () => {
    const host = document.querySelector(`#rrView[data-instance="${token}"]`)
    if (!host) return
    let frames
    try {
      const faultKey = project.files?.find(f=>f.path.endsWith('rr.fault.log'))?.key || project.faultLogKey
      if (!project.logKey || !faultKey) throw Error('Missing log file')
      frames = readArbitration(...await Promise.all([text(project.logKey), text(faultKey)]))
    } catch {
      host.textContent = '无法核对两组仲裁记录。请检查项目中的正常与注错日志。'
      return
    }
    if (!host.isConnected) return
    let step = 0, pick, expanded = false
    const why = [
      '复位后先看 0 号。它没有请求，继续找到了 1 号。',
      '上一步 1 号成交，正常组从 2 号开始。故障组却再次选了 1 号。',
      '2 号撤回了请求，查找时绕回 0 号。下游仍未接收，起点保持不变。',
      '2 号重新请求。这次下游接收，2 号完成交接。',
      '所有设备都在请求，0 号获准。下游这一步没有接收。'
    ]
    function draw() {
      const f = frames[step], mismatch = f.fault && f.fault.got !== f.got
      const correct = pick === f.next
      const reason = f.accept
        ? `${f.winner} 号成交，下一次从它的下一路 ${f.next} 号开始。`
        : `下游没有接收，仍从 ${f.start} 号开始。当前获准者可能随请求变化。`
      const footer = f.fault
        ? `<div class="rrLine${mismatch?' rrMismatch':''}"><span>注错组</span><code>${esc(f.fault.raw)}</code></div>`
        : ''
      host.innerHTML = `
        <div class="titleline"><h3>下一次先看哪一路？</h3><small>三路仲裁 · 实测回放</small></div>
        <p class="rrIntro">选一步看请求。三位数字从右往左对应 0、1、2 号，1 表示请求使用端口。</p>
        <div class="rrTrack" role="group" aria-label="选择请求步骤">${frames.map(r=>`
          <button type="button" data-rr-step="${r.n}" aria-pressed="${r.n===step}" aria-label="步骤 ${r.n}，请求 ${r.req}">
            <small>STEP ${r.n}</small><b>${r.req}</b></button>`).join('')}</div>
        <div class="rrState"><b>正常组的查找顺序</b><span>accept = ${f.accept} · ${f.accept?'接收':'等待'}</span></div>
        <div class="rrOrder">${f.order.map((lane,i)=>`
          ${i?ic('ChevronRight',15):''}
          <div class="rrLane${lane===f.winner?' rrWinner':''}"><b>${lane} 号</b>
            <span>${lane===f.winner?'获准':f.req[2-lane]==='1'?'有请求':'无请求'}</span>
          </div>`).join('')}</div>
        <div class="rrCompare" aria-live="polite">
          <div><span>正常组 grant</span><b>${f.got}</b></div>
          <div class="${mismatch?'rrMismatch':''}"><span>注错组 grant</span><b>${f.fault?f.fault.got:'已终止'}</b></div>
        </div>
        <p class="rrExplain">${why[step]}</p>
        <details${expanded?' open':''}><summary>查看这一步的日志</summary>
          <div class="rrLine"><span>正常组</span><code>${esc(f.raw)}</code></div>${footer}
          <small>expected 是期望值，got 是实测值。注错组在 STEP 1 首次不符后终止。查找顺序按正常组的成交记录推算。</small>
        </details>
        <div class="rrQuestion"><b>这一步结束后，正常组下次从谁开始？</b>
          <div class="rrAnswers">${[0,1,2].map(n=>`<button type="button" class="sub${pick===n?(correct?' yes':' no'):''}"
             data-rr-pick="${n}" aria-pressed="${pick===n}">${n} 号</button>`).join('')}</div>
          <div class="rrHint${pick===undefined?'':correct?' right':' bad'}" role="status">${pick===undefined
             ? '下游接收已获准的请求才算成交。' : correct?'答对了。'+reason:'再看一次。'+reason}</div>
        </div>
        <div class="rrNav">
          <button type="button" class="sub" data-rr-dir="-1" ${step===0?'disabled':''}>${ic('ChevronLeft',14)}上一步</button>
          <small>${step+1} / ${frames.length}</small>
          <button type="button" class="sub" data-rr-dir="1" ${step===frames.length-1?'disabled':''}>下一步${ic('ChevronRight',14)}</button>
        </div>`
    }
    draw()
    host.addEventListener('click', e=>{
      const t = e.target.closest('button')
      if (!t || t.disabled) return
      expanded = host.querySelector('details').open
      const {rrPick,rrStep,rrDir} = t.dataset
      if (rrPick !== undefined) pick = +rrPick
      else {
        step = rrStep !== undefined ? +rrStep : step + Number(rrDir)
        pick = undefined
      }
      draw()
      const selector = rrPick !== undefined ? `[data-rr-pick="${pick}"]`
        : rrDir !== undefined ? `[data-rr-dir="${rrDir}"]:not(:disabled)` : ''
      const focus = (selector && host.querySelector(selector)) || host.querySelector(`[data-rr-step="${step}"]`)
      focus.focus({preventScroll:true})
    })
  })
  return `<section id="rrView" class="numeric" data-instance="${token}" aria-label="三路仲裁实测回放">正在核对两组仲裁日志…</section>`
}
