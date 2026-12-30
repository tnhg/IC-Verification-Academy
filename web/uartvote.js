// Every sample and register value is taken from a recorded run. Verify the
// two traces and the independent 320-row sweep before enabling interaction.
const source='https://github.com/Aleksandar1567/uart-receiver-verilog @ 991fd7c52769dd830b940211674890d0226aca8c'
const mutation='Temporary RTL: majority -> middle sample only, sha256=0551c1ab2a49f263016b637734138ec4f2817ee53b21a1be8ed15f28883c320e'
const fail='WORD_MISMATCH cycle=680 expected=96 got=9e parity_err=1 noise=1'
const tail=[
  ['READ cycle=684 rd=1 valid=0 busy=0','TIMELINE PASS samples=33 symbols=11 data=96',
    'timeline.sv:55: $finish called at 6876000 (1ps)','EXIT 0',
    'PASS uartvote | 5 upstream configurations | 4 independent probes | 3 lint runs | 2 SVGs matched'],
  ['FATAL: timeline.sv:49: '+fail,'       Time: 6836000  Scope: timeline','EXIT 1','DETECTED uartvote | '+fail]
]
const labels=['起始','D0','D1','D2','D3','D4','D5','D6','D7','偶校验','停止']
const binary=(v,n=8)=>v.toString(2).padStart(n,'0')
const hex=v=>v.toString(16).padStart(2,'0')
const ones=s=>s.split('1').length-1
const reverse=s=>s.split('').reverse().join('')
const majority=s=>String(+(ones(s)>1))
const noisy=s=>String(+(ones(s)%3!==0))
const splitLines=s=>s.replace(/\r\n/g,'\n').replace(/\n$/,'').split('\n')
let serial=0

function requireValue(ok){
  if(!ok)throw new Error('UART evidence mismatch')
}

function parseTrace(log,bug){
  const lines=splitLines(log)
  const cmd='$ vvp -N timeline.vvp'
  const at=lines.indexOf(cmd)
  requireValue(lines[0]===source && at>3 && at===lines.lastIndexOf(cmd))
  requireValue(/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}\+00:00$/.test(lines[1]) && Number.isFinite(Date.parse(lines[1])))
  requireValue(lines[at-3]==='$ iverilog -g2012 -Wall -s timeline -o timeline.vvp rtl/baud_gen.v rtl/uart_rx.v timeline.sv')
  requireValue(lines[at-2]==='EXIT 0' && lines[at-1]==='' && lines.includes(mutation)===bug)
  requireValue(!lines.slice(0,at).some(s=>/^(SAMPLE |PULSE |DECIDE |AFTER |READ |TIMELINE |FATAL: |PASS |DETECTED )/.test(s)))
  const date=lines[1].slice(0,10)+' '+lines[1].slice(11,19)+' UTC'
  let i=at+1
  const symbols=[]
  const wire='0'+reverse(binary(0x96))+'01'
  let shift=0,acc=0
  for(let tick=0;tick<11;tick++){
    const raw=[]
    function row(tag,fields){
      const text=lines[i++]
      raw.push({text,line:i})
      const values=text.split(' ')
      requireValue(values.shift()===tag)
      const keys=Object.keys(fields)
      requireValue(values.length===keys.length)
      const result={}
      keys.forEach((k,j)=>{
        requireValue(values[j]===k+'='+fields[k])
        result[k]=values[j].slice(k.length+1)
      })
      return result
    }
    const samples=[]
    for(let os=7;os<=9;os++){
      const cycle=tick*64+(os+1)*4
      if(cycle===292)row('PULSE',{cycle:290,tick,wire:1,synced:0})
      samples.push(row('SAMPLE',{tick,cycle,os,wire:wire[tick],synced:cycle===292?'1':wire[tick]}))
    }
    const triple=samples.map(v=>v.synced).join('')
    const cycle=tick*64+40
    const vote=bug?triple[1]:majority(triple)
    const decision=row('DECIDE',{tick,cycle,samples:triple,vote,noisy:noisy(triple)})
    if(tick>=1 && tick<=8)shift=(shift>>1) | (+vote<<7)
    const valid=+(tick===10)
    acc|=+decision.noisy
    const post=row('AFTER',{tick,cycle,shift:hex(shift),acc,par:0,valid,data:valid?hex(shift):'00',
      noise:valid*acc,error:valid*(ones(binary(shift))%2),frame:0,brk:0,overrun:0})
    symbols.push({samples,decision,post,raw})
  }
  const end=tail[+bug]
  requireValue(lines.length===i+end.length && end.every((x,j)=>lines[i+j]===x))
  symbols[10].raw.push({line:i+1,text:lines[i]})
  return {date,symbols}
}

