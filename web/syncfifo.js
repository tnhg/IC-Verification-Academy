// The memory image, live queue and registered read value describe different things.
// Read the recorded samples. Reconstruct logical order only for occupied addresses.
const source='https://github.com/sindhelohitaksh/sync-fifo-verilog @ 910320179f77c9fd10a5a360f47b815938b0eb7d'
const actions=['011ff','111a1','110b2','110c3','110d4','110ee','111e5','110e5','10100',
  '111f6','11107','11118','10100','10100','10100','10100','11029','0113a','10000']
const failure='QUEUE_MISMATCH tick=9 expected_count=3 got_count=4 expected_data=c3 got_data=b2'
const ending=[
  ['TIMELINE PASS ticks=19 writes=9 reads=8 reset_drops=1','timeline.sv:78: $finish called at 196000 (1ps)',
   'EXIT 0','PASS syncfifo | 10 upstream groups | 4 independent probes | 4 upstream mutations caught'],
  ['FATAL: timeline.sv:51: '+failure,'       Time: 106000  Scope: timeline.step','EXIT 1','DETECTED syncfifo | '+failure]
]
const descriptions=[
  '同步复位优先。rst_n 为 0 时，即使两个请求都有效，本拍也不会读写。XX 表示该槽还没有已知数据。',
  '上升沿到来时队列为空。写 A1 成功，读取被挡住。A1 留在队首，读输出仍是 00。',
  'B2 追加在 A1 后面。队首仍在槽 0，读输出要等到真正读取时才会更新。',
  'C3 进入槽 2。数一数有效项，还可以再装一个字节。',
  '写入 D4 后满了。两个指针的低两位都是 00，最高位不同。',
  '沿前已经满了。写 EE 的请求被拒绝，旧的 A1 保留在槽 0。',
  '沿前满，只能读出 A1。虽然槽 0 在沿后腾出来了，E5 仍要等发起方重试。',
  '发起方重试。槽 0 写入 E5。队首是槽 1 的 B2，读队列时会绕回槽 0。',
  'B2 被读走。C3 成为新队首，此刻读输出显示的是刚刚读走的 B2。',
  '这一次两个请求都成功。C3 被读走，F6 写入槽 1。有效项数保持 3，两个指针各前进一步。',
  '读走 D4，写进 07。下一个要读的是槽 0 中的 E5。',
  'E5 在这里读出。写指针从 7 回到 0，读指针为 5。三位减法按 8 回绕，0 − 5 得到 3。',
  '读出 F6，剩下两个有效字节。写指针仍为 0。',
  '读出 07，队列只剩槽 3 中的 18。',
  '读出最后一个字节 18。完整的两个指针都归零，队列空了。',
  '沿前为空，读请求被拒绝。读输出保持上次的 18，这一拍没有再读到一个 18。',
  '29 成为新队首。只写不读，读输出暂时保留上次的 18。',
  '复位清了指针和读输出，槽 0 中还留有 29。但有效队列已清空，后续读操作不能取到这份旧数据。',
  '复位已释放，读写都没有请求。实测结束，成功写入 9 项、读出 8 项，复位丢弃 1 项。'
]
const jumps=[[1,'沿前空'],[6,'沿前满'],[9,'双请求'],[11,'回绕'],[15,'空读'],[17,'复位']]
const predictions=['都不做','只读','只写','读写都做']
const bin=x=>x.toString(2).padStart(3,'0')
const up=s=>s.toUpperCase()
let serial=0
function check(ok){
  if(!ok)throw new Error('FIFO trace mismatch')
}

