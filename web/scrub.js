let serial=0
const fingerprints={
 normal:'25bc8f60fddd8ef4a3c76446128ba117ebace3235657579dd45a7769c66ed361',
 blind:'7b593508c90a46faec08a98a48795111ca5fa5c358596b15e8476dae27d7f47f',
 stale:'dff94d08e08bc2f9819a7ec232610baf03b537a5ac049ce58074d260d6cd389f',
 steal:'e7476299660c329e9d8ef2799c222a2736c938e0a368e5b52264f5a1ef7eb5cb',
 controller:'6fb18f46e514be23eebc91f75ba1dc0a4f7fa8a0934df86be84aed3bb19b4d93',
 tb:'f9e9860ac0de391a04700e752109d2821469d9405e18c2cb9c112df4e112db56',
 readme:'d2edec126b64869fd61dbb27b93d1d3591124a4fa22c551c0e6965c8302bfb22'
}
const cases={
 normal:{name:'正常',first:0,last:41},
 blind:{name:'双错盲写',first:7,illegal:8,last:9},
 stale:{name:'旧值覆盖',first:27,illegal:28,last:29},
 steal:{name:'同拍争用',first:34,illegal:34,last:35}
}
const actions={reset:'复位',host:'业务写',read:'普通读',scan:'维护读',flip:'翻转',wait:'捕获回复',slot:'业务空闲'}
const cap=s=>s[0].toUpperCase()+s.slice(1)
function check(ok){if(!ok)throw Error('scrub evidence')}
async function fetchAll(db,text){
  const names=Object.keys(fingerprints)
  const keys=names.map(n=>db[n+'Key'])
  check(keys.every(Boolean)&&new Set(keys).size===names.length)
  return Object.fromEntries(await Promise.all(names.map(async(k,i)=>{
    const body=(await text(keys[i])).replaceAll('\r\n','\n')
    const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(body))
    check(Array.from(new Uint8Array(bytes),n=>n.toString(16).padStart(2,'0')).join('')===fingerprints[k])
    return [k,body]
  })))
}
function parse(raw,k){
  const lines=raw.split('\n'),rows=[],cfg=cases[k]
  lines.forEach((line,i)=>{
    if(!line.startsWith('TRACE '))return
    const r=Object.fromEntries(line.split(' ').slice(1).map(pair=>pair.split('=')))
    const t=rows.length
    check(+r.tick===t&&+r.ns===16+t*10)
    check((lines[i+1].startsWith('ILLEGAL '))===(t===cfg.illegal))
    check((lines[i+1].startsWith('FATAL:'))===(k!=='normal'&&t===cfg.last))
    const size=t===cfg.illegal?2:t===cfg.last?4:1
    r.log=lines.slice(i,i+size).map((s,j)=>`${i+j+1}   ${s}`).join('\n')
    rows.push(r)
  })
  check(rows.length===cfg.last+1)
  return rows
}
function decode(raw){
  const trials=Object.fromEntries(Object.keys(cases).map(k=>[k,parse(raw[k],k)]))
  for(const k of ['blind','stale','steal']){
    const first=trials[k].findIndex((r,t)=>Object.keys(r).some(f=>f!=='log'&&r[f]!==trials.normal[t][f]))
    check(first===cases[k].first)
  }
  return trials
}

