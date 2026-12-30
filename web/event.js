// Align both runs by time and meaning. Missing rows are intentional observations.
let serial=0
const stages={
  'evt-slice':{
    task:'5 ns 先发布 A5 再等待。要求 9 ns 前醒来，15 ns 还有一次用于结束迟到等待的通知。',
    diff:2,read:3,
    rows:[
      ['计划','BEGIN',null,'两个动作由同一线程按顺序执行。先判断等待方法能否看到刚才的触发。'],
      ['首发','PULSE',null,'生产者调用 trigger。现在两组都还没有开始等待。'],
      ['等待','WAIT',null,'当前仿真时间仍为 5 ns。wait_ptrigger 会先检查这个时间片内是否已经触发。wait_trigger 直接等下一次。'],
      ['早读','WAKE READ','','正常组在 5 ns 就返回，6 ns 读取 A5。故障组仍在等待。'],
      ['时限','DEADLINE',null,'9 ns 只检查是否已醒来，不会强制结束任务。overdue=1 表明故障组已经错过要求的时间。'],
      ['再发','PULSE',null,'这是第二次触发，携带的是 3C。即使它能唤醒等待者，也无法补回第一笔的时限。'],
      ['晚读','','WAKE READ','故障组在 15 ns 被唤醒，16 ns 读到 3C。正常组只要求第一笔，没有再次等待。'],
      ['汇总','RESULT','RESULT CHECK','两边都有一次返回和一次读取。只有核对了返回时间和数据，才能知道是否收到目标通知。']
    ]},
  'evt-data':{
    task:'连续发布两个不同对象，消费者到 20 ns 才来。约定先收到 A5，再收到 3C。',
    diff:2,read:5,
    rows:[
      ['计划','BEGIN',null,'这道题没有阻塞等待。请沿最新值和保存队列两条路径推演。'],
      ['首发','PULSE',null,'第一个对象的字节是 A5。每次发布都创建独立对象。'],
      ['保存','STORE',null,'两组最新值相同。正常组另存了一个字节，队列深度变为 1。'],
      ['再发','PULSE',null,'15 ns 发布第二个对象。消费者还没有开始读取。'],
      ['再存','STORE',null,'事件目前只保留最新的 3C。正常组的队列已经保存 A5 和 3C 两个字节。'],
      ['首读','FETCH READ',null,'正常组弹出最早保存的字节。故障组直接读最新值，首笔已经偏离预期。'],
      ['再读','FETCH READ',null,'get_trigger_data 没有移除上一条数据，也没有回到更早的对象。故障组两次读取结果完全相同。'],
      ['汇总','RESULT','RESULT CHECK','两个组的发布次数、读取次数和末值都相同。检查第一笔才能发现丢失的 A5。']
    ]},
  'evt-reset':{
    task:'第二轮要等 15 ns 的 3C。先看第一轮结束后，测试台有没有清除事件的 on 状态。',
    diff:2,read:4,
    rows:[
      ['计划','BEGIN',null,'wait_on 检查状态。想一想上一轮曾经触发过，会给这一轮留下什么。'],
      ['首发','PULSE',null,'第一轮发送 A5，事件进入 on 状态。'],
      ['重置','STATE ARM',null,'正常组调用事件的 reset，on 变为 0。本次 XSim UVM 1.2 里两组句柄都仍非空，不能拿 has_data 代替 on。'],
      ['等待','WAIT',null,'两个组都在 10 ns 调用 wait_on。它先检查 on 是否为真。'],
      ['早读','','WAKE READ','故障组沿用 5 ns 以来的状态，10 ns 就返回，11 ns 读到的是旧的 A5。'],
      ['再发','PULSE',null,'15 ns 第二轮通知才到。故障组已经结束了刚才那次等待。'],
      ['晚读','WAKE READ','','正常组等到新触发才醒来，16 ns 取到第二轮的 3C。'],
      ['汇总','RESULT','RESULT CHECK','两组都完成了一次等待。要证明属于第二轮，还必须看第二次通知和返回的相对位置。']
    ]}
}
const check=ok=>{if(!ok)throw Error('Bad event evidence')}

