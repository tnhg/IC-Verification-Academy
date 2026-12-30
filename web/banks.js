let serial=0
const hashes=[
  '8677e754d44d3c6e4e9a04dcc9a8fd9290095c987e5752a4e0c5d383cca74b6f',
  '62a054704c25d6af5938e4c862387fdf1797f4879dffebc90edd6f6ecf2a6d79',
  '4d240701cf4c5335ff360e7b55da84313df262de1ec10d63f1411d1cf39276a7'
]
function check(ok){if(!ok)throw new Error('banks evidence')}
const val=(mask,i)=>mask[3-i]==='1'
const lane=(field,i,n)=>field.slice((3-i)*n,(4-i)*n).toUpperCase()
const bytes=(field,i)=>lane(field,i,8).replace(/^0{6}/,'')
const ids=[0,1,2,3]
function clients(bits){
  return ids.filter(i=>val(bits,i)).map(i=>'C'+i).join('、')||'无人'
}
async function parse(raw,index){
  const body=raw.replaceAll('\r\n','\n')
  const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(body))
  check([...new Uint8Array(digest)].map(x=>x.toString(16).padStart(2,'0')).join('')===hashes[index])
  const lines=body.split('\n'), rows=[]
  if(index===2){
    lines.forEach((line,i)=>{
      if(/CHK_ARB: cycle|CHK_SPUR: cycle|\[SVA\] AST_ONE_OUTSTANDING/.test(line))rows.push((i+1)+'   '+line)
    })
    check(rows.length===3)
    return rows.join('\n')
  }
  let start=0,acks=0
  for(const [i,line] of lines.entries()){
    if(!line.startsWith('TRACE '))continue
    const r=Object.fromEntries(line.split(' ').slice(1).map(pair=>pair.split('=')))
    const t=rows.length,halt=!!index&&t===5
    check(+r.tick===t && (r.grant!==r.expect)===halt)
    if(!+r.rst_n){start=0;acks=0}
    r.acks=acks
    acks=(acks&~parseInt(r.rr,2))|(parseInt(r.we,2)&parseInt(r.grant,2))

    r.start=start
    r.eligible=ids.filter(c=>+r.rst_n&&val(r.valid,c)&&(!val(r.rv,c)||val(r.rr,c)))
    r.bank0=r.eligible.filter(c=>parseInt(lane(r.addr,c,2),16)%4===0)
    const winner=r.bank0.find(c=>c>=start)??r.bank0[0]
    if(winner!==undefined){check(val(r.expect,winner));start=(winner+1)%4}
    const after=lines[i+1].match(/^AFTER tick=(\d+) accepts=(\d+) conflict=(\d+) stall=(\d+)$/)
    check(halt?!after:after&&+after[1]===t)
    r.counters=after?after.slice(2):null
    r.excerpt=lines.slice(i,i+(halt?5:2)).map((l,j)=>(i+j+1)+'   '+l).join('\n')
    rows.push(r)
  }
  check(rows.length===(index?6:13))
  return rows
}

