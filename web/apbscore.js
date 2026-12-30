// This view replays one fixed archive. The Python audit rechecks source hashes and all 60 raw logs.
let serial=0
const tests=['reset_test','strb_test','irq_w1c_test','err_test','rand_test']
const labels=['复位','字节写','中断','错地址','随机']
const variants=['normal','BUG_STRB','BUG_W1C']
const regs=['CTRL','STATUS','INT_STAT','SCRATCH','DATA0','DATA1','DATA2','DATA3','ID']
const bins=[...regs.flatMap(n=>['rd_'+n,'wr_'+n]),'err_rd','err_wr','err_misaligned',
  'strb_full','strb_single_byte','strb_partial','strb_none','rd_with_wait_state','back_to_back',
  'evt_during_w1c_clear','evt_during_ctrl_write','irq_asserted','evt_while_disabled']
const goals=[...regs.flatMap(n=>['读 '+n,'写 '+n]),'错误读','错误写','未对齐','全字写','单字节写',
  '部分字节写','空掩码写','带等待读','连续传输','有效事件与写一清除同拍','事件与写 CTRL 同拍',
  '模型期望 IRQ 为高','禁用时发生事件']
const sum=list=>list.reduce((s,n)=>s+n,0)
const hex=n=>n.toString(16).toUpperCase().padStart(8,'0')
function check(ok){if(!ok)throw new Error('Unexpected APB evidence')}
function lines(text,expected){
  const body=text.replace(/\r\n/g,'\n').replace(/\n?$/,'\n')
  // Quick mismatch guard for accidental edits, including rows outside the displayed window.
  let value=2166136261
  for(let i=0;i<body.length;i++)value=Math.imul(value^body.charCodeAt(i),16777619)
  check((value>>>0)===expected)
  return body.slice(0,-1).split('\n')
}
function trace(text,bug){
  const source=lines(text,bug?0xa6c872c7:0x36e2d8a1)
  const pattern=/^TRACE tick=(\d+) rstn=([01]) sel=([01]) en=([01]) wr=([01]) addr=([a-f0-9]{3}) data=([a-f0-9]{8}) strb=([01]{4}) evt=([01]) ready=([01]) err=([01]) rd=([a-f0-9]{8}) irq=([01]) expect=([a-f0-9]{8}) count=(\d+)$/
  const raw=source.indexOf('$ ./obj_dir/Vprobe +trace +lines=30')
  check(raw>0)
  const samples=[],words=[0,0]
  let i=raw+1,total=0,waits=0
  while(source[i]?.startsWith('TRACE ')){
    const [,tick,rst,sel,en,wr,address,payload,strb,evt,ready,err,data,irq,expected,count]=pattern.exec(source[i])
    const row={tick:+tick,sel:+sel,en:+en,wr:+wr,evt:+evt,ready:+ready,err:+err,irq:+irq,count:+count,
      data:data.toUpperCase(),expect:expected.toUpperCase(),strb,addr:address.toUpperCase(),
      payload:payload.toUpperCase(),raw:[{line:i+1,text:source[i++]}]}
    check(+tick===samples.length && +rst===Number(+tick!==0))
    row.done=!!(+sel && +en && +ready)
    row.wait=!!(+sel && +en && !+ready)
    row.phase=!+rst?'复位':!+sel?'空闲':!+en?'建立请求':row.wait?'等待':+err?'错误响应':+wr?'写成交':'读成交'
    row.compare=row.done && !+wr
    row.bad=row.compare && data!==expected
    row.waits=waits+Number(row.wait)
    if(row.wait){
      waits++
      const [,t,rd]=/^AFTER tick=(\d+) ready=1 rd=([0-9a-f]{8})$/.exec(source[i])
      check(t===tick)
      row.after=rd.toUpperCase()
      row.raw.push({line:i+1,text:source[i++]})
    }
    if(row.done){
      total++
      waits=0
      const index=['010','014'].indexOf(address)
      if(index>=0){
        if(+wr){
          for(let lane=0;lane<4;lane++){
            const mask=255<<(lane*8)
            if(strb[3-lane]==='1')words[index]=((words[index]&~mask)|(parseInt(payload,16)&mask))>>>0
          }
        }else check(row.expect===hex(words[index]) && row.waits===1)
      }
    }
    check(+count===total && row.bad===(bug && +tick===9))
    row.words=words.map(hex)
    samples.push(row)
  }
  check(samples.length===(bug?10:30) && total===(bug?4:13))
  if(bug){
    check(source[i].includes('READ_MISMATCH tick=9 addr=010 expected=11bb33dd actual=55667788') && source[i+3]==='EXIT 1')
    samples[9].raw.push({line:i+1,text:source[i]})
  }else check(source[i]==='PROBE PASS cycles=30 transfers=13 waits=2 errors=1' && source[i+5]==='EXIT 0')
  return samples
}
function reports(text){
  const [header,...rows]=lines(text,0xa3acf580)
  check(header==='variant,test,seed,result,xfers,checks,mismatches,'+bins.join(',') && rows.length===60)
  return rows.map((line,j)=>{
    const [variant,test,seed,result,xfers,checks,bad,...hits]=line.split(',')
    const group=j<50?0:j<55?1:2
    const testId=group?j%5:Math.floor(j/10)
    check(variants[group]===variant && tests[testId]===test && +seed===(group?1:j%10+1))
    const h=hits.map(Number)
    check(h.length===31 && h.every(n=>Number.isInteger(n)&&n>=0) && sum(h.slice(0,20))===+xfers)
    check(sum([h[8],h[10],h[12],h[14]])===h[25] && (+bad?result==='FAIL':result==='PASS'))
    return {testId,variant,seed:+seed,xfers:+xfers,checks:+checks,bad:+bad,h,line,number:j+2}
  })
}
const button=(id,label)=>'<button type="button" id="apbscore'+id+'">'+label+'</button>'
const option=(v,s)=>'<option value="'+v+'">'+s+'</option>'
function setupMatrix(root,rows){
  const $=s=>root.querySelector(s)
  const host=$('#apbscoreMatrix')
  const inputs=tests.map((_,k)=>'#apbscoreTest'+k)
  host.innerHTML=`
    <div class="asHead"><h4>合并覆盖表</h4>${button('Reset','恢复默认')}</div>
    <p>选一组实测回归，勾选要合并的测试。三种版本各自统计，与上方慢读故障独立。</p>
    <div class="asFilters"><label>回归版本<select id="apbscoreVariant">
      ${option('normal','正常版')}${option('BUG_STRB','BUG_STRB · 忽略掩码')}${option('BUG_W1C','BUG_W1C · 误清中断')}</select></label>
      <label>种子<select id="apbscoreSeed"></select></label></div>
    <div class="asTests">${labels.map((label,k)=>'<label><input type="checkbox" id="apbscoreTest'+k+'" checked>'+label+'</label>').join('')}</div>
    <div id="apbscoreSummary" role="status"></div>
    <div id="apbscoreTable"></div>
    <div class="asHead"><b>每个覆盖桶的命中次数</b><small>选择一格查看定义</small></div>
    <select id="apbscorePick" aria-label="按名称查找覆盖桶">${bins.map((n,i)=>option(i,goals[i]+' · '+n)).join('')}</select>
    <div id="apbscoreBins"></div>
    <div id="apbscoreBucket" aria-live="polite"></div>
    <details><summary>核对所选数据行</summary><p>coverage.csv 依次列出版本、测试、种子、结论、传输数、检查数、失配数及 31 个桶。行号含表头。</p><div id="apbscoreRows"></div></details>`
  const mode=$('#apbscoreVariant'),seed=$('#apbscoreSeed')
  const bucket=$('#apbscoreBins')
  let selected=25
  bucket.innerHTML=bins.map((name,i)=>'<button type="button" title="'+name+'" data-bucket="'+i+'"></button>').join('')
  function seeds(){
    seed.innerHTML=mode.value==='normal'?option(0,'全部 10 个')+Array.from({length:10},(_,i)=>option(i+1,String(i+1))).join(''):option(1,'1')
    seed.disabled=mode.value!=='normal'
  }
  function draw(){
    const base=rows.filter(r=>r.variant===mode.value && (!+seed.value || +seed.value===r.seed))
    const chosen=base.filter(r=>$(inputs[r.testId]).checked)
    const counts=bins.map((_,i)=>sum(chosen.map(row=>row.h[i])))
    const hit=counts.filter(n=>n>0).length
    const failed=chosen.filter(r=>r.bad).length
    const summary=$('#apbscoreSummary')
    summary.dataset.status=failed?'bad':chosen.length?'pass':'empty'
    summary.innerHTML=chosen.length?'<b>'+hit+' / 31 桶</b><span>'+chosen.length+' 次运行 · '+failed+
      ' 次失败</span><span>'+sum(chosen.map(r=>r.bad))+' 个失配</span>':'请至少选一项测试'
    $('#apbscoreTable').innerHTML=chosen.length?'<div><span>测试</span><span>传输</span><span>命中桶</span><span>失配</span></div>'+
      tests.map((test,i)=>{
        const group=chosen.filter(r=>r.testId===i)
        if(!group.length)return ''
        const bad=sum(group.map(r=>r.bad))
        return '<div data-failed="'+!!bad+'"><span>'+test+'</span><span>'+sum(group.map(r=>r.xfers))+
          '</span><span>'+bins.filter((_,j)=>group.some(r=>r.h[j])).length+'</span><span>'+bad+'</span></div>'
      }).join(''):''
    bucket.querySelectorAll('button').forEach((b,i)=>{
      b.textContent=counts[i]
      b.disabled=!chosen.length
      b.setAttribute('aria-pressed',String(i===selected))
      b.setAttribute('aria-label',bins[i]+' · '+goals[i]+' · '+counts[i]+' 次')
      b.dataset.hit=String(counts[i]>0)
    })
    $('#apbscorePick').value=String(selected)
    $('#apbscoreBucket').textContent=chosen.length?bins[selected]+' · '+goals[selected]+' · 命中 '+counts[selected]+' 次':'没有选中数据'
    $('#apbscoreRows').innerHTML=chosen.map(r=>'<code>'+r.number+'　'+r.line+'</code>').join('')
  }
  host.addEventListener('change',e=>{
    if(e.target===mode)seeds()
    if(e.target.id==='apbscorePick')selected=Number(e.target.value)
    draw()
  })
  host.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b)return
    if(b.id==='apbscoreReset'){
      mode.value='normal'
      inputs.forEach(id=>$(id).checked=true)
      selected=25
      seeds()
    }else if(b.dataset.bucket!=null)selected=+b.dataset.bucket
    draw()
  })
  seeds()
  draw()
}
function explain(t,bug,r){
  if(t===0)return '第 0 拍复位。DATA0 和 DATA1 清零，后面给它们写入不同的值。'
  if(t===2 || t===4)return '整字写成交，保存 '+r.payload+'。'
  if(t===5 || t===6)return '0101 打开字节 0 和 2。用 DD、BB 替换 44、22。'+(t===6?'新值是':'成交后应为')+' 11BB33DD。'
  if(t===8)return '上升沿仍在等待，成交数保持 3。沿后 1 ns，正常为 11BB33DD，注错为 55667788。相邻字此时已出现在返回线上。'
  if(t===9)return bug?'第 4 笔终于成交。地址 010 请求 DATA0，实测 55667788 却来自 DATA1。':'第 4 笔读成交。等待一拍后，DATA0 返回 11BB33DD，与模型相符。'
  if(t===14 || t===16)return '第 14 拍使能与事件同拍，事件按旧使能判断，不计数。第 16 拍 STATUS 读数为 0。'
  if(t===18 || t===20)return '第 18 拍清除与新事件同拍，硬件置位优先。第 20 拍读到 1。'
  if(t===22 || t===24)return '第 22 拍只写一清除，中断随之撤销。第 24 拍读回 0。'
  if(t===26)return '清除中断不清计数器。第 18 拍有一次有效事件，STATUS 读回 1。'
  if(t===28)return '011 没有对齐到 4 字节。该请求如期以错误响应结束，属于预期行为。'
  if(r.wait)return 'PREADY 仍低，保持地址和控制不变，继续等候。'
  if(!r.en && r.sel)return '建立阶段只准备地址和方向。PREADY 即便为 1，也不能单独宣布成交。'
  return r.done?'本拍完成一笔传输，累计 '+r.count+' 笔。':'短测到此结束。共 13 笔，最后一次为预期的错误响应。'
}
function signals(samples,tick){
  const start=Math.max(0,Math.min(samples.length-7,tick-3))
  const selected=samples.slice(start,start+7)
  const table=[['tick','拍号'],['sel','PSEL'],['en','PENABLE'],['ready','PREADY'],['done','成交'],['count','累计']]
  return table.map(([key,label])=>'<div><span>'+label+'</span>'+selected.map(s=>
    '<b data-on="'+(key==='done' && s.done)+'" data-now="'+(s.tick===tick)+'">'+Number(s[key])+'</b>').join('')+'</div>').join('')
}
function mount(root,normal,fault,rows,{ic,esc}){
  const $=s=>root.querySelector(s)
  const delta=fault.findIndex((r,i)=>r.after!==normal[i].after || r.data!==normal[i].data)
  const failed=fault.findIndex(r=>r.bad)
  check(delta===8 && failed===9)
  let tick=0,bug=false
  root.innerHTML=`
    <div class="asHead"><h3>${ic('Activity',20)} 一笔读，等几拍</h3><small>归档实测 · APB4</small></div>
    <p>地址 010 的 DATA0 读回什么？先看选中、使能、就绪何时同时为 1。</p>
    <div class="asModes">${button('Normal','正常 · 30 拍')}${button('Fault','注错 · 10 拍')}
      ${button('Diff','首次偏差')}${button('Fail','首次报错')}</div>
    <div class="asNav">${button('Prev',ic('ChevronLeft',16)+'上一拍')}<strong id="apbscoreTick" role="status"></strong>
      ${button('Next','下一拍'+ic('ChevronRight',16))}</div>
    <input type="range" min="0" max="29" step="1" value="0" id="apbscoreRange" aria-label="选择上升沿拍号">
    <div class="asStops"></div>
    <div id="apbscoreSignals"></div>
    <div id="apbscoreRequest"></div>
    <div id="apbscoreModel"></div>
    <div id="apbscoreCompare"></div>
    <p id="apbscoreExplain" aria-live="polite"></p>
    <div id="apbscoreHalt" hidden></div>
    <details id="apbscoreLog"><summary>核对当前拍的日志与行号</summary>
      <p>TRACE 为沿上采样，AFTER 为等待沿后 1 ns，count 为累计成交笔数。模型值由写入数据和掩码推算。</p>
      <div class="asRaw"></div></details>
    <div id="apbscoreMatrix"></div>`
  setupMatrix(root,rows)
  function draw(){
    const samples=bug?fault:normal
    const max=samples.length-1
    tick=Math.min(max,Math.max(0,tick))
    const r=samples[tick]
    root.dataset.tick=String(tick)
    root.dataset.mode=bug?'fault':'normal'
    $('#apbscoreNormal').setAttribute('aria-pressed',String(!bug))
    $('#apbscoreFault').setAttribute('aria-pressed',String(bug))
    $('#apbscoreTick').textContent='第 '+tick+' 拍 · '+r.phase
    $('#apbscoreRange').max=String(max)
    $('#apbscoreRange').value=String(tick)
    $('#apbscorePrev').disabled=tick===0
    $('#apbscoreNext').disabled=tick===max
    const stops=$('.asStops')
    if(stops.dataset.mode!==root.dataset.mode){
      const links=[[2,'写入'],[6,'掩码'],[7,'建立'],[8,'等待'],[9,'读回']]
      if(!bug)links.push([14,'使能'],[18,'碰撞'],[28,'错误响应'])
      stops.innerHTML=links.map(([k,v])=>'<button type="button" data-score-tick="'+k+'">'+k+' '+v+'</button>').join('')
      stops.dataset.mode=root.dataset.mode
    }
    stops.querySelectorAll('button').forEach(b=>b.setAttribute('aria-current',Number(b.dataset.scoreTick)===tick?'step':'false'))
    $('#apbscoreSignals').innerHTML=signals(samples,tick)
    const transfer=r.wr?'写 '+r.payload+' · 掩码 '+r.strb:'读 · '+(r.compare?'返回 '+r.data:'尚未成交')
    $('#apbscoreRequest').innerHTML='<span>'+(r.sel?'0x'+r.addr+' '+transfer:'无传输')+'</span><span>事件 '+r.evt+' · IRQ '+r.irq+' · 错误 '+r.err+'</span>'
    $('#apbscoreModel').innerHTML=r.words.map((v,i)=>'<div><small>模型 DATA'+i+'</small><b>'+v+'</b></div>').join('')
    $('#apbscoreCompare').innerHTML=(r.after || r.compare)?
      [normal,fault].map((stream,j)=>{
        const a=stream[tick]
        if(!a)return ''
        const v=a.after || a.data
        const wrong=(a.after && a.after!==normal[tick].after) || a.bad
        return '<div data-error="'+!!wrong+'"><small>'+(j?'注错':'正常')+(a.after?' · 沿后':' · 采样')+'</small><b>'+v+'</b></div>'
      }).join(''):''
    $('#apbscoreExplain').textContent=explain(tick,bug,r)
    $('#apbscoreHalt').hidden=!r.bad
    $('#apbscoreHalt').textContent=r.bad?'READ_MISMATCH · 期望 '+r.expect+'，实际 '+r.data+'。故障运行在第 9 拍终止。':''
    $('.asRaw').innerHTML=[normal,fault].map((stream,i)=>{
      const a=stream[tick]
      if(!a)return '<p>故障日志止于第 9 拍。</p>'
      return '<b>apbscore'+(i?'.fault':'')+'.log</b>'+a.raw.map(l=>'<code>'+l.line+'　'+esc(l.text)+'</code>').join('')
    }).join('')
  }
  root.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b || b.disabled || b.closest('#apbscoreMatrix'))return
    if(b.dataset.scoreTick!=null)tick=Number(b.dataset.scoreTick)
    else if(b.id==='apbscorePrev')tick--
    else if(b.id==='apbscoreNext')tick++
    else if(b.id==='apbscoreDiff'){bug=true;tick=delta}
    else if(b.id==='apbscoreFail'){bug=true;tick=failed}
    else if(b.id==='apbscoreNormal' || b.id==='apbscoreFault')bug=b.id==='apbscoreFault'
    draw()
  })
  $('#apbscoreRange').addEventListener('input',e=>{tick=Number(e.target.value);draw()})
  draw()
  root.dataset.state='ready'
}

export function apbscoreWidget(project,{text,ic,esc}){
  if(project?.id!=='apbscore')return ''
  const id=++serial
  requestAnimationFrame(async()=>{
    const root=document.querySelector('#apbscoreLab[data-instance="'+id+'"]')
    if(!root)return
    try{
      const key=path=>{
        const files=project.files?.filter(r=>r.path===path)
        check(files?.length===1 && files[0].key)
        return files[0].key
      }
      const paths=[project.logKey,key('logs/apbscore.fault.log'),key('logs/coverage.csv')]
      check(paths[0])
      const [a,b,c]=await Promise.all(paths.map(k=>text(k)))
      if(root.isConnected)mount(root,trace(a,false),trace(b,true),reports(c),{ic,esc})
    }catch{
      if(!root.isConnected)return
      root.dataset.state='error'
      root.innerHTML='<p role="alert">APB 证据核对失败，已停止回放。请检查两份时序日志和 60 份实测结果。</p>'
    }
  })
  return '<section id="apbscoreLab" data-state="loading" data-instance="'+id+'" aria-label="APB4 时序与覆盖分析">正在核对日志和覆盖表…</section>'
}
