let serial=0
const refs={
  'apbsram.log':'0785ca3f47e18c2977a5346e66df90b108fd0431101a30e36fef2316b87f5b01',
  'apbsram.fault.log':'7bcece0e98dce4db6e062d1816b721aa2db58c5be5ae8236338afec9ce45c488',
  'trials.json':'cc542152f385c0489ff7db231d32825b5c38c740995c898cdecdc211445662a1',
  'mutants.json':'9fca125e49937b27802328d2b2c1694ffa12defed49b3fefc816e72e7e41298f'
}
function check(ok){if(!ok)throw Error('APB SRAM evidence')}
async function load(project,text){
  const keys=new Set()
  const [normal,fault,seeds,mutants]=await Promise.all(Object.entries(refs).map(async([name,stamp],i)=>{
    const found=project.files.filter(x=>x.path==='logs/'+name)
    check(found.length===1)
    const key=found[0].key
    check(key&&!keys.has(key)&&(i!==0||key===project.logKey))
    keys.add(key)
    const raw=(await text(key)).replaceAll('\r\n','\n')
    const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(raw))
    check(Array.from(new Uint8Array(hash),x=>x.toString(16).padStart(2,'0')).join('')===stamp)
    if(i>=2)return JSON.parse(raw)
    const rows=[]
    raw.split('\n').forEach((line,j)=>{
      if(!line.startsWith('SRAM tick='))return
      const row=Object.fromEntries(line.split(' ').slice(1).map(p=>p.split('=')))
      check(+row.tick===rows.length)
      rows.push({...row,excerpt:`${name} · L${j+1}\n${line}`})
    })
    check(rows.length===48)
    return rows
  }))
  check(seeds.length===200&&seeds.every((r,j)=>r.seed===j+1&&r.ops+r.reset_busy===r.start_ok))
  check(mutants.length===22&&mutants.every(r=>[r.directed,r.random].every(t=>t.first.startsWith('FAIL:'))))
  return {runs:[normal,fault],seeds,mutants}
}
const hints={
  0:'复位初始化了寄存器，第 9 号存储字还没写过。X 表示内容未知。试试第 2 拍的启动请求。',
  2:'数据 3 同时把 EN 和 START 写成 1。判断启动时看旧 EN，所以 start=0。总线没有报错，状态里的 ERR 已经置位。',
  4:'读 STATUS 得到 4。第 2 位 ERR 为 1。下一笔向该位写 1 可以清除它。',
  12:'这次旧 EN 已经为 1。CTRL 写入 7，启动向第 9 号字写 12345678。APB 访问已经结束，SRAM 还在忙。',
  14:'主机写入 FEEDABCD。总线访问完成，但忙时不能改 WDATA，沿后仍保持 12345678。',
  15:'控制器在这个沿提交写入。第 9 号字第一次变为已知。沿后 BUSY 已降，DONE 同时置位。',
  21:'第二次写已启动，准备把 DEADC0DE 写入同一个地址。先猜复位后能否读到它。',
  23:'复位打断第二次写。忙位和寄存器清零，内存里仍是第一次写完的值。这一次启动要计入忙时复位。',
  31:'暂存写数据改成 DEADBEEF。接下来要读内存。若写使能正确，这个值不该进入内存。',
  33:'内部开始读第 9 号字。向 CTRL 的 APB 写，触发的是 SRAM 读。两层的读写方向可以不同。',
  35:'这是向 STATUS 写 2 的建立阶段。沿后 BUSY 仍为 1，DONE 仍为 0。往后看一拍。',
  36:'APB 在写 STATUS 清 DONE，同一沿 SRAM 完成读。置位优先，沿后 DONE=1，BUSY=0，中间没有多等一拍。',
  37:'主机在准备读取 RDATA。本拍只建立地址，还不能把线上读数记作成交。',
  38:'第一次读回 12345678。把这个值和同拍的存储字分别记下来。再启动一次相同的读。',
  42:'第二次读开始，字地址仍是 9。中间没有再发起 SRAM 写操作。',
  45:'第二次内部读完成，读结果寄存器已经更新。总线空闲，主机还没有取走这个值。',
  46:'线上已有 PRDATA，当前仍是 SETUP。等到 ACCESS 且 PREADY=1 时，检查器才比较读数。',
  47:'第二次 APB 读在这一沿完成。回到第 36 拍，能解释两次读数的来源吗？'
}
const notes={
  36:'注错后，370 ns 读完成时也改写了存储字，371 ns 观察到变化。两次非阻塞赋值都取更新前的值，因此 RDATA 暂时仍对。',
  38:'读到的仍是旧值。只有检查存储字，或等下一次读，才能发现破坏。',
  45:'RDATA 现在也变成 DEADBEEF。这里刚刚完成内部读。',
  46:'总线数据已经偏离，距离正式采样还差一拍。',
  47:'480 ns 取到 DEADBEEF，期望 12345678。探针延后 1 ns 报告错值。首个内部差异比这次读完成早了 11 拍。'
}
const stats={start_ok:'接受启动',ops:'正常完成',reset_busy:'忙时复位',start_err_en:'未使能时拒绝',start_err_busy:'忙时拒绝',
  ignored_busy:'忙时忽略写',setclr_done:'完成撞上清除',pslverr:'总线错误',rdata_reads:'读 RDATA',checks:'检查次数'}
