// Timings come from archived HDL probes. Only the isolated 1-bit sandbox
// below uses JavaScript to derive a result from editable inputs.
export function gpioTrace(project, good, broken) {
  const parse = (log, fault) => {
    const [header, stamp] = log.split(/\r?\n/)
    const time = Date.parse(stamp)
    const valid = fault
      ? log.includes('DETECTED axigpio | W1C_COLLISION tick=3 expected_irq=1 got_irq=0 expected_sts=00000001 got_sts=00000000')
      : log.includes('COLLISION PASS irq_at_event=1 status=00000001 delayed_clear=00000000')
        && log.includes('PASS axigpio | 12 tests | 0 failed | 0 skipped')
    if (!valid || !Number.isFinite(time) || !/(?:Z|[+-]\d\d:\d\d)$/.test(stamp)
        || header !== project.repo + ' @ ' + project.commit) throw Error('Unverified log')
    const rows = log.split(/\r?\n/).filter(s=>s.startsWith('TRACE ')).map((raw, i) => {
      const m = raw.match(/^TRACE tick=(\d+) aw=([01]) w=([01]) b=([01]) ar=([01]) r=([01]) addr=([a-f0-9]{3}) data=([a-f0-9]{8}) strb=([a-f0-9]) count=(\d+) irq=([01]) rv=([01]) rd=([a-f0-9]{8})$/)
      if (!m || +m[1] !== i) throw Error('Invalid trace')
      const [, , aw, w, b, ar, r, addr, data, strb, count, irq, rv, rd] = m
      const action = aw+w+b+ar+r
      if (action !== ['11000','00100','10000','01000','00110','00001','11000','00110','00001'][i]
          || addr !== (i===0?'030':[2,4,6,7].includes(i)?'044':'000')
          || data !== (i===0?'00000029':[3,6].includes(i)?'00000001':'00000000')
          || strb !== (i===0?'f':[3,6].includes(i)?'1':'0')
          || +count !== Math.max(0,2-i) || +irq !== Number(!fault && i>=3 && i<=5)
          || +rv !== Number(i===4 || i===7)
          || (rv==='1' && rd !== (!fault && i===4?'00000001':'00000000')))
        throw Error('Inconsistent transfer')
      return {i, raw, irq, count, read:rv==='1'?rd:null,
        bus:['AW','W','B','AR','R'].filter((_,j)=>action[j]==='1').join(' + ')}
    })
    if (rows.length !== (fault?5:9)) throw Error('Incomplete trace')
    const local = new Date(time + 8*3600000).toISOString().slice(0,19).replace('T',' ')
    return {rows,local}
  }
  const normal = parse(good,false), fault = parse(broken,true)
  const first = fault.rows.findIndex((row,i)=>row.irq!==normal.rows[i].irq)
  return {normal, fault, first}
}

export function gpioPrediction(old,clear,event) {
  return [(old & (1-clear)) | event, (old | event) & (1-clear)]
}

