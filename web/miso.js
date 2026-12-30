// Guided comparison of one observed sample at a time. Never display the complete RESULT.
let serial=0
const lessons=['sv-miso-release','sv-miso-share']
const requireData=ok=>{if(!ok)throw Error('SPI trace')}
const bit=v=>v==='1'?'1':'0'
const resolve=(a,b)=>a==='Z'?b:b==='Z'||a===b?a:'X'
async function readPinned(text,key,expected){
  const raw=(await text(key)).replaceAll('\r\n','\n')
  const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(raw))
  requireData([...new Uint8Array(digest)].map(v=>v.toString(16).padStart(2,'0')).join('')===expected)
  return raw
}

async function readTrace(lesson,item,text,share){
  requireData(item?.lesson===lesson.id&&item.id===lesson.id.slice(3)&&item.key&&item.logKey&&item.key!==item.logKey)
  const [source,log]=await Promise.all([readPinned(text,item.key,item.sourceSha),readPinned(text,item.logKey,item.logSha)])
  requireData(source.includes('baby_spi_top dut(')&&log.startsWith('SHA256 '+item.sourceSha+' '+item.file+'\n')&&
    log.includes('xsim v2023.2')&&log.includes('$finish called at time')&&log.includes('Exiting xsim at'))
  const rows=[]
  for(const [n,raw] of log.split('\n').entries()){
    if(!/^(OBS|BIT|HANDOFF) /.test(raw))continue
    const [kind,...pairs]=raw.split(' ')
    const row=Object.fromEntries(pairs.map(p=>p.toUpperCase().split('=').map((v,i)=>i?v:v.toLowerCase())))
    requireData(row.ns&&/^\d+$/.test(row.ns)&&['0','1','Z'].includes(row.pin))
    if(!share){
      requireData(kind==='OBS'&&row.want===row.pin&&row.bits===bit(row.seen)+bit(row.want)&&
        row.strict===String(+(row.seen!==row.want))&&row.neq===(row.want==='Z'?'X':'0'))
    }else{
      requireData(row.bus===resolve(row.pin,row.peer))
      if(kind==='HANDOFF')requireData(rows.length===8&&row.pin==='Z'&&row.peer==='1')
      else requireData(kind==='BIT'&&+row.pos===7-rows.length&&row.pin==='10110101'[rows.length]&&row.bit===bit(row.bus))
    }
    rows.push({...row,kind,no:n+1,raw})
  }
  const times=share?[761,841,921,1001,1081,1161,1241,1321,1411]:[121,761,1401,1411,1421,1431]
  requireData(rows.length===times.length&&times.every((ns,i)=>+rows[i].ns===ns))
  return rows
}