function parseMatrix(log){
  const lines=splitLines(log)
  requireValue(lines.length===320)
  return lines.map((line,i)=>{
    const [os,tx,tick,triple,data,noise,error,frame]=line.split(' ')
    const sender=Math.floor(i/80)%2?'4f':'96'
    const k=Math.floor(i/8)%10
    const bits=reverse(binary(parseInt(sender,16)))
    const original=bits+String(ones(bits)%2)+'1'
    const received=original.slice(0,k)+majority(binary(i%8,3))+original.slice(k+1)
    const want=hex(parseInt(reverse(received.slice(0,8)),2))
    const match=[i<160?8:16,sender,k+1,binary(i%8,3),want,noisy(binary(i%8,3)),
      ones(received.slice(0,9))%2,+!Number(received[9])]
    requireValue(line===match.join(' '))
    return {os,tx,tick,triple,data,noise,error,frame,line:i+1}
  })
}

function matrixPanel(root,rows){
  const $=sel=>root.querySelector(sel)
  const choose=(id,title,options)=>'<label>'+title+'<select id="uartvote'+id+'">'+options.map(
    ([v,s])=>'<option value="'+v+'">'+s+'</option>').join('')+'</select></label>'
  const body=$('#uartvoteMatrix')
  body.innerHTML='<h4>换一组三点样本</h4><p>这里单独查阅原版的 320 组实测数据。点选三个样本，观察接收字节和标志。上方回放保持原样。</p>'+
    '<div class="uvPick">'+choose('Os','采样倍率',[[16,'16 倍'],[8,'8 倍']])+
      choose('Byte','发送字节',[['96','96'],['4f','4F']])+
      choose('Slot','改变位置',labels.slice(1).map((s,i)=>[i+1,s]))+'</div>'+
    '<div class="uvSwitch">'+[0,1,2].map(i=>'<button type="button" data-vote-bit="'+i+'"></button>').join('')+'</div>'+
    '<div id="uartvoteLookup" role="status"></div>'+
    '<div class="uvSub"><small id="uartvoteSource"></small><button type="button" id="uartvoteReset">还原 010</button></div>'
  const os=$('#uartvoteOs'),tx=$('#uartvoteByte'),slot=$('#uartvoteSlot')
  slot.value='4'
  let mask=2
  function refresh(){
    const sample=binary(mask,3)
    const row=rows.find(r=>r.os===os.value && r.tx===tx.value && r.tick===slot.value && r.triple===sample)
    body.querySelectorAll('[data-vote-bit]').forEach((b,j)=>{
      const count=+os.value/2-1+j
      b.innerHTML='<span>os '+count+'</span><b>'+sample[j]+'</b>'
      b.setAttribute('aria-pressed',sample[j]==='1')
      b.setAttribute('aria-label','切换第 '+(j+1)+' 个样本，当前为 '+sample[j])
    })
    $('#uartvoteLookup').innerHTML='<b>'+row.tx.toUpperCase()+' · '+labels[+row.tick]+' 取 '+majority(row.triple)+
      '　收到 '+row.data.toUpperCase()+'</b><p>噪声 '+row.noise+'　校验错 '+row.error+'　停止位错 '+row.frame+'</p>'
    $('#uartvoteSource').textContent='samples.txt 第 '+row.line+' 行'
    body.dataset.row=row.line
  }
  body.addEventListener('change',refresh)
  body.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b)return
    if(b.id==='uartvoteReset'){
      os.value='16'
      tx.value='96'
      slot.value='4'
      mask=2
    }else if(b.dataset.voteBit!==undefined)mask^=1<<(2-Number(b.dataset.voteBit))
    refresh()
  })
  refresh()
}

