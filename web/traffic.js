// Each timing configuration restarts at step 1. Keep separate traces,
// particularly for the fault run which ends at step 7.
const colors = {'100':'红', '010':'黄', '001':'绿'}
let instance = 0

function requireTrace(ok) {
  if (!ok) throw new Error('Inconsistent traffic records')
}

function trace(log, mode) {
  const fault=mode==='fault', alternate=mode==='alternate'
  const lines = log.split(/\r?\n/)
  const header = alternate?'CONFIG green=2 yellow=1 all_red=4 period=14':'CONFIG green=4 yellow=2 all_red=1 period=14'
  const start = lines.indexOf(header)
  const count = fault ? 7 : 15
  requireTrace(start>0 && start===lines.lastIndexOf(header) && lines[2] === 'MODE '+(fault?'fault':'normal') &&
    lines.filter(s=>s.startsWith('CONFIG ')).length===(fault?1:5))
  const phases = alternate ? ['001','001','010','100','100','100','100'] : ['001','001','001','001','010','010','100']
  const frames = []
  for (let i=0; i<count; i++) {
    const raw = lines[start+i+1]
    const match = raw?.match(/^STEP (\d+) ns=(\d+) expected=([01]{3}\/[01]{3}) got=([01]{3}\/[01]{3})$/)
    requireTrace(match)
    const [,step,ns,expected,got] = match
    const color = phases[i%7]
    const pair = i%14<7 ? color+'/100' : '100/'+color
    requireTrace(+step===i+1 && +ns===(i===0?21:17+i*10) && expected===pair &&
      got===(fault && i===6?'100/001':expected))
    const [north,east] = got.split('/')
    frames.push({n:+step,ns:+ns,north,east,raw,line:start+i+2,expected,got})
  }
  if (fault) {
    const mismatch = 'LIGHT_MISMATCH step=7 age=6 expected=100/100 got=100/001'
    requireTrace(lines.includes('FAIL at 77000: NS=100 EW=001 expected NS=100 EW=100') &&
      lines[start+8]?.endsWith(': '+mismatch) && lines[start+10]==='EXIT 1' &&
      lines.filter(s=>s.startsWith('STEP ')).length===count &&
      log.trimEnd().endsWith('DETECTED traffic | '+mismatch))
  } else {
    requireTrace(lines.includes('PASS: 14 phase checks completed') &&
      lines[start+16]==='CYCLE PASS samples=43 periods=3' &&
      lines[start+17]==='RESET PASS positions=14 green_boundary='+(alternate?2:4) && lines[start+19]==='EXIT 0' &&
      log.trimEnd().endsWith('PASS traffic | 1 upstream test + 5 timing sweeps = 6 tests | 0 failed'))
  }
  return frames
}

function signal(direction, code) {
  const lights = ['100','010','001'].map(k=>`<i class="tlBulb" data-lit="${k===code}"></i>`).join('')
  return `<div class="tlSignal">
    <span>${direction}</span>
    <div class="tlLamps" aria-hidden="true">${lights}</div>
    <strong>${colors[code]}灯 <code>${code}</code></strong>
  </div>`
}

function pairView(row, fault, ic) {
  if (!row) return `<div class="tlStop">${ic('Pause',18)}<b>第 7 步已停止</b>
    <span>77 ns 后没有注错组读数。</span></div>`
  const mismatch = row.got!==row.expected
  return `<div class="tlPair">${signal('南北 NS',row.north)}${signal('东西 EW',row.east)}</div>
    <div class="tlStatus">${mismatch?'首次不符 · 仿真停止':fault?'与原版相同':'符合预期'}</div>`
}

function note(n) {
  if (n===1) return '20 ns 释放复位，21 ns 读取初始灯色。第一个活动上升沿在 25 ns，因此这一步还没有经过活动上升沿。'
  if (n<=4) return '从第 2 步起，每次在上升沿后 2 ns 读取灯色。南北方向连续四步为绿灯，东西方向保持红灯。'
  if (n===5) return '南北方向由绿转黄。两步黄灯结束后，东西方向能立即放行吗？'
  if (n===6) return '南北方向的最后一拍黄灯。先预测下一步两个方向各亮什么灯，再点「下一步」。'
  if (n===7) return '原版两路全红。注错组的东西绿灯提前一拍亮起，检查器在这一刻停止了故障仿真。'
  if (n===8) return '原版经过一拍全红后，东西方向现在才亮绿灯。后续只回放原版实测值。'
  if (n<=11) return '东西绿灯从第 8 步持续到第 11 步，南北方向保持红灯。'
  if (n<=13) return '现在轮到东西方向亮黄灯，接着要给两路留一拍全红。'
  if (n===14) return '这一步也全红。对照第 7 步，两路灯色相同，但下一次放行的方向不同。'
  return '第 15 步回到南北绿、东西红。前面 14 步构成一轮，这一步是下一轮的起点。'
}