function parse(raw,bug){
  const lines=raw.replace(/\r\n/g,'\n').replace(/\n$/,'').split('\n')
  const cmd='$ vvp -N timeline.vvp'
  const compile='$ iverilog -g2012 -Wall '+(bug?'-DBUG_4 ':'')+'-s timeline -o timeline.vvp rtl/sync_fifo.v timeline.sv'
  const at=lines.indexOf(cmd)
  check(lines[0]===source && at>3 && at===lines.lastIndexOf(cmd) && lines[at-3]===compile)
  check(lines[at-2]==='EXIT 0' && lines[at-1]==='' && !lines.slice(0,at).some(s=>/^(TRACE |AFTER |FATAL: |TIMELINE |DETECTED |PASS )/.test(s)))
  check(/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}\+00:00$/.test(lines[1]) && Number.isFinite(Date.parse(lines[1])))
  const date=lines[1].slice(0,10)+' '+lines[1].slice(11,19)+' UTC'
  const result=[]
  const limit=bug?10:actions.length
  check(lines.length===at+1+2*limit+4 && ending[+bug].every((v,i)=>v===lines[at+2*limit+1+i]))
  const extract=(at,keys)=>{
    const line=lines[at],items=line.split(' ')
    const tag=items.shift()
    check(tag===keys[0] && items.length===keys.length-1)
    const state={raw:line,line:at+1}
    items.forEach((item,i)=>{
      const key=keys[i+1],value=item.slice(key.length+1)
      check(item.startsWith(key+'='))
      if(/^(?:din|dout|m\d)$/.test(key)){
        check(/^(?:[0-9a-f]{2}|xx)$/.test(value))
        state[key]=value
      }else{
        check(/^(0|[1-9]\d?)$/.test(value))
        state[key]=+value
      }
    })
    return state
  }
  let wp=0,rp=0,dout='00',q=[],cells=['xx','xx','xx','xx']
  const confirm=(s,t)=>{
    check(s.tick===t && s.count===q.length && s.full===+(q.length===4) && s.empty===+!q.length)
    check(s.wp===wp && s.rp===rp && s.dout===dout && (s.wp-s.rp+8)%8===s.count)
    s.live=Array.from({length:s.count},(_,i)=>(s.rp+i)%4)
    s.queue=s.live.map(k=>cells[k])
    check(s.queue.every((v,i)=>v===q[i]))
  }
  for(let t=0;t<limit;t++){
    const i=at+1+2*t
    const pre=extract(i,'TRACE tick rst_n wr rd din count full empty dout wp rp'.split(' '))
    const post=extract(i+1,'AFTER tick count full empty dout wp rp m0 m1 m2 m3'.split(' '))
    check([pre.rst_n,pre.wr,pre.rd,pre.din].join('')===actions[t])
    confirm(pre,t)
    const write=pre.rst_n && pre.wr && q.length<4
    const read=pre.rst_n && pre.rd && q.length>0
    if(!pre.rst_n){
      wp=rp=0
      dout='00'
      q=[]
    }else{
      if(read && !(bug && write)){
        dout=q.shift()
        rp=(rp+1)%8
      }
      if(write){
        cells[wp%4]=pre.din
        wp=(wp+1)%8
        q.push(pre.din)
      }
    }
    post.cells=[post.m0,post.m1,post.m2,post.m3]
    check(post.cells.every((x,j)=>x===cells[j]))
    cells=post.cells.slice()
    confirm(post,t)
    result.push({pre,post,correct:2*write+Number(read)})
  }
  return {date,result,last:limit-1,end:{raw:lines[lines.length-4],line:lines.length-3}}
}