const notes=[
 '业务与维护共用一个写口。复位清掉控制状态，地址 3 还没有写入，内部值未知。',
 '业务把 A5A51234 写到地址 3。内部存储还包含 7 位校验。',
 '位 0 翻转。内部码字末尾从 34 变成 35。',
 '读口把数据纠正了，内部码字仍以 35 结尾。普通读不会请求维护写回。',
 '连续第二次读，仍需纠正同一位。',
 '再翻转位 1。位 0 的损坏未消除，现在同一个字有两处损坏。',
 '维护读查出双错。只能报告不可纠正，不能拿这个读数去修复。',
 '上一拍 unc=1，因此本拍不入队。试试“双错盲写”。',
 '有写入机会却没有可靠的纠正值，保持写口空闲。',
 '再次读取仍有 unc=1。错误仍能被上层识别。',
 '业务重新写好地址 3。从同一个干净数据字开始下一组。',
 '位 0 再次翻转。这次将安排真正的修复。',
 '维护读得到 A5A51234，corr=1，unc=0。下一拍才捕获回复。',
 '保存上拍的纠正值和地址 3。内部存储还没有变化。',
 '待修复项获得写口。原码字恢复为 2CA5A51234，末尾重新变成 34。',
 '再次翻转位 1。先前的位 0 已修好，这次只有一处损坏。',
 '现在 corr=1，unc=0。与第 6 拍对照，前一次真正写回改变了结果。',
 '维护读取得位 1 损坏后的纠正值。',
 '修复地址 3 的请求已经入队，等待写口。',
 '业务写地址 9，维护要写地址 3。先服务业务，异址写没有使修复值过时。',
 '下一次机会到来，地址 3 的维护请求再次尝试并完成。',
 '读取地址 3，两个错误标志都为 0。',
 '改读地址 9，返回业务写入的 11223344。内部探针仍固定观察地址 3。',
 '重写地址 3，准备演示修复在排队期间过时。',
 '翻转位 0。',
 '维护读得到旧数据 A5A51234 的纠正值。',
 '待修复项已保存。此时业务尚未写入新值。',
 '业务把同址数据更新为 87654321。已排队的旧修复必须取消。',
 '维护窗口开启，但旧值已经过时，不能再写入。',
 '读回新值 87654321。比较“旧值覆盖”中这一拍的结果。',
 '从干净数据重新开始。接下来两方会在同一拍申请写口。',
 '位 0 翻转，内部码字已经带错。',
 '维护读拿到业务原值的纠正结果。',
 '已保存纠正值，准备申请写口。',
 '同址业务写与维护写在同一拍竞争。业务优先，旧修复同时取消。',
 '刚写入的 87654321 应被读回。',
 '再试一种时机。业务写会和维护回复的捕获撞在一起。',
 '位 0 翻转。',
 '维护读拿到旧值。下一拍业务将写入新值。',
 '同址新值恰好在捕获回复时写入。旧值直接丢弃，不能入队。',
 '队列为空，窗口开启也不产生写回。',
 '读回最新业务值。全部 42 拍结束，共 15 个读样本、2 次维护写回。'
]
const errors={
 blind:{7:'双错回复竟然入队。第一次偏差已经出现，写口尚未动作。',8:'首次非法写。坏值 A5A51237 被重新编码，内部校验位从 2C 变成 2A。',9:'两边读回的数据相同，故障一侧却不再报双错。重编码掩盖了损坏。'},
 stale:{27:'业务写成功，但故障控制器没有取消同址旧修复。',28:'首次非法写。旧的 A5A51234 覆盖了业务刚写入的 87654321。',29:'错误标志都是 0，却读到了旧值。必须对照最后一次业务写。'},
 steal:{34:'首处分歧也是首次非法写。维护占用了写口，同拍的业务新值没有写入。',35:'业务新值丢失。读到 A5A51234，期望 87654321。'}
}
function values(r){
  return [
    r.pre+' → '+r.pending,
    r.add==='1'?'已入队':'未入队',
    r.write==='1'?(r.wb==='1'?'维护':'业务')+' · 地址 '+r.wa:'空闲',
    r.write==='1'?r.wd.toUpperCase():'—',
    r.raw.toUpperCase(),
    r.valid==='1'?r.data.toUpperCase():'无新结果',
    r.valid==='1'?r.corr+' / '+r.unc:'—'
  ]
}
function mount(root,raw,{esc,ic}){
  const traces=decode(raw)
  const fields=['待写前后','新增修复','实际写口','写入值','码字 [3]','本拍读回','corr / unc']
  const jumps={Accum:[6,'两错积累'],Repair:[14,'完成修复'],Retry:[19,'异址延期'],Capture:[39,'捕获冲突']}
  root.innerHTML=`<h3>维护回写 · 谁拿到了写口</h3>
    <p>上游存储器外接一个教学控制器，最多暂存一项修复。业务写必须在当拍接收。选择故障会跳到第一次偏差，切回正常可以保留拍号。</p>
    <div class="sbLine" id="scrubChoices">${Object.entries(cases).map(([k,v])=>`<button id="scrub${cap(k)}">${v.name}</button>`).join('')}</div>
    <div class="sbLine" id="scrubGoodJumps">${Object.entries(jumps).map(([k,v])=>`<button id="scrub${k}">${v[1]}</button>`).join('')}</div>
    <div class="sbLine" id="scrubBadJumps" hidden>
      <button id="scrubFirst"></button><button id="scrubIllegal"></button><button id="scrubWitness"></button>
    </div>
    <div class="sbLine sbNav">
      <button id="scrubPrev" aria-label="上一拍">${ic('ChevronLeft',16)}</button>
      <strong id="scrubNow" aria-live="polite"></strong>
      <button id="scrubNext" aria-label="下一拍">${ic('ChevronRight',16)}</button>
    </div>
    <input type="range" id="scrubRange" min="0" step="1" aria-label="维护写回拍号">
    <p id="scrubInput"></p>
    <div id="scrubTable"></div>
    <p id="scrubExpected"></p>
    <p id="scrubExplain" role="status"></p>
    <p id="scrubHalt" hidden>已保留非法写入后的首个诊断读回。仿真在此处终止。</p>
    <details id="scrubEvidence"><summary>查看本拍原始记录</summary>
      <p>pre 和 pending 分别是上升沿前后的待写状态。实际写口取自该边沿，raw 始终观察地址 3。valid=0 时，读口保留的旧值不计新结果。行首为归档行号。</p>
      <pre id="scrubRaw"></pre>
    </details>
    <details id="scrubFiles"><summary>查看控制器与测试台</summary>
      <label>资料 <select id="scrubFile"><option value="controller">controller.sv</option><option value="tb">tb.sv</option><option value="readme">README.md</option></select></label>
      <p>控制器第 34 行决定能否入队，第 35–39 行分配写口，第 53 行判断旧项是否失效。三个故障分别用 BUG=1、2、3 编译。</p>
      <pre id="scrubSource"></pre>
    </details>`
  const get=n=>root.querySelector('#scrub'+n)
  let mode='normal',t=0
  function render(){
    const cfg=cases[mode],bad=mode!=='normal'
    t=Math.max(0,Math.min(t,cfg.last))
    const r=traces[mode][t],good=traces.normal[t],current=values(r),ref=values(good)
    root.dataset.mode=mode
    root.dataset.tick=t
    for(const k of Object.keys(cases))get(cap(k)).setAttribute('aria-pressed',String(k===mode))
    get('Range').max=cfg.last
    get('Range').value=t
    get('Prev').disabled=t===0
    get('Next').disabled=t===cfg.last
    get('Now').textContent=`第 ${t} / ${cfg.last} 拍 · ${r.ns} ns`
    get('GoodJumps').hidden=bad
    get('BadJumps').hidden=!bad
    if(bad){
      get('First').textContent=`首处分歧 ${cfg.first}`
      get('Illegal').textContent=`非法写入 ${cfg.illegal}`
      get('Witness').textContent=`诊断读回 ${cfg.last}`
    }
    const input=r.op==='host'?`业务写 [${r.addr}] ← ${r.arg.toUpperCase()}`:
      r.op==='flip'?`翻转地址 3 的位 ${r.arg.endsWith('1')?0:1}`:
      (r.op==='scan'||r.op==='read')?actions[r.op]+' · 地址 '+r.addr:actions[r.op]
    get('Input').textContent=input+' · '+(r.slot==='1'?'维护窗口开放':'维护窗口关闭')
    get('Table').innerHTML=`<span>观察项</span><span>正常</span>${bad?'<span>'+cfg.name+'</span>':''}`+
      fields.map((label,i)=>`<span>${label}</span><b>${esc(ref[i])}</b>${bad?`<b class="${current[i]===ref[i]?'':'sbDiff'}">${esc(current[i])}</b>`:''}`).join('')
    get('Expected').textContent=r.valid==='1'?`参考数据 ${r.want.toUpperCase()} · corr=${r.wc} · unc=${r.wu}`:'valid=0，本拍没有新的读回。'
    get('Halt').hidden=!(bad&&t===cfg.last)
    get('Explain').textContent=errors[mode]?.[t]||notes[t]
    get('Explain').classList.toggle('sbDiff',bad&&t>=cfg.first)
    get('Raw').textContent=klog(mode,r)+(bad?'\n\n'+klog('normal',good):'')
  }
  function klog(k,r){return k+'.log\n'+r.log}
  for(const key of Object.keys(cases))get(cap(key)).onclick=()=>{
    mode=key
    if(key!=='normal')t=cases[key].first
    render()
  }
  for(const [key,[when]] of Object.entries(jumps))get(key).onclick=()=>{mode='normal';t=when;render()}
  for(const [key,where] of [['First','first'],['Illegal','illegal'],['Witness','last']]){
    get(key).onclick=()=>{if(mode!=='normal'){t=cases[mode][where];render()}}
  }
  get('Prev').onclick=()=>{t--;render()}
  get('Next').onclick=()=>{t++;render()}
  get('Range').oninput=e=>{t=+e.target.value;render()}
  function code(){
    const k=get('File').value
    get('Source').textContent=raw[k].trimEnd().split('\n').map((s,i)=>(i+1)+'   '+s).join('\n')
    get('Source').scrollTop=0
  }
  get('File').onchange=code
  code()
  render()
  root.dataset.state='ready'
}

export function scrubWidget(db,{ic,text,esc}){
  const id=++serial
  requestAnimationFrame(async()=>{
    const root=document.querySelector(`#scrubLab[data-instance="${id}"]`)
    if(!root)return
    try{
      const raw=await fetchAll(db,text)
      if(root.isConnected)mount(root,raw,{ic,esc})
    }catch{
      root.dataset.state='error'
      root.innerHTML='<p role="alert">无法核对维护回写记录或源码，已停止回放。</p>'
    }
  })
  return `<section id="scrubLab" data-instance="${id}" data-state="loading" aria-label="纠错回写与业务写冲突">正在核对四场仿真和控制器源码…</section>`
}