const normal=s=>s.replace(/\r\n/g,'\n')
async function digest(s){
  const buf=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(normal(s)))
  return Array.from(new Uint8Array(buf),v=>v.toString(16).padStart(2,'0')).join('')
}
function decode(raw,ex,j){
  const events=[]
  normal(raw).split('\n').forEach((s,i)=>{
    let tag=''
    if(/^EVT_\w+ /.test(s))tag=s.split(' ')[0].slice(4)
    else if(/^RESULT /.test(s))tag='RESULT'
    else if(/^UVM_ERROR .*\[EVT_CHECK\]/.test(s))tag='CHECK'
    if(!tag)return
    const values=Object.fromEntries([...s.matchAll(/\b(\w+)=(\S+)/g)].map(m=>[m[1],m[2]]))
    events.push({tag,line:i+1,raw:s,...values})
  })
  check(events[0].case===ex.id&&+events[0].fault===j)
  let i=0
  const groups=stages[ex.id].rows.map(([,a,b])=>{
    const tags=j&&b!==null?b:a
    return !tags?[]:tags.split(' ').map(tag=>{
      const row=events[i++]
      check(row?.tag===tag)
      return row
    })
  })
  check(i===events.length)
  return groups
}
function explain(r){
  switch(r.tag){
    case 'BEGIN':return '准备接收事件通知'
    case 'PULSE':return '发布第 '+r.n+' 条，数据 '+r.data.toUpperCase()
    case 'WAIT':return '进入 '+r.api
    case 'WAKE':return '等待返回'
    case 'READ':return '读取第 '+r.n+' 笔，数据 '+r.data.toUpperCase()
    case 'DEADLINE':return r.overdue==='1'?'已超时，仍在等待':'检查时已返回'
    case 'STORE':return '最新值 '+r.latest.toUpperCase()+'，队列深度 '+r.depth
    case 'FETCH':return r.api==='pop_front'?'从队列头取出':'读取事件最新值'
    case 'STATE':return '处理前 on='+r.on
    case 'ARM':return (r.reset==='1'?'执行 reset':'跳过 reset')+'，on='+r.on+'，has_data='+r.has_data
    case 'RESULT':return '发布 '+r.pulses+' 次，返回 '+r.wakes+' 次，读取 '+r.reads+' 次'
    case 'CHECK':return '检查器报错 EVT_CHECK'
    default:throw Error('Unexpected event record')
  }
}
function history(groups,step,tag,label,esc){
  const rows=groups.slice(0,step+1).flat().filter(r=>r.tag===tag)
  return `<div class="evtTrack" data-track="${tag}" data-count="${rows.length}"><b>${label}</b>${rows.map(r=>`<span class="${groups[step].includes(r)?'evtNew':''}">${esc(r.data.toUpperCase())} <i>${esc(r.ns)} ns</i></span>`).join('')||'<small>暂无</small>'}</div>`
}

