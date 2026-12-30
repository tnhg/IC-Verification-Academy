let serial=0
const digests=[
  '2756403ab3c268fa14b9ee3b9e00138ae5b5d494eb6bee32161d360d8272c376',
  'ccf34af849d8ca07da273be23cd92022a5787bed57be312dabe3159ebe0a00cc',
  'b72b1cec7e5e04f0e733e02c6215c59f90a6757540e788e28b4fa79cf73359ec'
]
function check(ok){if(!ok)throw new Error('memuvm evidence')}
async function read(raw,which){
  const body=raw.replaceAll('\r\n','\n')
  const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(body))
  check([...new Uint8Array(hash)].map(b=>b.toString(16).padStart(2,'0')).join('')===digests[which])
  const lines=body.split('\n'),rows=[]
  if(which===2){
    lines.forEach((line,i)=>{
      if(/^UVM_ERROR \//.test(line))rows.push((i+1)+'   '+line)
    })
    check(rows.length===2&&rows[0].includes('2785001: uvm_test_top.env.sb [RDATA]')&&
      rows[1].includes('2795001: uvm_test_top.env.sb [HOLD]'))
    return rows.join('\n')
  }
  for(const [i,line] of lines.entries()){
    if(!line.startsWith('TRACE '))continue
    const r=Object.fromEntries(line.split(' ').slice(1).map(x=>x.split('=')))
    const t=rows.length
    check(+r.tick===t&&+r.ps===t*10000+5001&&r.valid===r.exp_valid)
    check((r.data!==r.exp_data)===!!(which&&t>=9)&&(r.cell0!==r.model0)===!!(which&&t>=7))
    const n=which&&t===10?4:which&&t===9?2:1
    r.excerpt=lines.slice(i,i+n).map((s,j)=>(i+j+1)+'   '+s).join('\n')
    rows.push(r)
  }
  check(rows.length===(which?11:12))
  return rows
}

const hex=x=>x==='xx'?'XX':x.toUpperCase()
const action=r=>r.rst_n==='0'?(r.req==='1'?'复位中尝试写':'同步复位'):
  r.req==='0'?'空闲':(r.we==='0'?'读地址 ':'写地址 ')+hex(r.addr)
const notes=[
  '同步复位清零读输出。地址 0 还没写过，XX 表示内容未知。',
  '写入地址 0。模型记下 58，读有效位仍为 0。',
  '写使能仍为 1，但 req 已撤销。这一拍没有写入。',
  '上升沿受理读，1 ps 后采样。读数 58，与上次写入一致。',
  '写入的是地址 F。读有效位降为 0，读数仍保持上一次的 58。',
  '读回地址 F 的 C3。地址 0 的内容保持不变。',
  '第二次复位，读输出清零。下一拍试着写入旧值的逐位反码。',
  '复位优先。写请求被忽略，地址 0 依然保存 58。',
  '已解除复位，但没有读请求。读数仍为 00。',
  '地址 0 第一次在复位后读回。58 证实旧数据保住了。',
  '空闲时读有效位为 0，读数仍须保持上次的 58。',
  '正常版读回另一端地址 F 的 C3。注错仿真已结束，没有这一拍。'
]
function explain(t,bug,internal){
  if(!internal&&(t===7||t===8))return '两项读输出都为 0。仅看接口，还无法确认地址 0 中的数据是否保留。'
  if(bug&&t>=7)return [
    '首次内部偏差。复位中误写 A7，模型仍是 58。两项读输出暂时都为 0。',
    '请求已撤销。错误值仍在存储单元里，接口上暂时看不见。',
    'RDATA · 第一次读错。有效读回 A7，模型期望 58。上一拍还无法从读输出看出差异。',
    'HOLD · 实测仍为 A7，模型要求保持 58。这是同一个错误延续了两拍。'
  ][t-7]
  return notes[t]
}

