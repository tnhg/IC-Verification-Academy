// Pick an observed boundary. Predict the relationship before showing the data.
let serial=0
const check=ok=>{if(!ok)throw Error('FIR observation')}
const origin='DUT https://github.com/Albin-cleatus/fixed-point-fir-rtl @ fd5a9d164efe89226ded684aa08eb67d785291bf'
const rtl=[
  'RTL 08d39ac240239c809dd37ef025aa7e6c8bcd33b0d37b5dc2b01e5a9217e58368 rtl/fir4.sv',
  'RTL 253515f6a9204d61defc447a5c2ca23459438d65ce3df612b23e0fb2633df71c rtl/fir4_pipeline.v'
]
async function read(text,key,sha){
  const raw=(await text(key)).replaceAll('\r\n','\n')
  const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(raw))
  check([...new Uint8Array(digest)].map(v=>v.toString(16).padStart(2,'0')).join('')===sha)
  return raw
}
const fields=s=>Object.fromEntries(s.split(' ').slice(1).map(p=>{
  const [key,v]=p.split('=')
  return [key,key==='taps'?v.split(',').map(Number):Number(v)]
}))

async function measured(lesson,item,text,rails){
  check(item?.id===lesson.id.slice(3)&&item.lesson===lesson.id&&item.key&&item.logKey&&item.key!==item.logKey)
  const [source,log]=await Promise.all([read(text,item.key,item.sourceSha),read(text,item.logKey,item.logSha)])
  check(source.includes(rails?'fir4_pipeline dut(':'fir_math #(.OPT(1))')&&
    log.startsWith(`SHA256 ${item.sourceSha} ${item.file}\n${origin}\n${rtl[+rails]}\n`)&&
    log.includes('xsim v2023.2')&&log.includes('$finish called at time')&&log.includes('Exiting xsim at'))
  const lines=log.split('\n'), rows=[]
  lines.forEach((line,i)=>{
    if(!line.startsWith(rails?'STAGE ':'POINT '))return
    const p=fields(line)
    if(!rails){
      const [a,b,c,d]=p.taps
      check(p.w===a+3*b+3*c+d&&p.raw===p.w*4096&&p.shift===Math.floor(p.w/8)&&
            p.div===Math.trunc(p.w/8)&&p.ns===p.w+262145)
      rows.push({...p,value:p.w,answer:Math.sign(p.shift-p.div)+1,source:`${i+1}  ${line}`})
    }else{
      check(lines[i+1].startsWith('GAIN '))
      const g=fields(lines[i+1]),wide=2*p.x,late=wide<<16>>16
      check(p.a===wide&&p.b===wide&&p.sum===8*p.x&&p.k===(p.x+32768)*4+3&&p.ns===16+10*p.k&&
        g.k===p.k&&g.ns===p.ns+19&&g.y===p.x&&g.raw===p.sum*4096&&g.wide===wide&&
        g.late===late&&g.sat===Math.min(32767,Math.max(-32768,wide)))
      rows.push({...p,g,value:p.x,answer:Math.sign(wide-g.sat)+1,source:`${i+1}  ${line}\n${i+2}  ${lines[i+1]}`})
    }
  })
  const points=rails?[-32768,-16386,-16385,-16384,-16383,-1,0,1,16382,16383,16384,16385,32767]:
    [-262144,...Array.from({length:19},(_,i)=>i-9),262136]
  check(points.length===rows.length&&points.every((v,i)=>v===rows[i].value))
  return rows
}

