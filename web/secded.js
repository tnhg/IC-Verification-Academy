let serial=0
const stamps=[
  '564f5bfa903611a82d9fe7a5a34f00b71c008f14e2b0bc530507593b5729efe9',
  'bfce1bf5b1c3eb8599adfc545f9e1ef0b9e7029a5b4585591008ad112add12e4',
  '5632e3963b7b7b4f489ffd9d98485ffde5b019f586df248c5f3491b1f4e5149e'
]
const positions=[3,5,6,7,9,10,11,12,13,14,15,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,33,34,35,36,37,38,1,2,4,8,16,32,0]
const labels={reset:'复位',idle:'空闲',write:'写入',flip:'翻转',read:'读取'}
function check(ok){if(!ok)throw Error('secded evidence')}
async function verified(text,i){
  const raw=text.replaceAll('\r\n','\n')
  const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(raw))
  check(Array.from(new Uint8Array(bytes),v=>v.toString(16).padStart(2,'0')).join('')===stamps[i])
  return raw
}
function decodeTrace(raw,bug){
  const lines=raw.split('\n'),events=[]
  lines.forEach((line,i)=>{
    if(!line.startsWith('TRACE '))return
    const r=Object.fromEntries(line.split(' ').slice(1).map(p=>p.split('=')))
    const bad=bug&&events.length===13
    check(+r.tick===events.length&&+r.ns===16+10*events.length&&r.data===r.want&&r.unc===r.wu&&(r.corr!==r.wc)===bad)
    r.excerpt=lines.slice(i,i+(bad?4:1)).map((s,k)=>(i+k+1)+'   '+s).join('\n')
    events.push(r)
  })
  check(events.length===(bug?14:20))
  return events
}
function decodeSweep(raw,normal){
  const rows=raw.trimEnd().split('\n'),index=new Map()
  check(rows.length===12497&&rows.shift()==='addr mask raw data valid corr unc'&&normal.includes('rows=12496 sha256='+stamps[2]))
  rows.forEach((line,i)=>{
    const [addr,mask,code,data,valid,corr,unc]=line.split(' ')
    check(parseInt(addr,16)===Math.floor(i/781)&&valid==='1')
    index.set(addr+':'+mask,{code,data,corr,unc,excerpt:(i+2)+'   '+line})
  })
  check(index.size===12496)
  return index
}
function decodeBits(raw){
  const bits=parseInt(raw,16).toString(2).padStart(39,'0').split('').reverse().map(Number)
  let syndrome=0,odd=0
  bits.forEach((on,i)=>{if(on){syndrome^=positions[i];odd^=1}})
  return {bits,syndrome,odd}
}

function mapLab(root,get,index){
  let flips=[0],addr='3'
  const keys=Array.from({length:39},(_,i)=>get('Bit'+i))
  const address=()=>Number(addr).toString(16)
  function render(){
    // A 39-bit selection does not fit in JavaScript's signed 32-bit bitwise operators.
    const mask=flips.reduce((n,k)=>n+2**k,0).toString(16).padStart(10,'0')
    const row=index.get(address()+':'+mask)
    const word=index.get(address()+':0000000000').data.toUpperCase()
    const {bits,syndrome,odd}=decodeBits(row.code)
    keys.forEach((button,i)=>{
      const selected=flips.includes(i)
      button.setAttribute('aria-pressed',String(selected))
      const kind=i<32?'数据':i<38?'分组校验':'总校验'
      const pos=positions[i]?'，逻辑位置 '+positions[i]:''
      button.setAttribute('aria-label',`${kind}位 ${i}${pos}，当前值 ${bits[i]}`)
      button.disabled=!selected&&flips.length===2
      button.querySelector('b').textContent=bits[i]
    })
    root.dataset.addr=addr
    root.dataset.mask=mask
    get('Written').textContent=word
    get('Stored').textContent=row.code.toUpperCase()
    get('Data').textContent=row.data.toUpperCase()
    get('Corr').textContent=row.corr
    get('Unc').textContent=row.unc
    get('Syndrome').textContent=`${syndrome.toString(2).padStart(6,'0')} = ${syndrome}`
    get('Odd').textContent=odd?'奇数 · 失败':'偶数 · 通过'
    const parts=flips.map(i=>positions[i]?`位 ${i} → 位置 ${positions[i]}`:'位 38 → 总校验')
    get('Selected').textContent=parts.length?parts.join('，')+(parts.length===2?'。取消一位后可重新选择。':''):'未翻转任何位。'
    const verdict=row.unc==='1'?'双错检出':row.corr==='1'?'单错纠正':'无错'
    get('Decision').textContent=verdict
    get('Decision').dataset.kind=flips.length
    const why=row.unc==='1'?
      (row.data.toUpperCase()===word?'两个校验位翻转，数据虽相同，也要按 unc=1 拒收。':'本次输出保留已损坏的数据，unc=1，使用方应拒收。'):
      row.corr==='0'?'各组检查和总奇偶检查均通过，读出的是原数据。':
      flips[0]===38?'总校验单独出错。六组都通过，仍要报告 corr=1。':
      flips[0]>=32?'只有分组校验位翻转，输出数据原本就正确，仍要报告 corr=1。':
      '检查结果指出一个数据位翻转。读口已纠正，内部存储仍带错。'
    get('Why').textContent=why
    get('Sweep').textContent='addr mask raw data valid corr unc\n'+row.excerpt
  }
  get('Address').onchange=e=>{addr=e.target.value;render()}
  const examples={Clear:[],One:[0],Two:[0,1],Overall:[38]}
  for(const [k,bits] of Object.entries(examples))get(k).onclick=()=>{flips=[...bits];render()}
  keys.forEach((button,i)=>{
    button.onclick=()=>{
      if(flips.includes(i))flips=flips.filter(k=>k!==i)
      else if(flips.length<2)flips=[...flips,i].sort((a,b)=>a-b)
      render()
    }
  })
  render()
}

