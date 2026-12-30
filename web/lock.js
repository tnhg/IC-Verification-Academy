// Rebuild the three teaching schedules from measured events. Never synthesize missing grants.
let serial=0
const plan={
  'lck-pair':['A 写后再读，B 也要写。看锁是否一直保留到 A 读完。','A 的读再次参与仲裁。B 从 8 ns 开始等，提前解锁让它先获准。','A 的两次请求分属两次仲裁。虽然两组最终都为 3C，读到的历史值不同。'],
  'lck-child':['A 正在持锁，委托新建的 C 读回。看 C 是否有父序列。','C 自己没有锁。只有正常组的 C 是 A 的子序列，能在 A 持锁时参与仲裁。','两组都读到 A5，故障组的读晚了 10 ns。28 ns 的解锁让被挡住的请求有机会完成。'],
  'lck-grab':['A 已获准，B 正排队，C 想优先读。看谁能影响正在驱动的一笔。','正常组 C 的 grab 挡住 B，B 申请时的 blocked=0 只代表当时。故障组先选较早申请的 B。','12 ns 的 grab 影响后续仲裁。两组在 15 ns 都接受了已经获准的 A 写。']
}
const ensure=v=>{if(!v)throw Error('Invalid lock trace')}
const norm=t=>t.replace(/\r\n/g,'\n')
const op=r=>r.who+(r.op==='W'?' 写':' 读')
const choose=(pending,owner,child)=>pending.find(r=>!owner||owner===r.who||owner==='A'&&r.who==='C'&&child)
async function digest(s){
  const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(norm(s)))
  return Array.from(new Uint8Array(bytes),v=>v.toString(16).padStart(2,'0')).join('')
}
function decode(log,ex,j){
  const records=[],tail=[]
  norm(log).split('\n').forEach((raw,i)=>{
    const tag=raw.startsWith('LCK_')?raw.split(' ')[0].slice(4):
      raw.startsWith('RESULT ')?'RESULT':/^UVM_INFO .*\[TEST_DONE\]/.test(raw)?'DONE':
      /^UVM_ERROR .*\[LOCK_CHECK\]/.test(raw)?'ERROR':''
    if(!tag)return
    const values=Object.fromEntries([...raw.matchAll(/\b(\w+)=(\S+)/g)].map(m=>[m[1],m[2]]))
    const row={tag,raw,line:i+1,...values}
    if(['RESULT','DONE','ERROR'].includes(tag))tail.push(row)
    else{
      ensure(!tail.length&&+row.ns>=(+records.at(-1)?.ns||0))
      records.push(row)
    }
  })
  ensure(records[0].tag==='BEGIN'&&records[0].case===ex.id&&+records[0].fault===j&&records[0].q==='00')
  ensure(tail.length===2+j&&tail[0].tag==='DONE'&&tail[1].tag==='RESULT'&&(!j||tail[2].tag==='ERROR'))
  ensure(tail[1].raw===(j?ex.faultResult:ex.result))
  return {records,tail}
}
function snapshot(run,at){
  const pending=[],pins=[]
  let owner='',linked=false,q='—',grant,pin,errors=0,checkedRead=false
  for(const r of run.records){
    if(+r.ns>at)break
    switch(r.tag){
      case 'BEGIN':q=r.q;break
      case 'WAIT':break
      case 'HAVE':ensure(!owner&&r.own==='1');owner=r.who;break
      case 'RELEASE':ensure(owner===r.who);owner='';break
      case 'PARENT':linked=r.linked==='1';break
      case 'LIMIT':ensure(+r.reads===pins.filter(p=>p.op==='R').length);break
      case 'REQ':
        ensure(+r.own===Number(owner===r.who)&&+r.blocked===Number(!choose([r],owner,linked)))
        pending.push(r)
        break
      case 'GRANT':{
        const req=choose(pending,owner,linked)
        ensure(!grant&&req&&req.who===r.who&&req.op===r.op)
        pending.splice(pending.indexOf(req),1)
        grant=r
        break
      }
      case 'IDLE':ensure(!grant&&!choose(pending,owner,linked));break
      case 'PIN':
        ensure(grant&&op(grant)===op(r)&&+grant.ns+5===+r.ns&&r.old===q&&(r.op==='W'||r.data===q))
        pins.push(r)
        pin=r
        grant=null
        break
      case 'CHECK':
        ensure(pin&&+r.ns===+pin.ns+1&&r.q===pin.data&&
          +r.bad===Number(pin.op==='R'&&(pin.data!=='a5'||+pin.ns>25)))
        q=r.q
        errors+=+r.bad
        if(pin.op==='R')checkedRead=true
        pin=null
        break
      default:ensure(false)
    }
  }
  const read=pins.find(p=>p.op==='R')
  if(at===Infinity){
    const result=run.tail[1]
    ensure(!pending.length&&!grant&&!pin&&!owner&&pins.length===+result.beats&&read?.data===result.data&&
      errors===+result.errors&&pins.filter(p=>p.op==='R').length===1)
  }
  return {pending,pins,owner,linked,q,grant,pin,read,errors,checkedRead}
}
const describe=r=>({
  BEGIN:'复位后 q=00',WAIT:r.who+' 申请 '+r.kind,HAVE:r.who+' 持锁',RELEASE:r.who+' 解锁',
  REQ:op(r)+'请求'+(r.blocked==='1'?'，当前受阻':''),GRANT:op(r)+'获准',IDLE:'本次取件为空',
  PIN:op(r)+' '+r.data?.toUpperCase(),CHECK:'沿后检查'+(+r.bad?'失败':'通过'),
  PARENT:r.linked==='1'?'C 的父序列是 A':'C 没有父序列',LIMIT:'到此已读 '+r.reads+' 笔',
  RESULT:r.end_ns+' ns 结束，失败 '+r.errors+' 笔',ERROR:'报出 LOCK_CHECK'
})[r.tag]
function panel(run,j,step,esc){
  const v=snapshot(run,step.at),col=step.rows[j],end=+run.tail[1].end_ns
  const notes=col.map(describe).filter(Boolean).join(' · ')||(step.at>end?'本组已在 '+end+' ns 收尾':'此刻无新增记录')
  const queue=v.pending.map(r=>{
    const ok=choose([r],v.owner,v.linked)
    return '<i data-ok="'+!!ok+'">'+op(r)+(ok?'':' 受阻')+'</i>'
  }).join('')||'—'
  const stamp=v.read?v.read.data.toUpperCase()+' · '+v.read.ns+' ns':'—'
  const verdict=!v.checkedRead?'待检查':v.errors?(v.read.data==='a5'?'数据正确，超时':'数据不同且超时'):'按时读到 A5'
  const slots=[15,25,35].map(ns=>{
    const p=v.pins.find(x=>+x.ns===ns)
    const value=p?op(p)+' '+p.data.toUpperCase():step.at<ns?'—':ns>end?'已结束':'无访问'
    return '<div data-op="'+(p?.op||'')+'"><small>'+ns+' ns</small><b>'+value+'</b></div>'
  }).join('')
  return `<section class="lckBox" data-errors="${v.errors}">
    <div class="lckHead"><b>${j?'故障组':'正常组'}</b><span>${verdict}</span></div>
    <div class="lckState"><span>持锁 <b>${v.owner||'—'}</b></span><span>获准未采样 <b>${v.grant?op(v.grant):'—'}</b></span></div>
    <div class="lckQueue">待获准　${queue}</div>
    <div class="lckPins">${slots}</div>
    <div class="lckState"><span>已核对 q <b>${v.q.toUpperCase()}</b></span><span>读回 <b>${stamp}</b></span></div>
    <p>${esc(notes)}</p></section>`
}
const labels={6:'起步',8:'申请',10:'取件',11:'申请',12:'申请',15:'采样',16:'核对',17:'锁关系',18:'申请',20:'取件',25:'采样',26:'核对',27:'解锁',28:'释放',30:'取件',35:'采样',36:'核对'}
function guide(ex,at){
  const p=plan[ex.id]
  if(!at)return '先选时间点，或用下一步逐项看。两组的要求相同，最晚在 25 ns 读到 A5。'
  if(at===Infinity)return p[2]
  if(at===20)return p[1]
  if(at===25)return '这是读的最后期限。若该组还没有读，继续查 30 ns 能否取到请求，再区分数据与超时。'
  if(at===12)return '此时 A 的写已获准，尚未到达采样沿。锁主人和已获准者可以不同。'
  if(at===17)return ex.id==='lck-pair'?'故障组第一笔写完成就释放了锁。正常组还在保护随后的读。':'C 在两组都不持锁。查 linked 和 blocked，分清没有持锁与不能获准。'
  if(at===28)return '独立分支在 28 ns 记录读数并解锁，避免因读请求被挡住而互相等待。'
  if(at%10===5)return '上升沿采样。写数据在本次时刻更新，已核对 q 仍保留原值，下一步才取得沿后检查。'
  if(at%10===6&&at!==6)return '采样后等 1 ns 检查寄存器。读数据与时限同时不符只记一笔失败。'
  if(at%10===0)return '下降沿尝试取一笔，按当时的锁和父子关系选择最早符合条件的请求。'
  if(at===27)return '驱动器在采样沿后 2 ns 调用 item_done。正常组读完成，允许后续请求参与仲裁。'
  return '请求时刻的 blocked 是一次查询。后续获准与否取决于仲裁时刻的锁状态。'
}
function mount(host,ex,runs,fixture,{ic,esc,lines,modal}){
  const times=[0,...new Set(runs.flatMap(r=>r.records.map(t=>+t.ns))),Infinity].sort((a,b)=>a-b)
  const steps=times.map(at=>({at,rows:runs.map(r=>at===Infinity?r.tail:r.records.filter(e=>+e.ns===at))}))
  const diff=steps.findIndex(s=>s.rows[0].map(r=>r.raw.replace('fault=0','')).join()!==s.rows[1].map(r=>r.raw.replace('fault=1','')).join())
  const grant=times.indexOf(20),read=times.indexOf(25),last=steps.length-1
  ensure(diff>0&&diff<grant&&grant<read)
  runs.forEach(r=>snapshot(r,Infinity))
  const q=sel=>host.querySelector(sel)
  let step=0
  host.innerHTML=`<div class="lckTitle"><h3>${ic('Workflow',18)}谁能拿到下一拍</h3><button class="more" id="lckFixture">${ic('FileCode',15)}共用测试台</button></div>
    <p>${plan[ex.id][0]}</p>
    <div class="lckSteps" role="group" aria-label="按仿真时刻回放">${times.map((at,k)=>'<button data-lck-step="'+k+'">'+(k===0?'起点':k===last?'结论':at+' ns')+'<small>'+(labels[at]||(k?'汇总':'准备'))+'</small></button>').join('')}</div>
    <div class="lckNav"><button id="lckPrev" aria-label="上一步" class="sub">${ic('ChevronLeft',16)}</button>
      <b id="lckStamp"></b><button id="lckNext" class="sub" aria-label="下一步">${ic('ChevronRight',16)}</button>
      <button id="lckDiff" class="sub">首处分歧</button><button id="lckGrant" class="sub">关键仲裁</button>
      <button id="lckRead" class="sub">读期限</button><button id="lckResult" class="sub">最终检查</button></div>
    <div class="lckStreams"></div>
    <small>待获准的请求按申请顺序排列，受阻状态由当前锁关系推算。每组三个时间格分别记录在上升沿实际接受的访问。</small>
    <p id="lckNote" role="status"></p>
    <details id="lckCalc"><summary>试排 20 ns 的仲裁顺序</summary><div></div></details>
    <details id="lckRaw"><summary>核对这一步的原始日志</summary><div></div></details>
    <small>XSim 2023.2 · UVM 1.2　十六进制数据。每个时间点按日志顺序读取，最后一页并列各组实际收尾时刻。</small>`
  function trial(owner){
    for(const btn of host.querySelectorAll('[data-lck-owner]'))btn.setAttribute('aria-pressed',String(btn.dataset.lckOwner===owner))
    q('#lckAnswer').innerHTML=runs.map((run,j)=>{
      const v=snapshot(run,19)
      const candidate=choose(v.pending,owner,v.linked)
      return '<div><b>'+(j?'故障':'正常')+'组</b>　'+v.pending.map(op).join(' → ')+(v.linked?'（C 是 A 的子序列）':'')+'<br>试算获准　<strong>'+(candidate?op(candidate):'空拍')+'</strong></div>'
    }).join('')
  }
  function render(){
    const s=steps[step]
    host.dataset.step=String(step)
    host.dataset.at=String(s.at)
    for(const [key,k] of Object.entries({change:diff,grant,read,report:last}))host.dataset[key]=String(step===k)
    for(const btn of host.querySelectorAll('[data-lck-step]'))btn.setAttribute('aria-pressed',String(+btn.dataset.lckStep===step))
    q('#lckPrev').disabled=step===0
    q('#lckNext').disabled=step===last
    q('#lckStamp').textContent=(step+1)+' / '+steps.length+' · '+(step===last?'汇总':step?s.at+' ns':'起点')
    q('.lckStreams').innerHTML=runs.map((r,j)=>panel(r,j,s,esc)).join('')
    q('#lckNote').textContent=guide(ex,s.at)
    q('#lckCalc>div').innerHTML=step<grant?'<p>先选关键仲裁，取得两组在 20 ns 取件前的请求。</p>':`<p>固定取件前的请求顺序和亲属关系，只假设持锁者不同。推演不改变原始记录，也不保证每种假设都能在原程序中发生。</p>
      <div class="lckOwners">${['','A','B','C'].map(w=>'<button data-lck-owner="'+w+'">'+(w?w+' 持锁':'无锁')+'</button>').join('')}</div>
      <div id="lckAnswer" role="status"></div>`
    if(step>=grant)trial('')
    q('#lckRaw>div').innerHTML=s.rows.map((rows,j)=>`<div><b>${j?'故障组':'正常组'}</b>${rows.map(r=>'<code>'+r.line+'　'+esc(r.raw)+'</code>').join('')||'<small>此步无新增记录</small>'}</div>`).join('')
  }
  host.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b||b.disabled)return
    if(b.hasAttribute('data-lck-owner')){trial(b.dataset.lckOwner);return}
    if(b.id==='lckFixture'){
      const t=steps[step].at
      const [a,z]=t===Infinity?[157,163]:!t||t===6?[139,153]:t%10===0?[69,81]:[5,6].includes(t%10)?[88,107]:[34,55]
      modal('<h2>fixture.sv · 共用测试台</h2><p>第 34–55 行申请锁与发送序列项，第 69–81 行驱动，第 88–107 行沿上采样和核对。第 141–150 行安排启动次序。</p><div class="codebody full">'+lines(fixture,a,z,true)+'</div>',true)
      const lit=document.querySelector('#dialog .lit')
      if(lit)document.querySelector('#dialog .codebody').scrollTop=lit.offsetTop-55
      return
    }
    const i={lckPrev:step-1,lckNext:step+1,lckDiff:diff,lckGrant:grant,lckRead:read,lckResult:last}[b.id]??Number(b.dataset.lckStep)
    if(Number.isInteger(i)&&i>=0&&i<=last){step=i;render()}
  })
  render()
  host.dataset.state='ready'
}
export function lockWidget(ex,env){
  const token=++serial
  requestAnimationFrame(async()=>{
    const host=document.querySelector('#lockLab[data-lck-token="'+token+'"]')
    if(!host)return
    try{
      const raw=await Promise.all([ex.logKey,ex.faultLogKey,ex.fixtureKey,ex.key].map(k=>env.text(k)))
      const sums=await Promise.all(raw.map(digest))
      const runs=raw.slice(0,2).map((s,j)=>{
        ensure(sums[j]===ex.logDigests[j])
        ensure(norm(s).startsWith('SOURCE src/fixture.sv SHA256 '+sums[2]+'\n'))
        ensure(norm(s).includes('\nSOURCE '+ex.file+' SHA256 '+sums[3]+'\n'))
        return decode(s,ex,j)
      })
      if(host.isConnected)mount(host,ex,runs,raw[2],env)
    }catch{
      if(host.isConnected){
        host.dataset.state='error'
        host.innerHTML='<p role="alert">无法核对仲裁日志与测试台，请重新加载后再试。</p>'
      }
    }
  })
  return '<section id="lockLab" data-lck-token="'+token+'" data-state="loading">正在核对仲裁记录…</section>'
}
