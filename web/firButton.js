// Only the observed interruption / first-clear records and the short-pulse result
// come from Icarus. The animation-free timing diagram is derived from button_tb.
let serial=0
const commit='fd5a9d164efe89226ded684aa08eb67d785291bf'
const sides=['original','revision']
const digest=['acc2de84418d30119ff6833f7a27234923850e7199ccc72733884725897eb6f5',
              'f83a91d35286c83a00196983c01c74505a60772ec441ae7f638797f7b6248187']
const phases=['FETCH 取数','SEND 送入','WAIT_OUT 等输出','DRAIN 排空']
const check=ok=>{if(!ok)throw Error('FIR board evidence')}

async function decode(text,key,i){
  const input=await text(key)
  const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(input))
  check([...new Uint8Array(hash)].map(v=>v.toString(16).padStart(2,'0')).join('')===digest[i])
  const lines=input.trimEnd().split('\n')
  check(lines[0]===commit&&lines[1]===sides[i]&&lines.at(-1)==='EXIT 0'&&
        lines.at(-3)==='PASS button_tb revision='+i&&lines[38]==='$ vvp build/button +revision='+i)
  const rows=[]
  for(const [no,line] of lines.entries()){
    const m=line.match(/^INTERRUPT run=(\d+) retired=(\d+) phase_before_edge=(\d+)$/)
    if(m){
      const p=lines[no+1].match(/^PRESS run=(\d+) offset_ns=(\d+) previous=(\d+) first_clear_edge=(\d+)$/)
      check(p&&p[1]===m[1]&&p[3]===m[2]&&+m[1]===rows.length+2&&+m[3]===rows.length&&
            +p[2]>0&&+p[2]<10&&+p[4]===(i?3:1))
      rows.push({run:m[1],phase:+m[3],retired:+m[2],offset:+p[2],clear:+p[4],start:no+1,end:no+2})
    }
    const s=line.match(/^SHORT_PULSE duration_ns=(\d+) captured=(\d+) done=(\d+)$/)
    if(s){
      check(rows.length===4&&+s[1]===3&&+s[2]===1-i&&+s[3]===i&&
            lines[no-1].startsWith('BIST run=7 accepted=4096 checked=4096 retired=4096 pass=1'))
      rows.push({run:'short',duration:+s[1],captured:+s[2],done:+s[3],start:no,end:no+2})
    }
  }
  check(rows.length===5)
  for(const row of rows){
    row.source=lines.slice(row.start-1,row.end).map((s,j)=>(row.start+j)+'  '+s).join('\n')
  }
  return rows
}

// t=0 is the rising edge before btnC is asserted. Long presses stay high
// beyond the time shown. The short-pulse diagram ends at the only sampled edge.
function draw(root,start,short,time){
  const width=300,end=short?10:30,px=t=>10+t*(width-20)/end
  const edges=short?[0,10]:[0,10,20,30]
  const clock=edges.map(t=>`V9H${px(Math.min(t+5,end))}${t<end?'V27H'+px(t+10):''}`).join('')
  const grid=edges.map(t=>`<path d="M${px(t)} 3V68" stroke="var(--border)" stroke-width="2"/>`).join('')
  const btn=`M0 62H${px(start)}V44${short?'H'+px(start+3)+'V62':''}H300`
  const ticks=edges.map(t=>`<span style="left:${px(t)/3}%">${t}</span>`).join('')
  root.innerHTML=`<span>时钟</span><span>按钮</span>
    <svg viewBox="0 0 300 70" preserveAspectRatio="none" role="img" aria-label="相对时刻 ${time} 纳秒。按钮在 ${start} 纳秒按下${short?'，5 纳秒放开':'，覆盖后面三个上升沿'}">
      ${grid}<g fill="none" stroke-width="2">
        <path d="M0 27H10${clock}H300" stroke="var(--body)"/>
        <path d="${btn}" stroke="var(--blue)"/>
        <path d="M${px(time)} 2V68" stroke="var(--bad)" stroke-dasharray="3 3"/>
      </g>
    </svg><small>ns</small><div>${ticks}</div>`
}