function timingNote(n) {
  if(n===1)return '两个独立的仿真都从南北绿开始。配时按绿、黄、全红排列，右栏绿灯只持续两拍。'
  if(n===2)return '右栏已读完两步绿灯。预测下一步哪边会先变黄。'
  if(n===3)return '首次差异在第 3 步。左栏南北仍是绿灯，右栏已经变黄。两组都符合自己的时长要求。'
  if(n<=6)return '右栏从第 4 步起连续四步全红。左栏要到第 7 步才全红。'
  if(n===7)return '左栏一次全红，右栏第四次全红。灯色相同，已经经过的全红拍数却不同。'
  if(n===8)return '两组都在第 8 步放行东西方向。只查这一步会漏掉第 3 到 6 步的差别。试着把绿、黄、全红的拍数分别加起来。'
  if(n===9)return '现在比较东西方向。右栏的第二拍绿灯结束后，又会先于左栏变黄。'
  if(n<=13)return '第 10 到 13 步两组灯色再次不同。按东西绿、东西黄、全红的顺序核对。'
  if(n===14)return '两组都回到全红。每个方向的绿、黄、全红合计都是 7 拍。'
  return '第 15 步重新放行南北。两组周期都是 14 拍，仅核对整个周期也会漏掉中途的灯色差异。'
}

function mount(host,good,bad,alternate,{ic,esc}) {
  let step=1, timer=null, timing=false, stop=bad.length
  const firstDiff=alternate.findIndex((row,i)=>row.got!==good[i].got)+1
  requireTrace(firstDiff===3)
  const $=s=>host.querySelector(s)
  const slot=row=>`<button type="button" data-traffic-step="${row.n}" aria-label="第 ${row.n} 步，${row.ns} ns">${row.n}</button>`
  host.innerHTML=`
    <div class="tlHead"><h3>${ic('Clock3',18)}两路灯色回放</h3>
      <div class="tlChoices" role="group" aria-label="选择日志">
        <button type="button" class="sub" data-traffic-mode="fault" aria-pressed="true">查漏拍</button>
        <button type="button" class="sub" data-traffic-mode="timing" aria-pressed="false">对比配时</button>
      </div>
    </div>
    <p class="tlGuide"></p>
    <div class="tlTrack" role="group" aria-label="原版采样步骤，左右键切换">${good.map(slot).join('')}</div>
    <div class="tlNav">
      <button type="button" class="sub" id="trafficPrev">${ic('ChevronLeft',15)}上一步</button>
      <button type="button" class="sub" id="trafficPlay"></button>
      <button type="button" class="sub" id="trafficNext">下一步${ic('ChevronRight',15)}</button>
      <button type="button" id="trafficDiff">${ic('Crosshair',15)}定位首错</button>
    </div>
    <output class="tlStamp" aria-live="polite"></output>
    <div class="tlCompare">
      <section class="tlGroup"><h4 id="tlLeft"></h4><div id="trafficNormal"></div></section>
      <section class="tlGroup"><h4 id="tlRight"></h4><div id="trafficFault"></div></section>
    </div>
    <p class="tlExplain"></p>
    <details id="trafficLog"><summary>对照本步实测日志</summary><div class="tlRaw"></div>
      <p>斜杠左边是南北，右边是东西。expected 表示应有的灯色，got 表示端口实测值。</p>
    </details>
    <details id="trafficQuiz"><summary>小练习 · 只检查两路不能同时绿，够吗？</summary>
      <p>在第 7 步，哪种检查能发现东西方向提前放行？</p>
      <div class="tlChoices">
        <button type="button" class="sub" data-traffic-check="mutex">只查两路不能同时绿</button>
        <button type="button" class="sub" data-traffic-check="phase">还要检查全红间隔</button>
      </div>
      <p role="status" id="trafficFeedback"></p>
    </details>`
  const track=[...host.querySelectorAll('[data-traffic-step]')]
  function setMode(compare) {
    pause()
    timing=compare
    stop=timing?firstDiff:bad.length
    host.dataset.mode=timing?'timing':'fault'
    for (const b of host.querySelectorAll('[data-traffic-mode]')) {
      b.setAttribute('aria-pressed',String(b.dataset.trafficMode===host.dataset.mode))
    }
    $('.tlGuide').textContent=(timing?'按绿、黄、全红的拍数对比两组正常仿真。':'绿 4 拍、黄 2 拍、全红 1 拍。')+
      '三位数从左到右表示红、黄、绿，1 代表亮。播放到首次差异会自动暂停。'
    $('#tlLeft').textContent=timing?'4 / 2 / 1 拍':'原版'
    $('#tlRight').textContent=timing?'2 / 1 / 4 拍':'注错组'
    $('#trafficDiff').innerHTML=ic('Crosshair',15)+(timing?'找首次差异':'定位首错')
    $('#trafficQuiz').hidden=timing
    seek(1)
  }
  function draw(){
    const normal=good[step-1], other=(timing?alternate:bad)[step-1]
    host.dataset.step=String(step)
    host.dataset.playing=String(timer!==null)
    host.dataset.fault=timing?'none':step<stop?'matching':step===stop?'mismatch':'stopped'
    track.forEach((button,i)=>{
      if(i+1===step)button.setAttribute('aria-current','step')
      else button.removeAttribute('aria-current')
    })
    $('#trafficPrev').disabled=step===1
    $('#trafficNext').disabled=step===good.length
    $('#trafficPlay').innerHTML=timer!==null?ic('Pause',15)+'暂停':step===good.length?
      ic('RotateCcw',15)+'重播':ic('Play',15)+(step===1?'播放':'继续')
    $('.tlStamp').textContent=`第 ${step} 步 · ${normal.ns} ns`+(step===1?' · 释放复位后':step===stop?' · 首次差异':'')
    $('#trafficNormal').innerHTML=pairView(normal,false,ic)
    $('#trafficFault').innerHTML=pairView(other,!timing,ic)
    $('.tlExplain').textContent=timing?timingNote(step):note(step)
    const evidence=(label,r)=>`<div><b>${label} · 日志第 ${r.line} 行</b><code>${esc(r.raw)}</code></div>`
    $('.tlRaw').innerHTML=evidence($('#tlLeft').textContent,normal)+(other?evidence($('#tlRight').textContent,other):'')
  }
  function pause(){
    if(timer!==null)clearInterval(timer)
    timer=null
  }
  function seek(n){
    pause()
    step=Math.max(1,Math.min(n,good.length))
    draw()
  }
  function play(){
    if(timer!==null){seek(step);return}
    if(step===good.length)step=1
    timer=setInterval(()=>{
      if(!host.isConnected){pause();return}
      if(document.hidden){seek(step);return}
      step++
      if(step===stop || step===good.length)pause()
      draw()
    },1100)
    draw()
  }
  host.addEventListener('click',event=>{
    const b=event.target.closest('button')
    if(!b || b.disabled || !host.contains(b))return
    if(b.dataset.trafficMode)setMode(b.dataset.trafficMode==='timing')
    else if(b.dataset.trafficStep)seek(+b.dataset.trafficStep)
    else if(b.id==='trafficPlay')play()
    else if(b.id==='trafficPrev')seek(step-1)
    else if(b.id==='trafficNext')seek(step+1)
    else if(b.id==='trafficDiff')seek(stop)
    else if(b.dataset.trafficCheck){
      seek(stop)
      for(const choice of host.querySelectorAll('[data-traffic-check]'))
        choice.setAttribute('aria-pressed',String(choice===b))
      const ok=b.dataset.trafficCheck==='phase'
      $('#trafficFeedback').dataset.result=ok?'correct':'retry'
      $('#trafficFeedback').textContent=ok?
        '正确。第 7 步必须保持 100/100。逐拍核对两路灯色，可以发现少掉的全红间隔。':
        '再看第 7 步。注错组是 100/001，只有一路亮绿灯，互斥检查仍通过。试试另一项。'
    }
  })
  host.addEventListener('keydown',event=>{
    if(!event.target.closest('[data-traffic-step]')||event.altKey||event.ctrlKey||event.metaKey)return
    const target={ArrowLeft:step-1,ArrowRight:step+1,Home:1,End:good.length}[event.key]
    if(target===undefined)return
    event.preventDefault()
    seek(target)
    track[step-1].focus({preventScroll:true})
  })
  for(const fold of host.querySelectorAll('details')){
    fold.addEventListener('toggle',()=>{if(fold.open && timer!==null)seek(step)})
  }
  setMode(false)
  host.dataset.state='ready'
}

