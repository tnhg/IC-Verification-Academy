// Every state is reconstructed from the verified traces. The queue shows its head on the left.
let serial=0
const plans={
  'tlm-peek':{
    size:2,task:'A5 和 3C 都已安排入队。消费者必须按先后顺序各取一笔。观察一次读数后，队首是否前进。',diff:3,mismatch:4,
    notes:[
      '队首在左边。先预测两次检查结束时，队列还会剩下几笔。',
      '5 ns 放入第一个字节。阻塞式 put 已返回，两组队首都是 A5。',
      '15 ns 放入 3C。队列现在已满，A5 仍在最前面。',
      '20 ns 都读到了 A5。故障组的 peek 只看队首，used 仍为 2。正常组的 get 已把 A5 取走。',
      '21 ns 两组都执行 get。故障组取走的还是 A5，3C 留在了队列里。',
      '成功读数 reads 相同。实际移走的条数 taken 却不同。故障组接收 2 笔，只取走 1 笔，最后积压了 1 笔。'
    ]},
  'tlm-snapshot':{
    size:0,task:'监视器先后填入 A5 和 3C。队列保存对象的句柄。看每项下方的对象名，判断哪一项会随 live 改变。',diff:1,mismatch:3,
    notes:[
      'size=0 表示容量没有固定上限。下方按对象来源标记 live 和副本，编号是为了方便追踪。',
      '两条队列都有一项。正常组写入新副本，故障组直接写入监视器手中的 live。两项现在都显示 A5。',
      '15 ns 修改 live.data，第一项若指向 live，内容也随之变化。两项都指向 live 时，队列里仍有两个位置。',
      '20 ns 第一次取出。故障组最先收到的对象已经被改成 3C。两组的 used 都降为 1。',
      '21 ns 的 same 比较这次和上一次取出的对象句柄。故障组 same=1，两个条目确实指向同一对象。',
      '两组都接收 2 项、移走 2 项、剩余 0 项。只核对数量发现不了第一笔被改写，还需要核对各笔的数据。'
    ]},
  'tlm-full':{
    size:1,task:'只有一个位置，A5 和 3C 间隔 10 ns 到来。第一次取走在 20 ns。请追踪第二次写入的返回值。',diff:4,mismatch:5,
    notes:[
      '只要还有未交付的字节，发送方就需要明确处理。空队列是否一定意味着两笔都已经交付？',
      '5 ns 唯一的位置已被 A5 占用。try_put 返回 1。',
      '15 ns 的 try_put 在两组都返回 0。3C 仍在发送方，没有覆盖 A5。现在还不能判断最终丢失。',
      '20 ns 第一个字节被取走。队列空了，先前失败的写入不会自动完成。',
      '21 ns 正常组重试 3C 并成功入队。故障组跳过重试，队列保持为空。',
      '22 ns 的 try_get 在空队列上立即返回 0。日志的 -- 表示没有有效数据，这次不计入成功读数。',
      '两组都没有残留。检查 accepted 才能看到故障组只接受了一笔，第二笔从未进入队列。'
    ]}
}
const check=ok=>{if(!ok)throw Error('Incomplete TLM evidence')}
const normal=s=>s.replace(/\r\n/g,'\n')
async function digest(s){
  const buf=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(normal(s)))
  return Array.from(new Uint8Array(buf),v=>v.toString(16).padStart(2,'0')).join('')
}
function decode(raw,ex,j){
  const rows=[],plan=plans[ex.id]
  normal(raw).split('\n').forEach((s,i)=>{
    let tag=''
    if(/^TLM_\w+ /.test(s))tag=s.split(' ')[0].slice(4)
    else if(/^RESULT /.test(s))tag='RESULT'
    else if(/^UVM_ERROR .*\[TLM_CHECK\]/.test(s))tag='CHECK'
    if(tag)rows.push({tag,line:i+1,raw:s,...Object.fromEntries([...s.matchAll(/\b(\w+)=(\S+)/g)].map(m=>[m[1],m[2]]))})
  })
  check(rows[0].case===ex.id&&+rows[0].fault===j&&+rows[1].size===plan.size)
  const tags=['BEGIN QUEUE','OFFER','OFFER','READ',...(plan.size===1?['RETRY']:[]),'READ',j?'RESULT CHECK':'RESULT']
  const queue=[],reads=[]
  let accepted=0,taken=0,pos=0
  const steps=tags.map((labels,i)=>{
    const group=labels.split(' ').map(label=>{
      const r=rows[pos++]
      check(r?.tag===label)
      return r
    })
    const r=i===0?group[1]:group[0]
    const ns=+(r.ns??r.end_ns)
    check(ns===[0,5,15,20,21,22,23][i])
    if(r.tag==='OFFER'||r.tag==='RETRY'){
      const shared=r.shared==='1'
      if(shared)for(const item of queue)if(item.label==='live')item.data=r.data
      if(r.ok==='1'){
        accepted++
        queue.push({data:r.data,label:shared?'live':plan.size===0?'副本 '+accepted:'第 '+accepted+' 项'})
      }
    }else if(r.tag==='READ'){
      if(r.ok==='1'){
        check(queue[0]?.data===r.data)
        reads.push({api:r.api,data:r.data})
        if(r.api!=='peek'){queue.shift();taken++}
      }else check(!queue.length&&r.data==='--')
    }else if(r.tag==='RESULT'){
      check(r.raw===(j?ex.faultResult:ex.result)&&+r.accepted===accepted&&+r.taken===taken&&+r.reads===reads.length)
    }
    check(+(r.used??r.pending)===queue.length&&accepted-taken===queue.length)
    return {group,r,ns,accepted,taken,queue:queue.map(v=>({...v})),reads:[...reads]}
  })
  check(pos===rows.length)
  return steps
}
function action(r){
  const byte=r.data?.toUpperCase()
  if(r.tag==='QUEUE')return '初始为空，'+(+r.size?'容量 '+r.size:'容量无固定上限')
  if(r.tag==='RESULT')return '首笔 '+r.first.toUpperCase()+' · 第二笔 '+r.second.toUpperCase()
  if(r.tag==='READ'){
    if(r.ok==='0')return 'try_get 返回 0，未读到数据'
    return r.api+' 读到 '+byte+(r.api==='peek'?'，保留队首':'，移走队首')+(r.same==='1'?'，两次句柄相同':'')
  }
  if(r.api==='write')return 'write 发布 '+byte+(r.shared==='1'?'，复用 live':'，保存副本')
  if(r.api==='skip')return '跳过重试，未提交 '+byte
  return (r.tag==='RETRY'?'重试 ':'')+r.api+' 写入 '+byte+(r.api==='try_put'?'，返回 '+r.ok:'')
}
function panel(s,j,changed,esc){
  const slot=(label,data)=>`<span><b>${esc(data.toUpperCase())}</b><small>${esc(label)}</small></span>`
  const checked=s.r.tag==='RESULT'
  return `<div class="tlmBox" data-changed="${changed}">
    <div class="tlmHead"><b>${j?'故障组':'正常组'}</b><small>${s.ns} ns</small></div>
    <div class="tlmAction">${esc(action(s.r))}</div>
    <div class="tlmLane" data-used="${s.queue.length}"><b>队首 →</b>${s.queue.map(v=>slot(v.label,v.data)).join('')||'<small>空队列</small>'}</div>
    <div class="tlmLane" data-reads="${s.reads.length}"><b>已读值</b>${s.reads.map(v=>slot(v.api,v.data)).join('')||'<small>暂无</small>'}</div>
    <div class="tlmCount">接收 ${s.accepted}　移走 ${s.taken}　剩余 ${s.queue.length}</div>
    ${checked?`<b class="tlmVerdict">${j?'检查报错 · TLM_CHECK':'两笔按序取走，数据相符'}</b>`:''}
  </div>`
}
function mount(host,ex,logs,fixture,{ic,esc,modal,lines}){
  const plan=plans[ex.id]
  const titles=['起点','首写','再写','首读',...(plan.size===1?['重试']:[]),'再读','核对']
  const q=s=>host.querySelector(s)
  let step=0
  host.innerHTML=`<div class="tlmTitle"><h3>${ic('Workflow',18)}FIFO 逐笔回放</h3><button id="tlmFixture" class="more">${ic('FileCode',15)}共用测试台</button></div>
    <p>${plan.task}</p>
    <div class="tlmSteps" role="group" aria-label="选择一次队列操作">${titles.map((title,i)=>`<button data-tlm-step="${i}">${title}<small>${logs[0][i].ns} ns</small></button>`).join('')}</div>
    <div class="tlmNav"><button id="tlmPrev" class="sub" aria-label="上一步">${ic('ChevronLeft',16)}</button><b id="tlmStamp"></b><button id="tlmNext" class="sub" aria-label="下一步">${ic('ChevronRight',16)}</button>
      <button id="tlmDiff" class="sub">首处分歧</button><button id="tlmRead" class="sub">首次读取</button><button id="tlmMismatch" class="sub">读数差异</button><button id="tlmResult" class="sub">最终检查</button></div>
    <div class="tlmStreams"></div>
    <p id="tlmNote" role="status"></p>
    <details id="tlmRaw"><summary>核对这一步的原始日志</summary><div></div></details>
    <small>XSim 2023.2 · UVM 1.2　字节按十六进制显示。队列内容由收发日志推演，剩余项数与 used 或 pending 逐步核对。</small>`
  function render(){
    const here=logs.map(steps=>steps[step])
    host.dataset.step=String(step)
    host.dataset.change=String(step===plan.diff)
    host.dataset.read=String(step===3)
    host.dataset.mismatch=String(step===plan.mismatch)
    host.dataset.report=String(step===titles.length-1)
    for(const b of host.querySelectorAll('[data-tlm-step]'))b.setAttribute('aria-pressed',String(+b.dataset.tlmStep===step))
    q('#tlmPrev').disabled=step===0
    q('#tlmNext').disabled=step===titles.length-1
    q('#tlmStamp').textContent=(step+1)+' / '+titles.length+' · '+titles[step]
    q('.tlmStreams').innerHTML=here.map((s,j)=>panel(s,j,j===1&&step>=plan.diff,esc)).join('')
    q('#tlmNote').textContent=plan.notes[step]
    q('#tlmRaw>div').innerHTML=here.map((s,j)=>`<div><b>${j?'故障组':'正常组'}</b>${s.group.map(r=>`<code>${r.line}　${esc(r.raw)}</code>`).join('')}</div>`).join('')
  }
  host.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b||b.disabled)return
    if(b.id==='tlmFixture'){
      const tag=logs[0][step].r.tag
      const [a,z]=tag==='READ'?[44,51]:tag==='RESULT'?[69,76]:tag==='OFFER'&&plan.size===0?[7,19]:[23,42]
      modal('<h2>fixture.sv · 共用测试台</h2><p>第 33–41 行建队列并连接端口，第 44–51 行分别统计读数和移走的条目，第 69–76 行按要求核对结果。</p><div class="codebody full">'+lines(fixture,a,z,true)+'</div>',true)
      const lit=document.querySelector('#dialog .lit')
      if(lit)document.querySelector('#dialog .codebody').scrollTop=lit.offsetTop-55
      return
    }
    const to={tlmPrev:step-1,tlmNext:step+1,tlmDiff:plan.diff,tlmRead:3,tlmMismatch:plan.mismatch,tlmResult:titles.length-1}[b.id]??Number(b.dataset.tlmStep)
    if(!Number.isInteger(to)||to<0||to>=titles.length)return
    step=to
    render()
  })
  render()
  host.dataset.state='ready'
}
export function tlmWidget(ex,env){
  const token=++serial
  requestAnimationFrame(async()=>{
    const host=document.querySelector('#tlmLab[data-tlm-token="'+token+'"]')
    if(!host)return
    try{
      const [a,b,fixture,source]=await Promise.all([ex.logKey,ex.faultLogKey,ex.fixtureKey,ex.key].map(key=>env.text(key)))
      const sums=await Promise.all([a,b,fixture,source].map(digest))
      const records=[a,b].map((s,j)=>{
        check(sums[j]===ex.logDigests[j])
        check(normal(s).startsWith('SOURCE src/fixture.sv SHA256 '+sums[2]+'\n'))
        check(normal(s).includes('\nSOURCE '+ex.file+' SHA256 '+sums[3]+'\n'))
        return decode(s,ex,j)
      })
      if(host.isConnected)mount(host,ex,records,fixture,env)
    }catch{
      if(host.isConnected){
        host.dataset.state='error'
        host.innerHTML='<p role="alert">无法核对队列日志与源码，请重新加载后再试。</p>'
      }
    }
  })
  return '<section id="tlmLab" data-tlm-token="'+token+'" data-state="loading">正在核对 FIFO 操作记录…</section>'
}
