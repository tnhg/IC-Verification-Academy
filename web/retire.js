// Parse only the directed test sections. The random regression earlier in
// each file has a different sampling contract and must not enter this view.
let instance = 0
const shortPC = pc => '0x' + pc.slice(-2).toUpperCase()
const signed = hex => (parseInt(hex, 16) | 0).toString().replace('-', '−')
const bits = hex => parseInt(hex,16).toString(2).padStart(32,'0')
const byteNames = { '0010':'SB', '1100':'SH', '1111':'SW' }

function section(log, options='') {
  const lines = log.replace(/\r/g,'').split('\n')
  const start = lines.indexOf(('$ vvp directed.vvp ' + options).trim())
  if (start < 0) throw Error('Missing directed test')
  const end = lines.indexOf('',start+1)
  return lines.slice(start+1,end < 0 ? undefined : end)
}

function parseLine(raw) {
  const store = raw.match(/^STORE pc=([\da-f]{8}) addr=([\da-f]{8}) mask=([01]{4}) data=([\da-f]{8})$/)
  if (store) {
    const [,pc,addr,mask,data] = store
    return {raw,pc,mask,addr,data,op:byteNames[mask]}
  }
  const match = raw.match(/^RETIRE pc=([\da-f]{8}) instr=([\da-f]{8}) (?:x(\d+)=([\da-f]{8})|no_write)$/)
  if (!match) throw Error('Invalid retirement')
  const [,pc,word,rd,value] = match
  const code = parseInt(word,16), opcode = code & 127
  const f3 = (code >>> 12) & 7
  const op = opcode===0x13 ? (f3===5 ? (code & 0x40000000 ? 'SRAI' : 'SRLI') : 'ADDI')
    : opcode===3 ? ['LB','LH','LW',null,'LBU','LHU'][f3]
    : opcode===0x33 ? 'ADD' : code===0x73 ? 'ECALL' : null
  if (!op || (rd && Number(rd)!==((code>>>7)&31))) throw Error('Instruction mismatch')
  const dest='x'+((code>>>7)&31), src='x'+((code>>>15)&31), arg=(code>>>20)&31
  const immediate=code>>20
  const assembly=opcode===3 ? `${op} ${dest}, ${immediate}(${src})`
    : op==='ECALL' ? op
    : `${op} ${dest}, ${src}, ${op==='ADDI'?immediate:op==='ADD'?'x'+arg:arg}`
  return {raw,pc,word,op,rd,value,assembly}
}

function parseProgram(log, options, count) {
  const rows = section(log,options).filter(s=>/^(RETIRE|STORE) /.test(s)).map(parseLine)
  if (rows.length!==count || rows.some((r,i)=>!r.op || parseInt(r.pc,16)!==4*i)) {
    throw Error('Incomplete instruction stream')
  }
  return rows
}

function resetRecord(log, original) {
  const rows=section(log,original?'+reset +observe':'+reset')
  const raw=rows.find(s=>s.startsWith('RESET valid='))
  const match=raw?.match(/^RESET valid=0 dmem_we=([01]) word=([\da-f]{8})$/)
  const after=rows.find(s=>s.startsWith('STORE pc=00000000 '))
  if(!match || !after || match[1]!==String(Number(original))) throw Error('Missing reset comparison')
  return {raw,enable:match[1],word:match[2],after:parseLine(after)}
}

function parseEvidence(normal, fault, original) {
  const shift=parseProgram(normal,'',6), broken=parseProgram(fault,'',2)
  const bytes=parseProgram(normal,'+bytes',9)
  const first=broken.findIndex((r,i)=>r.value!==shift[i].value)
  if(first<0 || broken.some((r,i)=>r.word!==shift[i].word || r.rd!==shift[i].rd) ||
     !fault.includes(`WRITEBACK pc=${shift[first].pc} x${shift[first].rd} expected=${shift[first].value} got=${broken[first].value}`) ||
     !normal.includes('PASS rv32i | 15 tests | 0 failed | 0 skipped') ||
     !original.includes('OBSERVED store during reset before first retire')) throw Error('Inconsistent evidence')
  const reset = [resetRecord(original,true),resetRecord(normal,false)]
  if (reset[0].after.raw!==reset[1].after.raw) throw Error('Store mismatch')
  return {shift,broken,bytes,first,reset}
}

