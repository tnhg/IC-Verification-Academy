// Align by frame role and active edge. Separate measured MOSI checks from receive-side checks.
let serial=0
const plans={
  'pck-order':['发送和接收共用位序设置，先比较线上地址，再看解包。','两组都从位数组的第一个元素开始发送。big=0 让地址和数据各自低位先行。','故障组收到 669，沿用错误位序反解仍能还原字段。独立的引脚检查从第 2 拍就发现不符。'],
  'pck-align':['两个存储字节能装下这帧。请留意片选期间到底有几个有效沿。','两个字节都是 00 和 10。只需要第二个字节的高四位。故障组把两个字节的全部容量当作发送长度。','第 13 拍起又移入四个零，最后的窗口从 001 变成 010。仅解包前十二拍不会察觉这种超长帧。'],
  'pck-swap':['检查发送和接收是否按同一顺序解释三个字段。','两组都从方向位开始发送，先发 3 位地址，再发 8 位数据。','引脚逐位一致，故障组解包却先取八位作数据，再取三位作地址。计数仍为 12，不能代替字段检查。']
}
const ensure=ok=>{if(!ok)throw Error('Invalid packing evidence')}
const norm=s=>s.replace(/\r\n/g,'\n')
const binary=(h,n)=>parseInt(h,16).toString(2).padStart(n,'0')
const hex=(bits,n=3)=>parseInt(bits,2).toString(16).toUpperCase().padStart(n,'0')
const flip=s=>[...s].reverse().join('')
async function digest(s){
  const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(norm(s)))
  return Array.from(new Uint8Array(bytes),v=>v.toString(16).padStart(2,'0')).join('')
}
function split(bits,mode){
  const swap=mode==='data',rev=mode==='lsb'
  let addr=swap?bits.slice(9,12):bits.slice(1,4),data=swap?bits.slice(1,9):bits.slice(4,12)
  const parts=swap?[bits[0],data,addr]:[bits[0],addr,data]
  if(rev){addr=flip(addr);data=flip(data)}
  return {parts,addr:String(parseInt(addr,2)),data:hex(data,2)}
}
function decode(log,ex,j){
  const lines=[]
  norm(log).split('\n').forEach((raw,i)=>{
    const tag=raw.startsWith('PCK_')?raw.split(' ')[0].slice(4):
      raw.startsWith('RESULT ')?'RESULT':/^UVM_INFO .*\[TEST_DONE\]/.test(raw)?'DONE':
      /^UVM_ERROR .*\[PACK_CHECK\]/.test(raw)?'ERROR':''
    if(!tag)return
    const values=Object.fromEntries([...raw.matchAll(/\b(\w+)=(\S+)/g)].map(m=>[m[1],m[2]]))
    lines.push({tag,rawLine:raw,line:i+1,...values})
  })
  const begin=lines.shift(),stream=lines.shift(),pins=[]
  ensure(begin.tag==='BEGIN'&&begin.case===ex.id&&+begin.fault===j&&begin.write==='1')
  const want='0'+Number(begin.addr).toString(2).padStart(3,'0')+binary(begin.data,8)
  ensure(hex(want)===begin.expected.toUpperCase()&&stream.tag==='STREAM'&&stream.bits==='12'&&stream.bytes==='2')
  while(lines[0]?.tag==='PIN')pins.push(lines.shift())
  const frame=lines.shift(),rx=lines.shift(),tail=lines
  ensure(frame.tag==='FRAME'&&rx.tag==='DECODE'&&pins.length===+frame.count&&pins.length===+stream.clocks)
  pins.forEach((r,i)=>ensure(+r.edge===i+1&&+r.ns===15+10*i&&r.want===(want[i]??'-1')&&/^[01]$/.test(r.got)))
  const wire=pins.map(r=>r.got).join(''),first=wire.slice(0,12),mismatch=pins.findIndex(r=>r.got!==r.want)+1
  ensure(hex(first)===frame.first.toUpperCase()&&hex(wire.slice(-12))===frame.last.toUpperCase()&&
    first===binary(stream.raw,12)&&mismatch===+frame.mismatch&&+frame.bad===Number(wire!==want))
  const parsed=split(first,rx.swap==='1'?'data':stream.big==='0'?'lsb':'addr')
  ensure(rx.write==='1'&&rx.used==='12'&&parsed.data===rx.data.toUpperCase()&&parsed.addr===rx.addr&&
    +rx.bad===Number(rx.data!==begin.data||rx.addr!==begin.addr))
  ensure(tail.length===2+j&&tail[0].tag==='DONE'&&tail[1].tag==='RESULT'&&(!j||tail[2].tag==='ERROR'))
  const result=tail[1]
  ensure(result.rawLine===(j?ex.faultResult:ex.result)&&result.edges===frame.count&&result.first_bad===frame.mismatch&&
    result.wire_bad===frame.bad&&result.decoded_bad===rx.bad&&result.end_ns===rx.ns&&rx.ns===frame.ns)
  return {begin,stream,pins,frame,rx,tail,want,first}
}
function align(runs){
  const steps=[]
  const add=(tag,label,cols,n=0)=>steps.push({tag,label,n,rows:cols.map(c=>Array.isArray(c)?c:c?[c]:[])})
  add('INTRO','起点',[null,null])
  add('BEGIN','字段',runs.map(r=>r.begin))
  add('STREAM','打包',runs.map(r=>r.stream))
  const longest=Math.max(...runs.map(r=>r.pins.length))
  for(let i=0;i<longest;i++)add('PIN','第 '+(i+1)+' 拍',runs.map(r=>r.pins[i]),i+1)
  add('FRAME','帧长',runs.map(r=>r.frame))
  add('DECODE','解包',runs.map(r=>r.rx))
  add('RESULT','汇总',runs.map(r=>r.tail))
  return steps
}
const label=i=>i===0?'方向':i<4?'地址':i<12?'数据':'额外'
function panel(run,j,steps,step,esc){
  const s=steps[step],final=['FRAME','DECODE','RESULT'].includes(s.tag),decoded=['DECODE','RESULT'].includes(s.tag)
  const pins=run.pins.slice(0,final?run.pins.length:s.n)
  const firstBad=pins.find(r=>r.got!==r.want),expected=step>0?run.want:''
  const bits=Array.from({length:16},(_,i)=>{
    const r=pins[i],bad=r&&r.want!==r.got
    const cell=bad?'bad':r?'same':i>=12?'spare':'waiting'
    const v=r?r.got:'·'
    let ref=expected[i]??'–'
    const note='第 '+(i+1)+' 拍，'+label(i)+'，要求 '+ref+'，实测 '+v
    return `<span data-cell="${cell}" data-now="${s.n===i+1}" aria-label="${note}" title="${note}"><small>${i+1}</small><i>${ref}</i><b>${v}</b></span>`
  }).join('')
  const stream=run.stream,frame=run.frame,rx=run.rx
  const at=s.rows[j][0]?.ns??(s.tag==='RESULT'?run.tail[1].end_ns:null)
  const status=!step?'等待开始':at?at+' ns':'本组已停止采样'
  const fault=!!firstBad||decoded&&rx.bad==='1'
  const sample=pins.at(-1)
  const text={
    INTRO:'先按约定写出有效的 12 位。',
    BEGIN:'写地址 '+run.begin.addr+'，数据 '+run.begin.data.toUpperCase()+'，期望 '+run.begin.expected.toUpperCase(),
    STREAM:'原始位串 '+stream.raw.toUpperCase()+' · 计划发送 '+stream.clocks+' 拍',
    PIN:sample&&sample.edge===String(s.n)?'第 '+s.n+' 拍 · '+label(s.n-1)+(sample.want==='-1'?'超出帧长':'，要求 '+sample.want+'，采到 '+sample.got):'没有新的有效沿。',
    FRAME:'前 12 位 '+frame.first.toUpperCase()+' · 末 12 位 '+frame.last.toUpperCase(),
    DECODE:'消耗 '+rx.used+' 位，地址 '+rx.addr+'，数据 '+rx.data.toUpperCase(),
    RESULT:fault?'报出 PACK_CHECK，核查下方原始记录。':'引脚和解包检查均通过。'
  }[s.tag]
  return `<section class="pckBox" data-bad="${fault}">
    <div class="pckHead"><b>${j?'故障组':'正常组'}</b><span>${status}</span></div>
    <div class="pckLine"><span>有效位 <b>${step>=2?stream.bits:'—'}</b></span>
      <span>存储字节 <b>${step>=2?(stream.b0+' '+stream.b1).toUpperCase():'—'}</b></span>
      <span>已采 <b>${pins.length}</b></span></div>
    <div class="pckBits">${bits}</div>
    <div class="pckLine"><span>引脚首错 <b>${firstBad?'第 '+firstBad.edge+' 拍':final?'无':'—'}</b></span><span>字段核对 <b>${decoded?rx.bad==='1'?'不符':'相符':'—'}</b></span></div>
    <p>${esc(text)}</p></section>`
}
function guide(ex,s){
  if(s.tag==='INTRO')return '三段按时间排列，先送写方向 0，再送 3 位地址、8 位数据。每一步都能展开核对原始记录。'
  if(s.tag==='BEGIN')return '对象 write=1 表示写。线上写命令的第一位取反为 0。三个十六进制数字刚好表示十二位。'
  if(s.tag==='STREAM')return plans[ex.id][1]
  if(s.tag==='FRAME')return '同时看总采样次数、前 12 位和最后 12 位。两组在各自的帧结束时核对，时刻可能不同。'
  if(s.tag==='DECODE')return '两组都只解包前十二个采样位。消耗位数相同，还要检查拆出的地址和数据。'
  if(s.tag==='RESULT')return plans[ex.id][2]
  if(s.n>12)return '正常组在第 12 拍后撤销片选。故障组继续移入填充零，want=-1 表示这一拍不应存在。'
  if(s.n===1)return '第 1 拍是方向位。这个 SPI 项目的写命令应当采到 0。'
  if(s.n<=4)return '地址占第 2 至 4 拍，先送地址最高位。注意接收端也采用错误位序时，往返结果可能恰好相同。'
  return '第 '+s.n+' 拍对应数据位 '+(12-s.n)+'。位号从 7 到 0，实际收到的值还要与期望逐位对齐。'
}
function mount(host,ex,runs,fixture,{ic,esc,lines,modal}){
  const steps=align(runs),last=steps.length-1
  const diff=steps.findIndex(s=>s.rows[0].map(r=>r.rawLine.replace('fault=0','')).join()!==s.rows[1].map(r=>r.rawLine.replace('fault=1','')).join())
  const frame=last-2,decode=last-1
  ensure(diff>0&&diff<=decode)
  const q=selector=>host.querySelector(selector)
  let step=0
  host.innerHTML=`<div class="pckTitle"><h3>${ic('Workflow',18)}一帧到底送了哪些位</h3><button class="more" id="pckFixture">${ic('FileCode',15)}共用测试台</button></div>
    <p>${plans[ex.id][0]}</p>
    <div class="pckSteps" role="group" aria-label="逐拍查看实测记录">${steps.map((s,i)=>'<button data-pck-step="'+i+'">'+s.label+'</button>').join('')}</div>
    <div class="pckNav"><button id="pckPrev" class="sub" aria-label="上一步">${ic('ChevronLeft',16)}</button><b id="pckStamp"></b>
      <button id="pckNext" class="sub" aria-label="下一步">${ic('ChevronRight',16)}</button>
      <button id="pckDiff" class="sub">首处分歧</button><button id="pckFrame" class="sub">检查帧长</button>
      <button id="pckDecode" class="sub">解包字段</button><button id="pckResult" class="sub">最终检查</button></div>
    <small>每格从上到下是拍号、协议要求、实际采样。前 12 格有效，最后 4 格按要求不应采样。红色代表引脚不符或多采。圆点代表还没有实测位。</small>
    <div class="pckStreams"></div><p id="pckNote" role="status"></p>
    <details id="pckCalc"><summary>换个字段顺序试解这一帧</summary><div></div></details>
    <details id="pckRaw"><summary>核对这一步的原始日志</summary><div></div></details>
    <small>XSim 2023.2 · UVM 1.2　地址按十进制显示，数据和窗口为十六进制。两组按同一检查步骤对齐。</small>`
  function trial(mode){
    for(const b of host.querySelectorAll('[data-pck-layout]'))b.setAttribute('aria-pressed',String(b.dataset.pckLayout===mode))
    q('#pckAnswer').innerHTML=runs.map((r,j)=>{
      const x=split(r.first,mode)
      return `<div><b>${j?'故障组':'正常组'}</b>　<code>${x.parts.join('｜')}</code><br><strong>地址 ${x.addr} · 数据 ${x.data}</strong></div>`
    }).join('')
  }
  function render(){
    const s=steps[step]
    host.dataset.step=String(step)
    host.dataset.edge=String(s.n)
    for(const [key,k] of Object.entries({change:diff,frame,decode,report:last}))host.dataset[key]=String(step===k)
    for(const b of host.querySelectorAll('[data-pck-step]'))b.setAttribute('aria-pressed',String(+b.dataset.pckStep===step))
    q('#pckPrev').disabled=step===0
    q('#pckNext').disabled=step===last
    q('#pckStamp').textContent=(step+1)+' / '+steps.length+' · '+s.label
    q('.pckStreams').innerHTML=runs.map((r,j)=>panel(r,j,steps,step,esc)).join('')
    q('#pckNote').textContent=guide(ex,s)
    q('#pckRaw>div').innerHTML=s.rows.map((rows,j)=>`<div><b>${j?'故障组':'正常组'}</b>${rows.map(r=>'<code>'+r.line+'　'+esc(r.rawLine)+'</code>').join('')||'<small>此步无新增记录</small>'}</div>`).join('')
    q('#pckCalc>div').innerHTML=step<frame?'<p>先选择检查帧长，再用实测的前 12 位试解。</p>':`<p>固定前 12 个采样位。选择读取顺序，十六进制数据会随解释改变。试算不改动日志。</p>
      <div class="pckModes"><button data-pck-layout="addr">地址在前</button><button data-pck-layout="data">数据在前</button><button data-pck-layout="lsb">各段低位先行</button></div>
      <small>前两种按高位先行读取，第三种地址仍在前。第一位永远是方向。</small><div id="pckAnswer" role="status"></div>`
    if(step>=frame)trial('addr')
  }
  host.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b||b.disabled)return
    if(b.hasAttribute('data-pck-layout')){trial(b.dataset.pckLayout);return}
    if(b.id==='pckFixture'){
      const [a,z]=({BEGIN:[81,96],STREAM:[97,109],PIN:[49,57],FRAME:[111,117],DECODE:[118,124],RESULT:[127,132]})[steps[step].tag]||[35,46]
      modal('<h2>fixture.sv · 共用测试台</h2><p>第 3–13 行为移位寄存器，第 35–46 行定义字段，第 49–57 行监视引脚。第 97–124 行驱动、比对和解包。</p><div class="codebody full">'+lines(fixture,a,z,true)+'</div>',true)
      const lit=document.querySelector('#dialog .lit')
      if(lit)document.querySelector('#dialog .codebody').scrollTop=lit.offsetTop-55
      return
    }
    const i={pckPrev:step-1,pckNext:step+1,pckDiff:diff,pckFrame:frame,pckDecode:decode,pckResult:last}[b.id]??Number(b.dataset.pckStep)
    if(Number.isInteger(i)&&i>=0&&i<=last){step=i;render()}
  })
  render()
  host.dataset.state='ready'
}
export function packWidget(ex,env){
  const token=++serial
  requestAnimationFrame(async()=>{
    const host=document.querySelector('#packLab[data-pck-token="'+token+'"]')
    if(!host)return
    try{
      const raw=await Promise.all([ex.logKey,ex.faultLogKey,ex.fixtureKey,ex.key].map(k=>env.text(k)))
      const sums=await Promise.all(raw.map(digest))
      const runs=raw.slice(0,2).map((s,j)=>{
        ensure(sums[j]===ex.logDigests[j])
        ensure(norm(s).startsWith('SOURCE src/fixture.sv SHA256 '+sums[2]+'\n'))
        ensure(norm(s).includes('\nSOURCE '+ex.file+' SHA256 '+sums[3]+'\n'))
        return decode(s,ex,j)
      })
      if(host.isConnected)mount(host,ex,runs,raw[2],env)
    }catch{
      if(host.isConnected){
        host.dataset.state='error'
        host.innerHTML='<p role="alert">无法核对打包、采样记录与源码，请重新加载后再试。</p>'
      }
    }
  })
  return '<section id="packLab" data-pck-token="'+token+'" data-state="loading">正在核对打包与逐位采样…</section>'
}
