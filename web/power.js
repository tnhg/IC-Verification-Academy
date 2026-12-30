// This is a digital controller trace. TRACE and AFTER are different samples
// within one step. The assertion samples the registered result one edge later.
const names=['OFF','POWERING','CLOCKING','RELEASE','RUN','SHUTDOWN','FAULT']
const labels=['关闭','等电源应答','等时钟应答','等复位完成','运行','停机中','故障']
const stages={1:'pg',2:'ck',3:'rd'}
const plan=[0,1,1,1,2,2,2,3,3,3,4,4,6,6,0,1,1,1,6,0,1,2,3,4,5,0,0]
const fields={pe:'电源使能',ce:'时钟使能',rel:'释放复位',iso:'隔离',ready:'就绪',latched:'故障锁存',events:'事件总数'}
const titles=['复位','启动','等应答','再等','末拍应答','检查进展','等时钟','时钟应答','等复位','继续等待','复位完成','运行','故障输入','保持故障','允许清除','再启动','等应答','再等','无应答','清超时','低配置','电源应答','时钟应答','复位完成','停机请求','回到关闭','核对总数']
const notes=[
  'rst_n=0，寄存器复位到 OFF。隔离请求为 1，累计事件为 0。',
  '本拍收到启动请求。上升沿后才进入 POWERING，下一拍是检查 pg 的第 1 次机会。',
  '第一次检查电源应答，pg 仍为 0。当前阶段最多检查 3 次。',
  '第二次检查仍没有应答。试着判断下一拍 pg 变为 1 时会发生什么。',
  '第 3 次检查，pg 及时变成 1。原版先接受应答，沿后状态为 CLOCKING，阶段计时重新开始。',
  '上一拍的 pg 已被接受。pg_progress 在本次上升沿采样，要求看到 CLOCKING。ck 从本拍开始单独计时。',
  '电源应答已经完成，这一阶段只等待时钟应答 ck。现在是第 2 次检查。',
  'ck 在当前阶段最后一次机会到达。沿后进入 RELEASE 并发出释放复位请求，仍维持隔离。',
  '从本拍开始检查复位完成 rd。把释放请求 rel 和外部完成应答 rd 分开看。',
  '第 2 次检查 rd。只要尚未进入 RUN，这个设计就不会撤销隔离请求。',
  'rd 在第 3 次检查到达。沿后进入 RUN，iso 降为 0，ready 升为 1。',
  '保持运行。下一拍同时给出 fault、off 和 clear。留意哪一个信号能在上升沿之前就改变输出。',
  '沿前状态仍为 RUN。fault=1 经组合逻辑使 iso=1，ready 和三个使能都降为 0。上升沿才登记第 1 次故障。关机和清除请求不能抢先。',
  '故障输入还在，尽管 clear=1 也不能清除。进入 FAULT 只计一次事件，持续高电平不会每拍增加。',
  'fault 已撤销且 clear=1，沿后回到 OFF。锁存位清零，但累计事件仍为 1。',
  '第二次启动。下一拍开始新的 3 次检查，这一轮 pg 会一直为 0。',
  '第 1 次检查没有应答，仍留在 POWERING。此前的故障已清除，事件总数保留。',
  '第 2 次检查没有应答。对照第 3 拍，看看同样的等待状态会导向什么结果。',
  '与第 4 拍不同，最后一次检查仍没有 pg。原版按设计进入 FAULT，事件总数增至 2。这一次是超时，外部 fault 一直为 0。',
  '超时也可以通过 clear 清除。回到 OFF 后事件总数仍为 2。',
  '日志里的 limit 是配置值 1。RTL 将小于 2 的配置提升到 2。后面应答都很早，仅凭这一段无法证明最短超时确实为 2。',
  'pg 在本阶段第 1 次机会到达，沿后转入 CLOCKING。',
  'ck 在新阶段第 1 次机会到达，沿后转入 RELEASE。',
  'rd 在新阶段第 1 次机会到达，沿后进入 RUN。',
  'off=1 且 fault=0。沿前还在 RUN，沿后进入 SHUTDOWN，恢复隔离。对照第 12 拍的沿前输出。',
  '停机请求已经撤销。沿后从 SHUTDOWN 回到 OFF，没有新增故障。',
  '最后停在 OFF。外部故障和无应答超时各计一次。锁存位已经清零，累计事件为 2。'
]
const questions={
  3:{ask:'下一拍 pg=1，原版沿后应该进入哪个状态？',options:['CLOCKING','FAULT'],field:'state',hint:'第 1 拍沿后才进入等待。数第 2、3、4 拍，最后一次机会仍先看应答。'},
  11:{ask:'下一拍 fault=1，沿前 iso 和 latched 分别是多少？',options:['0 / 0','1 / 0','1 / 1'],field:'mask',hint:'隔离请求由组合逻辑给出。锁存位要等到上升沿才更新。'},
  13:{ask:'下一拍可以清除故障。沿后事件总数 events 会是多少？',options:['0','1','2'],field:'events',hint:'清除锁存位与清零整个计数器是两个动作。看状态机的 FAULT 分支。'},
  17:{ask:'下一拍 pg 仍为 0，原版沿后会进入哪个状态？',options:['POWERING','FAULT'],field:'state',hint:'启动请求在第 15 拍。依次数第 16、17、18 拍的三次机会。'}
}
let serial=0
function check(ok){
  if(!ok)throw new Error('Power timeline mismatch')
}
function sample(t){
  const span=(a,b)=>t>=a&&t<=b
  return {tick:t,rst_n:+(t!==0),limit:t>=20?1:3,on:+[1,15,20].includes(t),off:+[12,24].includes(t),
    pg:+(span(4,12)||span(21,24)),ck:+(span(7,12)||span(22,24)),rd:+(span(10,12)||span(23,24)),
    fault:+span(12,13),clear:+(span(12,14)||t===19)}
}
function outputs(state,events,signal){
  const active=!signal && state>=1 && state<=4
  const run=active&&state===4
  return {state,pe:+active,ce:+(active&&state>=2),rel:+(active&&state>=3),
    iso:+!run,ready:+run,latched:+(state===6),events}
}
function record(lines,i,kind,expected){
  const raw=lines[i]
  check(raw===kind+' '+Object.entries(expected).map(([k,v])=>k+'='+v).join(' '))
  const values=Object.fromEntries(raw.split(' ').slice(1).map(s=>s.split('=')))
  return {raw,line:i+1,values}
}
function readTrace(log,bad){
  const lines=log.replace(/\r\n/g,'\n').replace(/\n$/,'').split('\n')
  const command='$ ./obj_dir/Vtimeline'
  const at=lines.indexOf(command)
  const source='https://github.com/vrctsssundaram/power-island-sequencer @ 06d3d91d7b47a9cf04c588584b5c143ec414e211'
  check(lines[0]===source && at>=2 && at===lines.lastIndexOf(command))
  const compile='$ verilator -Wall --binary --timing --assert -j 4 --top-module timeline power_island_fsm.sv timeline.sv'
  const mutation='Scratch only: refuse power_good on the final permitted edge'
  check(lines.includes(mutation)===bad && lines.indexOf(compile)>0 && lines.indexOf(compile)<at)
  check(lines[at-2]==='EXIT 0' && lines[at-1]==='')
  const size=bad?6:27
  check(lines.filter(l=>l.startsWith('TRACE ')).length===size)
  check(lines.filter(l=>l.startsWith('AFTER ')).length===size-Number(bad))
  check(lines.filter(l=>l.includes('%Fatal: timeline.sv:')).length===Number(bad))
  const tail=bad?[
    '[65] %Fatal: timeline.sv:24: Assertion failed in TOP.timeline.pg_progress: ACK_LOST tick=5 expected=2 got=6',
    '%Error: timeline.sv:24: Verilog $stop','Aborting...','EXIT -6','DETECTED power | ACK_LOST tick=5 expected=2 got=6'
  ]:[
    'TIMELINE PASS ticks=27 pg=2 ck=2 rd=2 mask=2 fault=1 clear=2 events=2',
    '- timeline.sv:91: Verilog $finish','EXIT 0','PASS power | upstream complete | 4 independent probes | synthesis 651 cells'
  ]
  const rows=[]
  let i=at+1,state=0,events=0
  for(let t=0;t<size;t++){
    const input=sample(t)
    const pre=record(lines,i++,'TRACE',{...input,...outputs(state,events,input.fault)})
    const halt=bad&&t===5
    let post=null
    if(!halt){
      const next=bad&&t===4?6:plan[t]
      if(next===6&&state!==6)events++
      state=next
      post=record(lines,i++,'AFTER',{tick:t,...outputs(state,events,input.fault)})
    }
    rows.push({t,pre,post,fatal:halt?{raw:lines[i],line:i+1}:null})
  }
  check(lines.slice(i).join('\n')===tail.join('\n'))
  return rows
}
function windowView(records,t){
  const v=records[t].pre.values, stage=stages[v.state], limit=Math.max(2,+v.limit)
  const start=stage?findStart(records,t,v.state):t
  const count=t-start+1
  const configured='配置 limit='+v.limit+' · 有效上限 '+limit+' 拍'
  if(!stage)return '<p>'+configured+' · 当前阶段不计时</p>'
  const ticks=Array.from({length:limit},(_,i)=>{
    const r=records[start+i]
    const value=i<count?r.pre.values[stage]:'—'
    return '<span data-opportunity="'+(i+1)+'" data-current="'+(i+1===count)+'">第 '+(i+1)+' 次<b>'+stage+'='+value+'</b></span>'
  })
  return '<p>'+configured+'</p><div class="pwWindow">'+ticks.join('')+'</div>'
}
function findStart(records,t,state){
  while(t>0&&records[t-1].pre.values.state===state)t--
  return t
}
function states(row){
  const a=row.pre.values,b=row.post?.values
  const value=(x,k)=>x?x[k]:'—'
  const tag=(x,cls)=>'<div class="pwState" data-sample="'+cls+'"><small>'+(cls==='pre'?'沿前 TRACE':'沿后 AFTER')+
    '</small><b>'+(x?x.state+' · '+names[x.state]:'无记录')+'</b><span>'+(x?labels[x.state]:'已报错')+'</span></div>'
  const signals=Object.keys(fields).map(k=>
    '<span data-field="'+k+'" data-change="'+!!(b&&a[k]!==b[k])+'"><small>'+fields[k]+' '+k+'</small><b>'+
    value(a,k)+' → '+value(b,k)+'</b></span>').join('')
  return '<div class="pwStates">'+tag(a,'pre')+tag(b,'post')+'</div><div class="pwSignals">'+signals+'</div>'
}
function expected(next,question){
  if(question.field==='mask')return next.pre.values.iso+' / '+next.pre.values.latched
  if(question.field==='state')return names[next.post.values.state]
  return next.post.values.events
}