function mount(root,data){
  const node=id=>root.querySelector('#firButton'+id)
  const btn=(id,label)=>`<button id="firButton${id}" type="button">${label}</button>`
  const labels=['0 · 取数','1 · 送入','2 · 等输出','3 · 排空','3 ns 短脉冲']
  const ids=['Run2','Run3','Run4','Run5','Short']
  root.innerHTML=`
    <div class="fbHead"><h3>同一次按下，哪一沿清零</h3><small>Icarus 12.0 · 数字仿真</small></div>
    <div class="fbCases" role="group" aria-label="选择中断阶段或短脉冲">${ids.map((id,i)=>btn(id,labels[i])).join('')}</div>
    <p id="firButtonCase"></p>
    <div class="fbCompare">${['上游原版','教学修订版'].map((side,i)=>`
      <div><small>${side} · 实测</small><b id="firButtonResult${i}"></b><span id="firButtonWait${i}"></span></div>`).join('')}</div>
    <div class="fbHead"><h4>沿着源码推演</h4><small>虚线为当前时刻</small></div>
    <div id="firButtonWave"></div>
    <div class="fbNav">${btn('Prev','上一步')}<b id="firButtonMoment"></b>${btn('Next','下一步')}</div>
    <div id="firButtonSteps" role="group" aria-label="选择按下后的观察时刻"></div>
    <div class="fbCompare fbBits">${['原版','修订'].map((name,i)=>`<div><small>${name} · 两级寄存器</small>
      <b id="firButtonBits${i}"></b><span id="firButtonSample${i}"></span></div>`).join('')}</div>
    <p id="firButtonExplain" aria-live="polite"></p>
    <details id="firButtonRaw"><summary>对照两份原始日志与行号</summary>
      ${sides.map((name,i)=>`<b id="firButtonPath${i}"></b><pre id="firButtonSource${i}"></pre>`).join('')}
      <small id="firButtonNote"></small>
    </details>
    <small class="fbScope">实测只给出指定数字激励的结果。图与两级位值由源码推演，无法判断真实按键抖动或亚稳态概率。</small>`

  let at=0,step=0
  function show(n){
    const a=data[0][at]
    const short=a.run==='short',start=short?2:a.offset
    const times=short?[2,5,10]:[start,10,20,30]
    step=Math.max(0,Math.min(n,times.length-1))
    const t=times[step],edge=short?step===2:step>0
    root.dataset.run=a.run
    root.dataset.step=step
    root.dataset.ns=t
    node('Moment').textContent=`相对 ${t} ns`
    node('Prev').disabled=step===0
    node('Next').disabled=step===times.length-1
    times.forEach((_,i)=>node('Step'+i).setAttribute('aria-pressed',String(i===step)))
    draw(node('Wave'),start,short,t)
    // Printed as reset_sync[1:0]. rst uses bit 1. Both begin at 11 here.
    const bits=short?[step===2?'01':'00','11']:['00',['11','10','00','00'][step]]
    for(let i=0;i<2;i++){
      const rst=1-Number(bits[i][0])
      const old=Number(i===0||(!short&&step===3))
      node('Bits'+i).textContent=bits[i]+' → rst='+rst
      node('Sample'+i).textContent=edge?'沿上读到 rst='+old:'此刻没有上升沿'
    }
    const hold=[
      '按下瞬间，原版两级异步清零，rst 已有效。自检寄存器还要等上升沿。修订版此刻不采样。',
      '原版自检读到 rst=1，首次清零。修订版只把 0 移入第一级，第二级仍是 1。',
      '修订版在这个沿读到旧 rst=0。第二级更新后，rst 才变成 1，清零要再等一拍。',
      '修订版自检终于在上升沿读到 rst=1。两版都已清零，首次清零沿相隔 20 ns。'
    ]
    const pulse=[
      '上轮自检已经完成。按钮在两个上升沿之间拉高，原版两级立刻清零，修订版尚未采样。',
      '按钮在下降沿放开。原版要等时钟才能解除复位。修订版没有在高电平期间采到按钮。',
      '沿后 0.1 ns 读取 rst 和 done。原版开始重启，修订版仍保持完成。这里的 captured 就是此时的 rst。'
    ]
    node('Explain').textContent=(short?pulse:hold)[step]
  }
  function choose(i){
    at=i
    const [a,b]=data.map(rows=>rows[i]),short=a.run==='short'
    ids.forEach((id,j)=>node(id).setAttribute('aria-pressed',String(i===j)))
    node('Case').textContent=short?
      `第 7 轮已完成。以相邻上升沿为 0 和 10 ns，按钮在 2 ns 按下，5 ns 松开，持续 ${a.duration} ns。`:
      `run=${a.run} · 定位时为 ${phases[a.phase]}，已核对 ${a.retired} 笔。把下一上升沿记为 0 ns，再过 ${a.offset} ns 按下并保持。`+
      (a.phase===3?' 已核对完 4096 笔，还要等待排空。':'')
    for(const [j,r]of [a,b].entries()){
      node('Result'+j).textContent=short?(r.captured?'捕获并重启':'没有捕获'):`第 ${r.clear} 沿清零`
      node('Wait'+j).textContent=short?`rst=${r.captured}，done=${r.done}`:`换算等待 ${10*r.clear-r.offset} ns`
      node('Path'+j).textContent=`board/${sides[j]}.log · 第 ${r.start}–${r.end} 行`
      node('Source'+j).textContent=r.source
    }
    node('Note').textContent=short?
      '第 55 行报告 3 ns 脉冲。前一行是第 7 轮完成，后一行原版记录重跑完成，修订版直接结束检测。':
      'INTERRUPT 是按钮变高前用来定位的下降沿。PRESS 的 previous 是参考上升沿后读到的计数。等待时间按 10 ns 周期和首次清零沿换算。'
    const steps=short?['按下','松开','第 1 沿']:['按下','第 1 沿','第 2 沿','第 3 沿']
    node('Steps').innerHTML=steps.map((s,k)=>btn('Step'+k,s)).join('')
    steps.forEach((_,k)=>node('Step'+k).onclick=()=>show(k))
    show(0)
  }
  node('Next').onclick=()=>show(step+1)
  node('Prev').onclick=()=>show(step-1)
  ids.forEach((id,j)=>node(id).onclick=()=>choose(j))
  choose(0)
  root.dataset.state='ready'
}

export function firButtonWidget(project,{text,ic,esc}){
  if(project?.id!=='fir4')return ''
  const id=++serial
  requestAnimationFrame(async()=>{
    const root=document.querySelector(`#firButtonLab[data-instance="${id}"]`)
    if(!root)return
    try{
      check(project.commit===commit)
      const keys=sides.map(name=>{
        const list=project.files.filter(f=>f.path===`board/${name}.log`)
        check(list.length===1&&list[0].key)
        return list[0].key
      })
      check(keys[0]!==keys[1])
      const data=await Promise.all(keys.map((k,i)=>decode(text,k,i)))
      data[0].forEach((p,j)=>{
        const q=data[1][j]
        check(['run','phase','offset','retired','duration'].every(key=>p[key]===q[key]))
      })
      if(root.isConnected)mount(root,data)
    }catch{
      root.dataset.state='error'
      root.innerHTML='<p role="alert">两版按钮日志缺失或与归档不符。已停止对照，请核对原始文件。</p>'
    }
  })
  return `<section id="firButtonLab" data-instance="${id}" data-state="loading" aria-label="按钮复位对照">正在核对两版按钮日志…</section>`
}
