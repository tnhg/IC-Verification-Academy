/** Fold accepted request and response events only. Each response consumes one head, even on a mismatch. */
function traceQueues(events, byID){
 const queues=new Map((byID?[...new Set(events.map(e=>e[1]))].sort((a,b)=>a-b):['全部']).map(k=>[k,[]]))
 const history=[]
 let first=0
 function capture(note,bad=false){
   if(bad&&!first)first=history.length
   history.push({note,bad,first,queues:[...queues].map(([id,q])=>[id,[...q]])})
 }
 capture('还没有收到请求。')
 for(const [type,id,value] of events){
   const q=queues.get(byID?id:'全部')
   if(type==='req'){
     q.push({id,value})
     capture(`登记期望值 ${value}。`)
   }else{
     const want=q.shift()
     if(!want)capture(`收到 ID ${id} 的响应，队列为空。`,true)
     else if(want.id!==id||want.value!==value)capture(`应为 ID ${want.id} 的 ${want.value}，收到 ID ${id} 的 ${value}。`,true)
     else capture(`成功匹配 ID ${id} 的 ${value}。`)
   }
 }
 const left=[...queues.values()].reduce((s,q)=>s+q.length,0)
 capture(left?`还有 ${left} 笔没有响应。`:'所有队列均已排空。',left>0)
 return history
}

