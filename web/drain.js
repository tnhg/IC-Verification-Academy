// Group records by simulated time. The two logs have different lengths.
let serial=0
const TOP='uvm_test_top'
const names={A:'A',B:'B',[TOP]:'父层'}
const tracks=['A','B',TOP]
const plans={
  'drn-path':{
    ask:'A 发出一笔，B 空闲。设置同样长的等待，谁的回调会被推迟？',
    cfg:'只有 A 会申请。沿着 A 到父层的路径查找配置，B 是兄弟组件。',
    0:'两组都由 A 申请并送入 0x35。父层自己的计数为 0，累计计数已经是 1。',
    4:'刚放下时两组都能读到 total=1。故障组的 A 没有等待，同一时刻便向父层传递，留下 1 笔未比对。',
    10:'正常组收到了 0x35。故障组在观察时刻之前已结束，无法由它的日志判断数据是否正确。',
    12:'正常组在 A 的等待结束后收尾。B 没有过计数降零的过程，给它设置时间无法保护 A。'
  },
  'drn-overlap':{
    ask:'两路都持有 objection。先在纸上标出各自的结束时刻，再看父层何时开始等。',
    cfg:'A 等 8 ns，B 等 4 ns。正常组在测试组件上另设 4 ns。先记住配置时长，实际开始时刻稍后再查。',
    0:'A 发出第一笔。此时尚未释放，8 ns 等待还没有开始。',
    1:'B 也发出请求。父层累计数为 2，两个响应都尚待比较。',
    4:'A 启动等待。B 还持有自己的计数，父层累计数仍为 2。',
    7:'从这里起两路等待重叠。两路来源计数都已清零，但父层还未收到任一路的释放。',
    9:'首笔已比较，第二笔仍在排队。观察时刻与释放时刻由不同线程控制。',
    11:'B 后释放却先回调。parent_total=2 是 B 向上传递前的读数。传递后才剩 1。',
    12:'A 回调时看到 parent_total=1。它传递后父层归零。正常组在这一刻才开始父层等待，故障组已经结束。',
    14:'正常组比较完 0x6C，仍要等父层回调。故障组错过这笔。',
    16:'两路分别在 12 和 11 ns 回调，取较晚的 12 ns 再加父层的 4 ns。该公式限于本例的独立分支和零耗时回调。'
  },
  'drn-rearm':{
    ask:'第二笔在第一轮等待期间到达。比较两次申请分别记在谁名下。',
    cfg:'两组都只给 A 设置 8 ns 等待。看第二次申请能不能到达 A。',
    0:'第一笔登记在 A 名下。父层 own=0，累计 total=1。',
    4:'A 开始第一段等待。若没有新的申请经过 A，它将在 12 ns 回调。',
    6:'队列暂时为空。还有第二笔没发，单看 pending=0 不能签核。',
    9:'正常组以 A 再次申请，撤销 A 原先的等待，父层累计仍为 1。故障组以父组件申请，累计变成 2，A 继续等。',
    10:'正常组从 10 ns 重新等满 8 ns。故障组只放下父组件自己的计数，A 的旧等待没有重启。',
    12:'故障组的 A 按原定时刻回调，第二笔仍未比较。正常组在此刻没有回调记录。',
    17:'正常组完成第二次比较。故障组已结束，后续时刻没有新增记录。',
    18:'正常组的 A 最终只回调一次。看第 9、10 ns 的来源和本次回调时刻，可以推断旧等待被撤销。'
  }
}
const ensure=ok=>{if(!ok)throw Error('Invalid drain evidence')}
const normalize=s=>s.replace(/\r\n/g,'\n')
async function digest(s){
  const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(normalize(s)))
  return Array.from(new Uint8Array(bytes),v=>v.toString(16).padStart(2,'0')).join('')
}
function decode(log,ex,j){
  const records=[]
  normalize(log).split('\n').forEach((raw,i)=>{
    const tag=raw.startsWith('DRN_')?raw.split(' ')[0].slice(4):
      raw.startsWith('RESULT ')?'RESULT':/^UVM_INFO .*\[TEST_DONE\]/.test(raw)?'DONE':
      /^UVM_ERROR .*\[DRAIN_CHECK\]/.test(raw)?'ERROR':''
    if(!tag)return
    const item=Object.fromEntries([...raw.matchAll(/\b(\w+)=(\S+)/g)].map(m=>[m[1],m[2]]))
    const t=tag==='BEGIN'?-2:tag==='CFG'?-1:Number(item.ns??item.end_ns??records.at(-1)?.t)
    ensure(Number.isInteger(t)&&(!records.length||records.at(-1).t<=t))
    records.push({tag,t,raw,line:i+1,...item})
  })
  ensure(records[0].tag==='BEGIN'&&records[0].case===ex.id&&+records[0].fault===j)
  const result=records.at(-1-j)
  ensure(result.raw===(j?ex.faultResult:ex.result))
  ensure(records.at(-2-j).tag==='DONE'&&records.at(-3-j).tag==='TOP')
  ensure(records.filter(r=>r.tag==='ERROR').length===j)
  const pending=[]
  for(const r of records){
    if(r.tag==='SEND')pending.push(r.data)
    if(r.tag==='CHECK')ensure(pending.shift()===r.expected&&r.expected===r.actual)
    if('pending' in r)ensure(pending.length===+r.pending)
    if('at' in r)ensure(tracks.includes(r.at))
  }
  ensure(pending.length===j&&+result.sent===records.filter(r=>r.tag==='SEND').length&&
    +result.compared===records.filter(r=>r.tag==='CHECK').length)
  return records
}
function view(log,t){
  // Intervals are inferred only from events seen up to t, never from future results.
  const seen=log.filter(r=>r.t<=t)
  const cfg={},spans=[],notes=[]
  let sent=0,compared=0,pending=0,end
  for(const r of seen){
    const here=r.t===t,at=names[r.at]
    let note=''
    if(r.tag==='BEGIN')note='测试组件下有两个子组件 A、B。'
    if(r.tag==='CFG')cfg[r.at]=+r.delay_ns
    if(r.tag==='EDGE'){
      if(r.op==='drop'&&r.at!==TOP&&cfg[r.at])spans.push({who:r.at,start:r.t})
      if(r.op==='raise'){
        const old=spans.find(s=>s.who===r.at&&s.stop===undefined)
        if(old){old.stop=r.t;old.cancel=true}
      }
      note=at+(r.op==='raise'?' 申请':' 释放')+' · A='+r.a+'，B='+r.b+'，父层自己='+r.own+'，父层累计='+r.total
    }
    if(r.tag==='ALL'||r.tag==='TOP'){
      const who=r.tag==='TOP'?TOP:r.at
      const current=spans.find(s=>s.who===who&&s.stop===undefined)
      if(current)current.stop=r.t
      if(+r.parent_total===1&&cfg[TOP])spans.push({who:TOP,start:r.t})
      note=names[who]+' 回调 · '+(who===TOP?'累计为 0':'传递前父层累计 '+r.parent_total)
    }
    if(r.tag==='SEND'){sent++;note='送出第 '+r.id+' 笔 0x'+r.data.toUpperCase()}
    if(r.tag==='CHECK'){compared++;note='比较第 '+r.id+' 笔 · 0x'+r.actual.toUpperCase()+' 相符'}
    if('pending' in r)pending=+r.pending
    if(r.tag==='RESULT'){end=r.t;note='检查收尾 · '+(pending?'DRAIN_CHECK 检出残留':'已全部比对')}
    if(here&&note)notes.push(note)
  }
  if(t===-1)notes.push('已登记等待时长，尚未开始计时。')
  if(!notes.length)notes.push(end!==undefined?'本组已在 '+end+' ns 结束。':'这一刻没有新记录。')
  return {cfg,spans,sent,compared,pending,end,notes,raw:seen.filter(r=>r.t===t)}
}
function panel(s,j,t,max,esc){
  const time=s.end??Math.max(0,t)
  const lane=k=>{
    const bars=s.spans.filter(span=>span.who===k).map(span=>{
      const stop=span.stop??time
      const desc=span.start+'–'+stop+' ns '+(span.cancel?'已撤销':span.stop===undefined?'等待中':'等待完成')
      return `<i data-cancel="${!!span.cancel}" title="${desc}" aria-label="${desc}" role="img" style="left:${100*span.start/max}%;width:${100*(stop-span.start)/max}%"></i>`
    })
    return `<div class="drnLane"><b>${names[k]}</b><div>${bars.join('')}</div><span>${s.cfg[k]?s.cfg[k]+' ns':'—'}</span></div>`
  }
  const metric=(name,v)=>`<span>${name}<strong>${v}</strong></span>`
  return `<section class="drnBox" data-end="${s.end??''}">
    <div class="drnHead"><b>${j?'故障组':'正常组'}</b><small>${s.end!==undefined?s.end+' ns 已结束':t<0?'准备':'观察至 '+t+' ns'}</small></div>
    <div class="drnLane drnLegend"><span>来源</span><div><span>0</span><span>${max} ns</span></div><span>配置</span></div>
    ${tracks.map(lane).join('')}
    <div class="drnCount">${metric('已发',s.sent)+metric('已比',s.compared)+metric('待比',s.pending)}</div>
    <div class="drnNotes">${s.notes.map(n=>'<p>'+esc(n)+'</p>').join('')}</div>
  </section>`
}
function mount(host,ex,logs,fixture,{esc,ic,modal,lines}){
  const plan=plans[ex.id],times=[...new Set(logs.flat().map(r=>r.t))].sort((a,b)=>a-b)
  const last=times.length-1,max=times[last],fail=times.indexOf(logs[1].at(-1).t)
  const diff=times.findIndex(t=>t!==-2&&view(logs[0],t).raw.map(r=>r.raw).join('\n')!==view(logs[1],t).raw.map(r=>r.raw).join('\n'))
  const drop=times.indexOf(logs[0].find(r=>r.op==='drop').t)
  ensure(diff>0&&diff<fail&&drop>0&&fail<last)
  const q=s=>host.querySelector(s)
  const title=t=>t===-2?'起点':t===-1?'配置':t+' ns'
  let i=0
  host.innerHTML=`<div class="drnTitle"><h3>${ic('Workflow',18)}从释放到最后一次比较</h3>
    <button id="drnFixture" class="more">${ic('FileCode',15)}共用测试台</button></div>
    <p>${plan.ask}</p>
    <div class="drnSteps" role="group" aria-label="按时间查看两组证据">${times.map((t,k)=>'<button data-drn-step="'+k+'">'+title(t)+'</button>').join('')}</div>
    <div class="drnNav">
      <button id="drnPrev" class="sub" aria-label="上一步">${ic('ChevronLeft',16)}</button><b id="drnStamp"></b>
      <button id="drnNext" class="sub" aria-label="下一步">${ic('ChevronRight',16)}</button>
      <button id="drnDiff" class="sub">首处分歧</button><button id="drnDrop" class="sub">首次释放</button>
      <button id="drnFault" class="sub">提前结束</button><button id="drnResult" class="sub">最终检查</button>
    </div>
    <div class="drnStreams"></div>
    <small>横条表示从释放到回调的等待，按当时已知的记录推算。斜纹表示这段等待被撤销。右侧为配置时长。父层指 uvm_test_top。</small>
    <p id="drnNote" role="status"></p>
    <details id="drnRaw"><summary>核对这一步的原始日志</summary><div></div></details>
    <small>XSim 2023.2 · UVM 1.2　响应由测试台定时给出，时间轴按两组的仿真时刻对齐。已结束的一组保留最后计数。</small>`
  function render(){
    const t=times[i],here=logs.map(log=>view(log,t))
    host.dataset.step=String(i)
    host.dataset.time=String(t)
    for(const [key,at] of Object.entries({change:diff,drop,fault:fail,report:last}))host.dataset[key]=String(i===at)
    for(const b of host.querySelectorAll('[data-drn-step]'))b.setAttribute('aria-pressed',String(+b.dataset.drnStep===i))
    q('#drnPrev').disabled=i===0
    q('#drnNext').disabled=i===last
    q('#drnStamp').textContent=(i+1)+' / '+times.length+' · '+title(t)
    q('.drnStreams').innerHTML=here.map((s,j)=>panel(s,j,t,max,esc)).join('')
    q('#drnNote').textContent=t===-2?'先推算两组能否完成所有比较，再向前一步看配置。':t===-1?plan.cfg:plan[t]
    q('#drnRaw>div').innerHTML=here.map((s,j)=>`<div><b>${j?'故障组':'正常组'}</b>${s.raw.map(r=>'<code>'+r.line+'　'+esc(r.raw)+'</code>').join('')||'<small>此刻无新增日志</small>'}</div>`).join('')
  }
  host.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b||b.disabled)return
    if(b.id==='drnFixture'){
      const tags=logs.flat().filter(r=>r.t===times[i]).map(r=>r.tag)
      const [a,z]=tags.includes('RESULT')?[103,109]:tags.includes('ALL')?[12,17]:tags.includes('EDGE')?[47,66]:tags.includes('CHECK')?[68,77]:i===1?[41,45]:[90,101]
      modal('<h2>fixture.sv · 共用测试台</h2><p>第 12–17 行和第 79–84 行记录子组件和测试组件的回调。第 47–77 行记录计数、入队和观察。第 103–109 行检查残留与数量。</p><div class="codebody full">'+lines(fixture,a,z,true)+'</div>',true)
      const lit=document.querySelector('#dialog .lit')
      if(lit)document.querySelector('#dialog .codebody').scrollTop=lit.offsetTop-55
      return
    }
    const target={drnPrev:i-1,drnNext:i+1,drnDiff:diff,drnDrop:drop,drnFault:fail,drnResult:last}[b.id]??Number(b.dataset.drnStep)
    if(!Number.isInteger(target)||target<0||target>last)return
    i=target
    render()
  })
  render()
  host.dataset.state='ready'
}
export function drainWidget(ex,env){
  const token=++serial
  requestAnimationFrame(async()=>{
    const host=document.querySelector('#drainLab[data-drn-token="'+token+'"]')
    if(!host)return
    try{
      const raw=await Promise.all([ex.logKey,ex.faultLogKey,ex.fixtureKey,ex.key].map(k=>env.text(k)))
      const sums=await Promise.all(raw.map(digest))
      const logs=raw.slice(0,2).map((s,j)=>{
        ensure(sums[j]===ex.logDigests[j])
        ensure(normalize(s).startsWith('SOURCE src/fixture.sv SHA256 '+sums[2]+'\n'))
        ensure(normalize(s).includes('\nSOURCE '+ex.file+' SHA256 '+sums[3]+'\n'))
        return decode(s,ex,j)
      })
      if(host.isConnected)mount(host,ex,logs,raw[2],env)
    }catch{
      if(host.isConnected){
        host.dataset.state='error'
        host.innerHTML='<p role="alert">无法核对排空时序记录与源码，请重新加载后再试。</p>'
      }
    }
  })
  return '<section id="drainLab" data-drn-token="'+token+'" data-state="loading">正在核对收尾记录…</section>'
}
