// Guided reconstruction from fixed, measured variants. Student selections never become simulator input.
const stages=[
 {name:'启动',title:'让测试找到硬件',file:'top',fault:'normal',sample:1,
  intro:'先从 top 找入口。这个双口 RAM 可以同时写一个地址、读另一个地址。顶层把实际接口 bus 放进配置库，环境从库里取到同一个接口，才能接触到 RAM 的引脚。',
  mission:'选出启动时传入的测试类，再把虚接口送到读取它的组件。可以先展开源码查证。',
  slots:[
   ['运行哪个测试类','run_test("', '")',['uvm_test_top','ram_test','ram_env'],1,'run_test 需要一个已注册的测试类名。uvm_test_top 是创建后的实例名，ram_env 是它的子组件类型。'],
   ['把接口交给哪条实例路径','set(null, "', '", "vif", bus)',['uvm_test_top.env','ram_test.env','uvm_test_top.seq'],0,'ram_test 在 build_phase 中创建名为 env 的子组件。环境本身调用 get(this, "", "vif", vif)，所以要写实际实例路径。']],
  reference:'uvm-run-test',explain:'0 ns，RNTST 报告实际类 ram_test，LAB_BUILD 给出 uvm_test_top.env 和 4 个子组件。验证平台由类对象组成，DUT 仍然是顶层里的模块实例。'},
 {name:'连接',title:'把请求与观测分成两条路',file:'env',fault:'unwired',sample:1,
  intro:'激励沿序列、仲裁器和驱动器送入硬件。监视器从引脚另建一笔观测，交给记分板。两条路缺一不可。',
  mission:'补全 connect_phase。试一次只接通请求的情况，先猜监视器能否采到数据，再查看记分板比对了几次。',
  slots:[
   ['驱动器从哪里取请求','drv.seq_item_port.connect(',')',['sb.analysis_export','mon.ap','seqr.seq_item_export'],2,'驱动器向序列器取请求。analysis_export 接收的是已经观察到的事务。'],
   ['监视器把采样送给谁','','',['仅创建分析端口，不连接','mon.ap.connect(sb.analysis_export)'],1,'分析端口可以没有订阅者。漏连时采样仍有四次，比较数却为零。']],
  reference:'uvm-analysis',explain:'断开分析端口的实验里，LAB_LINK 显示 monitor=0。四次 LAB_MON 仍然存在，却没有任何 LAB_COMPARE。MISSING_LINK 来自收尾检查。'},
 {name:'采样',title:'读出同址写入后的新值',file:'monitor',fault:'early',sample:3,
  intro:'前三笔依次写地址 1、6、1，读端一直指向地址 1。第三笔把 3C 改成 C3。这块 RAM 的写入在上升沿更新，读口反映更新后的存储内容。',
  mission:'按这块 RAM 的约定，恢复监视器的采样位置，并预测第 3 笔写完后的读值。这里的 2 ns 只适用于这个课堂时钟与测试台。',
  slots:[
   ['在上升沿后怎样安排读取','','',['t.rd = vif.rd;  #2ns;','#2ns;  t.rd = vif.rd;'],1,'提前读取会在写入更新前拿到旧值。即使晚一点打印，已经存入 t.rd 的值也不会自己更新。'],
   ['第三笔期望读到的值',"8\'h",'',['C3','3C','A5'],0,'第三笔读写的都是地址 1。A5 在地址 6，3C 是地址 1 的旧值。']],
  reference:'nba',explain:'第 3 笔在 35 ns 上升沿写入。引脚探针在 36 ns 已读到 C3。提前采样的监视器在 35 ns 保存了 3C，到 37 ns 才打印。第一笔还会读到未知值。'},
 {name:'收尾',title:'等最后一笔完成比较再结束',file:'test',fault:'drop',sample:4,
  intro:'测试用 objection 告诉 UVM 当前还有工作。最后一个请求交给引脚后，序列就能返回。此时最后一次读操作可能还没发生。',
  mission:'决定何时撤销 objection，再给收尾检查选一个标准。对照第 4 笔，确认读端有没有真正返回地址 6 的 A5。',
  slots:[
   ['seq.start 返回之后','','',['等待 env.mon.published.wait_trigger()','立刻执行 drop_objection'],0,'本例最后的 item_done 早于监视发布。published 在同步的 ap.write 返回后触发。换成异步记分板时，还需要单独等待比较完成。'],
   ['交付前核对哪些计数','','',['仅检查 errors == 0','发送、采样、比较都为 4，且错误为 0'],1,'漏采最后一笔时，剩下三次比较仍可能全部正确。还要核对链路与预期数量。']],
  reference:'uvm-objection',explain:'40 ns 时发送 4 笔，只有 3 笔被监视。正常组在 46 ns 看见引脚返回 A5，47 ns 完成发布和比较。提前结束组在 40 ns 停止，收尾时报告 MISSING_SAMPLE。'}
]
const ids=['normal','unwired','early','drop']
const titles={normal:'正常组',unwired:'漏连观测端口',early:'采样过早',drop:'提前结束'}
const correct=(i,p)=>Array.isArray(p)&&stages[i].slots.every((s,j)=>p[j]===s[4])
const blank=()=>({answers:{},passed:{},checked:{}})
function record(old,version){
 const next={...blank(),version}
 if(!version||old?.version!==version)return next
 for(const [i,g] of stages.entries()){
   const picks=g.slots.map((slot,j)=>{
     const v=old.answers?.[i]?.[j]
     return Number.isInteger(v)&&v>=0&&v<slot[3].length?v:null
   })
   next.answers[i]=picks
   if(old.checked?.[i]===true&&picks.every(Number.isInteger))next.checked[i]=true
   if(correct(i,old.passed?.[i]))next.passed[i]=g.slots.map(s=>s[4])
 }
 return next
}
function check(ok){if(!ok)throw Error('UVM archive mismatch')}
async function evidence(data,text){
 const load=async(key,hash)=>{
   const raw=(await text(key)).replaceAll('\r\n','\n')
   const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(raw))
   check([...new Uint8Array(bytes)].map(b=>b.toString(16).padStart(2,'0')).join('')===hash)
   return raw.trimEnd().split('\n')
 }
 const src=await load(data.sourceKey,data.sha)
 const logs={}
 check(data.cases.length===4)
 for(const c of data.cases){
   const raw=await load(c.key,c.sha)
   const events=raw.map((line,i)=>({line,i:i+1})).filter(v=>/^(LAB_|RESULT case=)|\[RNTST\] Running test/.test(v.line))
   const group=k=>events.filter(v=>v.line.startsWith('LAB_'+k+' '))
   const result=events.at(-1)
   check(result.line===c.result&&result.line.startsWith('RESULT case='+c.id+' '))
   check(group('DRIVE').length===c.sent&&group('MON').length===c.samples&&group('COMPARE').length===c.compared)
   check(raw.some(l=>l.includes('[RNTST] Running test ram_test')))
   if(c.code)check(raw.some(l=>l.includes('['+c.code+']')))
   logs[c.id]={events,raw,group,result,c}
 }
 check(ids.every(id=>logs[id]))
 return {src,logs}
}
function printed(rows){
 return rows.filter(Boolean).map(v=>'L'+v.i+'  '+v.line).join('\n')
}
function get(v,k){
 if(!v)return '—'
 const hit=v.line.split(' ').find(s=>s.startsWith(k+'='))
 return hit?.split('=')[1]?.toUpperCase()||'—'
}
function summary(r){
 const {sent,samples,compared,errors,endNs}=r.c
 return `发送 ${sent} · 采样 ${samples} · 比较 ${compared} · 不匹配 ${errors} · ${endNs} ns 结束`
}
export function makeAssembly({db,state,active,esc,ic,link,text,pad,download,toast}){
 const data=db.assembly
 const version=data?.version
 const $=s=>document.querySelector(s)
 let serial=0,busy=false
 // Personal reruns apply to this live session. Imported notes cannot grant a live result.
 const verified=new Map()
 function clean(){state.assembly=record(state.assembly,version)}
 clean()
 function merge(incoming){
   clean()
   const old=state.assembly,foreign=record(incoming,version)
   for(const i of Object.keys(foreign.answers)){
     if(foreign.passed[i])old.passed[i]=foreign.passed[i]
     if(!old.answers[i].some(Number.isInteger)&&foreign.answers[i].some(Number.isInteger)){
       old.answers[i]=foreign.answers[i]
       if(foreign.checked[i])old.checked[i]=true
     }
   }
 }
 function page(arg){
   clean()
   if(!version)return '<p>请重新启动本地课程服务，载入 RAM 教学台。</p>'
   const index=['1','2','3','4'].includes(arg)?+arg-1:stages.findIndex((g,j)=>!state.assembly.passed[j])
   const i=index===-1?0:index
   const view=++serial
   requestAnimationFrame(async()=>{
     const root=$('#assembly[data-id="'+view+'"]')
     if(!root)return
     try{
       const rows=await evidence(data,text)
       if(root.isConnected)mount(root,i,rows)
     }catch{
       root.dataset.state='error'
       root.innerHTML='<p role="alert">源码或实测日志与当前课程版本不一致，无法继续组装。请检查 RAM 教学台的四份记录。</p>'
     }
   })
   return `<div id="assembly" data-id="${view}" data-step="${i+1}" data-state="loading">正在核对 UVM 源码与四份实测记录…</div>`
 }

 function mount(root,i,{src,logs}){
   const g=stages[i], mode=g.fault, r=logs[mode]
   const local=s=>root.querySelector(s)
   const tag=location.hash.split('/')[3]
   const fromWeek=tag==='week-5', fromDay=tag==='study-task.assemble-'+(i+1)
   const suffix='/from-assemble-'+(i+1)+'-'+(fromWeek?'w':fromDay?'d':'o')
   const dest=j=>'assemble/'+(j+1)+(fromWeek?'/week-5':fromDay?'/study-task.assemble-'+(j+1):'')
   let sample=g.sample-1
   const stepButtons=()=>stages.map((z,j)=>link(dest(j),`<b>${pad(j+1)}</b>${z.name} ${state.assembly.passed[j]?ic('CircleCheck',16):''}`,j===i?'on':'')).join('')
   const component=c=>`<button type="button" data-file="${c.id}">${esc(c.name)}</button>`
   const chain=['sequence','driver','interface','monitor','scoreboard']
   const flow=chain.map(k=>component(data.components.find(c=>c.id===k))).join('<span>→</span>')
   const entries=data.steps.map((s,j)=>`<button type="button" data-line="${j}">${pad(j+1)}　${esc(s.title)}</button>`).join('')
   const refs=data.components.map(component).join('')
   const home=fromDay?link('study','回到日程','more'):link('weeks/5','回到第 5 周作品','more')
   root.innerHTML=`<nav class="asNav" aria-label="组装步骤">${stepButtons()}</nav>
   <div class="asGrid"><section class="card asLearn">
     <small>UVM 组装　/　${pad(i+1)}　${g.name}　·　约 12 分钟</small>
     <h1>${g.title}</h1><p>${g.intro}</p>
     <div class="asSketch"><b>ram_test　→　uvm_test_top.env</b>
       <div>${flow}</div><p>点击组件查看源码。序列通过 seqr 把请求交给驱动器，监视器从同一个接口读取引脚。</p>
     </div>
     <h2>补全两处选择</h2><p>${g.mission}</p>
     ${g.slots.map(([title,before,after,choices],j)=>`<fieldset><legend>${j+1}. ${title}</legend>
       ${choices.map((c,k)=>`<button type="button" data-pick="${j}-${k}" aria-pressed="false"><b>${String.fromCharCode(65+k)}</b><code>${esc(before+c+after)}</code></button>`).join('')}
       <p id="asHelp${j}" hidden></p></fieldset>`).join('')}
     <div class="row wrap"><button type="button" id="asCheck" class="primary">检查选择</button>
     ${link('lesson/'+g.reference+suffix,'查阅关联课 '+ic('ArrowRight',14),'more')}</div>
     <div role="status" id="asFeedback"></div>
   </section>
   <section class="card asRead">
    <div class="titleline"><h2>跟着源码走一遍</h2><small>UVM 1.2</small></div>
    <div class="asRefs">${refs}</div>
    <p id="asRole"></p><div id="asAnchor"></div>
    <pre id="asSource" tabindex="0" aria-label="课堂源码"></pre>
    <details id="asGuide"><summary>顺着正常日志读 12 个步骤</summary><div class="asSteps">${entries}</div></details>
    <p>课堂测试台复用${link('project/ram'+suffix,'双口 RAM 原始 RTL','more')}。读数延迟和 valid 标记只供本课使用。</p>
   </section></div>
   <section class="card asInspect">
    <div class="titleline"><h2>${i?'对照两组实测':'核对第一笔请求'}</h2><small>XSim 2023.2　·　种子 1</small></div>
    <p>选择事务，核对引脚值、监视器保留的值和记分板期望。下方显示归档记录，选择答案不会改变仿真输入。</p>
    <div class="asSamples" role="group" aria-label="选择事务">${['写 1 ← 3C','写 6 ← A5','写 1 ← C3','读地址 6'].map((s,j)=>`<button type="button" data-sample="${j}"><b>${pad(j+1)}</b>${s}</button>`).join('')}</div>
    <div class="asPair" id="asPair"></div>
    <p id="asWhy" hidden>${g.explain}</p>
    <details><summary>查看原始日志与命令</summary>
    ${(i?['normal',mode]:['normal']).map(id=>`<h3>${titles[id]} · ${logs[id].c.log}</h3><pre class="asLog" tabindex="0">${esc(logs[id].raw.join('\n'))}</pre>`).join('')}</details>
    <div class="asRunRow"><button id="asRun" type="button" ${db.xsim?'':'disabled'}>${ic('Play',15)}本机重跑${titles[mode]}</button>
     <div role="status" id="asReceipt"></div></div>
   </section>
   <section class="card asDone">
    <div><h2>带走你的组装记录</h2><p id="asCount"></p></div>
    <div class="row wrap"><button type="button" id="asSave">保存到第 5 周作品</button><button type="button" id="asDownload">下载 Markdown</button></div>
   </section><div class="nextrow">${home}<span id="asNext"></span></div>`
   function showSource(c,step){
     const part=src.slice(c.line-1,c.end).map((l,j)=>String(c.line+j).padStart(3)+'  '+l).join('\n')
     local('#asRole').textContent='L'+c.line+'–'+c.end+'　'+(c.role||c.text)
     local('#asSource').textContent=part
     local('#asSource').scrollTo(0,0)
     root.querySelectorAll('[data-file]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.file===c.id&&step===undefined))
     root.querySelectorAll('[data-line]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.line===step))
     const row=step===undefined?null:logs.normal.events.find(v=>v.line.startsWith(c.anchor))
     local('#asAnchor').innerHTML=row?'<pre>'+esc(printed([row]))+'</pre>':''
   }
   function focusSource(c,step){
     showSource(c,step)
     const y=local('#asRole').getBoundingClientRect().top
     if(y<90||y>innerHeight-245)local('#asRole').scrollIntoView({block:'start'})
   }
   function panel(id){
     const z=logs[id],row=k=>z.group(k)[sample]
     const d=row('DRIVE'),pin=row('PIN'),mon=row('MON'),sb=row('COMPARE')
     const timing=(e,k)=>e?get(e,k)+' · '+get(e,'ns')+' ns':'未发生'
     const early=id==='early'
     const facts=[
       ['驱动读地址',timing(d,'ra')],['探针读值',timing(pin,'rd')],
       ['保留读值 · 发布时间',timing(mon,'rd')],['记分板期望',sb?get(sb,'want'):'未比较']
     ]
     const head=i===0?z.events.filter(v=>v.line.includes('[RNTST]')||v.line.startsWith('LAB_BUILD')):z.group('LINK')
     const tail=i===3?[...z.group('SEQ_END'),...z.group('DROP')]:[]
     const rows=[...head,d,pin,mon,sb,...tail,z.result].filter(Boolean).sort((a,b)=>a.i-b.i)
     return `<article><h3>${titles[id]} <small>${esc(z.c.code||'PASS')}</small></h3>
       <dl>${facts.map(([k,v])=>`<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl>
       <p>${mon?'取值在 '+(Number(get(mon,'ns'))-(early?2:0))+' ns，发布在 '+get(mon,'ns')+' ns。':'没有这一笔的采样记录。'}
       ${sb?get(sb,'bad')==='1'?'数据不符。':'该笔吻合。':'没有该笔比较记录。'}</p>
       <pre tabindex="0">${esc(printed(rows))}</pre>
       <b>${summary(z)}</b></article>`
   }
   function inspect(){
     root.querySelectorAll('[data-sample]').forEach(b=>b.setAttribute('aria-pressed',Number(b.dataset.sample)===sample))
     local('#asPair').innerHTML=panel('normal')+(i?panel(mode):'')
   }

   function draw(){
     const a=state.assembly, picks=a.answers[i], checked=a.checked[i], ok=checked&&correct(i,picks)
     const count=Object.keys(a.passed).length
     local('.asNav').innerHTML=stepButtons()
     root.querySelectorAll('[data-pick]').forEach(b=>{
       const [j,k]=b.dataset.pick.split('-').map(Number)
       b.setAttribute('aria-pressed',picks[j]===k)
       b.classList.toggle('asMiss',!!checked&&picks[j]===k&&k!==g.slots[j][4])
     })
     g.slots.forEach((s,j)=>{
       const hint=local('#asHelp'+j)
       hint.hidden=!checked
       hint.textContent=checked?(picks[j]===s[4]?'正确。':'再试一次。')+s[5]:''
     })
     local('#asCheck').disabled=!picks.every(Number.isInteger)
     local('#asWhy').hidden=!checked
     local('#asFeedback').textContent=checked?(ok?'本步已通过。请对照下方实测记录，再进入下一步。':'有选择需要修正，请检查选项下的说明。'):''
     local('#asNext').innerHTML=ok?(i<3?link(dest(i+1),'下一步 · '+stages[i+1].name+' '+ic('ArrowRight',15),'primary'):count===4?link('weeks/5','查看第 5 周作品','primary'):link(dest(stages.findIndex((s,j)=>!a.passed[j])),'补齐未通过步骤','primary')):''
     local('#asCount').textContent=`已通过 ${count} / 4 步。记录保留每步答对时的选择。本页实跑 ${verified.size} / 4 组，重载后仅保留答题进度。`
     local('#asSave').disabled=count!==4
     local('#asDownload').disabled=!count
   }
   function writeup(){
     const passed=state.assembly.passed
     return ['### 双口 RAM · UVM 组装记录','课堂测试台 '+data.source+' · SHA-256 '+data.sha,'RTL '+data.rtl+' · '+data.commit,
       'XSim 2023.2 / UVM 1.2 · 种子 1 · 固定变体。选择题未直接参与编译。',
       ...stages.flatMap((z,j)=>{
         if(!passed[j])return []
         const id=z.fault,log=logs[id]
         return ['','#### '+pad(j+1)+' '+z.title,...z.slots.map(([t,l,h,c],k)=>'- '+t+'　'+l+c[passed[j][k]]+h),
           '- '+titles[id]+'　'+(verified.has(id)?'本页本机重跑已核对':'课程归档')+'　'+(log.c.code||'PASS'),
           '- '+log.c.log+' L'+log.result.i+'　'+log.result.line,'- '+z.explain]
       })].join('\n')
   }
   function receipt(){
     local('#asRun').disabled=!!busy||!db.xsim
     local('#asReceipt').textContent=busy?'正在重跑'+titles[busy]+'，离开页面后仍将继续。':verified.has(mode)?'本机已复核 · '+verified.get(mode):
       db.xsim?'只运行上方标出的固定组，故障组应检出对应错误。':'本机未检测到 XSim。可用已核对的归档完成全部步骤。'
   }
   async function run(){
     if(busy||!db.xsim)return
     busy=mode
     verified.delete(mode)
     receipt();draw()
     let err=''
     try{
       const res=await fetch('/api/run',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:'firstuvm-'+mode,fault:false})})
       const data=await res.json()
       if(!res.ok)throw Error(data.error||'重跑未成功')
       const rows=data.output.trimEnd().replaceAll('\r','').split('\n')
       const end=(r.c.code?'DETECTED '+mode+' '+r.c.code:'PASS normal')+' '+r.c.result
       const matches=rows.filter(l=>l.startsWith('LAB_')||l.startsWith('RESULT '))
       check(rows.at(-1)===end&&matches.join('\n')===r.events.filter(v=>!v.line.includes('[RNTST]')).map(v=>v.line).join('\n'))
       verified.set(mode,end)
     }catch(e){
       err=e.message==='UVM archive mismatch'?'实跑与归档事件不一致，本次未记为成功。':String(e.message).slice(-400)
     }finally{
       busy=false
       if(root.isConnected){
         receipt();draw()
         if(err)local('#asReceipt').textContent=err
       }else{
         $('#assembly')?.dispatchEvent(new Event('as-refresh'))
         toast(titles[mode]+(err?'未通过复核':'已完成复核'))
       }
     }
   }
   root.addEventListener('as-refresh',()=>{receipt();draw()})
   root.addEventListener('click',e=>{
     const b=e.target.closest('button')
     if(!b||b.disabled)return
     const k=b.dataset
     if(k.file)focusSource(data.components.find(c=>c.id===k.file))
     if(k.line!==undefined)focusSource(data.steps[k.line],k.line)
     if(k.sample!==undefined){sample=Number(k.sample);inspect()}
     if(k.pick){
       const [j,v]=k.pick.split('-').map(Number)
       const a=state.assembly
       a.answers[i][j]=v
       delete a.checked[i]
       active();draw()
     }
     if(b.id==='asCheck'){
       const a=state.assembly
       a.checked[i]=true
       if(correct(i,a.answers[i]))a.passed[i]=a.answers[i].slice()
       active();draw()
     }
     if(b.id==='asRun')run()
     if(b.id==='asDownload')download(writeup(),'UVM-RAM.md')
     if(b.id==='asSave'){
       const old=state.works[4]??db.weeks[4].template, doc=writeup()
       if(old.includes(doc)){toast('作品里已有这份组装记录');return}
       if((old+'\n\n'+doc).length>50000){toast('作品空间不足，请下载 Markdown 保留记录');return}
       state.works[4]=old+'\n\n'+doc
       active();toast('已追加到第 5 周作品，保留原有文字')
     }
   })
   showSource(data.components.find(c=>c.id===g.file))
   inspect();draw();receipt()
   root.dataset.state='ready'
 }
 function back(){
   const hit=/^#\/(lesson|project)\/([a-z0-9-]+)\/from-assemble-([1-4])-([wdo])$/.exec(location.hash)
   if(!hit)return
   const [,category,id,n,origin]=hit
   if(id!==(category==='project'?'ram':stages[n-1].reference))return
   const path='assemble/'+n+(origin==='w'?'/week-5':origin==='d'?'/study-task.assemble-'+n:'')
   const label='回到 UVM 组装第 '+n+' 步 · '+stages[n-1].name
   $('#main').insertAdjacentHTML('afterbegin','<div id="asBack">'+link(path,ic('ArrowLeft',16)+label,'inline')+'</div>')
   const invite=$('.asInvite a')
   if(invite){invite.href='#/'+path;invite.textContent=label}
 }
 return {page,merge,clean,back}
}