function createBench({db,state,esc,ic,link,button,heading,pad,text,modal,lines,view,active}){
 const kinds={practice:'代码预测',assemble:'UVM 组装',workshop:'检查器工坊',stimulus:'激励设计',constraints:'约束练习',methods:'UVM 编程',scorecode:'记分板实训',assertions:'SVA 找错',properties:'SVA 编程',bins:'功能覆盖',reorder:'乱序计分板'}
 const tabs=(selected,origin)=>'<div class="tabs benchTabs">'+Object.entries(kinds).map(([k,name])=>link(k==='properties'&&origin?origin:k,name,selected===k?'active':'')).join('')+'</div>'
 const related={assertions:['sva-timing','断言采样'],reorder:['id-order','多 ID 保序']}
 let item,mode,step,pick,correctVersion,traces,back
 const nextLabel=n=>n===0?'全部正确':n>item.events.length?'收尾检查':`第 ${n} 步`
 function page(group,arg){
   mode=group
   const list=db[group]
   item=list.find(x=>x.id===arg)||list[0]
   if(!item)return heading('SV 实验台','正在准备新的实验。')+tabs(group)
   const isSva=group==='assertions',n=list.indexOf(item)
   pick=undefined;correctVersion=false
   const [,,,tag,context,source]=location.hash.split('/')
   const from=isSva&&db.properties.find(c=>c.base===item.id&&tag==='from-properties-'+c.id)
   const extra=context&&/^(?:from-(?:lesson|project)-|study-)[a-z0-9.-]+$/.test(context)?'/'+context:''
   const parent=extra.startsWith('/from-')&&/^(?:core-\d+-\d+|plan-[a-z0-9-]+-\d+|study-[a-z0-9.-]+)$/.test(source||'')?'/'+source:''
   back=from?'properties/'+from.id+extra+parent:''
   if(!isSva){
     step=Math.max(0,item.events.findIndex(e=>e[0]==='rsp'))
     traces=[true,false].map(split=>traceQueues(item.events,split))
   }
   const [lesson,what]=item.id==='backpressure'?['sva','等待时的数据保持']:item.id==='reset-guard'?['sva-reset','复位与空成功']:related[group]
   const next=list[n+1]
   return heading('SV 实验台',isSva?'读一条断言，对照采样值找出首次违例。可换成正常波形，核对修正了哪个输入。':'跟踪一组单拍读事务，比较两种计分板。每一步表示一次已接受的请求或响应，步号和时钟拍号无关。')+tabs(group,back)+
     `<div class="reading"><div class="readMain"><section class="card article bench">
      <div class="titleline"><small>${kinds[group]}　${pad(n+1)} / ${pad(list.length)}</small>${link('lesson/'+lesson,what+'入门 '+ic('ArrowRight',14),'more')}</div>
      ${back?link(back,ic('ArrowLeft',14)+'回到原题 · '+esc(from.title),'inline'):''}
      <h2>${esc(item.title)}</h2><p>${esc(item.summary)}</p>
      ${isSva?(db.properties||[]).filter(x=>x.base===item.id).map(x=>link(from===x?back:'properties/'+x.id,'动手写 SVA · '+esc(x.title)+' '+ic('ArrowRight',15),'inline')).join(' '):''}
      <div id="benchWork">${isSva?waveTask():queueTask()}</div>
      <div id="resolution" aria-live="polite"></div>
      <hr><div class="titleline"><h3>核对 XSim 记录</h3>${button('benchFile:source',ic('FileCode',16)+'查看源码','more')}</div>
      <p class="fileHint">${isSva?'正常组应全部通过，注错组应捕获指定断言在目标拍的失败。':'两个检查器接收相同的事件。PASS 表示首错位置都与预期相符，允许样本中有错误响应。'}</p>
      <div class="row wrap benchRun">${button('benchRun:normal',ic('Play',15)+(isSva?'运行正常组':'本机重跑'),'primary')+
       (isSva?button('benchRun:fault',ic('Bug',15)+'运行注错组'):'')+button('benchFile:log',ic('FileText',15)+(isSva?'正常日志':'已存日志'))+
       (isSva?button('benchFile:faultLog','注错日志'):'')}</div>
      <div id="benchOutput" aria-live="polite"></div></section>
      <div class="nextrow">${link('practice','代码预测','more')+link(back||(next?group+'/'+next.id:isSva?'reorder':'weeks/9'),(back?'回到原题':next?'下一个实验':isSva?'乱序计分板':'第 9 周任务')+ic('ArrowRight',16),'primary')}</div></div>
      <section class="card related benchIndex">${index()}</section></div>`
 }
 function index(){
   return '<h2>实验目录　<small>'+db[mode].filter(e=>state.predict[e.id]).length+' / '+db[mode].length+'</small></h2>'+
    db[mode].map((e,j)=>link(mode+'/'+e.id,'<span>'+pad(j+1)+'</span>'+esc(e.title)+(state.predict[e.id]?ic('Check',15):''),e===item?'here':'')).join('')+
    '<hr>'+link('lesson/'+(mode==='assertions'?'sva-reset':'id-drain'),ic('BookOpen',16)+(mode==='assertions'?'复位与空成功':'收尾时怎样发现漏响应'))+
    link('project/'+(mode==='assertions'?'uvm-async':'uvm-bridge'),ic('Blocks',16)+(mode==='assertions'?'异步 FIFO 实战':'AXI4-Lite 桥接实战'))
 }
 function samples(rows){
   const columns=rows.length,labels=item.signals
   const bus=labels.map((_,i)=>[...item.rows,...item.goodRows].some(r=>![0,1].includes(r[i])))
   const diagram=rows.map((values,x)=>{
     const c=x+1,isPicked=!correctVersion&&pick===c
     const status=isPicked?(c===item.failCycle?'hit':'miss'):''
     const cells=values.map((v,y)=>{
       const previous=x?rows[x-1][y]:v
       const changed=correctVersion&&v!==item.rows[x][y]
       const path=bus[y]?'<path d="M0 8L5 4H95L100 8V30L95 34H5L0 30Z"/>':
         `<path d="M0 ${previous?6:32}V${v?6:32}H100"/>`
       return `<span class="${changed?'different':''}"><svg viewBox="0 0 100 38" preserveAspectRatio="none" aria-hidden="true">${path}</svg><b>${esc(v)}</b></span>`
     }).join('')
     const title=`第 ${c} 拍，`+labels.map((s,i)=>s+' '+values[i]).join('，')
     return `<button class="tick ${status}" data-action="benchTick:${c}" aria-label="${esc(title)}" ${correctVersion?'disabled':''}><strong>${c}</strong>${cells}</button>`
   }).join('')
   return `<div class="tickScroll" tabindex="0" aria-label="采样波形，共 ${columns} 拍，可左右滑动"><div class="ticks" style="--n:${columns}"><div class="tickLabels"><strong>采样沿</strong>${labels.map(l=>'<span>'+esc(l)+'</span>').join('')}</div>${diagram}</div></div>`
 }
 function waveTask(){
   return `<div class="snippet"><pre>${esc(item.property)}</pre></div>
     <div class="titleline"><h3>${correctVersion?'正常采样值':'点选首次违例的那一拍'}</h3>
     ${button('benchSwap',ic('ArrowUpDown',15)+(correctVersion?'回到注错组':'对比正常组'),'more')}</div>
     <div class="tickHelp">共 ${item.rows.length} 拍<span> · 显示不全时可左右滑动</span></div>
     ${samples(correctVersion?item.goodRows:item.rows)}
     <small>${correctVersion?'绿色底标出变化。'+esc(item.repair):'每列是一个上升沿的采样值，列间连线仅帮助读图。'}</small>`
 }
 function queueBox(split,h){
   const values=h.queues.map(([id,q])=>`<div class="qrow"><small>${split?'ID '+id:'队首'}</small><div>${q.length?q.map(e=>`<b>${split?'':'ID '+e.id+' · '}${e.value}</b>`).join(''):'<span>空</span>'}</div></div>`).join('')
   return `<div class="qbox"><h3>${split?'按 ID 分队列':'全局 FIFO'}</h3>${values}<p class="${h.bad?'issue':''}">${esc(h.note)}</p></div>`
 }
 function queueTask(){
   const events=item.events,max=events.length+1
   const label=step===0?'开始前':nextLabel(step)
   const event=events[step-1]
   const action=event?`${event[0]==='req'?'请求':'响应'}　ID ${event[1]} · ${event[2]}`:step?'核对未完成请求':'等待请求'
   const steps=events.map(([type,id,value],n)=>`<button data-action="benchStep:${n+1}" class="${step===n+1?'selected':''}" aria-pressed="${step===n+1}">
     <small>${pad(n+1)}　${type==='req'?'请求':'响应'}</small><b>ID ${id} · ${value}</b></button>`).join('')
   const answers=events.map(([type],n)=>type==='rsp'?n+1:0).filter(Boolean).concat(max,0)
   return `<div class="keyhint">ID 是请求的分组号。每个格子里，点号后是期望值（请求）或实收值（响应）。同 ID 按顺序返回，跨 ID 可乱序。</div>
     <div class="events">${steps}<button data-action="benchStep:${max}" class="${step===max?'selected':''}" aria-pressed="${step===max}">查看收尾</button></div>
     <div class="queueControls">${button('benchPrev',ic('ChevronLeft',16)+'上一步','sub')}<div><b>${label}</b><small>${action}</small></div>${button('benchNext','下一步'+ic('ChevronRight',16),'sub')}</div>
     <div class="queuePair">${queueBox(true,traces[0][step])}${queueBox(false,traces[1][step])}</div>
     <small>图中是执行当前一步后的队列，最左边先取出。有对应项时，即使比错也消耗一项。收尾时响应窗口已关闭，要检查有无遗留请求。</small>
     <h3>按 ID 检查，最早何时能判错？</h3>
     <div class="row wrap">${answers.map(n=>button('benchGuess:'+n,nextLabel(n),'sub '+(pick===n?(n===item.expected?'right':'bad'):''))).join('')}</div>`
 }
 function redraw(){
   const before=document.querySelector('.tickScroll')?.scrollLeft||0
   document.querySelector('#benchWork').innerHTML=mode==='assertions'?waveTask():queueTask()
   const pane=document.querySelector('.tickScroll')
   if(pane)pane.scrollLeft=before
 }
 function feedback(){
   const sva=mode==='assertions',ok=pick===(sva?item.failCycle:item.expected)
   const out=document.querySelector('#resolution')
   let html=''
   if(sva&&correctVersion){
     const at=item.failCycle-1
     const fixed=item.signals.flatMap((name,i)=>item.rows[at][i]===item.goodRows[at][i]?[]:[name+'='+item.goodRows[at][i]])
     html=`<div class="feedback right"><b>正常组 · ${item.checkCycles.length} 次检查全部通过</b><p>第 ${item.failCycle} 拍采到 ${esc(fixed.join('，'))}。实际检查拍为 ${item.checkCycles.join('、')}。${item.id==='reset-guard'?'第 2 拍触发的检查被第 3 拍的复位取消。':''}</p></div>`
   }else if(pick!==undefined){
     const result=!ok?'':sva?`触发拍为 ${item.triggerCycles.join('、')}，实际检查拍为 ${item.checkCycles.join('、')}。`:
       `按 ID 检查为${nextLabel(item.expected)}，全局 FIFO 为${nextLabel(item.fifoExpected)}。`
     html=`<div class="feedback ${ok?'right':'bad'}"><b>${ok?'判断正确':'再试一次，已加入错题'}</b><p>${esc(result)}${esc(ok?item.explanation:item.tip)}</p></div>`
   }
   out.innerHTML=html+(html&&back?link(back,'回到原题 '+ic('ArrowRight',15),'inline'):'')
 }
 function answer(n){
   pick=n
   const sva=mode==='assertions',ok=n===(sva?item.failCycle:item.expected)
   if(ok){
     delete state.wrong[item.id];state.predict[item.id]=true
     if(!sva)step=n||item.events.length+1
   }else state.wrong[item.id]=n+1
   active();view();redraw();feedback()
   document.querySelector('.benchIndex').innerHTML=index()
 }
 async function showFile(field){
   const path=location.hash,x=item,source=field==='source'
   const title=source?x.source.split('/').pop():field==='faultLog'?'注错日志':'已存实测日志'
   modal('<h2>正在读取…</h2>',true)
   try{
     const body=await text(x[field+'Key'])
     if(location.hash!==path||!document.querySelector('dialog').open)return
     const sva=mode==='assertions'
     const guide=sva?'HIT 表示后件检查通过，VIOLATION 表示失败。cycle 是采样拍号，ns 是仿真时间。EXIT 0 仅表示进程正常退出，断言结论要看前面的判定行。':
       'DRAIN 是收尾步骤，pending 是未响应数。RESULT 的两个首错步号依次属于按 ID 检查和全局 FIFO。0 表示没有出错。'
     const keyLines=body.split('\n').filter(line=>(sva?/^(HIT|VIOLATION) /:/^(DRAIN|RESULT) /).test(line)).join('\n')
     modal('<h2>'+esc(title)+'</h2>'+(source?'<div class="codebody full">'+lines(body,0,0,true)+'</div>':
       '<p>'+guide+'</p><pre class="log logKeys">'+esc(keyLines)+'</pre><h3>完整记录</h3><pre class="log">'+esc(body)+'</pre>'),true)
   }catch{if(location.hash===path&&document.querySelector('dialog').open)modal('<p>读取失败，请检查本地服务。</p>')}
 }
 async function run(fault){
   const out=document.querySelector('#benchOutput')
   const buttons=document.querySelectorAll('.benchRun [data-action^=benchRun]')
   buttons.forEach(b=>b.disabled=true)
   out.innerHTML='<p class="running">正在用 XSim 编译并核对记录…</p>'
   try{
     const r=await fetch('/api/run',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:item.id,fault})})
     const result=await r.json()
     out.innerHTML=`<div class="feedback ${r.ok?'right':'bad'}"><b>${r.ok?fault?'捕获到预期违例':'与预期一致':'本次运行未通过'}</b><pre>${esc(result.output||result.error)}</pre></div>`
     if(r.ok)active()
   }catch{out.textContent='未能连接仿真服务。'}
   finally{buttons.forEach(b=>b.disabled=false)}
 }
 function action(k,s){
   if(k==='benchFile')return showFile(s)
   if(k==='benchRun')return run(s==='fault')
   if(k==='benchGuess'||k==='benchTick')return answer(Number(s))
   if(k==='benchSwap')correctVersion=!correctVersion
   if(k==='benchStep')step=Number(s)
   if(k==='benchPrev')step=Math.max(0,step-1)
   if(k==='benchNext')step=Math.min(item.events.length+1,step+1)
   redraw()
   if(k==='benchSwap'){feedback();document.querySelector('[data-action=benchSwap]')?.focus({preventScroll:true})}
 }
 return {tabs,page,action}
}

export { createBench, traceQueues }
