// The four normal observations and two faulty observations are data from
// the HDL simulator. The remainder calculations below explain each edge.
let instance=0

function observations(log) {
  return [...log.matchAll(/^TRACE tick=(\d+) count=(\d+) q=(\d+) r=(\d+) done=([01])\r?$/gm)]
    .map(([raw,tick,count,q,r,done])=>({raw:raw.trim(),tick:+tick,count:+count,q:+q,r:+r,done:+done}))
}

function evidence(good,bad) {
  const job=good.match(/^TRACE PASS (\d+)=(\d+)\*(\d+)\+(\d+) busy_request_ignored=1\r?$/m)
  const rows=observations(good), fault=observations(bad)
  if(!job || rows.length!==4 || fault.length!==2 ||
     !good.includes('PASS divider | 6 tests | 0 failed | 0 skipped')) throw Error('Incomplete divider experiment')
  const dividend=Number(job[1]), divisor=Number(job[3])
  const digits=dividend.toString(2).padStart(rows.length,'0').split('').map(Number)
  if(dividend!==13 || divisor!==3 || Number(job[2])!==rows[3].q || Number(job[4])!==rows[3].r) {
    throw Error('Unexpected operands or result')
  }
  for(const [i,row] of rows.entries()) {
    const before=rows[i-1] || {q:0,r:0}
    const trial=2*before.r+digits[i], take=+(trial>=divisor)
    if(row.tick!==i+1 || row.count!==rows.length-i-1 || row.done!==+(row.count===0) ||
       row.q!==2*before.q+take || row.r!==trial-take*divisor)throw Error('Inconsistent normal trace')
    Object.assign(row,{priorQ:before.q,priorR:before.r,trial,take,bit:digits[i]})
  }
  const first=fault.findIndex((r,i)=>r.q!==rows[i].q||r.r!==rows[i].r)
  if(first!==1 || fault.some((r,i)=>r.tick!==i+1||r.done!==rows[i].done||r.count!==rows[i].count) ||
     fault[first].q!==2*rows[first].priorQ || fault[first].r!==rows[first].trial) {
    throw Error('Inconsistent negative control')
  }
  const failure=`STEP_MISMATCH tick=${rows[first].tick} expected_q=${rows[first].q} expected_r=${rows[first].r} got_q=${fault[first].q} got_r=${fault[first].r}`
  const fatal=bad.split(/\r?\n/).filter(line=>line.startsWith('FATAL:'))
  if(fatal.length!==1 || !fatal[0].endsWith(': '+failure) || !bad.trim().endsWith('DETECTED divider | '+failure)) {
    throw Error('Incorrect error attribution')
  }
  return {dividend,divisor,digits,rows,fault,first}
}

function compare(label,row,tone) {
  return `<div class="dvResult ${tone}">
    <small>${label}</small>
    ${row?`<b>商 ${row.q}　余 ${row.r}</b><code>done = ${row.done}</code>`
      :'<b>已中止</b><small>无后续采样</small>'}
  </div>`
}

function explanation(model,i,ic) {
  const {rows,divisor,fault,first}=model
  const row=rows[i], mismatch=i===first
  const relation=row.trial===divisor?'等于':row.take?'大于':'小于'
  const remainder=row.take?`${row.trial} − ${divisor} = ${row.r}`:`保留 ${row.r}`
  const note=mismatch
    ?`试算值刚好等于 ${divisor}，应当减一次。注错版把 ≥ 改成了 >，漏减后余数仍是 ${fault[i].r}，已经不满足余数小于除数的要求。`
    :i<first?'这时还不够减，两个版本结果相同。下一拍会遇到恰好相等的情况。'
    :row.done?'正常版的完成信号已拉高，这时才可以取走最终商和余数。'
    :'注错仿真在首次不一致时结束。正常版继续处理下一位，当前商和余数仍是中间值。'
  return `<div class="dvCalc">
    <div><small>上拍余数 × 2 ＋ 输入位</small><b>${row.priorR} × 2 + ${row.bit} = ${row.trial}</b></div>
    ${ic('ArrowRight',17)}
    <div><small>试算值${relation}除数</small><b>${row.take?'减 '+divisor:'不减'}，商补 ${row.take}</b></div>
  </div>
  <div class="dvMath"><span>商　${row.priorQ} × 2 + ${row.take} = <b>${row.q}</b></span><span>余数　${remainder}</span></div>
  <div class="dvCompare">
    ${compare('正常 · ≥',row,mismatch?'dvOK':'')}
    ${compare('注错 · >',fault[i],mismatch?'dvBad':'')}
  </div>
  <p class="dvComment">${mismatch?`<strong>${ic('CircleAlert',16)}首次差异</strong>`:''}${note}</p>`
}

function forecast(model,i,answers,ic) {
  const {rows,dividend,divisor}=model
  const row=rows[i], next=rows[i+1]
  if(!next)return `<div class="dvProof"><b>${ic('CheckCircle2',18)}${dividend} = ${row.q} × ${divisor} + ${row.r}</b>
    <p>余数 ${row.r} 小于除数 ${divisor}，两项检查都满足。只查乘加等式会漏掉“商 3、余数 4”这样的错误答案。</p></div>`
  const chosen=answers[i]
  const feedback=chosen===undefined?'':`<p class="${chosen===next.take?'dvRight':'dvTry'}">
    ${chosen===next.take?'判断正确。':'再算一次。'}${row.r} × 2 + ${next.bit} = ${next.trial}，
    ${next.take?'够减，商补 1':'不够减，商补 0'}。点击“下一拍”核对实测值。</p>`
  return `<div class="dvGuess"><b>预测第 ${next.tick} 拍</b>
    <p>当前余数是 ${row.r}，接入下一位 ${next.bit} 后，该减去 ${divisor} 吗？</p>
    <div class="dvChoices">${[1,0].map(take=>
      `<button type="button" class="sub" data-dv-answer="${take}" aria-pressed="${chosen===take}">${take?'减 '+divisor+'，商补 1':'不减，商补 0'}</button>`).join('')}
    </div><div aria-live="polite">${feedback}</div></div>`
}