function mount(root,rows,rails){
  const node=id=>root.querySelector('#firFixed'+id)
  const btn=(key,label)=>`<button type="button" id="firFixed${key}">${label}</button>`
  const options=rails?['低于下限','范围内','高于上限']:['右移更小','相同','右移更大']
  const solved=new Set()
  let at=rows.findIndex(p=>p.value===(rails?16383:-7))
  root.innerHTML=`
    <div class="fxTop"><h3>${rails?'守住输出的符号':'同一个商，两种取整'}</h3><small>XSim 2023.2 · 实测</small></div>
    <div class="fxNav">${btn('Prev','上一个')}
      <select id="firFixedPoint" aria-label="选择实测边界">${rows.map((p,i)=>`<option value="${i}">${rails?'y':'w'} = ${p.value}</option>`).join('')}</select>${btn('Next','下一个')}
    </div>
    <p id="firFixedInput"></p>
    <b>${rails?'乘 2 的宽值落在哪里？':'右移和有符号整数除法相比，哪种更小？'}</b>
    <div class="fxOptions">${options.map((v,i)=>btn('Pick'+i,v)).join('')}</div>
    <p id="firFixedHint" role="status"></p>
    <div id="firFixedResult" hidden>
      <div id="firFixedPlot"></div>
      <div id="firFixedValues"></div>
      <p id="firFixedWhy"></p>
      <details id="firFixedDetails"><summary>看实测行和采样时间</summary><pre id="firFixedTrace"></pre></details>
      ${btn('Again','再猜一次')}
    </div>
    <small id="firFixedCount"></small>`
  function reveal(p){
    const label=(name,n)=>`<div>${name}<strong>${n}</strong></div>`
    if(rails){
      const g=p.g
      const bits=(g.wide&131071).toString(2).padStart(17,'0')
      node('Plot').innerHTML=`<div class="fxBits"><span>${bits[0]}</span><b>${bits[1]}</b>${bits.slice(2)}</div>
        <small>从左读，第一位是保护位，第二位是保留 16 位后的符号。</small>`
      node('Values').innerHTML=label('宽值',g.wide)+label('先截断',g.late)+label('饱和',g.sat)
      node('Why').textContent=bits[0]===bits[1]?'前两位相同。删去一位后仍保留原符号，结果在范围内。':
        '前两位不同。删掉保护位会改变符号。按宽值判断，应当钳在'+(g.wide<0?'下限 −32768。':'上限 32767。')
    }else{
      const l=p.shift,x=p.w/8
      node('Plot').innerHTML=`<div class="fxRuler"><i style="left:${(x-l)*100}%"></i></div><div class="fxEnds"><span>${l}</span><span>${l+1}</span></div>`
      node('Values').innerHTML=label('商',x)+label('右移',p.shift)+label('除法',p.div)
      node('Why').textContent=x===l?'圆点刚好落在整数上，两种取整结果一致。':
        x<0?'圆点在 0 左边。右移取左边界，除法取靠近 0 的右边界。':
        '圆点在 0 的右侧。向下和向零都会到左边界。'
    }
    node('Trace').textContent=p.source
    node('Result').hidden=false
  }
  function paint(){
    const p=rows[at],done=solved.has(at)
    root.dataset.index=at
    root.dataset.value=p.value
    root.dataset.solved=String(done)
    node('Point').value=at
    node('Prev').disabled=at===0
    node('Next').disabled=at===rows.length-1
    node('Input').textContent=rails?
      `第 ${p.k} 号样本，四格均为 ${p.x}。原件输出 y=${p.x}。外接增益乘 2，接收范围是 −32768 到 32767。`:
      `四格为 ${p.taps.join('、')}。加权和 w=${p.w}，raw=${p.raw}。把 w 除以 8，先判断商在数轴上的位置。`
    node('Result').hidden=!done
    node('Details').open=false
    for(const id of ['Plot','Trace','Why','Values'])node(id).textContent=''
    options.forEach((_,i)=>node('Pick'+i).setAttribute('aria-pressed',String(done&&i===p.answer)))
    node('Hint').textContent=done?'判断正确。':''
    if(done)reveal(p)
    node('Count').textContent=`本次已核对 ${solved.size} / ${rows.length} 个实测点。可直接选点，不用全部完成。`
  }
  options.forEach((_,i)=>{
    node('Pick'+i).onclick=()=>{
      if(i===rows[at].answer){solved.add(at);paint();return}
      solved.delete(at);paint()
      node('Hint').textContent=rails?
        '再算一次。先把有符号值乘 2，恰好等于任一边界仍在范围内。':
        '再试一次。带符号算术右移向下取整，整数除法向零取整。能整除时会怎样？'
    }
  })
  node('Point').onchange=e=>{at=+e.target.value;paint()}
  node('Prev').onclick=()=>{if(at>0){at--;paint()}}
  node('Next').onclick=()=>{if(at<rows.length-1){at++;paint()}}
  node('Again').onclick=()=>{solved.delete(at);paint();node('Pick0').focus()}
  paint()
  root.dataset.state='ready'
}

export function firFixedWidget(lesson,{text,ic,esc},exercise){
  if(!['sv-fir-floor','sv-fir-rails'].includes(lesson?.id))return ''
  const id=++serial,rails=lesson.id==='sv-fir-rails'
  requestAnimationFrame(async()=>{
    const root=document.querySelector(`#firFixedLab[data-instance="${id}"]`)
    if(!root)return
    try{
      const rows=await measured(lesson,exercise,text,rails)
      if(root.isConnected)mount(root,rows,rails)
    }catch{
      root.dataset.state='error'
      root.innerHTML='<p role="alert">FIR 练习源码或日志与归档不符。请核对原始文件后重试。</p>'
    }
  })
  return `<section id="firFixedLab" data-instance="${id}" data-mode="${rails?'rails':'floor'}" data-state="loading" aria-label="定点数边界判读">正在核对原版 RTL 来源与实测点…</section>`
}