const notes=[
  '复位后读口清零。此时还没写过这个地址，内部码字中的 X 表示未知。',
  '写入 A5A51234，内部额外保存七个校验位。还没有读结果。',
  '干净字首次读回，状态为 00。',
  '翻转物理位 0。内部码字末尾变为 35。下一拍才发起读取。',
  '数据被纠正到 34 结尾，corr=1。留意内部存储仍以 35 结尾。',
  '再读一次还要纠正。读口的修正没有自动写回存储。',
  '再翻转物理位 1，累计两处出错。当前 valid=0，corr 沿用旧值。',
  '两处数据位都错了。unc=1，使用方应拒收这次读回。',
  '重新写入干净字。上一拍的 unc 仍显示为 1，这拍没有新结果。',
  '单独翻转物理位 32，改变了一个分组校验位。',
  '只有分组校验位出错。数据无变化，corr 仍要置 1。',
  '重写同一个字，清除上一次翻转。',
  '只翻转物理位 38。当前 valid=0，先别用这一拍判断纠正标志。',
  '总校验单独翻转，读回值正确，corr=1 也符合预期。',
  '同一个错误仍在。连续两拍读取都需要上报。',
  '异步复位使读口清零。内部码字仍是 6CA5A51234。',
  '复位后重新读取。总校验位还带错，corr 再次置 1。',
  '写入干净字。旧的 corr 要等下一次读回才会更新。',
  '重写后的读回无错。此时 corr 和 unc 都是 0。',
  '没有提出读请求。读口保留数据，但 valid=0，不能再算一次。'
]

function timeline(root,get,traces){
  let fault=false,t=0
  function render(){
    const rows=traces[+fault],last=rows.length-1
    t=Math.min(last,Math.max(0,t))
    const r=rows[t],bad=r.corr!==r.wc
    root.dataset.mode=fault?'fault':'normal'
    root.dataset.tick=String(t)
    get('Prev').disabled=t===0
    get('Next').disabled=t===last
    get('Normal').setAttribute('aria-pressed',String(!fault))
    get('Fault').setAttribute('aria-pressed',String(fault))
    get('Range').max=last
    get('Range').value=t
    get('Now').textContent=`第 ${t} / ${last} 拍 · ${r.ns} ns`
    get('Op').textContent=labels[r.op]
    get('Tap').textContent=r.raw.toUpperCase()
    get('Valid').textContent=r.valid==='1'?'valid=1 · 有新读回':'valid=0 · 无新读回'
    get('Valid').dataset.valid=r.valid
    get('Result').textContent=r.data.toUpperCase()
    get('Actual').textContent=r.corr
    get('Actual').classList.toggle('scBad',bad)
    get('Fatal').textContent=r.unc
    get('Want').textContent=r.want.toUpperCase()
    get('Expected').textContent=r.wc
    get('WantUnc').textContent=r.wu
    get('Explain').textContent=bad?'首错出现在纠正标志。总校验位已翻转，读回 A5A51234 正确，corr 却是 0，应为 1。':notes[t]
    get('Explain').classList.toggle('scBad',bad)
    get('Halt').hidden=!bad
    get('Raw').textContent=r.excerpt
  }
  for(const [key,n] of Object.entries({Again:5,Double:7,Diff:13,Reset:16})){
    get(key).onclick=()=>{fault=key==='Diff';t=n;render()}
  }
  for(const key of ['Normal','Fault'])get(key).onclick=()=>{fault=key==='Fault';render()}
  get('Range').oninput=e=>{t=+e.target.value;render()}
  get('Next').onclick=()=>{t++;render()}
  get('Prev').onclick=()=>{t--;render()}
  render()
}