function lessonStep(row){
  const {kind,pin,seen,want,bits,bus,peer}=row
  if(kind==='OBS'){
    const z=want==='Z'
    return {
      label:row.cs_n==='1'?'已撤选':row.ns==='121'?'发送报头':'读编号首位',
      signals:[['引脚 pin',pin],['副本 seen',seen],['期望 want',want]],
      intro:z?'从机已释放线路。日志中的 seen 对应监视器副本 watched，测试台只改变副本。':'从机已被选中。日志中的 seen 对应监视器副本 watched。',
      question:'把 seen 和 want 依次存入 bit，得到哪一对？',values:['00','01','10','11'],answer:bits,
      hint:'左位记副本，右位记期望。bit 只有 0、1，遇到 Z 会记为 0。',
      show:`写进 bit 后，副本为 ${bits[0]}，期望为 ${bits[1]}。${z?'期望中的 Z 已经消失。':''}`,
      next:'哪些检查器在这一拍会报错？',
      tests:[
        ['普通不等分支','if (watched != want)',row.neq==='1',z?'与 Z 做普通不等得到 X，if 不进入真分支。':'两个已知值相同，普通不等得到 0。'],
        ['两侧先转 bit','data_bit != want_bit',bits[0]!==bits[1],`转换后比较的是 ${bits[0]} 和 ${bits[1]}。`],
        ['保留四态','watched !== want',row.strict==='1',`四态比较区分 ${seen} 与 ${want} 的实际状态，结果为 ${row.strict}。`]
      ]
    }
  }
  const hand=kind==='HANDOFF'
  const same=pin===peer
  return {
    label:hand?'合法交接':`读取 B5 · 第 ${row.pos} 位`,
    signals:[['从机 pin',pin],['另一端 peer',peer],['总线 bus',bus]],
    intro:hand?'本从机撤选后，另一端可以单独接手。这里只核对交接状态。':'两端以相同强度驱动共享线。读取 ID 时，只允许本从机驱动。',
    question:'两路同时接到这条线上，bus 应该是多少？',values:['0','1','X','Z'],answer:bus,
    hint:'Z 表示这一端让出线路。两端都驱动时，同值保持原值，等强反向得到 X。',
    show:hand?'另一端单独驱动，bus 为 '+bus+'。交接不计入八位读数据。':
      (peer==='Z'?'只有本从机在驱动。':same?'两路都在驱动相同的值。':'两个等强驱动值相反。')+
      `总线为 ${bus}，写入 bit 后为 ${row.bit}，本位期望为 ${pin}。`,
    next:hand?'交接时，哪些描述成立？':'哪些检查器在这一拍会报错？',
    tests:hand?[
      ['本从机已释放',"miso === 1'bz",pin==='Z','只看本从机的原引脚，Z 表示已释放。'],
      ['另一端在驱动',"peer !== 1'bz",peer!=='Z','另一端此时主动输出 1。'],
      ['整条线已空闲',"shared_line === 1'bz",bus==='Z','合法交接后仍有一端驱动，合并后的线不为 Z。']
    ]:[
      ['驱动重叠','!cs_n && peer_en',peer!=='Z','读取时片选有效。只要另一端也在驱动，就发生重叠，即使电平相同。'],
      ['四态数据错误','bus !== ID[pos]',bus!==pin,'按四态比较总线和期望。X 与已知的 0 或 1 都不同。'],
      ['先转 bit 再比较','captured != ID[pos]',row.bit!==pin,`转换后拿 ${row.bit} 与期望 ${pin} 比。若原值是 X，它在这里已变成 0。`]
    ]
  }
}

