// Fixed timeline.sv experiment: 256 equal 32-bit samples, then a one-sample
// frame with the same value. TRACE is sampled before the rising edge.
const source='https://github.com/vrctsssundaram/run-length-trace-compressor @ e7fedcefc39cfa2f8ed8e143160e30a5e23f5a0b'
const word='a5a55a5a'
const anchors=[[255,'满段'],[256,'等收'],[257,'暂停'],[259,'送出'],[260,'收尾'],[264,'核账']]
const titles={
  0:'复位',1:'首个样本',255:'段长到顶',256:'尾部等待',257:'下游暂停',258:'继续保持',
  259:'交付首段',260:'接收帧尾',261:'首帧结束',262:'收第二帧',263:'送第二帧',264:'核对总数'
}
const questions={
  256:{ask:'下一拍第一段有效时，输出尾位 ml 应为几？',answers:['0','1'],field:'ml',
    hint:'看第一帧第 256 个样本是否已经握手。第一段只装了前 255 个样本。'},
  258:{ask:'下一拍沿前，已经送出的段数 runs 是多少？',answers:['0','1','2'],field:'runs',
    hint:'先数之前有几拍 mv 和 mr 同时为 1。第 259 拍的上升沿还没有发生。'},
  259:{ask:'下一拍沿前，已经接收的样本数 samples 是多少？',answers:['255','256'],field:'samples',
    hint:'第 259 拍送出的是旧段。另看输入侧的 sr，第 256 个样本能在本拍被接收吗？'},
  262:{ask:'下一拍的最后一段，段长 mc 应为几？',answers:['1','2'],field:'mc',
    hint:'上一帧已经送出尾段。即使数据相同，下一帧也要从头计数。'}
}
const notes={
  0:'低电平复位，两个计数器清零。ready 为 1 也要等 valid 才有传输。',
  1:'输入提供第一个 32 位样本。沿前 samples 仍为 0，下一行才会变成 1。',
  255:'沿前已经收了 254 个相同样本。这个上升沿再接收一个，段长达到 8 位能表示的最大值 255。',
  256:'输入正在提供第 256 个样本，sl=1 表示它是第一帧的最后一个。段已满，sr=0。编码器准备输出旧段，尾样本必须留在输入端。',
  257:'第一段有效，但下游 mr=0。第一帧的尾样本还在输入端等候，旧段只包含前 255 个样本，ml 应为 0。',
  258:'下游继续暂停。对比前一拍，数据、段长和尾位必须保持，重复看到有效段也不能重复计数。',
  259:'mr 恢复为 1。这个上升沿只送出首段，长度 255，尾位 0。此时输入端仍未准备好。',
  260:'首段已交付。输入端现在才接收第一帧的最后一个样本，sl=1 会让这一段立即结束累积。',
  261:'第二段长度为 1，ml=1。第一帧在这个上升沿交付完毕。输入正在等候的同值样本已经属于下一帧。',
  262:'第二帧只有一个样本。它和上一帧同值，sl 也相同，但这是一次新的输入交接。',
  263:'第三段也是长度 1、ml=1。连续两个同值的尾段分别结束两帧，不能合并。',
  264:'257 个输入样本还原为 255 + 1 + 1。按尾位分成两帧，第一帧 256 个，第二帧 1 个。此时输入和输出都不再有效。'
}
let serial=0

function check(ok){
  if(!ok)throw new Error('Inconsistent RLE timeline')
}

