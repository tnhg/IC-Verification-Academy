// Only archived transfers are shown. No interpolation after the negative
// test stopped; masked bytes stay visible on the bus, never in the packet.
export function readAxis(project, normalLog, faultLog) {
  function read(log, fault) {
    const [header, timestamp] = log.split(/\r?\n/)
    if (header!==project.repo+' @ '+project.commit || !Number.isFinite(Date.parse(timestamp))
        || !/(?:Z|[+-]\d\d:\d\d)$/.test(timestamp)) throw Error('Wrong source or timestamp')
    const verdict = fault
      ? 'DETECTED axiswide | KEEP_MISMATCH tick=7 packet=1 expected_keep=011 got_keep=111 data=a15544'
      : 'PASS axiswide | 1259 tests | 0 failed | 0 skipped'
    if (!log.trim().endsWith(verdict) || (fault
        ? !/FATAL: probes\.sv:\d+: KEEP_MISMATCH tick=7/.test(log)
        : !log.includes('PACKETS PASS bytes=8 packets=2 transfers=3 stalled_cycles=4')))
      throw Error('Missing verdict')
    const rows = log.split(/\r?\n/).filter(line=>line.startsWith('TRACE ')).map((raw,i)=>{
      const m = raw.match(/^TRACE tick=(\d+) sv=([01]) sr=([01]) sd=([a-f0-9]{8}) sk=([01]{4}) sl=([01]) mv=([01]) mr=([01]) md=([a-f0-9]{6}) mk=([01]{3}) ml=([01])$/)
      if (!m || +m[1]!==i) throw Error('Malformed transfer')
      const [,,sv,sr,sd,sk,sl,mv,mr,md,mk,ml] = m
      const source = ['44332211 1111 0','deadbe55 0001 1','00a3a2a1 0111 1'][i] || '00000000 0000 0'
      const sink = i<2||i>8?'000000 000 0':i<5?'332211 111 0':i<8?'a15544 '+(fault?'111':'011')+' 1':'a3a2a1 111 1'
      if (sr!=='1' || +sv!==Number(i<3) || [sd,sk,sl].join(' ')!==source
          || +mv!==Number(i>=2 && i<=8) || +mr!==Number(![2,3,5,6].includes(i))
          || [md,mk,ml].join(' ')!==sink) throw Error('Inconsistent trace')
      return {raw,i,sv:+sv,sr:+sr,sd,sk,sl:+sl,mv:+mv,mr:+mr,md,mk,ml:+ml}
    })
    if (rows.length!==(fault?8:10)) throw Error('Missing ticks')
    const time = new Date(Date.parse(timestamp)+8*3600000).toISOString().slice(0,19).replace('T',' ')
    return {rows,time}
  }
  const normal=read(normalLog,false), fault=read(faultLog,true)
  const differs = r=>r.mk!==normal.rows[r.i].mk
  const first=fault.rows.findIndex(differs)
  const hit=fault.rows.findIndex(r=>differs(r) && r.mv && r.mr)
  return {normal,fault,first,hit}
}

// TDATA is printed most significant digit first in a raw hex dump.
// Here the learner follows the stream, so lane 0 appears on the left.
function lanes(row, side) {
  const bytes=row[side+'d'].toUpperCase().match(/../g).reverse()
  const mask=row[side+'k']
  return bytes.map((value,i)=>({value,keep:mask[mask.length-1-i]==='1'}))
}

export function axisPackets(rows, tick) {
  const packets=[]
  let bytes=[]
  for (const r of rows.slice(0,tick+1)) {
    if (!(r.mv && r.mr)) continue
    for (const b of lanes(r,'m')) if (b.keep) bytes.push(b.value)
    if (r.ml) { packets.push({bytes,done:true}); bytes=[] }
  }
  if (bytes.length) packets.push({bytes,done:false})
  return packets
}