const labels={
  A:'延迟改为四拍',B:'清除优先于置位',C:'忙时仍改地址',D:'忙时仍改写数据',E:'忙时仍改方向',
  F:'未使能启动不报错',G:'忙时启动不报错',H:'启动判断使用新 EN',I:'清 ERR 误清 DONE',
  J:'器件编号改变',K:'写只读寄存器不报错',L:'越界不报错',M:'地址高位读出 1',
  N:'读返回写数据',O:'写错地址',Q:'DONE 未复位',R:'BUSY 始终读为 0',S:'读数据未复位',
  T:'高地址出现别名',V:'ERR 清不掉',W:'DONE 清不掉',X:'读操作破坏存储'
}

function mount(root,{runs,seeds,mutants},page){
  const node=name=>root.querySelector('#apbsram'+name)
  const buttons=items=>items.map(([name,label])=>`<button type="button" id="apbsram${name}">${label}</button>`).join('')
  const jumps=[
    ['Reject','启动被拒',2],['Write','首次写入',15],['Reset','忙时复位',23],
    ['First','注错首差',36],['Read1','首次读回',38],['Read2','二次读回',47]
  ]
  const timeline=`<div class="sramPanel">
    <div class="sramHead"><h3>同一个字，连读两次</h3><div class="sramRow">${buttons([['Normal','原版'],['Fault','注错 X']])}</div></div>
    <p>先看第 9 号存储字。切到注错首差，再对照两次读回。试着找出主机最早能在哪个上升沿抓到错误。</p>
    <div class="sramRow sramSteps">${buttons(jumps)}</div>
    <div class="sramHead sramScrub"><output id="apbsramTime" for="apbsramRange"></output>
      <div class="sramRow">${buttons([['Prev','上一拍'],['Next','下一拍']])}</div></div>
    <input type="range" min="0" max="47" step="1" aria-label="选择 APB 实测拍" id="apbsramRange">
    <div id="apbsramSummary"></div>
    <div class="sramValues" id="apbsramValues"></div>
    <p id="apbsramExplain" aria-live="polite"></p>
    <details><summary>对照探针原始行</summary><pre id="apbsramSample"></pre>
      <p>上升沿读取 APB 引脚、start 和 finish。延后 1 ns 再观察寄存器和内存。finish 是本次完成脉冲，done 是保留到清除的状态位。</p></details></div>`
  const maxSeed=seeds.reduce((a,b)=>a.reset_busy>=b.reset_busy?a:b)
  const counters=`<div class="sramPanel">
    <h3>被接受的启动，后来去了哪里</h3>
    <p>每个种子执行 3,000 轮激励。一次循环可以空闲、复位，也可以连发多笔访问。先挑种子 1，再看没有忙时复位的种子。</p>
    <label for="apbsramSeed">选择随机回归记录</label>
    <select id="apbsramSeed"><option value="all">200 个种子合计</option>
      ${seeds.map(r=>`<option value="${r.seed}">种子 ${r.seed}</option>`).join('')}</select>
    <div class="sramRow">${buttons([['One','种子 1'],['None','无忙时复位'],['Most','忙时复位最多'],['All','全部']])}</div>
    <output id="apbsramEquation" for="apbsramSeed"></output>
    <div id="apbsramCounts" class="sramValues"></div>
    <details><summary>为什么其他事件不加进等式</summary>
      <p>被拒的请求没启动。ignored_busy 只数忙时试图改变地址、写数据或方向的写入。setclr_done 是完成时恰逢清除，已经计在完成里。它们无法解释启动和完成的差额。</p>
      <p>本组在结束前等控制器空闲，才有这条等式。换成在中途截取日志，还要查是否有尚在进行的操作。</p></details></div>`
  const mutations=`<div class="sramPanel">
    <h3>从首条错误反查改动</h3>
    <p>每次只编译一个变体。下列 22 组各有定向和随机种子 1 的实际错值。先比较 N 和 X 的定向报告，再比较 D 和 N 的随机报告。</p>
    <label for="apbsramMutation">选择一处故意修改的行为</label>
    <select id="apbsramMutation">${mutants.map(r=>`<option value="${r.id}">${r.id[0]} · ${labels[r.id[0]]}</option>`).join('')}</select>
    <div class="sramRow">${buttons([['CaseD','D · 改写数据'],['CaseN','N · 读错来源'],['CaseX','X · 读时误写']])}</div>
    <div id="apbsramEvidence" aria-live="polite"></div>
    <details><summary>相同的错值能合并成一个缺陷吗</summary><p>先保留变体编号、改动行和随机种子。N 与 X 首次定向错误的实际值和期望值一样，时间不同。D 和 N 的随机首错连时间也相同。还需要回到改动的条件和后续数据才能判断原因。</p>
    <p>这里展示上游测试台原文。上面的逐拍回放来自单独的课堂探针，两套激励各有时间起点。变体检出只说明这些修改在所选测试下可见。</p></details></div>`
  root.innerHTML=page==='apbsram-counts'?counters+timeline+mutations:
      page==='apbsram-mutations'?mutations+timeline+counters:timeline+counters+mutations
  const press=(name,flag)=>node(name).setAttribute('aria-pressed',String(flag))
  const value=(label,v,expected=v)=>`<div data-match="${v===expected}">${label}<b>${v.toUpperCase()}</b>
    ${v===expected?'':`<small>原版 ${expected.toUpperCase()}</small>`}</div>`
  let tick=0,bug=0
  function show(t){
    tick=t
    const r=runs[bug][t],good=runs[0][t]
    Object.assign(root.dataset,{tick,mode:bug?'fault':'normal'})
    press('Normal',!bug)
    press('Fault',!!bug)
    jumps.forEach(([id,,n])=>press(id,t===n&&(id!=='First'||!!bug)))
    node('Time').textContent=`第 ${t} 拍 · ${(t+1)*10} ns`
    node('Range').value=t
    node('Prev').disabled=t===0
    node('Next').disabled=t===47
    const op=r.wr==='1'?'写':'读'
    const target=({'00':'CTRL','04':'STATUS','08':'ADDR','0c':'WDATA','10':'RDATA'})[r.addr]
    const phase={RESET:'复位',IDLE:'空闲',SETUP:'建立 · 准备'+op+target,ACCESS:'成交 · '+op+target}[r.phase]
    const evt=r.start==='1'?'启动':r.finish==='1'?'完成':r.busy==='1'?'忙碌':'空闲'
    node('Summary').innerHTML=`<div>上升沿 · APB <b>${r.phase} · ${phase}</b></div>
      <div>SRAM <b>${evt}${evt==='空闲'?'':r.mode==='1'?'写':'读'}</b> · 沿后 BUSY ${r.busy} · DONE ${r.done} · STATUS.ERR ${r.sticky_err} · APB PSLVERR ${r.err}</div>`
    node('Values').innerHTML=value('沿后 · 存储字 [9]',r.cell,good.cell)+value('沿后 · RDATA',r.rdata,good.rdata)
        +value('沿上 · PRDATA',r.prdata,good.prdata)+value('沿上 · PWDATA',r.wdata)
        +value('沿后 · WDATA',r.held)+value('沿上 · PREADY',r.ready)
    node('Explain').textContent=(hints[t]||'确认当前阶段，再看启动和完成。只有 ACCESS 且 PREADY 为 1 才记录一次 APB 访问。')+(bug&&notes[t]?' '+notes[t]:'')
    node('Sample').textContent=r.excerpt
  }

  node('Normal').onclick=()=>{bug=0;show(tick)}
  node('Fault').onclick=()=>{bug=1;show(tick)}
  node('Prev').onclick=()=>show(tick-1)
  node('Next').onclick=()=>show(tick+1)
  node('Range').oninput=e=>show(+e.target.value)
  jumps.forEach(([id,,t])=>node(id).onclick=()=>{if(id==='First')bug=1;show(t)})
  const sum=Object.fromEntries(Object.keys(stats).map(k=>[k,seeds.reduce((n,r)=>n+r[k],0)]))
  const seed=node('Seed')
  function count(v){
    seed.value=v
    const r=seed.value==='all'?sum:seeds[+seed.value-1]
    node('Equation').textContent=`启动 ${r.start_ok} = 完成 ${r.ops} + 复位中断 ${r.reset_busy}`
    node('Counts').innerHTML=Object.entries(stats).map(([k,title])=>
      `<div data-key="${k}" data-value="${r[k]}">${title}<b>${r[k]}</b><small>${k}</small></div>`).join('')
  }
  seed.onchange=()=>count(seed.value)
  for(const [id,v] of Object.entries({One:1,None:seeds.find(r=>!r.reset_busy).seed,Most:maxSeed.seed,All:'all'})){
    node(id).onclick=()=>count(v)
  }
  const mutation=node('Mutation')
  function evidence(row){
    mutation.value=row.id
    const block=(title,t)=>`<b>${title}</b><pre>${t.first}\n${t.result}</pre>`
    node('Evidence').innerHTML=`<p>${row.id}<br>rtl/${row.file} · L${row.lines.join('、L')}</p>`+
       block('定向测试',row.directed)+block('随机测试 · 种子 1',row.random)
  }
  mutation.onchange=()=>evidence(mutants[mutation.selectedIndex])
  for(const letter of 'DNX')node('Case'+letter).onclick=()=>evidence(mutants.find(r=>r.id[0]===letter))
  show(0)
  count(1)
  evidence(mutants.find(r=>r.id[0]==='X'))
  root.dataset.state='ready'
}
export function apbsramWidget(project,{text},page){
  if(project?.id!=='apbsram')return ''
  const id=++serial
  requestAnimationFrame(async()=>{
    const root=document.querySelector(`#apbsramLab[data-instance="${id}"]`)
    if(!root)return
    try{
      const data=await load(project,text)
      if(root.isConnected)mount(root,data,page)
    }catch{
      root.dataset.state='error'
      root.innerHTML='<p role="alert">APB 与 SRAM 的实测证据不完整或已改变。请核对原版、注错、种子与变体四份记录后再试。</p>'
    }
  })
  return `<section id="apbsramLab" data-instance="${id}" data-state="loading" aria-label="APB3 与 SRAM 实测工作台">正在核对四份仿真记录…</section>`
}
