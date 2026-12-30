// Compare matching actions, not timestamps alone. More than one callback can run at 1 ns.
let serial=0
const stages={
  'rnd-guard':{
    task:'要求只发一笔 34，另一次尝试故意指定 F2。先看第一笔，再跟踪同一个对象的下一次求解。',
    diff:6,solve:5,pin:8,
    rows:[
      ['计划','BEGIN',null,'硬约束允许 20 到 7E。先预测 34 和 F2 各自能否求解。'],
      ['首轮','TRY PRE POST RETURN',null,'先求解再申请授权。PRE 清掉自定义标记 ready，成功后的 POST 才把它设为 1。'],
      ['发送','GRANT MID DRIVE',null,'本轮求解已成功。看到 DRIVE 表明驱动器已取件，还需等待采样。'],
      ['采样','PIN DONE',null,'5 ns 采到 34。10 ns 驱动撤销 valid，通知完成后，序列才会运行 post_do。'],
      ['再试','TRY PRE',null,'对象再次进入 pre_randomize 时仍是 34。ready 已被主动清零。'],
      ['求解','SOLVER RETURN',null,'F2 超出硬范围。两组都返回 0，这次没有 POST。失败现场只供诊断，不能拿它作有效数据。'],
      ['分流','BLOCK','GRANT MID','正常组在申请授权前主动停止。故障组忽略返回值，仍拿到了第二次授权。'],
      ['驱动','','DRIVE','故障组第二次取件时 ready=0。正常组没有这次取件。'],
      ['引脚','','PIN DONE','故障组又采到一个字节。正常组在 15 ns 也观察了采样沿，没有新的 valid 数据。'],
      ['汇总','RESULT','RESULT CHECK','一次预期的求解失败可以安全地被拦住。判定时还要核对有效采样次数。']
    ]},
  'rnd-macro':{
    task:'计划发一笔 3C。两组都使用 UVM 1.2 的 uvm_do_with，沿着宏展开后的调用顺序看。',
    diff:1,solve:4,pin:7,
    rows:[
      ['计划','BEGIN',null,'硬约束只允许 20 到 7E。先想一想，宏在什么时候才知道这次能否求解。'],
      ['目标','TRY',null,'正常组的内联目标是 3C，故障组要求 F2。只有前者落在硬约束内。'],
      ['授权','GRANT',null,'这里先申请授权，取得授权并不表示求解成功。'],
      ['进入','PRE',null,'两组都进入 pre_randomize。0D 是构造时写入的初始值。'],
      ['求解','POST','SOLVER RNDFLD','一次求解失败留下两条记录。第一条来自 XSim，第二条是宏发出的 UVM 警告。宏没有单独打印返回值。'],
      ['回调','MID',null,'警告之后仍执行了 mid_do。故障组的字段值即便在允许范围内，也不能证明约束求解成功。'],
      ['驱动','DRIVE',null,'两组驱动都取到了对象。故障组没有执行 post_randomize，ready 仍为 0。'],
      ['引脚','PIN',null,'5 ns 监视器在 valid 有效时采样。比对数据与原计划的 3C，不能只看两边各有一笔。'],
      ['完成','DONE',null,'post_do 在驱动完成之后执行。它和求解成功后执行的 post_randomize 属于不同对象。'],
      ['汇总','RESULT','RESULT CHECK','两个组取件次数相同。故障组有一次未成功求解的取件，最终数据也不符合计划。']
    ]},
  'rnd-hook':{
    task:'要求发送一笔 52。把求解器完成时的字段和引脚采样值对齐，找出数据第一次变化的位置。',
    diff:5,solve:4,pin:7,
    rows:[
      ['计划','BEGIN',null,'字节按十六进制读。先预测最低位翻转对 52 有什么影响。'],
      ['目标','TRY',null,'两组都使用同一个内联目标，后续还要看谁接触了这个对象。'],
      ['授权','GRANT',null,'序列在 start_item 获得授权后执行 pre_do。此时尚未调用本次随机化。'],
      ['进入','PRE',null,'序列项执行 pre_randomize，清除上一次的标记。'],
      ['求解','POST RETURN',null,'两组都执行了 post_randomize，并且显式返回 1。此时数据相同。'],
      ['回调','MID',null,'故障组在 mid_do 中用 01 翻转数据最低位。进入时是 52，离开时已是 53。'],
      ['驱动','DRIVE',null,'驱动器拿到的是回调修改后的对象。ready 只能表明这一轮运行过 post_randomize。'],
      ['引脚','PIN',null,'两组各采到一笔，且和各自的驱动一致。首次偏差早在发送之前就出现了。'],
      ['完成','DONE',null,'驱动调用 item_done，序列随后进入 post_do。完成握手并不能证明内容正确。'],
      ['汇总','RESULT','RESULT CHECK','即使没有未求解的请求，也需要用计划值核对引脚上的实际字节。']
    ]}
}
const check=ok=>{if(!ok)throw Error('Bad stimulus evidence')}
const normal=s=>s.replace(/\r\n/g,'\n')
async function digest(s){
  const buf=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(normal(s)))
  return Array.from(new Uint8Array(buf),v=>v.toString(16).padStart(2,'0')).join('')
}
function decode(raw,ex,j){
  const events=[]
  normal(raw).split('\n').forEach((s,i)=>{
    let tag=''
    if(/^RND_\w+ /.test(s))tag=s.split(' ')[0].slice(4)
    else if(/^RESULT /.test(s))tag='RESULT'
    else if(/^WARNING: File: .*randomize failed to meet constraint\.$/.test(s))tag='SOLVER'
    else if(/^UVM_WARNING .*\[RNDFLD\]/.test(s))tag='RNDFLD'
    else if(/^UVM_ERROR .*\[RND_CHECK\]/.test(s))tag='CHECK'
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
  const byte=s=>s.toUpperCase()
  const d=byte(r.data||'')
  switch(r.tag){
    case 'BEGIN':return '计划只发 1 笔 '+byte(r.target)
    case 'TRY':return '内联约束指定 '+byte(r.want)
    case 'PRE':return 'pre_randomize 进入时为 '+d+'，清 ready'
    case 'POST':return 'post_randomize 得到 '+d+'，设 ready'
    case 'RETURN':return '返回 '+r.ok+'，'+(r.ok==='1'?'求解成功':'求解失败')+'，字段为 '+d
    case 'BLOCK':return '主动阻止，不申请授权'
    case 'SOLVER':return 'XSim 提示约束无解'
    case 'RNDFLD':return 'UVM 发出 RNDFLD 警告'
    case 'GRANT':return '已获授权，进入 pre_do'
    case 'MID':return 'mid_do　'+byte(r.before)+' → '+byte(r.after)
    case 'DRIVE':return '取件并驱动 '+d+'，ready='+r.ready
    case 'PIN':return '有效采样 '+d
    case 'DONE':return '驱动完成，进入 post_do'
    case 'RESULT':return '取件 '+r.taken+' 笔，其中未成功求解 '+r.invalid+' 笔'
    case 'CHECK':return '检查器报错 RND_CHECK'
    default:throw Error('Unexpected stimulus event')
  }
}
function mount(host,ex,logs,fixture,{ic,esc,modal,lines}){
  const plan=stages[ex.id]
  const q=s=>host.querySelector(s)
  const labels=['正常组','故障组']
  let step=0
  const nav=(id,name,alt)=>'<button id="'+id+'" class="sub" aria-label="'+alt+'">'+ic(name,15)+'</button>'
  host.innerHTML=`<div class="rndTitle"><h3>${ic('Workflow',18)}从求解到采样</h3><button id="rndFixture" class="more">${ic('FileCode',15)}共用测试台</button></div>
    <p>${plan.task}</p>
    <div class="rndSteps" role="group" aria-label="激励事件">${plan.rows.map(([label],i)=>`<button data-rnd-event="${i}">${label}</button>`).join('')}</div>
    <div class="rndNav">${nav('rndPrev','ChevronLeft','上一步')}<b id="rndStamp"></b>${nav('rndNext','ChevronRight','下一步')}
      <button id="rndSolve" class="sub">求解结果</button><button id="rndDiff" class="sub">首处分歧</button><button id="rndPin" class="sub">对照采样</button></div>
    <div class="rndStreams"></div>
    <p id="rndNote" role="status"></p>
    <details id="rndRaw"><summary>对照这一步的原始日志</summary><div></div></details>
    <small>XSim 2023.2 · UVM 1.2　字节用十六进制。ready 是自定义标记，监视器只在上升沿采样有效数据。</small>`
  function render(){
    const here=logs.map(groups=>groups[step])
    const rows=here.flat()
    host.dataset.step=String(step)
    host.dataset.change=String(step===plan.diff)
    host.dataset.pinDelta=String(step===plan.pin)
    host.dataset.solve=String(step===plan.solve)
    for(const b of host.querySelectorAll('[data-rnd-event]'))b.setAttribute('aria-pressed',String(+b.dataset.rndEvent===step))
    q('#rndPrev').disabled=step===0
    q('#rndNext').disabled=step===plan.rows.length-1
    q('#rndStamp').textContent=(step+1)+' / '+plan.rows.length+' · '+plan.rows[step][0]
    const missing=step===plan.pin?'未新增有效采样':'未再次驱动'
    q('.rndStreams').innerHTML=here.map((group,j)=>{
      const pins=logs[j].slice(0,step+1).flat().filter(r=>r.tag==='PIN')
      const changed=j===1&&step!==0&&group.map(r=>r.raw).join()!==here[0].map(r=>r.raw).join()
      return `<div class="rndBox" data-changed="${changed}" data-count="${pins.length}">
        <div class="rndHead"><b>${labels[j]}</b><small>${group.map(r=>r.tag).join(' · ')||'无新增事件'}</small></div>
        <div class="rndEvents">${group.length?group.map(r=>`<div data-tag="${r.tag}"><small>${(r.ns??r.end_ns)??'·'}${r.ns||r.end_ns?' ns':''}</small><span>${esc(explain(r))}</span></div>`).join(''):esc(missing)}</div>
        <div class="rndPins"><b>采样</b>${pins.map(r=>`<span class="${group.includes(r)?'rndNew':''}">${esc(r.data.toUpperCase())} <i>${esc(r.ns)} ns</i></span>`).join('')||'<small>暂无</small>'}</div></div>`
    }).join('')
    q('#rndNote').textContent=plan.rows[step][3]
    q('#rndRaw>div').innerHTML=here.map((group,j)=>`<div><b>${labels[j]}</b>${group.map(r=>`<code>${r.line}　${esc(r.raw)}</code>`).join('')||`<p>${missing}</p>`}</div>`).join('')
  }
  host.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b||b.disabled)return
    if(b.id==='rndFixture'){
      const tags=logs.flatMap(groups=>groups[step].map(r=>r.tag))
      const [,a,z]=[['RESULT',141,149],['PIN',92,101],['DRIVE',69,81],['MID',48,52],['DONE',54,56],['POST',26,34],['PRE',26,34],['GRANT',44,46]].find(([tag])=>tags.includes(tag))||['',15,34]
      modal('<h2>fixture.sv · 共用测试台</h2><p>第 15–35 行定义随机字段与回调，第 63–82 行驱动，第 85–103 行采样。具体序列和重写的 mid_do 见题目源码。</p><div class="codebody full">'+lines(fixture,a,z,true)+'</div>',true)
      const lit=document.querySelector('#dialog .lit')
      if(lit)document.querySelector('#dialog .codebody').scrollTop=lit.offsetTop-55
      return
    }
    const to={rndPrev:step-1,rndNext:step+1,rndSolve:plan.solve,rndDiff:plan.diff,rndPin:plan.pin}[b.id]??Number(b.dataset.rndEvent)
    if(!Number.isInteger(to)||to<0||to>=plan.rows.length)return
    step=to
    render()
  })
  render()
  host.dataset.state='ready'
}
export function randomWidget(ex,env){
  const token=++serial
  requestAnimationFrame(async()=>{
    const host=document.querySelector('#randomLab[data-rnd-token="'+token+'"]')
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
        host.innerHTML='<p role="alert">无法核对两组激励日志与测试台，请重新加载后再试。</p>'
      }
    }
  })
  return '<section id="randomLab" data-rnd-token="'+token+'" data-state="loading">正在核对激励和引脚记录…</section>'
}