function mount(host,ex,logs,fixture,{ic,esc,modal,lines}){
  const plan=stages[ex.id]
  const q=s=>host.querySelector(s)
  const labels=['正常组','故障组']
  let step=0
  const nav=(id,name,alt)=>'<button id="'+id+'" class="sub" aria-label="'+alt+'">'+ic(name,15)+'</button>'
  host.innerHTML=`<div class="evtTitle"><h3>${ic('Workflow',18)}事件通知回放</h3><button id="evtFixture" class="more">${ic('FileCode',15)}共用测试台</button></div>
    <p>${plan.task}</p>
    <div class="evtSteps" role="group" aria-label="通知与读取事件">${plan.rows.map(([label],i)=>`<button data-evt-event="${i}">${label}</button>`).join('')}</div>
    <div class="evtNav">${nav('evtPrev','ChevronLeft','上一步')}<b id="evtStamp"></b>${nav('evtNext','ChevronRight','下一步')}
      <button id="evtRead" class="sub">首次读数</button><button id="evtDiff" class="sub">首处分歧</button><button id="evtResult" class="sub">最终检查</button></div>
    <div class="evtStreams"></div>
    <p id="evtNote" role="status"></p>
    <details id="evtRaw"><summary>对照这一步的原始日志</summary><div></div></details>
    <small>XSim 2023.2 · UVM 1.2　字节用十六进制。按动作和时间对齐两组记录。带等待的两题在返回后 1 ns 取数。</small>`
  function render(){
    const here=logs.map(groups=>groups[step])
    host.dataset.step=String(step)
    host.dataset.change=String(step===plan.diff)
    host.dataset.report=String(step===plan.rows.length-1)
    host.dataset.read=String(step===plan.read)
    for(const b of host.querySelectorAll('[data-evt-event]'))b.setAttribute('aria-pressed',String(+b.dataset.evtEvent===step))
    q('#evtPrev').disabled=step===0
    q('#evtNext').disabled=step===plan.rows.length-1
    q('#evtStamp').textContent=(step+1)+' / '+plan.rows.length+' · '+plan.rows[step][0]
    const missing='这一步没有新的动作'
    q('.evtStreams').innerHTML=here.map((group,j)=>{
      const changed=j===1&&step!==0&&group.map(r=>r.raw).join()!==here[0].map(r=>r.raw).join()
      return `<div class="evtBox" data-changed="${changed}">
        <div class="evtHead"><b>${labels[j]}</b><small>${group.map(r=>r.tag).join(' · ')||'无新增事件'}</small></div>
        <div class="evtEvents">${group.length?group.map(r=>`<div data-tag="${r.tag}"><small>${(r.ns??r.end_ns)??'·'}${r.ns||r.end_ns?' ns':''}</small><span>${esc(explain(r))}</span></div>`).join(''):esc(missing)}</div>
        <div class="evtHistory">${history(logs[j],step,'PULSE','发布',esc)}${history(logs[j],step,'READ','读取',esc)}</div></div>`
    }).join('')
    q('#evtNote').textContent=plan.rows[step][3]
    q('#evtRaw>div').innerHTML=here.map((group,j)=>`<div><b>${labels[j]}</b>${group.map(r=>`<code>${r.line}　${esc(r.raw)}</code>`).join('')||`<p>${missing}</p>`}</div>`).join('')
  }
  host.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b||b.disabled)return
    if(b.id==='evtFixture'){
      const tags=logs.flatMap(groups=>groups[step].map(r=>r.tag))
      const [,a,z]=[['RESULT',70,89],['READ',43,57],['WAKE',50,57],['PULSE',29,34],['STORE',36,41],['FETCH',36,41]].find(([tag])=>tags.includes(tag))||['',14,26]
      modal('<h2>fixture.sv · 共用测试台</h2><p>第 29–41 行发布和读取最新数据，第 43–57 行记录读数与返回时刻。等待和复位的具体写法见题目源码。</p><div class="codebody full">'+lines(fixture,a,z,true)+'</div>',true)
      const lit=document.querySelector('#dialog .lit')
      if(lit)document.querySelector('#dialog .codebody').scrollTop=lit.offsetTop-55
      return
    }
    const to={evtPrev:step-1,evtNext:step+1,evtRead:plan.read,evtDiff:plan.diff,evtResult:plan.rows.length-1}[b.id]??Number(b.dataset.evtEvent)
    if(!Number.isInteger(to)||to<0||to>=plan.rows.length)return
    step=to
    render()
  })
  render()
  host.dataset.state='ready'
}
export function eventWidget(ex,env){
  const token=++serial
  requestAnimationFrame(async()=>{
    const host=document.querySelector('#eventLab[data-evt-token="'+token+'"]')
    if(!host)return
    try{
      const [a,b,fixture]=await Promise.all([ex.logKey,ex.faultLogKey,ex.fixtureKey].map(key=>env.text(key)))
      const sums=await Promise.all([a,b,fixture].map(digest))
      const marker='SOURCE src/fixture.sv SHA256 '+sums[2]
      const groups=[a,b].map((s,j)=>{
        check(sums[j]===ex.logDigests[j]&&normal(s).startsWith(marker+'\n'))
        return decode(s,ex,j)
      })
      if(host.isConnected)mount(host,ex,groups,fixture,env)
    }catch{
      if(host.isConnected){
        host.dataset.state='error'
        host.innerHTML='<p role="alert">无法核对两组事件日志与测试台，请重新加载后再试。</p>'
      }
    }
  })
  return '<section id="eventLab" data-evt-token="'+token+'" data-state="loading">正在核对通知与读取记录…</section>'
}