const explanations = {
  ADDI:'把立即数加到寄存器的值上。x0 恒为 0，因而这里可用它给 x1 赋初值。',
  SRAI:'算术右移保留负号。−8 的最高位是 1，右移两位时左端补两个 1。注错版补了两个 0。',
  SRLI:'逻辑右移总在左端补 0。输入还是 −8，这次得到一个正数。这个结果恰好与上一条指令的错误输出相同。',
  ADD:'把 x2 和 x0 相加。x0 仍为 0，所以 x4 应当与 x2 相同。',
  ECALL:'这个教学 CPU 用 ECALL 停机。它正常提交，不写寄存器或内存。',
  SB:'把 x1 的低 8 位写入字节地址 1。掩码从右往左数，只有第 1 位为 1，另外三个字节保持原值。',
  SH:'把 x1 的低 16 位写到字节地址 2 和 3。只更新字的高半部分，地址 0 和 1 对应的字节保持不变。',
  LB:'取出字节 0x80。它的最高位为 1，符号扩展时把这个 1 复制到高 24 位，结果是 −128。',
  LBU:'同一个字节 0x80 按无符号数读取，高 24 位补 0，结果是 128。',
  LH:'半字 0xff80 的最高位为 1。带符号读取时，高 16 位全部补 1。',
  LHU:'半字 0xff80 按无符号数读取。高 16 位全部补 0，结果是 65408。',
  LW:'读取完整的 32 位字。低位字节在右边，最高两个字节来自 SH，次低字节来自 SB。'
}

function explain(row) {
  if (row.op==='ADDI' && !row.rd) return '这条指令试图把 7 写入 x0。零寄存器始终为 0，处理器丢弃这次写回，但指令仍然提交。'
  return explanations[row.op]
}

function renderValue(row,label,tone='') {
  let main,sub
  if (!row) {
    main='未执行'
    sub='检测到差异后，注错仿真已中止。'
  } else if (!row.value) {
    main='无写回'
    sub='提交有效，寄存器写使能为 0。'
  } else {
    main=`<code>0x${row.value}</code>`
    sub=`x${row.rd} · 有符号十进制 ${signed(row.value)}`
  }
  return `<div class="rtValue ${tone}"><small>${label}</small><b>${main}</b><span>${sub}</span></div>`
}

// Only the highlighted bits are expanded. The unhighlighted bits come
// directly from the recorded result, including the unchanged low bits.
function bitRow(label,value,width,tone='') {
  const binary=bits(value)
  const groups=Array.from({length:8},(_,g)=>{
    const at=g*4, n=Math.max(0,Math.min(4,width-at))
    return `<span>${n?`<mark>${binary.slice(at,at+n)}</mark>`:''}${binary.slice(at+n,at+4)}</span>`
  }).join('')
  return `<div class="rtBits ${tone}"><span>${label}</span><code>${groups}</code></div>`
}

function shiftPanel(model,row,i,ic) {
  const wrong=model.broken[i], differs=i===model.first
  const state=differs?'首处写回差异':wrong?'两次写回一致':'只剩正常记录'
  const shift=row.op==='SRAI'||row.op==='SRLI'
  const width=shift?(parseInt(row.word,16)>>>20)&31:0
  return `<div class="rtPair">
      ${renderValue(row,'正常仿真',differs?'rtOk':'')}
      ${renderValue(wrong,'注错仿真',differs?'rtBad':'')}
    </div>
    ${shift?`<div class="rtBinary"><small>32 位写回值 · 高亮左端补入的 ${width} 位</small>
       ${bitRow('正常',row.value,width)}
       ${wrong?bitRow('注错',wrong.value,width,'rtWrongBits'):''}
    </div>`:''}
    <p class="rtNote"><strong class="${differs?'rtAlert':''}">${ic(differs?'CircleAlert':wrong?'CheckCircle2':'Info',16)}${state}</strong>${explain(row)}</p>`
}