function explain(k,bad){
  if(!k)return '起始位为 0。三个同步样本都低，接收器确认这帧开始。下面的 D0 是第一个要接收的数据位。'
  if(k===4)return 'cycle=290 在线上加入一个周期的高脉冲。经过两级同步，在 cycle=292 采到 1。'+
    (bad?'注错版只取中间样本，cycle=296 错把 D3 判成 1。此时还没发布字节。':
    '两个 0 占多数，D3 仍为 0。虽然数据没变，采样有分歧，内部 acc 记下噪声。')
  if(k===8)return '八个数据位已经收齐。移位寄存器现在是 '+(bad?'9E':'96')+'。还要接收偶校验和停止位。'
  if(k===9)return '发端 96 有四个 1，偶校验位是 0。'+
    (bad?'错误的 9E 有五个 1，校验结果将随接收字节一起发布。':'数据与校验位合起来仍有偶数个 1。现在还要检查停止位。')
  if(k===10)return bad?'停止位判为 1。接收器发布 9E，噪声和偶校验错误都置位。':
    '停止位判为 1，接收数据 96 有效。噪声已记下，偶校验正确。主机随后在 cycle=684 读取并清除 valid。'
  return labels[k]+' 的判决从左边移入，先到的数据向右移动一位。'+
    (k<4?'最早收到的 D0 最后会到达最低位。':'留意 D3 的位置。此前的噪声一直保存在内部 acc 中。')
}

