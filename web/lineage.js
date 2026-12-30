// Two separate runs. Their only shared convention is the seven-bit key.
// Pin classroom evidence to the archived versions, normalizing CRLF only.
const hashes={
  source:'3272029de44664c85994a85769ce99b2eb2fb19d48c1b36d1eaa3b9113e11e34',
  log:'87b4d19c51a8c7d91c75bb2ccef56549bc2b2379b080d56c1db495056e962bae',
  bench:'2908a490aa2d3c39a0fbcb9269d21f345d82c481fe44d730e35fe73e34e800d8',
  rtl:'2015326e24f77e9a4a6c33887c1aa5e53d757003e918d9795746dd4ce7cfcbe1',
  apb:'8290322e08de2841f223e519a2bceb8f5b73769ceb8645c4674a7b569e3753f5'
}
const commit='d8a7f568b86a8aa46c794984ba4a63c55e11cc16'
const registers=['RELOAD','COUNT','CTRL','STATUS']
const ticks=[3,4,8,9,13,14,21,22,27,28]
const plan=[0,...Array.from({length:15},(_,i)=>17+i),32,64,81,96,113]
let seq=0
function requireEvidence(ok){
  if(!ok)throw new Error('Lineage evidence mismatch')
}
function equal(a,b){requireEvidence(JSON.stringify(a)===JSON.stringify(b))}
async function lines(name,s){
  const normalized=s.replace(/\r\n/g,'\n')
  const bytes=new TextEncoder().encode(normalized)
  const sha=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))
  requireEvidence(Array.from(sha,b=>b.toString(16).padStart(2,'0')).join('')===hashes[name])
  return normalized.split('\n')
}

async function evidence(project,text){
  const file=path=>{
    const files=project.files.filter(p=>p.path===path)
    requireEvidence(files.length===1&&files[0].key)
    return text(files[0].key)
  }
  requireEvidence(project.commit===commit&&project.logKey)
  const [response,apb,bench,rtl]=await Promise.all([
    fetch('/api/constraints/archive',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({id:'timer-mask',kind:'reference'})}),
    text(project.logKey),file('timeline.sv'),file('vendor/apbtimer/rtl/soc_top.sv')
  ])
  requireEvidence(response.ok)
  const a=await response.json()
  requireEvidence(a.id==='timer-mask'&&a.mode==='reference'&&a.seed===7&&a.size===128&&
    a.passed===true&&a.exact===true&&a.sha===hashes.source)
  const [A,S,B,T,R]=await Promise.all([
    lines('log',a.log),lines('source',a.source),lines('apb',apb),lines('bench',bench),lines('rtl',rtl)
  ])
  const bits=A.find(l=>l.startsWith('DOMAIN bits=')).slice(12).split('').reverse()
  equal(a.target,plan)
  equal(a.allowed,plan)
  equal(bits.flatMap((bit,i)=>bit==='1'?[i]:[]),plan)
  const draws=A.flatMap((l,i)=>{
    const m=l.match(/^DRAW n=(\d+) key=(\d+)$/)
    return m?[{n:+m[1],key:+m[2],line:i+1}]:[]
  })
  const keys=draws.map(d=>d.key)
  const seen=plan.filter(k=>keys.includes(k))
  const target=+A.find(l=>l.startsWith('TARGET key=')).split('=')[1]
  const unseen=plan.filter(k=>!seen.includes(k))
  const after=unseen.filter(k=>k!==target)
  equal(a.draws.map(({n,key,line})=>({n,key,line})),draws)
  equal(a.seen,seen)
  equal(a.unseen,unseen)
  equal(a.after,after)
  requireEvidence(a.supplement===target&&keys.length===16&&target===0&&seen.length===6&&after.includes(31))
  const rows=[]
  B.forEach((raw,i)=>{
    if(!raw.startsWith('TRACE tick='))return
    const v=Object.fromEntries(raw.split(' ').slice(1).map(token=>token.split('=')))
    if(v.sel!=='1')return
    const tick=+v.tick,reg=(parseInt(v.addr,16)-0x40001000)/4
    const key=reg*32+Number(v.wr)*16+parseInt(v.strb,16)
    const done=v.en==='1'&&v.ready==='1'
    const phase=v.en==='0'?'setup':done?'transfer':'wait'
    requireEvidence(v.resetn==='1'&&v.wr==='1'&&v.commit===String(+done)&&plan.includes(key))
    rows.push({tick,v,reg,key,phase,done,line:i+1})
  })
  equal(rows.map(r=>r.tick),ticks)
  equal(rows.filter(r=>r.done).map(r=>r.key),[31,81,31,113,113])
  return {keys,seen,target,after,rows,A,S,B,T,R}
}