function explain(r,bad) {
  if (r.i===0) return '输入按低字节优先，接收 11、22、33、44。第一包还没结束。'
  if (r.i===1) return '输入掩码 0001 只留下 55。TLAST 为 1，第一包收齐 5 个字节。'
  if (r.i===2) return '输入接收第二包 A1、A2、A3。输出已给出第一包的前三个字节，但接收方还没准备好。'
  if (r.i===3) return '输出还是 11、22、33。TREADY 为 0，数据、掩码和包尾都要保持，接收方没有取走字节。'
  if (r.i===4) return '输出第一次握手，交付 11、22、33。TLAST 为 0，第一包还有字节没送完。'
  if (r.i<7) return bad
    ? '尾拍把 A1 错标为有效。TREADY 为 0，错误已经可见，接收方尚未取走这些字节。'
    : '尾拍里出现了下一包的 A1。K2 为 0，A1 被屏蔽。接收方仍在暂停，44、55 也要等到握手才交付。'
  if (r.i===7) return bad
    ? '错误成交。掩码 111 把 A1 也计入第一包，记分板预期 011。仿真在这里终止，没有后续故障记录。'
    : '尾拍成交。掩码 011 只交付 44、55，并结束第一包。被屏蔽的 A1 没有计入这一包。'
  if (r.i===8) return '新的输出拍从最低字节重新开始。A1 这次才有效，和 A2、A3 一起交付，第二包结束。'
  return '两包已经交付。输出 TVALID 为 0，日志中的数据占位值不代表又传了一拍。'
}