function mount(root,normal,fault,rows,{esc,ic}){
  const first=fault.symbols.findIndex((v,i)=>v.decision.vote!==normal.symbols[i].decision.vote)
  requireValue(first===4)
  const $=s=>root.querySelector(s)
  const button=(id,s)=>'<button type="button" id="uartvote'+id+'">'+s+'</button>'
  let tick=0,bug=false
  root.innerHTML='<div class="uvHead"><h3>'+ic('Activity',20)+' UART · 逐位接收</h3>'+
    '<div>'+button('Diff','跳到首错')+button('Fail','跳到报错')+'</div></div>'+
    '<p class="uvGuide">8E1 · 发送 96 · 最低位先发。按时间顺序点选一个符号，查看三次采样。</p>'+
    '<div class="uvMode">'+button('Normal','原版 · 三点投票')+button('Fault','注错 · 只取中间')+'</div>'+
    '<div class="uvStrip">'+labels.map((s,k)=>'<button type="button" data-uart-tick="'+k+'"><span>'+s+'</span><b></b></button>').join('')+'</div>'+
    '<div class="uvNav">'+button('Prev',ic('ChevronLeft',15)+'上一位')+'<strong id="uartvoteTick" role="status"></strong>'+
      button('Next','下一位'+ic('ChevronRight',15))+'</div>'+
    '<div id="uartvoteSamples"></div><div id="uartvoteVerdict"></div><p id="uartvoteExplain"></p>'+
    '<div id="uartvoteRegister"></div><div id="uartvotePublished"></div><p id="uartvoteHalt" hidden></p>'+
    '<div id="uartvoteCompare"></div>'+
    '<details id="uartvoteLog"><summary>核对本位的两份原始记录</summary>'+
      '<p>tick 是符号编号，cycle 是系统时钟编号。SAMPLE 按同步后的值判读，DECIDE 记录本位判决，AFTER 在上升沿后 1 ns 记录状态。error 是奇偶校验错误标志。</p><div class="uvRaw"></div></details>'+
    '<div id="uartvoteMatrix"></div>'
  matrixPanel(root,rows)
  function raw(r,name){
    return '<div><b>'+name+' · '+esc(r.date)+'</b>'+r.symbols[tick].raw.map(
      v=>'<code>'+v.line+'　'+esc(v.text)+'</code>').join('')+'</div>'
  }
  function render(){
    const active=bug?fault:normal
    const {samples,decision:d,post:p}=active.symbols[tick]
    const stopped=bug && tick===10
    root.dataset.tick=tick
    root.dataset.mode=bug?'fault':'normal'
    $('#uartvoteNormal').setAttribute('aria-pressed',!bug)
    $('#uartvoteFault').setAttribute('aria-pressed',bug)
    $('#uartvotePrev').disabled=tick===0
    $('#uartvoteNext').disabled=tick===10
    root.querySelectorAll('[data-uart-tick]').forEach((b,k)=>{
      b.querySelector('b').textContent=active.symbols[k].decision.vote
      b.setAttribute('aria-label','符号 '+k+' '+labels[k]+' 判为 '+active.symbols[k].decision.vote)
      b.dataset.diff=k===first && bug
      if(k===tick)b.setAttribute('aria-current','step')
      else b.removeAttribute('aria-current')
    })
    $('#uartvoteTick').textContent='tick '+tick+' · '+labels[tick]
    $('#uartvoteSamples').innerHTML=['采样序号 os','系统周期','引脚 wire','同步 synced'].map((label,j)=>
      '<div><span>'+label+'</span>'+samples.map(s=>'<b data-pulse="'+(j===3 && s.synced!==s.wire)+'">'+
        s[['os','cycle','wire','synced'][j]]+'</b>').join('')+'</div>').join('')
    $('#uartvoteVerdict').innerHTML='<span>周期 '+d.cycle+'</span><b>'+d.samples+' → 判为 '+d.vote+
      '</b><span>采样'+(d.noisy==='1'?'有分歧':'一致')+'</span>'
    $('#uartvoteExplain').textContent=explain(tick,bug)
    const count=Math.min(8,tick)
    $('#uartvoteRegister').innerHTML='<div class="uvSub"><b>沿后移位寄存器 · '+p.shift.toUpperCase()+'</b><span>噪声累计 acc '+p.acc+'</span></div>'+
      '<div class="uvBits">'+binary(parseInt(p.shift,16)).split('').map((v,i)=>{
        const slot=count-i-1
        return '<div data-position="'+slot+'"><small>'+(slot>=0?'D'+slot:'空')+'</small><b>'+v+'</b></div>'
      }).join('')+'</div>'
    $('#uartvotePublished').innerHTML='<b>接收输出</b><span>valid '+p.valid+'</span>'+
      (p.valid==='1'?'<span>数据 '+p.data.toUpperCase()+'</span><span>噪声 '+p.noise+'</span><span>校验错 '+p.error+'</span>':
        '<span>等停止位判决后再读</span>')
    $('#uartvoteHalt').hidden=!stopped
    $('#uartvoteHalt').textContent=stopped?'cycle=680 交付时报告 WORD_MISMATCH。故障仿真在此停止。':''
    const pair=(r,title)=>{
      const v=r.symbols[tick].post
      return '<div><span>'+title+' ·  '+(tick===10?'交付':'移位')+'</span><b>'+(tick===10?v.data:v.shift).toUpperCase()+'</b></div>'
    }
    $('#uartvoteCompare').innerHTML=tick<first?'':pair(normal,'原版')+pair(fault,'注错')
    $('.uvRaw').innerHTML=raw(normal,'uartvote.log')+raw(fault,'uartvote.fault.log')
  }
  root.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b || !root.contains(b) || b.disabled || b.closest('#uartvoteMatrix'))return
    if(b.dataset.uartTick!==undefined)tick=Number(b.dataset.uartTick)
    else if(b.id==='uartvotePrev')tick--
    else if(b.id==='uartvoteNext')tick++
    else if(b.id==='uartvoteDiff'){bug=true;tick=first}
    else if(b.id==='uartvoteFail'){bug=true;tick=10}
    else if(b.id==='uartvoteNormal' || b.id==='uartvoteFault')bug=b.id==='uartvoteFault'
    render()
  })
  render()
  root.dataset.state='ready'
}

export function uartvoteWidget(project,{text,ic,esc}){
  if(project?.id!=='uartvote')return ''
  const id=++serial
  requestAnimationFrame(async()=>{
    const root=document.querySelector('#uartvoteLab[data-instance="'+id+'"]')
    if(!root)return
    try{
      const key=path=>{
        const entries=project.files?.filter(f=>f.path===path)
        requireValue(entries?.length===1 && entries[0].key)
        return entries[0].key
      }
      requireValue(project.logKey)
      const paths=[project.logKey,key('logs/uartvote.fault.log'),key('logs/samples.txt')]
      const [a,b,matrix]=await Promise.all(paths.map(k=>text(k)))
      if(root.isConnected)mount(root,parseTrace(a,false),parseTrace(b,true),parseMatrix(matrix),{ic,esc})
    }catch{
      if(!root.isConnected)return
      root.dataset.state='error'
      root.innerHTML='<p role="alert">UART 采样核对失败，已停止回放。请检查两份接收记录及 320 组实测样本是否完整、一致。</p>'
    }
  })
  return '<section id="uartvoteLab" data-instance="'+id+'" data-state="loading" aria-label="UART 三点采样回放">正在核对两份接收记录和采样组合…</section>'
}
