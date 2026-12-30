let serial=0
const digests=['5e1a7cb31491ef8abe42e386c853f3e1e92f63be53b6d162229ac9e3b17e9324',
               'ad08931c5174df0a6335d1330603c827f65300674cce1c003122310502818c92']
const names={I:'无效',S:'共享',E:'独占',M:'已修改'}
const agents=[0,1,2]
const mark=(r,i)=>r.wr[2-i]==='1'?'写':r.rd[2-i]==='1'?'读':''
const action=r=>agents.filter(i=>mark(r,i)).map(i=>'C'+i+' '+mark(r,i)).join('，')||'无请求'
const bus=r=>{
  const tx=r.BusRd!=='000'?'BusRd':r.BusRdX!=='000'?'BusRdX':null
  return tx?'C'+(2-r[tx].indexOf('1'))+' 发 '+tx:'没有总线请求'
}
function check(ok){if(!ok)throw new Error('MESI evidence')}
async function read(raw,bug){
  const body=raw.replaceAll('\r\n','\n')
  const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(body))
  check([...new Uint8Array(hash)].map(b=>b.toString(16).padStart(2,'0')).join('')===digests[+bug])
  const lines=body.split('\n'),frames=[],waves=[],edges=new Map()
  const parse=s=>Object.fromEntries(s.split(' ').slice(1).map(pair=>pair.split('=')))
  for(const [i,line] of lines.entries()){
    if(line.startsWith('EDGE ')){
      const row=parse(line)
      if(!edges.has(row.state))edges.set(row.state,[])
      edges.get(row.state).push({...row,raw:line,no:i+1})
    }
    if(line.startsWith('SMT ')){
      const row=parse(line)
      check(+row.step===waves.length)
      waves.push({...row,raw:line,no:i+1})
    }
    if(!line.startsWith('TRACE '))continue
    const row=parse(line),after=parse(lines[i+1]),n=frames.length
    check(+row.tick===n&&+after.tick===n&&lines[i+1].startsWith('AFTER '))
    if(row.rst_n==='1')check(frames.at(-1).out===row.state)
    const failed=after.state!==after.expected
    check(failed===(bug&&n===2))
    const excerpt=lines.slice(i,i+(failed?3:2)).map((s,j)=>(i+j+1)+'   '+s).join('\n')
    frames.push({...row,out:after.state,expect:after.expected,failed,excerpt})
  }
  check(frames.length===(bug?3:14)&&waves.length===5&&edges.size===(bug?0:11))
  if(!bug){
    const all=[...edges.values()].flat()
    check(all.length===141&&all.every(v=>edges.has(v.next))&&
      new Set(all.map(v=>v.state+v.rd+v.wr)).size===141)
    for(const v of frames)if(v.rst_n==='1'){
      const hit=edges.get(v.state).find(e=>e.rd===v.rd&&e.wr===v.wr)
      check(hit.next===v.out&&hit.BusRd===v.BusRd&&hit.BusRdX===v.BusRdX)
    }
  }else check(waves[3].state==='IMS'&&frames[2].out==='IMS')
  return {frames,edges,waves}
}
function map(root,edges){
  const get=id=>root.querySelector('#mesi'+id)
  const state=get('State'),input=get('Input')
  const history=[]
  state.innerHTML=[...edges.keys()].map(s=>`<option>${s}</option>`).join('')
  function render(){
    const row=edges.get(state.value).find(r=>r.rd+r.wr===input.value)
    get('Edge').innerHTML=`<b>${row.state} → ${row.next}</b><span>${bus(row)}</span>`
    get('RawEdge').textContent=row.no+'   '+row.raw
    get('Undo').disabled=!history.length
    get('Trail').textContent=(history.length>5?'… → ':'')+[...history.slice(-5).map(h=>h.state),row.state].join(' → ')
    get('Step').disabled=row.state===row.next
  }
  function load(s,wanted){
    state.value=s
    const opts=edges.get(s)
    input.innerHTML=opts.map(r=>`<option value="${r.rd+r.wr}">${action(r)}</option>`).join('')
    const first=opts.find(r=>r.next!==s&&r.wr==='000')||opts.find(r=>r.next!==s)||opts[0]
    input.value=wanted||first.rd+first.wr
    render()
  }
  get('Step').onclick=()=>{
    const row=edges.get(state.value).find(r=>r.rd+r.wr===input.value)
    history.push(row)
    load(row.next)
  }
  get('Undo').onclick=()=>{const r=history.pop();if(r)load(r.state,r.rd+r.wr)}
  get('Restart').onclick=()=>{history.length=0;load('III','001000')}
  state.onchange=()=>{history.length=0;load(state.value)}
  input.onchange=render
  load('III','001000')
}
function explain(t,bug){
  if(bug&&t===2)return 'C1 没有从 M 降到 S。实际 IMS 只有一个 M，却让 C1 的独占权限与 C2 的共享副本同时存在。'
  return [
   '先复位。三份缓存都没有有效副本，状态为 III。点右箭头，看看 C1 写入以后谁获得写权限。',
   'C1 要写入一条尚未持有的行。它发出 BusRdX，取得独占写权限并进入 M。',
   'C1 和 C2 同时读。C1 命中，只有 C2 需要发 BusRd。原持有者 C1 必须降为 S，沿后得到 ISS。',
   'C1 要重新写入共享行。BusRdX 让 C2 的副本失效，C1 独自进入 M。',
   'C0 读缺失，C1 交出写权限，两份副本共享。',
   'C2 加入共享。此时三份缓存都是 S，还没有任何一份可以单独写。',
   '三路读都命中。此时不需要总线事务，三份副本继续共享。',
   'C2 想写共享行。C0 和 C1 同时失效，只有 C2 变成 M。',
   'C0 发出读请求，C2 降级。C1 仍无有效副本。',
   'C0 发出 BusRdX，C2 的共享副本失效。',
   '异步复位在上升沿前已经生效，沿前和沿后都是 III。',
   'C0 读缺失，另外两份都无效，因此它拿到 E，独占但尚未修改。',
   'C0 已经独占，只需把 E 升为 M。总线上没有请求，这是一次静默升级。',
   '没有新请求，C0 保持已修改的独占副本。'
  ][t]
}
function mount(root,data,{ic,esc}){
  const get=id=>root.querySelector('#mesi'+id)
  const files=data.map(d=>d.frames)
  const chip=s=>`<span class="msChip ms${s}">${s}</span>`
  const proof=data[1].waves
  root.innerHTML=`<h3>这一拍谁有写权限</h3>
    <div class="msLegend">${Object.entries(names).map(([k,v])=>`<span>${chip(k)} ${v}</span>`).join('')}</div>
    <div class="msButtons"><button id="mesiNormal">正常</button><button id="mesiFault">注错</button>
      <button id="mesiDiff">首次偏差</button><button id="mesiFail">形式反例</button>
      <button id="mesiShared">三路共享</button><button id="mesiUpgrade">静默升级</button></div>
    <div class="msNav"><button id="mesiPrev" aria-label="上一拍">${ic('ChevronLeft',16)}</button>
       <strong id="mesiNow"></strong><button id="mesiNext" aria-label="下一拍">${ic('ChevronRight',16)}</button></div>
    <input type="range" id="mesiRange" min="0" max="13" step="1" aria-label="MESI 仿真拍号">
    <div id="mesiFrame" aria-live="polite"></div>
    <p id="mesiHalt" hidden>NEXT_STATE · 仿真在第 2 拍沿后停止。</p>
    <details id="mesiProof"><summary>对照求解器的反例</summary>
      <p>以下只看故障版。对照请求和状态，不要直接把形式步号当成仿真拍号。</p>
      <ol id="mesiProofRows">${proof.map((v,i)=>`<li class="${i===3?'msDanger':''}">
        <b>步 ${i} · ${v.state}</b><span>${['初始复位','C1 写入','C1 和 C2 同时读','出现非法状态 IMS','工具报告 P2 与 P8 失败，此时波形已复位'][i]}</span></li>`).join('')}</ol>
      <p>第 3 步 C1 仍独占，C2 却已共享。P2 要求独占时其他副本全无效。P8 要求远端读后原独占者降为 S。第 4 步的报错对应此前采样的状态。</p>
      <details><summary>展开反例的五行记录</summary><pre id="mesiProofRaw"></pre></details>
    </details>
    <details id="mesiMap"><summary>换一个起点和请求 · 141 条实测转移</summary>
      <p>选择起点后先想一想结果，再切换输入。每项取自独立仿真，菜单只列符合当前状态和输入假设的组合。</p>
      <div class="msSelect"><label>起点<select id="mesiState"></select></label>
        <label>这一拍的输入<select id="mesiInput"></select></label></div>
      <div id="mesiEdge" aria-live="polite"></div>
      <div class="msButtons"><button id="mesiStep">用结果继续</button><button id="mesiUndo">退一步</button><button id="mesiRestart">从 III 重新开始</button></div>
      <p>已走路径 <strong id="mesiTrail"></strong></p>
      <details><summary>核对这条转移</summary><pre id="mesiRawEdge"></pre></details>
    </details>
    <details><summary>展开当前拍原始记录</summary><pre id="mesiRaw"></pre>
      <p>状态从左到右为 C0、C1、C2。掩码用二进制显示，最右边一位为 C0。TRACE 在沿前观察，AFTER 在沿后观察。两份仿真用同一套输入，正常覆盖波形和故障反例则各由求解器独立生成。</p></details>`
  let t=0,bug=false
  get('ProofRaw').textContent=proof.map(v=>v.no+'   '+v.raw).join('\n')
  map(root,data[0].edges)
  function render(){
    const frames=files[+bug],last=frames.length-1
    t=Math.max(0,Math.min(t,last))
    const row=frames[t]
    root.dataset.mode=bug?'fault':'normal'
    root.dataset.tick=t
    get('Normal').setAttribute('aria-pressed',String(!bug))
    get('Fault').setAttribute('aria-pressed',String(bug))
    get('Prev').disabled=t===0
    get('Next').disabled=t===last
    get('Range').max=last
    get('Range').value=t
    get('Now').textContent=`第 ${t} 拍 · ${row.rst_n==='0'?'复位':action(row)}`
    get('Range').setAttribute('aria-valuetext',get('Now').textContent)
    get('Raw').textContent=row.excerpt
    get('Halt').hidden=!row.failed
    get('Frame').innerHTML=`<div class="msPeers">${agents.map(i=>`<div class="${row.out[i]!==row.expect[i]?'msWrong':''}">
        <b>C${i} · ${mark(row,i)||'无请求'}</b>
        <div>${chip(row.state[i])}<span>→</span>${chip(row.out[i])}</div>
        <span>${row.out[i]===row.expect[i]?names[row.out[i]]:'预期 '+row.expect[i]}</span>
      </div>`).join('')}</div>
      <div class="msBus">${bus(row)}<span>沿前 → 沿后</span></div>
      <p id="mesiExplain" class="${row.failed?'msDanger':''}">${esc(explain(t,bug))}</p>
      <div id="mesiCompare"><span>正常 <b>${files[0][t].out}</b></span>
      <span>注错 <b>${files[1][t]?.out||'无后续记录'}</b></span></div>`
  }
  const jump={Diff:[true,2],Fail:[true,2],Shared:[false,5],Upgrade:[false,12]}
  root.addEventListener('click',e=>{
    const btn=e.target.closest('button')
    if(!btn||btn.disabled)return
    const key=btn.id.slice(4)
    if(key==='Normal'||key==='Fault')bug=key==='Fault'
    else if(key==='Prev'||key==='Next')t+=key==='Next'?1:-1
    else if(Object.hasOwn(jump,key))[bug,t]=jump[key]
    else return
    render()
    get('Proof').open=key==='Fail'
  })
  get('Range').oninput=e=>{t=+e.target.value;get('Proof').open=false;render()}
  render()
  root.dataset.state='ready'
}
export function mesiWidget(project,{ic,text,esc}){
  if(project?.id!=='mesi')return ''
  const instance=++serial
  requestAnimationFrame(async()=>{
    const root=document.querySelector(`#mesiLab[data-instance="${instance}"]`)
    if(!root)return
    try{
      const f=project.files.filter(s=>s.path==='logs/mesi.fault.log')
      check(f.length===1&&f[0].key&&project.logKey)
      const datasets=await Promise.all([project.logKey,f[0].key].map(async(k,i)=>read(await text(k),!!i)))
      if(root.isConnected)mount(root,datasets,{ic,esc})
    }catch{
      root.dataset.state='error'
      root.innerHTML='<p role="alert">无法核对 MESI 的原始记录。回放已停，请核对正常与故障日志。</p>'
    }
  })
  return `<section id="mesiLab" data-state="loading" data-instance="${instance}" aria-label="缓存一致性逐拍回放">正在核对实测记录…</section>`
}