export async function trafficRecords(project,text) {
  const key=project.files?.find(f=>f.path.endsWith('traffic.fault.log'))?.key||project.faultLogKey
  requireTrace(key && project.logKey)
  const [original,control]=await Promise.all([text(project.logKey),text(key)])
  return [trace(original,'baseline'),trace(control,'fault'),trace(original,'alternate')]
}

export function trafficWidget(project,{ic,text,esc,replay=false}){
  if(project?.id!=='traffic')return ''
  const token=++instance
  requestAnimationFrame(async()=>{
    const host=document.querySelector(`#trafficLab[data-instance="${token}"]`)
    if(!host)return
    try{
      const rows=await trafficRecords(project,text)
      if(!host.isConnected)return
      mount(host,...rows,{ic,esc})
      if(replay){
        const jump=host.querySelector('[data-traffic-step="7"]')
        jump.click()
        jump.focus({preventScroll:true})
        host.scrollIntoView({block:'start'})
      }

    }catch{
      if(!host.isConnected)return
      host.dataset.state='error'
      host.innerHTML='<p role="alert">无法核对灯色记录。请刷新页面，或查看项目的正常日志与注错日志。</p>'
    }finally{
      host.dispatchEvent(new Event('traffic-ready'))
    }
  })
  return `<section id="trafficLab" data-instance="${token}" data-state="loading" aria-label="交通灯时序实测回放">正在核对两份灯色记录…</section>`
}