function mount(root,index,traces,{ic}){
  const buttons=(from,n)=>Array.from({length:n},(_,i)=>`<button type="button" id="secdedBit${from+i}"><small>${from+i}</small><b></b></button>`).join('')
  root.innerHTML=`<h3>实测位图 · 选择要翻转的位</h3>
    <p>每次选择都对应一次独立实测。先写入干净数据，再翻转零至两位，最后读取。小号数字是从 0 开始的物理位号，大号数字是翻转后的存储值。</p>
    <div class="scLine">
      <label>地址 <select id="secdedAddress">${Array.from({length:16},(_,i)=>`<option value="${i}"${i===3?' selected':''}>${i}</option>`).join('')}</select></label>
      <div><button id="secdedClear">清除翻转</button><button id="secdedOne">单错</button><button id="secdedTwo">双错</button><button id="secdedOverall">总校验</button></div>
    </div>
    <div class="scHeader">32 位数据 <span>写入 <b id="secdedWritten"></b></span></div>
    <div id="secdedBits" class="scGrid" role="group" aria-label="32 个数据位">${buttons(0,32)}</div>
    <div class="scHeader">6 位分组校验 <span>总校验</span></div>
    <div id="secdedChecks" class="scGrid" role="group" aria-label="分组和总校验位">${buttons(32,7)}</div>
    <p id="secdedSelected" role="status"></p>
    <div class="scPair">
      <div>内部存储 raw <b id="secdedStored"></b></div><div>读回 data <b id="secdedData"></b></div>
      <div>纠正 corr <b id="secdedCorr"></b></div><div>不可纠正 unc <b id="secdedUnc"></b></div>
    </div>
    <div class="scRead"><strong id="secdedDecision"></strong><span id="secdedWhy"></span></div>
    <details id="secdedSource" open>
      <summary>从码字算综合征</summary>
      <div class="scPair"><div>六组检查 <b id="secdedSyndrome"></b></div><div>总奇偶 <b id="secdedOdd"></b></div></div>
      <p>以上两项由页面根据实测存储值计算。六组检查从高位到低位排列，1 表示该组未通过。只有总奇偶失败且至多翻转两位时，非零综合征才指出单错的逻辑位置。</p>
      <p>下面一行来自 sweep.log。地址、掩码、存储值和输出数据均为十六进制。行首数字是日志行号。</p>
      <pre id="secdedSweep"></pre>
    </details>
    <h3>连续读回 · 标志在哪一拍失配</h3>
    <p>这是地址 3 的另一场短测。错误可以累积。每个上升沿后 1 ns 采样，先判断 valid，再比数据和两个状态位。</p>
    <div class="scLine">
      <div><button id="secdedNormal">正常</button><button id="secdedFault">注错</button></div>
      <div><button id="secdedAgain">再读一次</button><button id="secdedDouble">双错读回</button><button id="secdedDiff">首错</button><button id="secdedReset">复位后</button></div>
    </div>
    <div class="scLine scNav">
      <button id="secdedPrev" aria-label="上一拍">${ic('ChevronLeft',16)}</button>
      <strong id="secdedNow" aria-live="polite"></strong>
      <button id="secdedNext" aria-label="下一拍">${ic('ChevronRight',16)}</button>
    </div>
    <input type="range" id="secdedRange" min="0" step="1" aria-label="短测拍号">
    <div class="scLine"><span><b id="secdedOp"></b> · raw <b id="secdedTap"></b></span><span id="secdedValid"></span></div>
    <div id="secdedTable">
      <span>读口</span><span>data</span><span>corr</span><span>unc</span>
      <span>期望</span><b id="secdedWant"></b><b id="secdedExpected"></b><b id="secdedWantUnc"></b>
      <span>实测</span><b id="secdedResult"></b><b id="secdedActual"></b><b id="secdedFatal"></b>
    </div>
    <p id="secdedExplain"></p>
    <p id="secdedHalt" hidden>独立短测在 146 ns 停止。上游原测试在另一场仿真的 276 ns 报错。</p>
    <details id="secdedEvidence"><summary>查看当前拍原始记录</summary>
      <p>mask 是本拍新增的翻转掩码。raw 取自存储阵列。want、wc、wu 分别是数据、纠正位、不可纠正位的期望。</p>
      <pre id="secdedRaw"></pre>
    </details>`
  const get=key=>root.querySelector('#secded'+key)
  mapLab(root,get,index)
  timeline(root,get,traces)
  root.dataset.state='ready'
}

export function secdedWidget(project,{ic,text,esc}){
  if(project?.id!=='secded')return ''
  const id=++serial
  requestAnimationFrame(async()=>{
    const root=document.querySelector(`#secdedLab[data-instance="${id}"]`)
    if(!root)return
    try{
      const keys=[project.logKey,...['secded.fault.log','sweep.log'].map(name=>{
        const files=project.files.filter(f=>f.path==='logs/'+name)
        check(files.length===1)
        return files[0].key
      })]
      check(new Set(keys).size===3&&keys.every(Boolean))
      const [normal,fault,sweep]=await Promise.all(keys.map(async(k,i)=>verified(await text(k),i)))
      const index=decodeSweep(sweep,normal)
      const traces=[decodeTrace(normal,false),decodeTrace(fault,true)]
      if(root.isConnected)mount(root,index,traces,{ic})
    }catch{
      root.dataset.state='error'
      root.innerHTML='<p role="alert">SECDED 位图或读回记录不完整，已停止回放。请检查三份日志。</p>'
    }
  })
  return `<section id="secdedLab" data-state="loading" data-instance="${id}" aria-label="SECDED 实测位图与短测回放">正在核对 12,496 个组合与两份短测…</section>`
}