function mount(root,rows,share,esc){
  const by=id=>root.querySelector('#miso'+id)
  const btn=(id,title,attr='')=>`<button type="button" id="miso${id}" ${attr}>${title}</button>`
  const clear=()=>({pick:'',answers:[null,null,null],checked:false})
  const work=rows.map(clear)
  let at=share?1:2
  root.innerHTML=`<div class="miHead"><h3>${share?'两路驱动，一条线':'从引脚到两态记录'}</h3><small>XSim 2023.2 · 实测</small></div>
    <p>选一个时刻，先读信号，再判这一行。最后到预测题里自己合计。</p>
    <div id="misoTimes" aria-label="选择采样时刻">${rows.map((r,i)=>btn('Time'+i,
      `<b>${r.ns} ns</b><small>${share?(r.kind==='HANDOFF'?'交接':'第 '+r.pos+' 位'):(r.cs_n==='1'?'已撤选':'已选中')}</small>`,
      `data-time="${r.ns}"`)).join('')}</div>
    <div class="miHead"><b id="misoCurrent" tabindex="-1"></b><div>${btn('Prev','上一处')}${btn('Next','下一处')}</div></div>
    <div id="misoSignals"></div><p id="misoIntro"></p>
    <div class="miTitle" id="misoQuestion"></div>
    <div id="misoOptions"></div>
    <p id="misoHint" role="status"></p>
    <div id="misoSecond" hidden>
      <div class="miTitle" id="misoJudge"></div>
      <div id="misoTests">${[0,1,2].map(i=>`<div data-test="${i}"><div><b></b><code></code></div>
        <div>${btn('Yes'+i,'是')}${btn('No'+i,'否')}</div><small></small></div>`).join('')}</div>
      <div class="miHead">${btn('Check','核对这一行')}${btn('Again','重新判断')}</div>
      <p id="misoVerdict" role="status"></p>
      ${btn('Advance','下一处待判读','hidden')}
      <details id="misoEvidence" hidden><summary>查看这条原始记录</summary><pre id="misoRaw"></pre></details>
    </div>`
  const optionSet=lessonStep(rows[0]).values
  by('Options').innerHTML=optionSet.map(value=>btn('Pick'+value,value,`data-value="${value}"`)).join('')
  const pressed=(id,on)=>by(id).setAttribute('aria-pressed',String(on))
  function nextUnanswered(){
    for(let k=1;k<rows.length;k++){
      const i=(at+k)%rows.length,w=work[i]
      if(!w.checked||!lessonStep(rows[i]).tests.every((item,j)=>w.answers[j]===item[2]))return i
    }
    return -1
  }
  function paint(){
    const r=rows[at],step=lessonStep(r),w=work[at]
    const correct=w.pick===step.answer
    const solved=correct&&w.checked&&step.tests.every((v,i)=>w.answers[i]===v[2])
    Object.assign(root.dataset,{ns:r.ns,phase:solved?'done':correct?'judge':'sample'})
    rows.forEach((_,i)=>pressed('Time'+i,at===i))
    by('Prev').disabled=at===0
    by('Next').disabled=at===rows.length-1
    by('Current').textContent=r.ns+' ns · '+step.label
    by('Signals').innerHTML=step.signals.map(([name,level],i)=>{
      const val=share&&i===2&&!correct?'?':level
      return `<div><span>${esc(name)}</span><b data-level="${esc(val)}">${esc(val)}</b></div>`
    }).join('')
    by('Intro').textContent=step.intro
    by('Question').textContent='1 · '+step.question
    optionSet.forEach(v=>pressed('Pick'+v,w.pick===v))
    by('Hint').textContent=correct?'判断正确。'+step.show:w.pick?'再试一次。'+step.hint:''
    by('Hint').dataset.ok=String(correct)
    by('Second').hidden=!correct
    by('Verdict').textContent=''
    by('Evidence').hidden=!solved
    by('Advance').hidden=!solved||nextUnanswered()===-1
    by('Raw').textContent=solved?`L${r.no}  ${r.raw}`:''
    if(!solved)by('Evidence').open=false
    by('Judge').textContent='2 · '+step.next
    let missing=0
    step.tests.forEach(([label,expr,target,hint],i)=>{
      const div=by('Tests').children[i]
      div.querySelector('b').textContent=label
      div.querySelector('code').textContent=expr
      for(const yes of [true,false]){
        const key=(yes?'Yes':'No')+i
        pressed(key,w.answers[i]===yes)
        by(key).setAttribute('aria-label',label+'，'+(yes?'是':'否'))
      }
      const hit=w.answers[i]===target
      if(w.answers[i]===null)missing++
      div.dataset.hit=w.checked?String(hit):''
      div.querySelector('small').textContent=w.checked?(hit?'正确。':'再想一下。')+hint:''
    })
    by('Check').disabled=!!missing
    if(correct)by('Verdict').textContent=solved?'本行核对通过。可以打开原始记录，或切换到另一个时刻。':
      w.checked?'对照提示修改后，再核对一次。':missing?'还有 '+missing+' 项待判断。':'选择完毕，点「核对这一行」。'
  }
  function go(i){
    at=i
    by('Evidence').open=false
    paint()
  }
  rows.forEach((_,i)=>by('Time'+i).onclick=()=>go(i))
  by('Prev').onclick=()=>go(at-1)
  by('Next').onclick=()=>go(at+1)
  optionSet.forEach(v=>by('Pick'+v).onclick=()=>{
    if(work[at].pick!==v)work[at]={...clear(),pick:v}
    paint()
  })
  for(let i=0;i<3;i++)for(const yes of [true,false])by((yes?'Yes':'No')+i).onclick=()=>{
    work[at].answers[i]=yes
    work[at].checked=false
    paint()
  }
  by('Check').onclick=()=>{work[at].checked=true;paint()}
  by('Advance').onclick=()=>{
    const i=nextUnanswered()
    if(i!==-1){
      go(i)
      by('Current').focus({preventScroll:true})
      by('Current').scrollIntoView({block:'center'})
    }
  }
  by('Again').onclick=()=>{work[at]=clear();paint();by('Pick'+optionSet[0]).focus()}
  paint()
  root.dataset.state='ready'
}

export function misoWidget(lesson,{text,ic,esc},exercise){
  if(!lessons.includes(lesson?.id))return ''
  const id=++serial,share=lesson.id===lessons[1]
  requestAnimationFrame(async()=>{
    const root=document.querySelector(`#misoLab[data-instance="${id}"]`)
    if(!root)return
    try{
      const rows=await readTrace(lesson,exercise,text,share)
      if(root.isConnected)mount(root,rows,share,esc)
    }catch{
      root.dataset.state='error'
      root.innerHTML='<p role="alert">SPI 练习源码或日志与存档不符，暂时无法判读。请核对两份文件后重试。</p>'
    }
  })
  return `<section id="misoLab" data-instance="${id}" data-state="loading" data-mode="${share?'share':'release'}" aria-label="SPI 实测单点判读">正在核对实验源码与记录…</section>`
}