function mount(host,model,{esc,ic}) {
  const {rows,dividend,divisor,fault,first}=model
  let i=0
  const answers=[]
  const $=s=>host.querySelector(s)
  host.innerHTML=`<div class="dvTitle"><h3>${ic('Binary',20)}${dividend} ÷ ${divisor} 的四次试减</h3><small>逐拍实测</small></div>
    <p>${dividend} 写成二进制是 ${model.digits.join('')}。锁存输入后，每拍从左往右取一位。第一拍之前，商和余数都是 0。</p>
    <div class="dvRail" role="group" aria-label="选择除法器迭代拍">
      ${rows.map((row,n)=>`<button type="button" data-dv-step="${row.tick}" aria-label="第 ${row.tick} 拍，接入 ${row.bit}${n===first?'，首次差异':''}">
        <small>第 ${row.tick} 拍</small><b>${row.bit}</b>
      </button>`).join('')}
    </div>
    <div class="dvNav">
      <button type="button" class="sub" id="dividerPrev">${ic('ChevronLeft',16)}上一拍</button>
      <output aria-live="polite"></output>
      <button type="button" class="sub" id="dividerNext">下一拍${ic('ChevronRight',16)}</button>
    </div>
    <div class="dvDetail"></div>
    <div class="dvForecast"></div>
    <div class="dvTools">
      <button type="button" id="dividerDiff">${ic('Crosshair',16)}定位首次差异</button>
      <button type="button" id="dividerRestart">${ic('RotateCcw',16)}重新预测</button>
    </div>
    <details class="dvLog"><summary>查看本拍原始记录</summary>
      <p>count 是剩余迭代次数，q 是部分商，r 是余数。done 为 1 时，本次运算完成。</p><pre></pre>
    </details>`
  function draw() {
    const row=rows[i]
    host.dataset.step=String(row.tick)
    host.querySelectorAll('[data-dv-step]').forEach((b,n)=>{
      b.setAttribute('aria-current',n===i?'step':'false')
      b.classList.toggle('dvTaken',n<i)
    })
    $('#dividerPrev').disabled=i===0
    $('#dividerNext').disabled=i===rows.length-1
    $('output').textContent=`第 ${row.tick} 拍 · ${row.done?'已完成':'还剩 '+row.count+' 拍'}`
    $('.dvDetail').innerHTML=explanation(model,i,ic)
    $('.dvForecast').innerHTML=forecast(model,i,answers,ic)
    const raw=[`正常  ${row.raw}`,...(fault[i]?[`注错  ${fault[i].raw}`]:[])]
    $('.dvLog pre').innerHTML=esc(raw.join('\n'))
  }
  host.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b || b.disabled || !host.contains(b))return
    if(b.dataset.dvStep)i=Number(b.dataset.dvStep)-1
    else if(b.dataset.dvAnswer!==undefined) {
      answers[i]=Number(b.dataset.dvAnswer)
      $('.dvForecast').innerHTML=forecast(model,i,answers,ic)
      $(`[data-dv-answer="${answers[i]}"]`).focus({preventScroll:true})
      return
    } else if(b.id==='dividerPrev')i--
    else if(b.id==='dividerNext')i++
    else if(b.id==='dividerDiff')i=first
    else if(b.id==='dividerRestart'){i=0;answers.length=0}
    else return
    draw()
    if(b.disabled||b.id==='dividerRestart'||b.id==='dividerDiff') {
      const active=$('[aria-current="step"]')
      active.focus({preventScroll:true})
      if(active.getBoundingClientRect().top<70)active.scrollIntoView({block:'center'})
    }
  })
  host.addEventListener('keydown',e=>{
    if(!e.target.closest('[data-dv-step]') || e.altKey || e.ctrlKey || e.metaKey)return
    const max=rows.length-1
    const target={Home:0,End:max,ArrowLeft:Math.max(0,i-1),ArrowRight:Math.min(max,i+1)}[e.key]
    if(target===undefined)return
    e.preventDefault()
    i=target
    draw()
    $('[aria-current="step"]').focus({preventScroll:true})
  })
  draw()
  host.dataset.state='ready'
}

export function dividerWidget(project,{text,ic,esc,button}) {
  if(project?.id!=='divider')return ''
  const token=String(++instance)
  requestAnimationFrame(async()=>{
    const host=document.querySelector('#dividerLab')
    if(host?.dataset.instance!==token)return
    try{
      const badKey=project.files.find(f=>f.path==='logs/divider.fault.log')?.key
      if(!badKey||!project.logKey)throw Error('Missing divider logs')
      const logs=await Promise.all([text(project.logKey),text(badKey)])
      if(host.isConnected)mount(host,evidence(...logs),{esc,ic})
    }catch{
      if(!host.isConnected)return
      host.dataset.state='error'
      host.innerHTML='<p role="alert">未能核对正常和注错记录。请刷新页面，或从项目文件查看原始日志。</p>'
    }
  })
  return `<section id="dividerLab" data-instance="${token}" data-state="loading" aria-label="除法器实测回放">正在核对两份仿真日志…</section>`
}