function mount(root,files,{ic,esc}){
  const get=id=>root.querySelector('#memuvm'+id)
  root.innerHTML=`<h3>复位会清掉哪些数据</h3>
    <p>这里回放 Icarus 独立短测，上升沿后 1 ps 采样，地址和数据用十六进制。下方 UVM 种子 1 的报告单独计时。</p>
    <div class="muButtons">
      <button id="memuvmNormal">正常</button><button id="memuvmFault">注错</button>
      <button id="memuvmRead">读地址 0</button><button id="memuvmDiff">首次偏差</button>
      <button id="memuvmFail">首次读错</button><button id="memuvmHold">保持报错</button>
    </div>
    <div class="muNav"><button id="memuvmPrev" aria-label="上一拍">${ic('ChevronLeft',16)}</button>
      <strong id="memuvmNow"></strong><button id="memuvmNext" aria-label="下一拍">${ic('ChevronRight',16)}</button></div>
    <input type="range" id="memuvmRange" min="0" max="11" step="1" aria-label="RAM 独立探针拍号">
    <div id="memuvmPins"></div>
    <div class="muTap"><span id="memuvmTime"></span><label><input type="checkbox" id="memuvmTap" checked>显示内部单元</label></div>
    <div id="memuvmFrame" aria-live="polite"></div>
    <p id="memuvmHalt" hidden>仿真在第 10 拍停止。两次检查都已检出错误。</p>
    <details id="memuvmPractice"><summary>试一试 · 这拍该计入 checked_ops 吗</summary>
      <p>把 UVM 记分板的计数规则用在这段短测上。</p>
      <div class="muButtons"><button id="memuvmAdd">加 1 笔</button><button id="memuvmSkip">不计入</button></div>
      <p id="memuvmResult" role="status"></p>
    </details>
    <details id="memuvmReport"><summary>对照 UVM 种子 1 的两次报错</summary>
      <p>原 UVM 是另一场仿真。下面两条记录相隔 10000 ps，也就是一个时钟周期。先读错，下一拍仍与期望值不符。</p>
      <pre id="memuvmErrors"></pre>
    </details>
    <details><summary>查看当前拍的独立仿真原文</summary><pre id="memuvmRaw"></pre></details>`
  get('Errors').textContent=files[2]
  let t=0,bug=false
  function render(){
    const last=files[+bug].length-1
    t=Math.min(t,last)
    const r=files[+bug][t],internal=get('Tap').checked
    root.dataset.mode=bug?'fault':'normal'
    root.dataset.tick=t
    get('Normal').setAttribute('aria-pressed',!bug)
    get('Fault').setAttribute('aria-pressed',bug)
    get('Prev').disabled=t===0
    get('Next').disabled=t===last
    get('Range').max=last
    get('Range').value=t
    get('Now').textContent=`第 ${t} 拍 · ${action(r)}`
    get('Range').setAttribute('aria-valuetext',get('Now').textContent)
    get('Time').textContent=r.ps+' ps'
    get('Pins').innerHTML=['rst_n','req','we','addr','wdata'].map(k=>
      `<span>${k}<b>${hex(r[k])}</b></span>`).join('')
    const rows=[['读有效','valid','exp_valid'],['读输出','data','exp_data']]
    if(internal)rows.push(['单元 0','cell0','model0'])
    const failed=rows.some(([,a,b])=>r[a]!==r[b])
    get('Frame').innerHTML=`<table aria-label="即时响应与参考值"><thead><tr><th>观察点</th><th>模型</th><th>${bug?'注错':'正常'}实测</th></tr></thead>
      <tbody>${rows.map(([label,key,want])=>`<tr class="${r[key]!==r[want]?'muWrong':''}">
        <th scope="row">${label}</th><td>${hex(r[want])}</td><td id="memuvm-${key}">${hex(r[key])}</td></tr>`).join('')}</tbody></table>
      <p id="memuvmExplain" class="${failed?'muWrong':''}">${esc(explain(t,bug,internal))}</p>`
    get('Halt').hidden=!(bug&&t===10)
    get('Raw').textContent=r.excerpt
    get('Result').textContent='先选择本拍如何计数。'
  }
  const jumps={Read:[false,3],Diff:[true,7],Fail:[true,9],Hold:[true,10]}
  root.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b||b.disabled)return
    const key=b.id.slice(6)
    if(key==='Add'||key==='Skip'){
      const r=files[+bug][t],count=r.rst_n==='1'&&r.req==='1'
      const reason=count?'有效读或写都计 1 笔。':r.rst_n==='0'?'复位优先，尝试写不计入有效请求。':'req=0，空闲不计数。'
      get('Result').textContent=((key==='Add')===count?'正确。':'再看控制线。')+reason
      return
    }
    if(key==='Normal'||key==='Fault')bug=key==='Fault'
    else if(key==='Next'||key==='Prev')t+=key==='Next'?1:-1
    else if(Object.hasOwn(jumps,key)){
      ;[bug,t]=jumps[key]
      if(key==='Diff')get('Tap').checked=true
    }else return
    render()
  })
  get('Tap').onchange=render
  get('Range').oninput=e=>{t=+e.target.value;render()}
  render()
  root.dataset.state='ready'
}

export function memuvmWidget(project,{text,ic,esc}){
  if(project?.id!=='memuvm')return ''
  const instance=++serial
  requestAnimationFrame(async()=>{
    const root=document.querySelector(`#memuvmLab[data-instance="${instance}"]`)
    if(!root)return
    try{
      const keys=[project.logKey,...['memuvm.fault.log','seed-1.fault.log'].map(name=>{
        const files=project.files.filter(f=>f.path==='logs/'+name)
        check(files.length===1)
        return files[0].key
      })]
      check(keys.every(Boolean)&&new Set(keys).size===3)
      const files=await Promise.all(keys.map(async(key,i)=>read(await text(key),i)))
      if(root.isConnected)mount(root,files,{ic,esc})
    }catch{
      root.dataset.state='error'
      root.innerHTML='<p role="alert">无法核对单端口 RAM 实测记录。请检查正常、注错及 UVM 报告。</p>'
    }
  })
  return `<section id="memuvmLab" data-state="loading" data-instance="${instance}" aria-label="单端口 RAM 实测回放">正在核对实测记录…</section>`
}