function queueRow(s,phase){
  let html='<div class="sfQueue" data-sample="'+phase+'"><div><b>'+(phase==='pre'?'沿前':'沿后')+
    '</b><span>'+s.count+' / 4</span></div>'
  for(let i=0;i<4;i++){
    html+=i<s.count?'<div data-live="yes"><strong>'+up(s.queue[i])+'</strong><small>槽 '+s.live[i]+'</small></div>':
      '<div data-live="no" aria-label="空位">·</div>'
  }
  return html+'<div><small>读输出</small><strong>'+up(s.dout)+'</strong></div></div>'
}
function layout(s,pre){
  const slots=s.cells.map((v,i)=>{
    const index=s.live.indexOf(i)
    const label=index===-1?(v==='xx'?'未知':'残留'):index===0?'队首':'第 '+(index+1)+' 项'
    return '<div data-slot="'+i+'" data-valid="'+(index!==-1)+'"><span>槽 '+i+'</span><strong>'+
      up(v)+'</strong><small>'+label+'</small></div>'
  })
  const arrow=(k,title)=>{
    const bits=bin(s[k])
    return '<div data-pointer="'+k+'"><b>'+title+' '+k+'</b><span>'+pre[k]+' → '+s[k]+'</span>'+
      '<span class="sfBits">'+bits[0]+'<strong>'+bits.slice(1)+'</strong></span>槽 '+s[k]%4+'</div>'
  }
  return '<div class="sfSlots">'+slots.join('')+'</div><div class="sfPointers">'+
    arrow('rp','读')+arrow('wp','写')+'</div>'
}
function mount(root,normal,fault,{esc,ic}){
  const $=q=>root.querySelector(q)
  const diff=fault.result.findIndex(({post},k)=>post.raw!==normal.result[k].post.raw)
  check(diff===9 && fault.result.every(({pre},k)=>pre.raw===normal.result[k].pre.raw))
  let t=1,bug=false,predict=false,revealed=false,timer=null
  const button=(id,name)=>'<button type="button" id="syncfifo'+id+'">'+name+'</button>'
  root.innerHTML=
    '<div class="sfTitle"><h3>'+ic('Boxes',20)+' 四槽 FIFO · 逐拍回放</h3>'+
      button('Diff',ic('Bug',16)+' 跳到首错')+'</div>'+
    '<div class="sfMode">'+button('Normal','原版 · 19 拍')+button('Fault','注错 · 10 拍')+'</div>'+
    '<div class="sfJump">'+jumps.map(([tick,name])=>'<button type="button" data-fifo-tick="'+tick+
      '"><b>'+tick+'</b> '+name+'</button>').join('')+'</div>'+
    '<div class="sfNav">'+button('Prev',ic('ChevronLeft',15)+'上拍')+
      '<label><strong id="syncfifoTick"></strong><input type="range" min="0" step="1" id="syncfifoRange" aria-label="选择采样拍"></label>'+
      button('Next','下拍'+ic('ChevronRight',15))+button('Play','播放')+'</div>'+
    '<div class="sfSub"><b>上升沿前</b><label><input type="checkbox" id="syncfifoPredict">先预测，再看沿后</label></div>'+
    '<div class="sfPins" id="syncfifoPins"></div>'+
    '<div class="sfRows"><div id="syncfifoBefore"></div><div id="syncfifoAfter"></div></div>'+
    '<div id="syncfifoAsk" hidden><b>按接口规则，这一拍应该做什么？</b>'+
      '<div class="sfChoose">'+predictions.map((x,i)=>'<button type="button" data-fifo-guess="'+i+'">'+x+'</button>').join('')+'</div>'+
      '<p id="syncfifoTip" role="status"></p>'+button('Reveal','查看沿后记录')+'</div>'+
    '<div id="syncfifoResult"><p id="syncfifoExplain"></p>'+
      '<div class="sfSub"><b>沿后存储槽</b><span>低两位选槽，最高位区分圈次</span></div>'+
      '<div id="syncfifoLayout"></div>'+
      '<div id="syncfifoContrast"></div></div>'+
    '<div id="syncfifoHalt" hidden></div>'+
    '<p class="sfFoot">有效队列按队首到队尾排列。字节用十六进制表示，槽号与指针数值用十进制表示。注错版在第 9 拍停止。</p>'+
    '<details id="syncfifoLog"><summary>核对原始日志和行号</summary><p>TRACE 是上升沿前记录，AFTER 在上升沿后 1 ns 采样。回放使用两份归档的实测数据。</p><div class="sfRaw"></div></details>'
  function stop(){
    clearInterval(timer)
    timer=null
    $('#syncfifoPlay').textContent='播放'
  }
  function log(record,name){
    const r=record.result[t]
    if(!r)return ''
    const lines=[r.pre,...(revealed?[r.post,...(t===record.last?[record.end]:[])]:[])]
    return '<div><b>'+name+' · '+esc(record.date)+'</b>'+lines.map(x=>'<code>'+x.line+'　'+esc(x.raw)+'</code>').join('')+'</div>'
  }
  function paint(){
    const active=bug?fault:normal
    const {pre,post}=active.result[t]
    const fatal=bug && t===diff
    const pin=(label,value,highlight)=>'<span data-active="'+!!highlight+'">'+label+' <b>'+value+'</b></span>'
    Object.assign(root.dataset,{tick:t,mode:bug?'fault':'normal',phase:revealed?'both':'pre'})
    $('#syncfifoTick').textContent='第 '+t+' 拍'
    $('#syncfifoRange').max=active.last
    $('#syncfifoRange').value=t
    $('#syncfifoRange').setAttribute('aria-valuetext','第 '+t+' 拍')
    $('#syncfifoPrev').disabled=t===0
    $('#syncfifoNext').disabled=t===active.last
    $('#syncfifoPlay').disabled=predict || t===active.last
    $('#syncfifoNormal').setAttribute('aria-pressed',!bug)
    $('#syncfifoFault').setAttribute('aria-pressed',bug)
    root.querySelectorAll('[data-fifo-tick]').forEach(b=>{
      b.disabled=+b.dataset.fifoTick>active.last
      if(+b.dataset.fifoTick===t)b.setAttribute('aria-current','step')
      else b.removeAttribute('aria-current')
    })
    $('#syncfifoPins').innerHTML=pin(pre.rst_n?'释放 rst_n':'复位 rst_n',pre.rst_n,!pre.rst_n)+pin('写 wr',pre.wr,pre.wr)+pin('读 rd',pre.rd,pre.rd)+
      pin('写值',up(pre.din),pre.wr)+pin('满 full',pre.full,pre.full)+pin('空 empty',pre.empty,pre.empty)
    $('#syncfifoBefore').innerHTML=queueRow(pre,'pre')
    $('#syncfifoAfter').innerHTML=revealed?queueRow(post,'post'):''
    $('#syncfifoAsk').hidden=!predict
    $('#syncfifoReveal').hidden=revealed
    $('#syncfifoResult').hidden=!revealed
    $('#syncfifoHalt').hidden=!(fatal && revealed)
    $('#syncfifoHalt').textContent=fatal && revealed?'第 9 拍沿后首次出错。检查器同拍报 QUEUE_MISMATCH，仿真已停止。':''
    $('#syncfifoExplain').textContent=revealed?(fatal?
      '虽然两个请求都合法，BUG_4 在写 F6 后跳过了读取。读指针停在 2，C3 仍是队首，读输出停在 B2。':descriptions[t]):''
    $('#syncfifoLayout').innerHTML=revealed?layout(post,pre):''
    let compare=''
    if(revealed && t===diff){
      const contrast=(r,title)=>'<div><b>'+title+' · '+r.count+' 项</b><strong>'+r.queue.map(up).join(' ')+'</strong><span>rp='+r.rp+' · 读输出 '+up(r.dout)+'</span></div>'
      compare='<b>第 9 拍四个槽的内容相同。哪一版还把 C3 算在队列里？</b><div class="sfCompare">'+
        contrast(normal.result[diff].post,'原版')+contrast(fault.result[diff].post,'注错')+'</div>'
    }
    $('#syncfifoContrast').innerHTML=compare
    $('.sfRaw').innerHTML=log(normal,'syncfifo.log')+log(fault,'syncfifo.fault.log')
  }
  function seek(n,mode=bug){
    bug=mode
    t=Math.max(0,Math.min(n,(bug?fault:normal).last))
    revealed=!predict
    $('#syncfifoTip').textContent=''
    root.querySelectorAll('[data-fifo-guess]').forEach(b=>{
      b.disabled=false
      b.removeAttribute('aria-pressed')
    })
    paint()
  }
  function reveal(){
    revealed=true
    root.querySelectorAll('[data-fifo-guess]').forEach(b=>b.disabled=true)
    paint()
  }
  $('#syncfifoRange').addEventListener('input',e=>{stop();seek(+e.target.value)})
  $('#syncfifoPredict').addEventListener('change',e=>{
    stop()
    predict=e.target.checked
    seek(t)
  })
  root.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b || b.disabled || !root.contains(b))return
    if(b.id==='syncfifoPlay'){
      if(timer!==null){stop();return}
      b.textContent='暂停'
      timer=setInterval(()=>{
        if(!root.isConnected || document.hidden){stop();return}
        seek(t+1)
        if(t===(bug?fault:normal).last)stop()
      },1350)
      return
    }
    stop()
    if(b.dataset.fifoTick)seek(+b.dataset.fifoTick)
    else if(b.id==='syncfifoPrev')seek(t-1)
    else if(b.id==='syncfifoNext')seek(t+1)
    else if(b.id==='syncfifoNormal')seek(t,false)
    else if(b.id==='syncfifoFault')seek(t,true)
    else if(b.id==='syncfifoDiff'){
      seek(diff,true)
      if(predict){
        $('#syncfifoTip').textContent='已跳到第 9 拍。按接口规则预测，随后对照注错记录。'
      }
    }else if(b.id==='syncfifoReveal'){
      $('#syncfifoTip').textContent='按规则应当'+predictions[normal.result[t].correct]+'。'
      reveal()
    }else if(b.dataset.fifoGuess!==undefined){
      const {pre,correct}=normal.result[t]
      const right=+b.dataset.fifoGuess===correct
      b.setAttribute('aria-pressed','true')
      $('#syncfifoTip').textContent=right?'答对了，按规则应当'+predictions[correct]+'。'+
        (bug && t===diff?'再对照注错版的实际行为。':''):
        !pre.rst_n?'rst_n 为 0，先处理同步复位。':
        !pre.wr && !pre.rd?'两个请求都是 0。':
        pre.full?'再看一次 full。队列已经满了，不能借本拍腾出的空位。':
        pre.empty?'留意 empty。上升沿前有没有可读的数据？':
        '队列既没满也没空。再检查 wr 和 rd 这两个请求。'
      if(right)reveal()
    }
  })
  seek(t)
  root.dataset.state='ready'
}

export function syncfifoWidget(project,{text,esc,ic}){
  if(project?.id!=='syncfifo')return ''
  const id=++serial
  requestAnimationFrame(async()=>{
    const root=document.querySelector('#syncfifoLab[data-instance="'+id+'"]')
    if(!root)return
    try{
      const files=project.files?.filter(x=>x.path==='logs/syncfifo.fault.log')
      check(project.logKey && files?.length===1 && files[0].key)
      const [a,b]=await Promise.all([text(project.logKey),text(files[0].key)])
      if(root.isConnected)mount(root,parse(a,false),parse(b,true),{esc,ic})
    }catch{
      if(!root.isConnected)return
      root.dataset.state='error'
      root.innerHTML='<p role="alert">同步 FIFO 记录不完整或不一致，已停止回放。请检查原版与注错版的版本、采样值和结束位置。</p>'
    }
  })
  return '<section id="syncfifoLab" data-state="loading" data-instance="'+id+
    '" aria-label="同步 FIFO 同拍读写回放">正在核对队列记录…</section>'
}