function mount(host,normal,fault,{esc,ic}){
  const $=s=>host.querySelector(s)
  const diff=fault.findIndex((x,i)=>x.post&&x.post.raw!==normal[i].post.raw)
  const fail=fault.findIndex(x=>x.fatal)
  check(diff===4 && fail===5)
  const keyframes=[[1,'启动'],[4,'应答'],[5,'断言'],[12,'故障'],[18,'超时'],[24,'停机']]
  const options=titles.map((s,n)=>'<option value="'+n+'">第 '+n+' 拍 · '+s+'</option>').join('')
  const jumps=keyframes.map(([n,label])=>'<button type="button" data-power-tick="'+n+'"><b>'+n+'</b>'+label+'</button>').join('')
  const button=(id,t)=>'<button type="button" id="'+id+'">'+t+'</button>'
  host.innerHTML='<div class="pwHead"><h3>'+ic('Clock3',18)+'上电时序 · 哪一拍算超时？</h3>'+
    '<div>'+button('powerDiff','首处差异')+button('powerFail','断言报错')+'</div></div>'+
    '<p>第 1 拍沿后进入等待。点右箭头，看第三次检查时到达的应答是否有效。箭头表示上升沿前 → 沿后。</p>'+
    '<p class="pwLimit">只回放数字控制信号。使能和隔离都是逻辑请求，仿真结果不能证明真实电压、时钟质量或硬件安全。</p>'+
    '<div class="pwJump" role="group" aria-label="关键拍号">'+jumps+'</div>'+
    '<div class="pwNav"><button type="button" class="sub" id="powerPrev" aria-label="上一拍">'+ic('ChevronLeft',16)+'</button>'+
    '<select id="powerScene" aria-label="实测拍号">'+options+'</select>'+
    '<button type="button" class="sub" id="powerNext" aria-label="下一拍">'+ic('ChevronRight',16)+'</button></div>'+
    '<div class="pwModes" role="group" aria-label="切换记录">'+button('powerNormal','原版')+button('powerFault','注错版')+'</div>'+
    '<p id="powerHalt" role="status" hidden></p><div id="powerInputs"></div><div id="powerWindow"></div>'+
    '<div id="powerStates"></div><div id="powerExplain" aria-live="polite"></div><div id="powerCompare"></div>'+
    '<div id="powerAsk"></div>'+
    '<details id="powerLog"><summary>本拍原始记录与行号</summary>'+
    '<p>on、off 是启动和停机请求。pg、ck、rd 分别是电源、时钟、复位完成的应答。fault 是外部故障输入，clear 是清除请求。这里的 fault 输入与“注错版”开关含义不同。</p>'+
    '<p>TRACE 在下降沿驱动后延迟一个仿真时间单位记录，AFTER 在上升沿后延迟一个单位记录。等待次数根据同一阶段的连续沿前状态推算。断言在上升沿采样。</p>'+
    '<div class="pwRaw"></div></details>'
  let t=3,bad=false
  const solved=new Set()
  function render(){
    const n=normal[t],f=fault[t],row=bad?f:n,v=row.pre.values
    const q=!bad&&questions[t]
    host.dataset.mode=bad?'fault':'normal'
    host.dataset.tick=String(t)
    host.dataset.event=t<diff?'match':t===diff?'difference':t===fail?'fatal':'normal-only'
    host.dataset.predict=q?(solved.has(t)?'revealed':'open'):'none'
    $('#powerPrev').disabled=t===0
    $('#powerNext').disabled=!!row.fatal||t===normal.length-1
    $('#powerScene').value=String(t)
    $('#powerFault').disabled=!f
    $('#powerFault').setAttribute('aria-pressed',String(bad))
    $('#powerNormal').setAttribute('aria-pressed',String(!bad))
    for(const b of host.querySelectorAll('[data-power-tick]')){
      if(+b.dataset.powerTick===t)b.setAttribute('aria-current','step')
      else b.removeAttribute('aria-current')
    }
    $('#powerHalt').hidden=!row.fatal
    $('#powerHalt').textContent=row.fatal?'第 5 拍上升沿采样时断言报错，没有这一拍的 AFTER。横线代表缺少记录。切回原版继续。':''
    $('#powerInputs').innerHTML=['rst_n','on','off','pg','ck','rd','fault','clear'].map(k=>
      '<span data-input="'+k+'" data-on="'+v[k]+'">'+k+'='+v[k]+'</span>').join('')
    $('#powerWindow').innerHTML=windowView(bad?fault:normal,t)
    $('#powerStates').innerHTML=states(row)
    const note=bad&&t===4?'同样在第 3 次检查收到 pg，注错版却把它当成超时。沿后状态和事件数已经偏离原版。继续看下一拍。':
      row.fatal?'上一次满足 accept_pg。|=> 要求本次看到 CLOCKING（2），实际为 FAULT（6），pg_progress 报 ACK_LOST。':notes[t]
    $('#powerExplain').innerHTML='<b>'+(bad?'注错版':'原版')+' · 第 '+t+' 拍</b><p>'+note+'</p>'
    const stage=t===4?'post':'pre'
    $('#powerCompare').innerHTML=!f?'注错版在第 5 拍停止。当前只显示原版。':t<4?'两组本拍采样记录相同。':
      '<div class="pwPair"><b>原版 '+names[n[stage].values.state]+'</b><b>注错 '+names[f[stage].values.state]+'</b></div><p>'+
      (t===4?'第 4 拍沿前一致，首个差异在本拍 AFTER。第 5 拍的断言再检查这次状态更新。':
        '这里对比两组第 5 拍沿前记录。只有原版还有本拍的沿后记录。')+'</p>'
    $('#powerAsk').hidden=!q
    $('#powerAsk').innerHTML=!q?'':solved.has(t)?
      '<b>答对了 · '+expected(normal[t+1],q)+'</b><div class="pwOptions">'+button('powerInspect','核对第 '+(t+1)+' 拍')+button('powerRetry','再预测')+'</div>':
      '<b>先预测下一拍</b><p>'+q.ask+'</p><div class="pwOptions">'+q.options.map((x,i)=>
        '<button type="button" data-power-answer="'+i+'">'+x+'</button>').join('')+'</div><p role="status" id="powerHint"></p>'
    const group=(file,records)=>[records.pre,records.post,records.fatal].filter(Boolean).map(item=>
      '<div><b>'+file+' 第 '+item.line+' 行</b><code>'+esc(item.raw)+'</code></div>').join('')
    $('.pwRaw').innerHTML=group('power.log',n)+(f?group('power.fault.log',f):'')
  }
  function seek(k,mode=bad){
    t=k
    bad=mode&&k<=fail
    render()
  }
  $('#powerScene').addEventListener('change',e=>seek(+e.target.value))
  host.addEventListener('click',e=>{
    const btn=e.target.closest('button')
    if(!btn||btn.disabled||!host.contains(btn))return
    const id=btn.id
    if(btn.dataset.powerTick)seek(+btn.dataset.powerTick)
    else if(id==='powerPrev')seek(t-1)
    else if(id==='powerNext'||id==='powerInspect')seek(t+1)
    else if(id==='powerDiff')seek(diff,true)
    else if(id==='powerFail')seek(fail,true)
    else if(id==='powerNormal'||id==='powerFault')seek(t,id==='powerFault')
    else if(id==='powerRetry'){
      solved.delete(t)
      render()
      $('[data-power-answer]').focus({preventScroll:true})
    }else if(btn.dataset.powerAnswer){
      const q=questions[t]
      if(q.options[+btn.dataset.powerAnswer]===expected(normal[t+1],q)){
        solved.add(t)
        render()
        $('#powerInspect').focus({preventScroll:true})
      }else{
        btn.setAttribute('aria-pressed','true')
        $('#powerHint').textContent='再想想。'+q.hint
      }
    }
  })
  render()
  host.dataset.state='ready'
}

export function powerWidget(project,{text,esc,ic}){
  if(project?.id!=='power')return ''
  const id=++serial
  requestAnimationFrame(async()=>{
    const host=document.querySelector('#powerLab[data-instance="'+id+'"]')
    if(!host)return
    try{
      const keys=project.files?.filter(x=>x.path==='logs/power.fault.log')
      check(project.logKey&&keys?.length===1&&keys[0].key)
      const [a,b]=await Promise.all([text(project.logKey),text(keys[0].key)])
      if(host.isConnected)mount(host,readTrace(a,false),readTrace(b,true),{esc,ic})
    }catch{
      if(!host.isConnected)return
      host.dataset.state='error'
      host.innerHTML='<p role="alert">上电时序核对失败，已停止回放。请检查两份日志的沿前、沿后记录和断言停止位置。</p>'
    }
  })
  return '<section id="powerLab" data-state="loading" data-instance="'+id+'" aria-label="数字电源域时序回放">正在核对两组实测记录…</section>'
}