const explain = [
  '写地址和数据一起到达。控制字 0x29 让计数器装入 2，开启一次性倒计时和中断。',
  '处理器收到了启动命令的写响应。倒计时从 2 减到 1，中断继续为低。',
  '外设先锁存地址 0x044。计数刚减到 0，下一拍才会用这个 0 判断到期。',
  '写数据 1 到达，配对的是上一拍的地址 0x044。恰好同时到期，正常组保留新事件，注错组把它清掉了。',
  '写响应和读请求同时完成。边沿后读数据已经有效，正常组的最低位为 1，注错组为 0。两组总线检查均未报错。',
  '处理器在上升沿接收上一拍准备好的数据。边沿后读有效位已经拉低，不能重复计一次读取。',
  '再次向 0x044 写 1。这次没有新事件，正常组按要求清除中断。',
  '处理器再次查询状态。边沿后读数据有效，最低位为 0，说明上一步清除成功。',
  '处理器接收清除后的返回值 0。一次性定时器已经停止，不会反复产生新事件。'
]
let serial = 0
export function gpioWidget(project,{ic,text,esc}) {
  if (!project) return ''
  const id = ++serial
  requestAnimationFrame(async()=>{
    const host = document.querySelector('#gpioLab[data-instance="'+id+'"]')
    if (!host) return
    let trace
    try {
      const key = project.files?.find(f=>f.path.endsWith('axigpio.fault.log'))?.key || project.faultLogKey
      if (!project.logKey || !key) throw Error('Missing keys')
      trace = gpioTrace(project,...await Promise.all([text(project.logKey),text(key)]))
    } catch {
      host.dataset.state = 'error'
      host.textContent = '无法核对两份定时器日志。请查看项目的实测记录和注错记录。'
      return
    }
    if (!host.isConnected) return
    const {normal,fault,first} = trace
    let step = first, bits = [0,1,1]
    const day = normal.local.slice(0,10)
    const dates = day===fault.local.slice(0,10)?day:day+' / '+fault.local.slice(0,10)
    const levels = (rows,i) => {
      if (!rows[i]) return '<span class="gpEnded">—</span>'
      const bit = rows[i].irq, edge = i>0 && bit!==rows[i-1].irq
      return '<span class="gpWave gpV'+bit+(edge?' gpEdge':'')+'"></span>'
    }
    host.innerHTML = `
      <div class="titleline"><h3>清中断遇上定时器到期</h3><small>实测归档 · ${dates}（UTC+8）</small></div>
      <p>IRQ 是中断信号。高电平为 1，低电平为 0。选择一拍对照两次仿真。rv 为 1 时才有有效的读数据。</p>
      <div class="gpChart" role="group" aria-label="按拍选择实测中断波形">
        <div class="gpLabels"><span>拍号</span><b>正常</b><b>注错</b></div>
        ${normal.rows.map(({i,irq})=>`<button type="button" data-gpio-step="${i}"
          aria-label="第 ${i} 拍，正常 IRQ ${irq}，注错${fault.rows[i]?' IRQ '+fault.rows[i].irq:'已结束'}${i===first?'，首次差异':''}">
          <b>${i}</b>${levels(normal.rows,i)}${levels(fault.rows,i)}</button>`).join('')}
      </div>
      <div class="gpNav">
        <button type="button" class="sub" data-gpio-nav="-1">${ic('ChevronLeft',15)}上一拍</button>
        <button type="button" data-gpio-first>首个差异 · 第 ${first} 拍</button>
        <button type="button" class="sub" data-gpio-nav="1">下一拍${ic('ChevronRight',15)}</button>
      </div>
      <div class="gpCurrent" aria-live="polite"></div>
      <details><summary>查看本拍的两份原始记录</summary><div class="gpEvidence"></div>
        <small>时间取自各次运行开始时的日志，已换算为 UTC+8。aw、w、b、ar、r 表示上升沿握手。irq、rv、rd 在边沿后采样，只有 rv=1 才解释 rd。注错仿真在第 4 拍读回后终止，横线表示没有记录。</small>
      </details>
      <div class="gpModel">
        <div class="titleline"><h3>动手推演一位状态</h3><button type="button" data-gpio-reset>恢复碰撞条件</button></div>
        <p>切换任意一位试试。W1C 为 1 表示软件请求清除，事件为 1 表示硬件刚到期。这里按逻辑式推演，不会重新仿真或改变上方记录。</p>
        <div class="gpBits">${['旧状态','W1C 清除','到期事件'].map((name,i)=>`<button class="sub" type="button" data-gpio-bit="${i}">${name}<b></b></button>`).join('')}</div>
        <div class="gpAnswer" role="status"></div>
      </div>`
    const one = s=>host.querySelector(s)
    function frame() {
      const a = normal.rows[step], b = fault.rows[step], differs = b && a.irq!==b.irq
      host.dataset.tick = step
      host.querySelectorAll('[data-gpio-step]').forEach(el=>el.setAttribute('aria-pressed', +el.dataset.gpioStep===step))
      one('[data-gpio-nav="-1"]').disabled = step===0
      one('[data-gpio-nav="1"]').disabled = step===normal.rows.length-1
      const compare = (name,row,bad) => `<div class="${bad?'gpBad':''}"><span>${name}</span>${row
        ? `<b>IRQ = ${row.irq}</b><span>${row.read?'读回最低位 = '+row.read.slice(-1):'边沿后 rv = 0'}</span>`
        : '<b>已终止</b><span>第 4 拍后无记录</span>'}</div>`
      one('.gpCurrent').innerHTML = `
        <div class="titleline"><b>第 ${step} 拍 · ${a.bus} 握手</b><span>边沿后计数 ${a.count}</span></div>
        <div class="gpPair">${compare('正常组',a,false)}${compare('注错组',b,differs)}</div><p>${explain[step]}</p>`
      one('.gpEvidence').innerHTML = [normal,fault].map((run,i)=>{
        const row = run.rows[step]
        const line = row?esc(row.raw).replace(/irq=[01]|rd=[0-9a-f]{8}/g,token=>
          differs && (token.startsWith('irq') || row.read)?'<mark>'+token+'</mark>':token):'本拍无记录'
        return `<div><small>${i?'注错组':'正常组'} · ${run.local}</small><code>${line}</code></div>`
      }).join('')
    }
    function model() {
      host.querySelectorAll('[data-gpio-bit]').forEach((el,i)=>{
        el.setAttribute('aria-pressed',bits[i]===1)
        el.querySelector('b').textContent = bits[i]
      })
      const [keep,drop] = gpioPrediction(...bits)
      const why = keep!==drop?'新事件和清除同拍。外设要求硬件优先，先置位再清除会丢掉这次事件。'
        : bits[2]?'只有新事件在置位，两种次序都会保留它。':bits[1]?'没有新事件，清除请求会把状态置 0。':'没有清除，也没有新事件，状态保持原值。'
      one('.gpAnswer').innerHTML = `<div class="gpPair">
        <div><span>硬件优先</span><b>新状态 = ${keep}</b><code>(旧&amp;~清)|事件</code></div>
        <div class="${keep===drop?'':'gpBad'}"><span>清除优先</span><b>新状态 = ${drop}</b><code>(旧|事件)&amp;~清</code></div>
      </div><p>${why}</p>`
    }
    host.addEventListener('click', e=>{
      const btn = e.target.closest('button')
      if (!btn || btn.disabled) return
      const {gpioBit,gpioStep,gpioNav} = btn.dataset
      if (gpioBit!==undefined) {bits[+gpioBit] ^= 1; model(); return}
      if (btn.hasAttribute('data-gpio-reset')) {bits=[0,1,1]; model(); return}
      step = gpioStep!==undefined?+gpioStep:gpioNav?step+Number(gpioNav):first
      frame()
      if (btn.disabled) one('[data-gpio-step="'+step+'"]').focus({preventScroll:true})
    })
    one('.gpChart').addEventListener('keydown',e=>{
      if (!['ArrowLeft','ArrowRight','Home','End'].includes(e.key)) return
      e.preventDefault()
      const from = Number(e.target.closest('button').dataset.gpioStep)
      step = e.key==='Home'?0:e.key==='End'?8:Math.min(8,Math.max(0,from+(e.key==='ArrowRight'?1:-1)))
      frame()
      one('[data-gpio-step="'+step+'"]').focus({preventScroll:true})
    })
    frame()
    model()
    host.dataset.state='ready'
  })
  return `<section class="numeric" id="gpioLab" data-instance="${id}" data-state="loading" aria-label="定时器中断实测对照与推演">正在核对定时器日志…</section>`
}