function memoryPanel(rows,row) {
  if (row.mask) {
    const lanes=Array.from(row.mask,(bit,i)=>`<div class="${bit==='1'?'rtWrite':''}">
      <small>字节 ${3-i}</small><b>${bit==='1'?row.data.slice(i*2,i*2+2):'保持'}</b>
    </div>`).join('')
    return `<div class="rtBinary"><small>对齐地址 ${shortPC(row.addr)} · 写掩码 ${row.mask}</small>
       <div class="rtLanes">${lanes}</div></div><p>${explain(row)}</p>`
  }
  const pair={LB:['LB','LBU',24],LBU:['LB','LBU',24],LH:['LH','LHU',16],LHU:['LH','LHU',16]}[row.op]
  if (!pair) return `${renderValue(row,'正常仿真')}<p>${explain(row)}</p>`
  const signedRow=rows.find(r=>r.op===pair[0]), unsignedRow=rows.find(r=>r.op===pair[1])
  return `<div class="rtPair">
      ${renderValue(signedRow,pair[0]+' · 符号扩展',row===signedRow?'rtChosen':'')}
      ${renderValue(unsignedRow,pair[1]+' · 零扩展',row===unsignedRow?'rtChosen':'')}
    </div><div class="rtBinary"><small>同一段内存 · 高亮补入的 ${pair[2]} 位</small>
      ${bitRow(pair[0],signedRow.value,pair[2])}${bitRow(pair[1],unsignedRow.value,pair[2],'rtZeroBits')}
    </div><p>${explain(row)}</p>`
}

function resetPanel([before,after],esc,ic) {
  return `<details class="rtReset"><summary>${ic('Database',17)}复位时没有提交记录，内存还会被写吗？${ic('ChevronDown',16)}</summary>
    <p>两个版本的首条指令都是 SW x0, 0(x0)，它会把第一个字清零。复位期间提交信号均为 0，此时存储器应该保留初值。</p>
    <div class="rtPair">${[before,after].map((r,i)=>`<div class="rtValue ${i?'rtOk':'rtBad'}">
      <small>${i?'修订版':'上游原版'} · 复位期间</small><b><code>0x${r.word}</code></b>
      <span>内存写使能 ${r.enable} · ${i?'保持初值':'提前清零'}</span></div>`).join('')}</div>
    <p>释放复位之后，两版都正常写入 0。只看最后的内存值，或只在 retire_valid 为 1 时检查，就会漏掉提前写入。这里要从复位开始观察写使能和内存本身。</p>
    <pre>${esc([before.raw,after.raw,after.after.raw].join('\n'))}</pre></details>`
}