let serial=0
export function axisWidget(project,{ic,text,esc}) {
  if (!project) return ''
  const id=++serial
  requestAnimationFrame(async()=>{
    const host=document.querySelector('#axisLab[data-instance="'+id+'"]')
    if (!host) return
    let trace
    try {
      const key=project.files?.find(f=>f.path.endsWith('axiswide.fault.log'))?.key || project.faultLogKey
      if (!project.logKey || !key) throw Error('No archive')
      trace=readAxis(project,...await Promise.all([text(project.logKey),text(key)]))
    } catch {
      host.dataset.state='error'
      host.textContent='无法核对两份宽度转换日志。请查看项目中的正常和注错记录。'
      return
    }
    if (!host.isConnected) return
    const {normal,fault,first,hit}=trace
    let mode='normal', tick=first
    const one=s=>host.querySelector(s)
    host.innerHTML=`
      <div class="titleline"><h3>同一个 A1 传了几次？</h3>
        <div class="axModes" role="group" aria-label="选择归档仿真">
          <button type="button" data-axis-mode="normal">正常</button><button type="button" data-axis-mode="fault">注错</button>
        </div>
      </div>
      <p>4 字节进，3 字节出。选择拍号查看实测值。“停”表示输出已有效，接收方还没有准备好。</p>
      <div class="axSteps" role="group" aria-label="选择采样拍号">
        ${normal.rows.map(r=>`<button type="button" data-axis-step="${r.i}"><b>${r.i}</b><span></span></button>`).join('')}
      </div>
      <div class="axJumps">
        <button type="button" data-axis-jump="first">首个差异 · 第 ${first} 拍</button>
        <button type="button" data-axis-jump="hit">错误成交 · 第 ${hit} 拍</button>
      </div>
      <div class="axView" aria-live="polite"></div>
      <div class="axNav">
        <button type="button" class="sub" data-axis-nav="-1">${ic('ChevronLeft',14)}上一拍</button>
        <small></small>
        <button type="button" class="sub" data-axis-nav="1">下一拍${ic('ChevronRight',14)}</button>
      </div>
      <details><summary>对照本拍原始日志</summary><div class="axEvidence"></div>
        <small>时间取自仿真日志，已换算为 UTC+8。s 和 m 对应输入与输出。v、r、d、k、l 分别代表有效、就绪、数据、字节掩码和包尾。注错组在第 7 拍终止，之后没有采样值。</small>
      </details>`

    function bus(row,side,bad) {
      const out=side==='m', valid=row[side+'v'], ready=row[side+'r']
      const error=out && bad && row.i>=first
      const status=!valid?'空闲':!ready?'背压停顿':error?'错误成交':'已成交'
      const style=!valid?'idle':!ready?'wait':error?'bad':'pass'
      const blocks=lanes(row,side).map(({value,keep},i)=>{
        const masked=valid && !keep
        const isA=valid && value==='A1'
        const cls=!valid?'idle':masked?'masked':isA&&error?'bad':isA?'focus':''
        return `<div class="axByte ${cls}" data-axis-lane="${side}${i}">
           <b>${valid?value:'—'}</b><span>K${i}=${valid?Number(keep):'—'}</span></div>`
      }).join('')
      return `<div class="axBus" data-axis-side="${side}">
        <div class="titleline"><b>${out?'输出':'输入'}</b><span class="axFlag ${style}">${status}</span></div>
        <div class="axBytes">${blocks}</div>
        <div class="axMeta"><span>TVALID ${valid}</span><span>TREADY ${ready}</span>
          <span class="${error?'bad':''}">TKEEP ${valid?row[side+'k']:'—'}</span><span>TLAST ${valid?row[side+'l']:'—'}</span></div>
      </div>`
    }

    function draw() {
      const bad=mode==='fault', {rows,time}=trace[mode], r=rows[tick]
      host.dataset.mode=mode
      host.dataset.tick=tick
      host.querySelectorAll('[data-axis-mode]').forEach(el=>el.setAttribute('aria-pressed',el.dataset.axisMode===mode))
      host.querySelectorAll('[data-axis-step]').forEach((btn,i)=>{
        const v=rows[i], state=!v?'—':!v.mv?'入':!v.mr?'停':bad && i===hit?'错':'出'
        btn.disabled=!v
        btn.querySelector('span').textContent=v && !v.mv && !v.sv?'空':state
        btn.setAttribute('aria-pressed',i===tick)
        btn.setAttribute('aria-label','第 '+i+' 拍，'+(!v?'没有记录':v.mv?(v.mr?'输出成交':'输出停顿'):(v.sv?'输入成交':'空闲')))
      })
      const packets=axisPackets(rows,tick)
      const received=packets.map(({bytes,done},i)=>`<div class="axPacket"><span>第 ${i+1} 包</span>
        <b>${bytes.map(b=>bad && b==='A1'?'<em>A1</em>':b).join(' ')}</b>
        <span>${done?'包尾':'未结束'}</span></div>`).join('')
      one('.axView').innerHTML=`
        <div class="titleline"><b>第 ${tick} 拍</b><small>低字节在左 · 删除线表示被屏蔽</small></div>
        <div class="axBuses">${bus(r,'s',bad)}${bus(r,'m',bad)}</div>
        <div class="axReceived"><b>输出已成交的字节</b>${received||'<span>尚未交付</span>'}</div>
        <p class="axWhy${bad && tick===hit?' bad':''}">${explain(r,bad)}</p>`
      one('[data-axis-nav="-1"]').disabled=tick===0
      one('[data-axis-nav="1"]').disabled=tick===rows.length-1
      one('.axNav small').textContent=bad?'注错 · 到第 7 拍':'实测 · '+time.slice(0,10)
      one('.axEvidence').innerHTML=[normal,fault].map((run,i)=>{
        const v=run.rows[tick], differs=fault.rows[tick] && normal.rows[tick].mk!==fault.rows[tick].mk
        let line=v?esc(v.raw):'仿真已终止，本拍无记录。'
        if (v && differs) line=line.replace(/mk=[01]{3}/,'<mark>$&</mark>')
        return `<div><small>${i?'注错':'正常'} · ${run.time}</small><code>${line}</code></div>`
      }).join('')
    }
    host.addEventListener('click',e=>{
      const btn=e.target.closest('button')
      if (!btn || btn.disabled) return
      const {axisMode,axisStep,axisNav,axisJump}=btn.dataset
      if (axisMode) mode=axisMode
      if (axisStep!==undefined) tick=+axisStep
      if (axisNav) tick+=Number(axisNav)
      if (axisJump) {mode='fault'; tick=axisJump==='first'?first:hit}
      tick=Math.min(tick,trace[mode].rows.length-1)
      draw()
      if (btn.disabled) one('[data-axis-step="'+tick+'"]').focus({preventScroll:true})
    })
    one('.axSteps').addEventListener('keydown',e=>{
      if (!['Home','End','ArrowLeft','ArrowRight'].includes(e.key)) return
      e.preventDefault()
      const i=Number(e.target.closest('button').dataset.axisStep), end=trace[mode].rows.length-1
      tick=e.key==='Home'?0:e.key==='End'?end:Math.min(end,Math.max(0,i+(e.key==='ArrowRight'?1:-1)))
      draw()
      one('[data-axis-step="'+tick+'"]').focus({preventScroll:true})
    })
    draw()
    host.dataset.state='ready'
  })
  return `<section id="axisLab" class="numeric" data-instance="${id}" data-state="loading" aria-label="AXI4-Stream 字节回放">正在核对双包仿真…</section>`
}