// Verify every column against the stimulus schedule and absolute deadlines.
// Visible values always come from the stored transcript, never the model.
function readTrace(log,fault){
  const lines=log.replace(/\r\n/g,'\n').replace(/\n$/,'').split('\n')
  const command='$ vvp -N timeline.vvp', at=lines.indexOf(command)
  const compile='$ iverilog -g2012 -Wall -s timeline -o timeline.vvp rtl/trace_rle32.sv timeline.sv'
  const mutation='Scratch only: copy s_last before accepting the 256th equal sample'
  const start=at+1, size=fault?258:265
  const fail='EARLY_LAST tick=257 accepted=255 run=0 expected=0 got=1'
  const tail=fault?['FATAL: timeline.sv:43: '+fail,'       Time: 2581  Scope: timeline','EXIT 1','DETECTED rle | '+fail]:
    ['TIMELINE PASS ticks=265 samples=257 runs=3 frames=2','timeline.sv:64: $finish called at 2656 (1s)',
      'EXIT 0','PASS rle | upstream complete | 4 independent probes | synthesis 398 cells']
  check(lines[0]===source && at>=3 && lines.lastIndexOf(command)===at)
  check(lines[at-3]===compile && lines.includes(mutation)===fault)
  check(lines[at-2]==='EXIT 0' && lines[at-1]==='')
  check(lines.slice(start+size).join('\n')===tail.join('\n'))
  check(lines.filter(x=>x.startsWith('TRACE ')).length===size)
  check(lines.filter(x=>x.startsWith('FATAL: timeline.sv:')).length===Number(fault))
  check(lines.filter(x=>x.startsWith('TIMELINE PASS ')).length===Number(!fault))
  const rows=[], sent=[]
  let accepted=0
  for(let t=0;t<size;t++){
    const valid=+(t>=1&&t<=262)
    const take=+((t>=1&&t<=255)||t===260||t===262)
    const emitting=+((t>=257&&t<=259)||t===261||t===263)
    const stopped=fault&&t===257
    const expected={
      tick:t,rst_n:+(t!==0),sv:valid,sr:+(t===0||take||t===264),sd:valid?word:'00000000',sl:+(valid&&t>=256),
      mv:emitting,mr:+(t!==257&&t!==258),md:t>=2?word:'00000000',
      mc:t<=1?0:t<=256?t-1:t<=259?255:emitting,ml:+(t===261||t===263||stopped),
      take,send:+(t===259||t===261||t===263),samples:accepted,runs:sent.length
    }
    const raw=lines[start+t]
    check(raw==='TRACE '+Object.entries(expected).map(([k,v])=>k+'='+v).join(' '))
    const obs=Object.fromEntries(raw.slice(6).split(' ').map(token=>token.split('=')))
    rows.push({t,raw,line:start+t+1,obs,stopped,sent:sent.slice(),fatal:stopped?lines[start+t+1]:null})
    if(stopped)break
    accepted+=+obs.take
    if(obs.send==='1')sent.push({tick:t,mc:obs.mc,ml:obs.ml})
  }
  if(!fault)check(accepted===257 && sent.length===3 && sent.reduce((s,x)=>s+Number(x.mc),0)===accepted)
  return rows
}

function port(row,input){
  const v=row.obs
  const prefix=input?'s':'m'
  const valid=v[prefix+'v']==='1',ready=v[prefix+'r']==='1'
  const handshake=input?'take':'send'
  const pending=input?'等接收':'等下游'
  const action=!valid?'无有效'+(input?'样本':'段'):row.stopped?'沿前停止':ready?(input?'本沿接收':'本沿送出'):pending
  const head=input?'输入样本':'输出段'
  const unit=!valid?'—':input?'第 '+(+v.samples+1)+' 个':'长度 '+v.mc
  const data=valid?v[prefix+'d'].toUpperCase():'—'
  const state=!valid?'idle':row.stopped?'error':ready?'pass':'wait'
  const flags=['v','r','l'].map(end=>{
    const k=prefix+end, value=v[k]
    return '<span data-signal="'+k+'" data-high="'+value+'">'+k+'='+value+'</span>'
  }).join('')
  return '<div class="rlPort" data-side="'+prefix+'" data-status="'+state+'">'+
    '<div><b>'+head+'</b><strong>'+action+'</strong></div>'+
    '<div class="rlPayload"><b>'+unit+'</b><code>'+data+'</code></div>'+
    '<div class="rlBits">'+flags+'<span data-signal="'+handshake+'" data-high="'+v[handshake]+'">'+handshake+'='+v[handshake]+'</span></div></div>'
}

function records(row){
  const {sent,obs:v}=row
  const frames=sent.filter(x=>x.ml==='1').length
  const cards=[0,1,2].map(i=>{
    const done=sent[i], waiting=!done && sent.length===i && v.mv==='1'
    const packet=done||(waiting?v:null)
    const status=done?'已送':waiting?(row.stopped?'报错':'待送'):'未到'
    const state=done?'sent':waiting?(row.stopped?'fault':'active'):'future'
    return '<div data-run="'+i+'" data-status="'+state+'"><small>段 '+(i+1)+' · '+status+'</small>'+
      '<b>'+(packet?'长度 '+packet.mc:'—')+'</b><span>'+(packet?'ml='+packet.ml:'—')+'</span></div>'
  }).join('')
  return '<div class="rlCounts">沿前累计<span>已收 <b data-total="samples">'+v.samples+'</b> 个</span>'+
    '<span>已送 <b data-total="runs">'+v.runs+'</b> 段</span><span>已结束 <b data-total="frames">'+frames+'</b> 帧</span></div>'+
    '<div class="rlRuns">'+cards+'</div>'
}