const notes=[
  '复位有效。所有响应槽清空，四个分区都从 C0 开始找。地址以字为单位，表内地址和数据均为十六进制。',
  '四个客户端分别写入分区 0 至 3，同一拍接收四笔。分区 0 刚给了 C0，下一轮从 C1 开始。',
  'C0、C1、C2 都要读地址 00。分区 0 轮到 C1，分区 3 同时给 C3。四个旧写确认也在本拍被取走。',
  '分区 0 从 C2 开始。C0 继续等，C1 已经拿到 A0，又去读另一个分区的地址 01。',
  '分区 0 从 C3 开始，绕回 C0。C0 从第 2 拍起一直举着同一笔请求，终于获准读地址 00。',
  'C0 暂不接收 A0。即使目标分区 1 空闲，C0 也没有空位存放新响应。只有 C1 能写地址 04。',
  'C1 再读地址 04，分区 0 又被使用。C0 的响应槽保存着旧值 A0，仍不能接收新请求。',
  'C1 拿到了 E4。C0 仍看见 A0，读地址 01 的请求保持不变。本拍没有新请求获准。',
  'C0 在同一拍取走 A0 并获准读地址 01。响应槽可以直接复用，本拍还看不到新读数。',
  'C0 现在取到 B1。与此同时 C3 向地址 00 写入 F0，等待下拍的写确认。',
  '复位清掉 C3 尚未交付的写确认。C2 此时尝试写 CF，未获准。复位不擦除已存入的 F0。',
  '复位已解除，C1 读地址 00。本拍获准，读数要到下一拍才有效。',
  'C1 读回 F0。第 9 拍的写已经生效，取消响应不会撤销一次已经接收的写。'
]
function mount(root,logs,{ic,esc}){
  root.innerHTML=`<h3>谁能发出下一笔请求？</h3>
    <p>4 个客户端共享 4 个单端口分区。每个客户端只有一个响应槽。这里回放独立探针，原项目 T4 单独计时。</p>
    <div class="bkLine">
      <div><button id="banksNormal">正常</button><button id="banksFault">注错</button></div>
      <div><button id="banksRace">同区竞争</button><button id="banksDiff">首处偏差</button><button id="banksReuse">同拍复用</button></div>
    </div>
    <div class="bkLine bkNav">
      <button id="banksPrev" aria-label="上一拍">${ic('ChevronLeft',16)}</button>
      <b id="banksNow" aria-live="polite"></b>
      <button id="banksNext" aria-label="下一拍">${ic('ChevronRight',16)}</button>
    </div>
    <input type="range" id="banksRange" aria-label="实测采样拍" step="1" min="0">
    <div id="banksPriority"></div>
    <table aria-label="上升沿前的请求、响应与准许">
      <thead><tr><th>端口</th><th>请求</th><th>旧响应</th><th>可参选</th><th>实测</th></tr></thead>
      <tbody id="banksPorts"></tbody>
    </table>
    <div id="banksCompare"></div>
    <div id="banksMeters"></div>
    <p id="banksExplain"></p>
    <p id="banksHalt" hidden>探针在该上升沿前检查到非法许可，立即终止。没有该拍的沿后计数和后续注错记录。</p>
    <details id="banksPractice"><summary>自己试一次 · 预测谁应获准</summary>
      <p>只选符合规格且赢得仲裁的客户端，可以多选或都不选。练习时隐藏实测结果。</p>
      <div class="bkLine"><div>${ids.map(i=>`<button id="banksPick${i}" aria-pressed="false">C${i}</button>`).join('')}</div>
      <button id="banksCheck">核对预测</button></div>
      <p id="banksResult" role="status"></p>
    </details>
    <details id="banksSource"><summary>查看该拍原始记录与位序</summary>
      <p>从高位到低位为 C3 至 C0。rr 是 resp_ready，rv 是 resp_valid。grant 为实测 req_ready，expect 为独立模型的预测。无效响应的数据已遮成零。</p><pre id="banksRaw"></pre>
    </details>
    <details id="banksReport"><summary>原工程 T4 · 为什么两次检查相差 10 ns</summary>
      <p>另一次仿真中发生问题的是 C2。pyuvm 在 60 ns 进入只读阶段，先发现即将交给下个上升沿的许可有误。70 ns 时，SVA 采到这次违规。两者对应同一问题。</p><pre id="banksErrors"></pre>
    </details>`
  const get=k=>root.querySelector('#banks'+k)
  get('Errors').textContent=logs[2]
  let t=0,bug=false,choices=0
  function conceal(hide){
    root.dataset.hide=hide?'yes':'no'
  }
  function draw(){
    const frames=logs[+bug],last=frames.length-1
    t=Math.max(0,Math.min(last,t))
    const r=frames[t],halt=r.grant!==r.expect
    root.dataset.tick=String(t)
    root.dataset.mode=bug?'fault':'normal'
    get('Normal').setAttribute('aria-pressed',String(!bug))
    get('Fault').setAttribute('aria-pressed',String(bug))
    get('Prev').disabled=t===0
    get('Next').disabled=t===last
    get('Range').max=last
    get('Range').value=t
    get('Now').textContent=`${bug?'注错':'正常'} · 第 ${t} / ${last} 拍 · ${5+t*10} ns`
    get('Priority').textContent=+r.rst_n?`分区 0 从 C${r.start} 开始轮询 · 候选 ${r.bank0.map(i=>'C'+i).join('、')||'无'}`:'复位中 · 不能发出请求'
    get('Ports').innerHTML=ids.map(i=>{
      const asked=val(r.valid,i),buf=val(r.rv,i),wait=buf&&!val(r.rr,i)
      const grant=val(r.grant,i),error=grant!==val(r.expect,i)
      const request=asked?(val(r.we,i)?'写 ':'读 ')+lane(r.addr,i,2):'—'
      const sub=asked?'分区 '+parseInt(lane(r.addr,i,2),16)%4+(val(r.we,i)?' · '+bytes(r.wdata,i):''):''
      const ack=r.acks&(1<<i)
      const data=buf?(ack?'写确认':bytes(r.rdata,i)):'—'
      const outcome=error?'误放行':grant?'获准':!asked?'—':!+r.rst_n?'复位':wait?'等空位':'等轮询'
      return `<tr><th scope="row">C${i}</th><td>${request}<small>${sub}</small></td>
        <td class="${wait?'bkHold':''}">${data}<small>${buf?wait?'暂存':'取走':''}</small></td>
        <td>${asked?r.eligible.includes(i)?'是':'否':'—'}</td>
        <td class="${error?'bkBad':grant?'bkGo':''}"><span>${outcome}</span></td></tr>`
    }).join('')
    get('Compare').innerHTML=`<span>模型 <b id="banksExpected">${esc(r.expect)}</b></span><span class="${halt?'bkBad':''}">实测 <b id="banksActual">${esc(r.grant)}</b></span><small>位序 C3 → C0</small>`
    get('Meters').textContent=r.counters?`沿后累计 · 接收 ${r.counters[0]} 笔 · 冲突 ${r.counters[1]} 拍 · 停顿 ${r.counters[2]} 拍`:''
    get('Halt').hidden=!halt
    get('Explain').className=halt?'bkBad':''
    get('Explain').textContent=halt?'首次偏差在 C0。旧响应 A0 仍在等待，故障逻辑却给读地址 01 的新请求放行。模型只允许 C1，实际还多了 C0。':notes[t]
    get('Raw').textContent=r.excerpt
    choices=0
    ids.forEach(i=>get('Pick'+i).setAttribute('aria-pressed','false'))
    get('Result').textContent='按 C0 至 C3 选择客户端，再核对预测。'
    conceal(get('Practice').open)
  }
  root.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b||b.disabled)return
    const key=b.id.slice(5)
    if(key.startsWith('Pick')){
      const i=Number(key.slice(-1))
      choices^=1<<i
      b.setAttribute('aria-pressed',String(!!(choices&(1<<i))))
      get('Result').textContent='已选 '+clients(choices.toString(2).padStart(4,'0'))
      conceal(true)
      return
    }
    if(key==='Check'){
      const r=logs[+bug][t]
      get('Result').textContent=(parseInt(r.expect,2)===choices?'正确。':'再看响应槽和轮询起点。')+'本拍应获准的客户端为'+clients(r.expect)+'。'
      conceal(false)
      return
    }
    if(key==='Next'||key==='Prev')t+=key==='Next'?1:-1
    else if(key==='Normal'||key==='Fault')bug=key==='Fault'
    else if(key==='Race'){bug=false;t=2}
    else if(key==='Diff'){bug=true;t=5}
    else if(key==='Reuse'){bug=false;t=8}
    else return
    draw()
  })
  get('Practice').ontoggle=()=>conceal(get('Practice').open)
  get('Range').oninput=e=>{t=+e.target.value;draw()}
  draw()
  root.dataset.state='ready'
}

export function banksWidget(project,{text,ic,esc}){
  if(project?.id!=='banks')return ''
  const instance=++serial
  requestAnimationFrame(async()=>{
    const root=document.querySelector(`#banksLab[data-instance="${instance}"]`)
    if(!root)return
    try{
      const keys=[project.logKey,...['banks.fault.log','T4.fault.log'].map(name=>{
        const files=project.files.filter(f=>f.path==='logs/'+name)
        check(files.length===1)
        return files[0].key
      })]
      check(keys.every(Boolean)&&new Set(keys).size===3)
      const logs=await Promise.all(keys.map(async(k,i)=>parse(await text(k),i)))
      if(root.isConnected)mount(root,logs,{ic,esc})
    }catch{
      root.dataset.state='error'
      root.innerHTML='<p role="alert">无法核对多分区存储实测记录。请检查两份探针日志与原工程的 T4 报告。</p>'
    }
  })
  return `<section id="banksLab" data-state="loading" data-instance="${instance}" aria-label="多分区存储仲裁回放">正在核对实测记录…</section>`
}
