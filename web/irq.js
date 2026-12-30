// Run two directions through an unmodified irq_item and through one controlled mutation.
let serial=0
const labels=['相同时刻','晚到 · 界内 1 ps','晚到 · 恰好到界','晚到 · 超出 1 ps','早到 · 界内 1 ps','早到 · 恰好到界','早到 · 超出 1 ps','只改 asserted','只改 deaserted','两个标志都变','两端容差不同','工程回放 · 上升','工程回放 · 下降']
const revision='0a69f6e33df5a910764c06a2ea206d08a050562b'
const norm=s=>s.replaceAll('\r\n','\n')
const need=ok=>{if(!ok)throw Error('IRQ evidence mismatch')}
async function sha(value){
 const data=new TextEncoder().encode(norm(value))
 const buf=await crypto.subtle.digest('SHA-256',data)
 return Array.from(new Uint8Array(buf),n=>n.toString(16).padStart(2,'0')).join('')
}
function collect(log,fault){
 const lines=norm(log).split('\n')
 need(lines[0]==='SPI '+revision+(fault?' fault line=40 > to >=':' normal'))
 const rows=lines.flatMap((line,i)=>line.startsWith('IRQ_')?[{line,no:i+1,...Object.fromEntries([...line.matchAll(/ (\w+)=(\S+)/g)].map(m=>[m[1],m[2]]))}]:[])
 need(rows.length===28&&rows[0].line==='IRQ_UNITS tolerance=2000000 rise=31 fall=32 high_flags=10 low_flags=01')
 need(rows[27].line==='IRQ_TOTAL rows=13 mismatches='+(fault?'2 first=3':'0 first=0')+' end_ps=33')
 return labels.map((label,i)=>{
   const a=rows[2*i+1],b=rows[2*i+2]
   need(a.line.startsWith('IRQ_INPUT id='+(i+1)+' ')&&b.line.startsWith('IRQ_RESULT id='+(i+1)+' '))
   need(+a.delta===Math.abs(+a.actual_ps- +a.pred_ps))
   for(const dir of ['f','r']){
     const want=Number(a.pred_flags===a.actual_flags&&+a.delta<=Number(dir==='f'?a.pred_tol:a.actual_tol))
     need(+b['want_'+dir]===want&&b[dir+'_compare']===b[dir+'_direct'])
     const wrong=fault&&((dir==='f'&&i===2)||(dir==='r'&&i===5))
     need(+b[dir+'_compare']===(wrong?1-want:want))
   }
   return {label,a,b,raw:[rows[0],a,b,rows[27]].map(e=>'L'+e.no+'  '+e.line).join('\n')}
 })
}
function explain(n){
 if(n===3||n===6)return (n===3?'监测值较晚，正向':'监测值较早，反向')+'调用走第 40 行，注错后等于容差也被拒绝。另一个方向走未改的第 43 行。交换两个对象，能看出这次注错只影响一个分支。'
 if(n===4||n===7)return '相差 2,000,001 ps，比容差多 1 ps。手写 do_compare 直接返回 0，没有给比较器追加差异记录。compare 已经失败，不能把计数 0 当成通过。'
 if(n>=8&&n<=10)return '状态标志参加自动比较，手写代码也会检查。计数 1 不代表只有一个字段不同。00 和 11 仅用于隔离单个标志位。'
 if(n===11)return '只把预测对象的容差收紧到 1 μs。1.5 μs 超过预测侧容差，仍在监测侧容差内。每次采用发起调用的那个对象的容差。'
 if(n>=12)return (n===12?'上升时，监视器比预测晚 34,000 ps。':'下降时，监视器比预测早 1,980,000 ps，距离边界只剩 20,000 ps。')+'来自 SPI 的 basic_test 时间记录，本课用原对象重放，未重跑整套硬件。'
 if(n===1)return '时刻和标志都相同，四种调用均通过。接下来分别试着只改变时间或标志。'
 return '误差为 1,999,999 ps，距离默认边界还差 1 ps。两种实现都会接受，仍需补测刚好等于容差的输入。'
}
function render(root,tracks,sources,{esc,ic,modal,lines}){
 const q=s=>root.querySelector(s)
 const anchors={
  irqSource:['irq_item.sv',sources[1],27,47],irqPackage:['irq_pkg.svh',sources[2],2,10],
  irqMonitor:['irq_monitor.sv',sources[3],26,43],irqProbe:['probe.sv',sources[0],36,50]
 }
 root.innerHTML=`<div class="titleline"><h3>早到和晚到，差 1 ps 会改变结果吗？</h3><small>XSim · UVM 1.2</small></div>
 <p>原工程允许中断与预测相差 2 μs。注错组只改第 40 行，把大于改成大于等于。先看谁调用 compare，再看走哪个分支。</p>
 <div class="iqBtns">${Object.entries(anchors).map(([id,[label]])=>`<button id="${id}" class="sub">${ic('FileText',15)}${label}</button>`).join('')}</div>
 <p class="iqUnits">原监视器收到 31 ps 和 32 ps 两条记录。包中 1 单位为 1 ps，默认容差为 2,000,000 ps。</p>
 <div class="iqNav"><button class="sub" id="irqPrev" aria-label="上一组">${ic('ChevronLeft',16)}</button>
  <select id="irqCase" aria-label="时间与标志输入">${labels.map((s,i)=>`<option value="${i+1}">${i+1} · ${s}</option>`).join('')}</select>
  <button class="sub" id="irqNext" aria-label="下一组">${ic('ChevronRight',16)}</button></div>
 <div class="iqBtns">${[[3,'晚到边界'],[6,'早到边界'],[11,'容差不同'],[13,'工程回放']].map(([n,s])=>`<button class="sub" data-irq-step="${n}">${s}</button>`).join('')}</div>
 <div id="irqCompare" aria-live="polite"></div>
 <p id="irqWhy"></p>
 <details id="irqEvidence"><summary>查看两组记录、原始行号与全组汇总</summary><pre id="irqRaw"></pre></details>
 <details id="irqChallenge"><summary>能否只看比较器的计数？</summary><p>选第 4 组。比较器记录为 0，验证人员可以签为通过吗？</p>
  <div class="iqBtns"><button class="sub" data-irq-answer="yes">计数为零就通过</button><button class="sub" data-irq-answer="no">先查返回值</button></div>
  <p id="irqFeedback" role="status"></p></details>
 <small>正向用预测对象调用，反向用监测对象调用。原 <a href="#/project/uvm-spi">SPI 工程</a> 计分板采用正向返回值。表中计数为各次 compare 使用的独立 comparer.result。</small>`
 let at=3
 function select(n){
   if(!Number.isInteger(n)||n<1||n>13)return
   at=n;root.dataset.step=String(n)
   q('#irqCase').value=String(n)
   q('#irqPrev').disabled=n===1
   q('#irqNext').disabled=n===13
   for(const b of root.querySelectorAll('[data-irq-step]'))b.setAttribute('aria-pressed',String(+b.dataset.irqStep===n))
   const both=tracks.map(t=>t[n-1]),a=both[0].a
   const fmt=x=>Number(x).toLocaleString('en-US')
   const change=+a.actual_ps- +a.pred_ps
   const flags=(v,name)=>`<div><small>${name} · 标志 ${esc(a[v+'_flags'])}</small><b>${fmt(a[v+'_ps'])} ps</b><small>容差 ${fmt(a[v+'_tol'])} ps</small></div>`
   const row=(key,title)=>{
     const values=both.map(e=>e.b[key])
     return `<div class="${values[0]===values[1]?'':'iqBad'}"><span>${title}</span>${values.map(v=>`<b>${key.endsWith('_count')?esc(v):v==='1'?'1 · 通过':'0 · 失败'}</b>`).join('')}</div>`
   }
   const direction=(dir,title)=>`<div class="iqTable"><div><small>${title}</small><small>原版</small><small>注错</small></div>
      ${row('want_'+dir,'规则要求')}${row(dir+'_compare','compare')}${row(dir+'_direct','do_compare')}${row(dir+'_count','比较器计数')}</div>`
   q('#irqCompare').innerHTML=`<div class="iqValues">${flags('pred','预测') }${flags('actual','监测')}</div>
    <small>标志依次为 asserted、deaserted，沿用工程拼写。</small>
    <div class="iqDelta">监测减预测　<b>${change>0?'+':''}${fmt(change)} ps</b></div>
    <div class="iqDirections">${direction('f','正向 · 预测方')}${direction('r','反向 · 监测方')}</div>`
   q('#irqWhy').textContent=explain(n)
   q('#irqRaw').textContent='原版\n'+both[0].raw+'\n\n注错\n'+both[1].raw
 }
 q('#irqCase').onchange=e=>select(+e.target.value)
 root.onclick=e=>{
   const b=e.target.closest('button')
   if(!b||b.disabled)return
   if(Object.hasOwn(anchors,b.id)){
      const [name,source,start,end]=anchors[b.id]
      modal(`<h2>${name} · 第 ${start}–${end} 行</h2><div class="codebody full">${lines(source,start,end,true)}</div>`,true)
      const first=document.querySelector('#dialog .lit')
      if(first)document.querySelector('#dialog .codebody').scrollTop=first.offsetTop-55
   }else if(b.dataset.irqAnswer){
      select(4)
      const ok=b.dataset.irqAnswer==='no'
      q('#irqFeedback').dataset.ok=String(ok)
      q('#irqFeedback').textContent=ok?'正确。两个函数都返回失败，手写分支没有累加比较器的计数。':'看第 4 组的 compare 返回值。超窗时第 41 行会直接返回 0。'
   }else select(b.id==='irqPrev'?at-1:b.id==='irqNext'?at+1:+b.dataset.irqStep)
 }
 select(3)
 root.dataset.state='ready'
}
export function irqWidget(ex,env){
 const token=++serial
 requestAnimationFrame(async()=>{
   const root=document.querySelector('#irqLab[data-token="'+token+'"]')
   if(!root)return
   try{
     const [normal,fault,...src]=await Promise.all([ex.logKey,ex.faultLogKey,ex.key,ex.sourceKey,ex.packageKey,ex.monitorKey].map(k=>env.text(k)))
     const line='(m_irq_item.time_val - time_val) > timestamp_tolerance'
     need(norm(src[1]).split('\n')[39].includes(line)&&src[1].split(line).length===2)
     const [hashA,hashB,mutated,...hashes]=await Promise.all([normal,fault,src[1].replace(line,line.replace(' > ',' >= ')),...src].map(sha))
     need(hashA===ex.logDigests[0]&&hashB===ex.logDigests[1])
     const tracks=[normal,fault].map((log,i)=>{
       ;['probe.sv','TB/irq/irq_item.sv','TB/irq/irq_pkg.svh','TB/irq/irq_monitor.sv'].forEach((name,j)=>{
          const digest=i===1&&j===1?mutated:hashes[j]
          need(norm(log).includes('\nSOURCE '+name+' SHA256 '+digest+'\n'))
       })
       return collect(log,i===1)
     })
     tracks[0].forEach((r,i)=>need(r.a.line===tracks[1][i].a.line))
     if(root.isConnected)render(root,tracks,src,env)
   }catch{
      if(!root.isConnected)return
      root.dataset.state='error'
      root.innerHTML='<p role="alert">无法匹配 IRQ 原始源码与实测日志，已暂停回放。</p>'
   }
 })
 return '<section id="irqLab" data-state="loading" data-token="'+token+'">正在核对中断记录…</section>'
}