function mount(host,normal,bad,{esc,ic}){
  const diff=bad.findIndex((x,i)=>x.raw!==normal[i].raw)
  check(diff===257 && bad[diff].fatal)
  const $=s=>host.querySelector(s)
  const button=(id,s)=>'<button type="button" id="'+id+'">'+s+'</button>'
  const choices=normal.map(({t})=>'<option value="'+t+'">第 '+t+' 拍 · '+(titles[t]||'重复输入')+'</option>').join('')
  let t=255,fault=false
  const solved=new Set()
  host.innerHTML='<div class="rlHead"><h3>'+ic('Layers',18)+'255 个样本以后</h3>'+button('rleDiff','定位首错')+'</div>'+
    '<p>第一帧有 256 个相同的 32 位样本，第二帧只有一个，值也相同。点右箭头，找到第 256 个样本真正被接收的时刻。</p>'+
    '<div class="rlJump" role="group" aria-label="关键拍号">'+anchors.map(([n,s])=>
      '<button type="button" data-rle-tick="'+n+'"><b>'+n+'</b>'+s+'</button>').join('')+'</div>'+
    '<div class="rlNav"><button class="sub" type="button" id="rlePrev" aria-label="上一拍">'+ic('ChevronLeft',16)+'</button>'+
    '<select aria-label="选择沿前采样拍号" id="rleScene">'+choices+'</select>'+
    '<button type="button" class="sub" id="rleNext" aria-label="下一拍">'+ic('ChevronRight',16)+'</button></div>'+
    '<div class="rlModes" role="group" aria-label="切换实测记录">'+button('rleNormal','原版')+button('rleFault','注错')+'</div>'+
    '<p id="rleHalt" role="status" hidden></p>'+
    '<div id="rlePorts"></div>'+
    '<p class="rlKey">v 有效，r 就绪，l 帧尾。只有 v 和 r 都为 1，才在上升沿交接。take 看输入，send 看输出。</p>'+
    '<div id="rleRecords"></div>'+
    '<div id="rleExplain" aria-live="polite"></div><div id="rleCompare"></div><div id="rleAsk"></div>'+
    '<details id="rleLog"><summary>核对原始记录与行号</summary>'+
    '<p>每行在上升沿前读取。samples 和 runs 只计之前已经完成的交接。本拍发生的交接要到下一行才能从计数器看见。</p>'+
    '<p>sd、md 是输入和输出的十六进制数据，mc 是输出段长。mv=0 时，md、mc、ml 即使有数值也不能当作有效段。run=0 指从零编号的第一段。</p>'+
    '<div class="rlRaw"></div></details>'
  function render(){
    const n=normal[t], b=bad[t], row=fault?b:n
    const v=row.obs
    const test=!fault&&questions[t]
    host.dataset.tick=String(t)
    host.dataset.mode=fault?'fault':'normal'
    host.dataset.event=t<diff?'matching':t===diff?'mismatch':'normal-only'
    host.dataset.predict=test?(solved.has(t)?'revealed':'open'):'none'
    $('#rleScene').value=String(t)
    $('#rlePrev').disabled=t===0
    $('#rleNext').disabled=row.stopped||t===normal.length-1
    $('#rleNormal').setAttribute('aria-pressed',String(!fault))
    $('#rleFault').setAttribute('aria-pressed',String(fault))
    $('#rleFault').disabled=!b
    for(const btn of host.querySelectorAll('[data-rle-tick]')){
      if(+btn.dataset.rleTick===t)btn.setAttribute('aria-current','step')
      else btn.removeAttribute('aria-current')
    }
    $('#rleHalt').hidden=!row.stopped
    $('#rleHalt').textContent=row.stopped?'第 257 拍上升沿前报错。下游尚未接收第一段，注错组到此终止。切回原版继续。':''
    $('#rlePorts').innerHTML=port(row,true)+port(row,false)
    $('#rleRecords').innerHTML=records(row)
    const note=row.stopped?'前一拍输入尾位 sl=1，但 sr=0。注错组把未接收的尾位提前复制给了第一段。mv 已为 1，检查器立即核对 ml。':
      notes[t]||'沿前已经接收 '+v.samples+' 个。还有空间，这个相同样本将在本沿并入当前段。此时 mv=0，输出端还没有有效段。'
    $('#rleExplain').innerHTML='<b>'+(fault?'注错':'原版')+' · 第 '+t+' 拍</b><p>'+note+'</p>'
    $('#rleCompare').innerHTML=t===diff?
      '<div class="rlPair"><b>原版 ml='+n.obs.ml+'</b><b>注错 ml='+b.obs.ml+'</b></div>'+
      '<p>首处分歧在输出尾位。两组 mc 都是 255，send 都是 0。有效段一旦出现，尾位就必须正确。</p>':
      !b?'注错组没有本拍的采样，仅显示原版。':'两组本拍的接口记录相同。'
    $('#rleAsk').hidden=!test
    $('#rleAsk').innerHTML=!test?'':solved.has(t)?
      '<b>答对了 · '+test.field+'='+normal[t+1].obs[test.field]+'</b><div class="rlOptions">'+
      button('rleInspect','核对第 '+(t+1)+' 拍')+button('rleRetry','再预测')+'</div>':
      '<b>先预测下一拍</b><p>'+test.ask+'</p><div class="rlOptions">'+
      test.answers.map(x=>'<button type="button" data-rle-answer="'+x+'">'+x+'</button>').join('')+
      '</div><p id="rleHint" role="status"></p>'
    const raw=(file,line,text)=>'<div><b>'+file+' 第 '+line+' 行</b><code>'+esc(text)+'</code></div>'
    $('.rlRaw').innerHTML=raw('rle.log',n.line,n.raw)+(b?raw('rle.fault.log',b.line,b.raw):'')+
      (b?.fatal?raw('rle.fault.log',b.line+1,b.fatal):'')
  }
  function seek(k,mode=fault){
    t=k
    fault=mode&&k<=diff
    render()
  }
  $('#rleScene').addEventListener('change',e=>seek(+e.target.value))
  host.addEventListener('click',e=>{
    const btn=e.target.closest('button')
    if(!btn||btn.disabled||!host.contains(btn))return
    const id=btn.id
    if(btn.dataset.rleTick)seek(+btn.dataset.rleTick)
    else if(id==='rlePrev')seek(t-1)
    else if(id==='rleNext'||id==='rleInspect')seek(t+1)
    else if(id==='rleNormal'||id==='rleFault')seek(t,id==='rleFault')
    else if(id==='rleDiff')seek(diff,true)
    else if(id==='rleRetry'){
      solved.delete(t)
      render()
      $('[data-rle-answer]').focus({preventScroll:true})
    }else if(btn.dataset.rleAnswer){
      const test=questions[t]
      if(btn.dataset.rleAnswer===normal[t+1].obs[test.field]){
        solved.add(t)
        render()
        $('#rleInspect').focus({preventScroll:true})
      }else{
        $('#rleHint').textContent='再想一想。'+test.hint
        btn.setAttribute('aria-pressed','true')
      }
    }
  })
  render()
  host.dataset.state='ready'
}

export function rleWidget(project,{text,esc,ic}){
  if(project?.id!=='rle')return ''
  const id=++serial
  requestAnimationFrame(async()=>{
    const host=document.querySelector('#rleLab[data-instance="'+id+'"]')
    if(!host)return
    try{
      const records=project.files?.filter(f=>f.path==='logs/rle.fault.log')
      check(project.logKey&&records?.length===1&&records[0].key)
      const [normal,fault]=await Promise.all([text(project.logKey),text(records[0].key)])
      if(host.isConnected)mount(host,readTrace(normal,false),readTrace(fault,true),{esc,ic})
    }catch{
      if(!host.isConnected)return
      host.dataset.state='error'
      host.innerHTML='<p role="alert">压缩记录核对失败，已停止回放。请检查两份日志中的计数、尾位与结束位置。</p>'
    }
  })
  return '<section id="rleLab" data-state="loading" data-instance="'+id+'" aria-label="游程编码逐拍回放">正在核对帧记录…</section>'
}