function mount(host,model,{ic,esc}) {
  const loads=location.hash.split('?')[0]==='#/lesson/signed-load'
  let mode=loads?'bytes':'shift', i=loads?model.bytes.findIndex(r=>r.op==='LB'):0
  host.innerHTML=`<div class="rtTitle"><h3>${ic('Cpu',19)}逐条回放 CPU 提交记录</h3><small>实测日志</small></div>
    <p>一条指令完成时，CPU 会提交记录。PC 是它的字节地址，x1、x2 等是保存结果的寄存器。选一条指令，看它改了什么。</p>
    <div class="rtModes" role="group" aria-label="选择回放程序">
      <button type="button" data-rt-mode="shift">右移与注错</button>
      <button type="button" data-rt-mode="bytes">字节与符号扩展</button>
    </div>
    <div class="rtSteps" role="group" aria-label="按指令地址选择"></div>
    <div class="rtNav">
      <button type="button" class="sub" id="retirePrev">${ic('ChevronLeft',16)}上一条</button>
      <output aria-live="polite"></output>
      <button type="button" class="sub" id="retireNext">下一条${ic('ChevronRight',16)}</button>
    </div>
    <div class="rtDisplay"></div>
    <button type="button" id="retireDiff">${ic('Crosshair',16)}定位第一处写回差异</button>
    ${resetPanel(model.reset,esc,ic)}`
  const $=sel=>host.querySelector(sel)
  function draw() {
    const rows=model[mode], row=rows[i], shift=mode==='shift'
    host.dataset.mode=mode
    host.dataset.step=String(i)
    host.querySelectorAll('[data-rt-mode]').forEach(b=>b.setAttribute('aria-pressed',String(mode===b.dataset.rtMode)))
    const steps=$('.rtSteps')
    if(steps.dataset.mode!==mode) {
      steps.dataset.mode=mode
      steps.innerHTML=rows.map((r,n)=>{
        const diff=shift&&n===model.first
        return `<button type="button" data-rt-step="${n}" class="${diff?'rtFirst':''}"
          aria-label="第 ${n+1} 条，PC ${shortPC(r.pc)}，${r.op}${diff?'，首处写回差异':''}">
          <small>${shortPC(r.pc)}</small><b>${r.op}</b></button>`
      }).join('')
    }
    steps.querySelectorAll('button').forEach((b,n)=>b.setAttribute('aria-current',n===i?'step':'false'))
    $('#retirePrev').disabled=i===0
    $('#retireNext').disabled=i===rows.length-1
    $('#retireDiff').hidden=!shift
    $('output').textContent=`${i+1} / ${rows.length} · ${row.op}`
    const other=shift?model.broken[i]:null
    const records=[`正常  ${row.raw}`,...(other?[`注错  ${other.raw}`]:[])]
    $('.rtDisplay').innerHTML=`
      <div class="rtInstruction"><b>PC ${shortPC(row.pc)} · ${row.assembly||row.op}</b>
        <small>${row.word?'机器码 0x'+row.word:'写入总线 0x'+row.data}</small></div>
      ${shift?shiftPanel(model,row,i,ic):memoryPanel(rows,row)}
      <details class="rtRaw"><summary>查看本条日志</summary><pre>${esc(records.join('\n'))}</pre></details>`
  }
  host.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b||b.disabled||!host.contains(b))return
    if(b.dataset.rtMode) {
      if(b.dataset.rtMode===mode)return
      mode=b.dataset.rtMode
      i=0
    } else if(b.dataset.rtStep!==undefined)i=Number(b.dataset.rtStep)
    else if(b.id==='retirePrev')i--
    else if(b.id==='retireNext')i++
    else if(b.id==='retireDiff')i=model.first
    else return
    draw()
    if(b.id==='retireDiff'||b.disabled)$('[aria-current="step"]').focus({preventScroll:true})
  })
  host.addEventListener('keydown',e=>{
    if(!e.target.closest('[data-rt-step]')||e.altKey||e.ctrlKey||e.metaKey)return
    const last=model[mode].length-1
    const next={ArrowLeft:Math.max(0,i-1),ArrowRight:Math.min(last,i+1),Home:0,End:last}[e.key]
    if(next===undefined)return
    e.preventDefault()
    i=next
    draw()
    $('[aria-current="step"]').focus({preventScroll:true})
  })
  draw()
  host.dataset.state='ready'
}

export function retireWidget(project,{esc,ic,text}) {
  if(project?.id!=='rv32i')return ''
  const token=String(++instance)
  requestAnimationFrame(async()=>{
    const host=document.querySelector('#retireLab')
    if(host?.dataset.instance!==token)return
    try {
      const keys=[project.logKey,...['fault','upstream'].map(name=>
        project.files.find(f=>f.path===`logs/rv32i.${name}.log`)?.key)]
      if(keys.some(k=>!k))throw Error('Missing key')
      const logs=await Promise.all(keys.map(k=>text(k)))
      if(host.isConnected)mount(host,parseEvidence(...logs),{esc,ic})
    } catch {
      if(!host.isConnected)return
      host.dataset.state='error'
      host.innerHTML='<p role="alert">未能核对三份回放日志。请刷新页面，或在项目文件中查看原始记录。</p>'
    }
  })
  return `<section id="retireLab" data-instance="${token}" data-state="loading" aria-label="RV32I 逐条回放">正在读取正常、注错和复位对照日志…</section>`
}