function mount(root,d,{esc,ic,link}){
  const $=s=>root.querySelector(s), all=s=>root.querySelectorAll(s)
  const raw=(name,arr,ns)=>`<div class="lnFile"><b>${name}</b><code>${
    ns.map(n=>n+'  '+esc(arr[n-1].trim())).join('\n')}</code></div>`
  const unit=(n,s)=>`<div><b>${n}</b><small>${s}</small></div>`
  const allWrites=d.rows.filter(r=>r.done)
  const distinct=rows=>new Set(rows.map(w=>w.key)).size
  const packed=allWrites.map(w=>w.key).join('、')
  const at=ns=>ns.map(t=>`<button type="button" data-lineage-tick="${t}">第 ${t} 拍</button>`).join('')
  const labels={setup:'准备',wait:'等待',transfer:'成交'}
  const choices=Object.entries(labels).map(([id,s])=>
    `<button type="button" data-lineage-choice="${id}">${s}</button>`).join('')
  const picks=d.rows.map(r=>`<option value="${r.tick}">第 ${r.tick} 拍 · ${registers[r.reg]}</option>`).join('')
  $('#lineageBody').innerHTML=`
    <p class="lnIntro">这是两次独立仿真。甲只生成请求，乙用测试台另写的输入驱动电路。两边共用编号，次数分别统计。</p>
    <p>写 RELOAD 的全部四个字节。寄存器 00、写标志 1 和字节选通 1111 拼成 <b class="lnAtom">00 1 1111</b>，十进制编号是 <b>31</b>。</p>
    <section>
      <h4>甲 · 约束允许，随机就能抽到吗？</h4>
      <p>timer-mask 参考写法 · XSim · 种子 7</p>
      <div class="lnMeter">${unit(plan.length,'计划')+unit(plan.length,'允许')+unit(d.seen.length,'随机见过')+unit(plan.length-d.after.length,'补测后')}</div>
      <p>计划有 4 种读、15 种 RELOAD 写、2 种其他写，共 21 种。下方是 16 次随机抽到的编号。</p>
      <div class="lnKeys" aria-label="随机抽样编号">${d.keys.map((k,i)=>`<span title="第 ${i+1} 笔">${k}</span>`).join('')}</div>
      <p>随机见过 ${d.seen.length} 种，定向补了编号 ${d.target}，还有 ${d.after.length} 种未见。<b>31 合法，但这轮没抽到。</b></p>
      <label class="lnTest"><input id="lineageWhatIf" type="checkbox">试把 RELOAD 写掩码上限从 15 改成 14</label>
      <p id="lineagePlan" role="status"></p>
      <details id="lineageArchive"><summary>查随机编号和约束源码</summary>
        <p>日志中 unique 只数随机阶段。TARGET 单独记。DOMAIN 位图从右到左对应编号 0 到 127。</p>
        ${raw('timer-mask-reference.log',d.A,Array.from({length:19},(_,i)=>34+i))}
        ${raw('work.sv · 约束、抽样与补测',d.S,[8,9,10,11,28,29,33,38,40,41,46,48,52,54])}
      </details>
    </section>
    <section>
      <h4>乙 · APB 哪一拍记一次？</h4>
      <p>apbtimer · Icarus · 独立定向用例。先看第 3、4 拍，再看第 13、14 拍。选中 sel、使能 en、就绪 ready <b>同时为 1</b> 才算传输完成。</p>
      <div class="lnTicks" aria-label="两次写 RELOAD">${at([3,4,13,14])}</div>
      <div class="lnStep">
        <button type="button" id="lineagePrev" aria-label="上一条选中记录">${ic('ChevronLeft',16)}</button>
        <select id="lineageTick" aria-label="已选中定时器的第几拍">${picks}</select>
        <button type="button" id="lineageNext" aria-label="下一条选中记录">${ic('ChevronRight',16)}</button>
      </div>
      <div id="lineagePins"></div>
      <p id="lineageAsk"></p>
      <div class="lnChoices">${choices}</div>
      <div id="lineageFeedback" role="status"></div>
      <details id="lineageLog"><summary>核对这拍原始行和测试台</summary>
        <div id="lineageRaw"></div>
        <p>探针先采上升沿的总线，再过 1 ns 读取寄存器。commit 表示这笔写入被接受。SETUP 是准备阶段，只有进入 ACCESS 后 ready 仍为 0 才在等待。</p>
        ${raw('timeline.sv · 独立发起的写请求',d.T,[44,45,46,47,48,56,57,59,60,70,71,72,73])}
        ${raw('soc_top.sv · 写入条件',d.R,[23,27,28,89,90])}
      </details>
      <details id="lineageSummary"><summary>核对全部成交和覆盖格数</summary>
        <p>按同一张 21 格计划给乙的记录分类。按成交先后得到 ${packed}，共 ${allWrites.length} 笔，命中 ${distinct(allWrites)} 格。</p>
        <div class="lnList">${allWrites.map(w=>`<button type="button" data-summary-tick="${w.tick}"><span>第 ${w.tick} 拍</span><b>${registers[w.reg]}</b><span>编号 ${w.key}</span></button>`).join('')}</div>
        <p>这里统计所选探针的访问，未读取仿真器覆盖率。乙两次写中编号 31，不能据此给甲增加一笔。要补甲的缺口，请在约束练习中把 31 选作定向目标。</p>
      </details>
    </section>
    <div class="lnFoot">${link('constraints/timer-mask','去看约束练习')}${link('lesson/timer-reload','看定时器完整时序')}</div>`
  let index=0
  const whatIf=$('#lineageWhatIf')
  function preview(){
    const n=plan.filter(k=>!whatIf.checked||k!==31).length
    $('#lineagePlan').textContent=whatIf.checked?
      '假设推演 · 只允许 '+n+'/21 种。编号 31 被误排，再换种子也抽不到。计划仍有 21 种，上方归档不变。':
      '参考写法 · 允许 '+n+'/21 种。RELOAD 写掩码可以是 1 到 15。'
  }
  function show(i){
    index=i
    const r=d.rows[i],v=r.v
    root.dataset.tick=String(r.tick)
    root.dataset.result='open'
    $('#lineagePrev').disabled=i===0
    $('#lineageNext').disabled=i===d.rows.length-1
    $('#lineageTick').value=String(r.tick)
    for(const btn of all('[data-lineage-tick],[data-summary-tick]')){
      if(+(btn.dataset.lineageTick||btn.dataset.summaryTick)===r.tick)btn.setAttribute('aria-current','step')
      else btn.removeAttribute('aria-current')
    }
    for(const b of all('[data-lineage-choice]'))b.removeAttribute('aria-pressed')
    $('#lineagePins').innerHTML=`<div class="lnMeter lnPins">${unit(v.sel,'sel')+unit(v.en,'en')+unit(v.ready,'ready')}</div>
      <p>写 ${registers[r.reg]} · 数据 ${parseInt(v.data,16)} · strb=${parseInt(v.strb,16).toString(2).padStart(4,'0')} · <span class="lnAtom">编号 ${r.key}</span></p>`
    $('#lineageAsk').textContent='第 '+r.tick+' 拍属于哪种情况？'
    $('#lineageFeedback').textContent=''
    $('#lineageRaw').innerHTML=raw('apbtimer.log · 第 '+r.line+' 行',d.B,[r.line])
  }
  function answer(btn){
    const r=d.rows[index], chosen=btn.dataset.lineageChoice
    const hits=d.rows.slice(0,index+1).filter(w=>w.done)
    const count=hits.filter(w=>w.key===r.key).length
    const success=r.phase===chosen
    for(const b of all('[data-lineage-choice]'))b.setAttribute('aria-pressed',String(b===btn))
    root.dataset.result=success?'right':'wrong'
    const reason=r.done?'sel、en、ready 都是 1，ACCESS 成交。':'en=0，仍是 SETUP。ready 即使为 1 也不记一笔。'
    const tally='截至第 '+r.tick+' 拍，乙共成交 '+hits.length+' 笔，命中 '+distinct(hits)+'/21 格。其中编号 '+r.key+' 成交 '+count+' 次。'
    $('#lineageFeedback').innerHTML=success?
      `<b>答对了 · ${labels[r.phase]}</b><p>${reason}${r.done&&count>1?'重复写入增加次数，命中格数不变。':''}</p><p>${tally}</p>`:
      `<b>再看一次</b><p>${chosen==='wait'?'等待需要 sel=1、en=1、ready=0。准备拍不算等待。':r.done?'三个条件都满足了，留意 en=1 的访问阶段。':'仅有 sel 和 ready 还不够。先看 en。'}</p>`
  }
  root.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b||b.disabled)return
    if(b.dataset.lineageTick)show(ticks.indexOf(+b.dataset.lineageTick))
    else if(b.dataset.summaryTick){
      show(ticks.indexOf(+b.dataset.summaryTick))
      $('#lineagePins').scrollIntoView({block:'center'})
    }
    else if(b.id==='lineagePrev')show(index-1)
    else if(b.id==='lineageNext')show(index+1)
    else if(b.dataset.lineageChoice)answer(b)
  })
  $('#lineageTick').addEventListener('change',e=>show(ticks.indexOf(+e.target.value)))
  whatIf.addEventListener('change',preview)
  preview()
  show(0)
  root.dataset.state='ready'
}

export function lineageWidget(project,helpers){
  if(project?.id!=='apbtimer')return ''
  const instance=++seq
  requestAnimationFrame(()=>{
    const root=document.querySelector(`#lineageLab[data-instance="${instance}"]`)
    if(!root)return
    async function start(){
      if(!root.open||root.dataset.state!=='idle')return
      root.dataset.state='loading'
      try{
        const d=await evidence(project,helpers.text)
        if(root.isConnected)mount(root,d,helpers)
      }catch{
        if(!root.isConnected)return
        root.dataset.state='error'
        root.querySelector('#lineageBody').innerHTML='<p role="alert">源码或归档未能核对，已停止展示。请检查本地服务与文件版本。</p>'
      }
    }
    root.addEventListener('toggle',start)
    start()
  })
  return `<details id="lineageLab" data-instance="${instance}" data-state="idle">
    <summary>${helpers.ic('Lightbulb',17)}<span>动手核对 · 编号 31 真写进了吗？</span>${helpers.ic('ChevronDown',16)}</summary>
    <div id="lineageBody"><p role="status">正在核对两次仿真的源码和记录…</p></div></details>`
}
