const labels={'same-pass':'同拍通过','same-fail':'同拍违例','next-pass':'下一拍通过','next-fail':'下一拍违例',skip:'不触发'}
const issues={missed:'漏掉触发',extra:'多余触发',timing:'检查拍错误',weak:'漏报',strict:'误报'}
const details={
 'no-entry':'take 是面向出口 0 的接收事件，等于 |(in_valid & in_ready & ~in_dest)。valid 和 ready 分别取 out_valid[0] 与 out_ready[0]。',
 'keep-word':'valid 取 out_valid[0]，ready 取 out_ready[0]。data 是 out_data[15:0]，src 是 out_src[0]。不能用另一出口的就绪位。',
 'flush-run':'sv 和 sr 取 s_valid 与 s_ready。mv 和 ml 取 m_valid 与 m_last。先分清收集阶段和输出阶段。',
 'idle-count':'sv 和 sr 取 s_valid 与 s_ready，samples 是 input_samples。这里的 DUT 只在输入握手时累计一次。'
}
const how={starter:'起始写法 · 实测归档',reference:'参考写法 · 实测归档',preview:'静态推演 · 未调用 XSim',live:'本机实跑 · XSim 2023.2'}
const group=r=>r.fault?'注错组':'正常组'
const textValue=(k,n)=>k==='data'?'0x'+n.toString(16).padStart(4,'0').toUpperCase():String(n)
const sourceRows=(r,i)=>r.log.split('\n').slice(Math.max(0,i-1),i)
const checkName=x=>(x.start===x.end?'第 '+x.start+' 拍':x.start+' → '+x.end)+' · '+(x.passed?'通过':'违例')
function report(c,r){
 const [good,bad]=r.pair
 const out=['### SVA 实验 · '+c.title,'',c.task,'',how[r.mode]+'。'+r.tool+'，种子 1。',r.repo+' @ '+r.commit,'work.sv SHA-256 '+r.sha,
  '','~~~systemverilog','assert property ('+r.statement+');','~~~','',
  '抽象检查共 '+r.matrix.size+' 种输入，和计划不同的有 '+r.matrix.different+' 种。',
  '本次结论为'+(r.passed?'通过。':'仍需修改。')+' 新测试台使用同一个编译快照，两次仿真分别观察原版和教学注错版。']
 for(const a of [good,bad]){
   out.push('', '#### '+group(a), '触发 '+a.starts.length+' 次，完成 '+a.checks.length+' 次，违例 '+a.fails.length+' 次。')
   if(a.pending.length)out.push('截至仿真结束仍待检查的触发拍为 '+a.pending.join('、')+'，未计入通过。')
   const q=a.checks.find(x=>!x.passed)||a.checks.find(x=>x.end===c.last)||a.checks[0]
   if(q){
     const start=a.rows[q.start],end=a.rows[q.end]
     out.push(checkName(q),'~~~text',start.line+'  '+start.trace)
     if(start!==end)out.push(end.line+'  '+end.trace)
     out.push(q.stamp+'  '+sourceRows(r,q.stamp)[0],q.line+'  '+sourceRows(r,q.line)[0],'~~~')
   }
 }
 out.push('', '#### 复核',c.trace,'仅记录选中规则在给定序列中的行为。使用本次下载的 work.sv 复现。','~~~text',
   ...r.log.split('\n').filter(l=>l.startsWith('$ ')).map(l=>l.slice(2)),'~~~')
 return out.join('\n')
}
async function request(endpoint,body){
 let res,data
 try{
   res=await fetch('/api/properties'+endpoint,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
   data=await res.json()
 }catch{throw Error('无法取得结果，请检查本地服务。')}
 if(!res.ok)throw Error(data.error||'运行未完成。')
 return data
}
export function makeProperties({db,state,esc,ic,link,heading,pad,toast,active,view,lines,modal,download,tabs}){
 const items=db.properties||[],cache=new Map(),running=new Set()
 let mounted,serial=0
 const menu=c=>items.map((e,j)=>link('properties/'+e.id,'<span>'+pad(j+1)+'</span>'+esc(e.title)+(state.predict[e.id]?ic('CircleCheck',15):''),e===c?'here':'')).join('')
 const progress=()=>items.filter(e=>state.predict[e.id]).length+' / '+items.length
 function page(id){
  const c=items.find(x=>x.id===id)||items[0],idx=items.indexOf(c),token=++serial
  const tag=location.hash.split('/')[3]||''
  const origin=tag.match(/^from-(lesson|project)-([a-z0-9-]+)$/)
  const source=location.hash.split('/')[4]||''
  const extra=origin&&/^(?:core-\d+-\d+|plan-[a-z0-9-]+-\d+|study-[a-z0-9.-]+)$/.test(source)?'/'+source:''
  const returnTo=origin?origin[1]+'/'+origin[2]+extra:''
  const toBench='assertions/'+c.base+'/from-properties-'+c.id+(tag&&/^[a-z0-9.-]+$/.test(tag)?'/'+tag+extra:'')
  const fields=Object.entries({...c.flags,...c.history}).map(([k,v])=>`<div><code>${k}</code><span>${esc(v)}</span>${k in c.history?'<small>可检查保持</small>':''}</div>`).join('')
  requestAnimationFrame(()=>{
    const host=document.querySelector('#propertyLab[data-token="'+token+'"]')
    if(host)mount(host,c)
  })
  return heading('SV 实验台','手写一条并发断言，用原版和注错版 RTL 检查误报、漏报与采样时刻。')+tabs('properties')+
    `<div class="reading"><div class="readMain"><section class="card" id="propertyLab" data-token="${token}" data-id="${c.id}">
      <div class="titleline"><small>SVA 编程 ${pad(idx+1)} / ${pad(items.length)}</small>${link(toBench,'先练读图 '+ic('ArrowRight',15),'more')}</div>
      <h2>${esc(c.title)}</h2><p>${esc(c.task)}</p>
      <div class="prSignals">${fields}</div>
      <details id="prPorts"><summary>信号对应项目里的哪个端口？</summary><p>${esc(details[c.id])}</p>
        <p>${c.project==='router2'?'项目同步高有效复位。本测试只在开头复位，运行期间不会再次复位。':'项目低有效异步复位。'}测试台的 active 用于屏蔽开始采样前的空拍。disable iff 会异步取消待查项。</p></details>
      <div class="prEditor"><label for="prCode">assert property (@(posedge clk)<br>　disable iff (!active || ${c.project==='router2'?'rst':'!rst_n'})</label>
        <textarea rows="3" maxlength="320" id="prCode" autocomplete="off" spellcheck="false" autocorrect="off" autocapitalize="off" aria-label="编辑 SVA 前件、蕴含符和后件">${esc(state.propDrafts[c.id]??c.starter)}</textarea>
        <div>);<span id="prSaved">草稿自动保存</span><button id="prUndo" disabled>撤销替换</button></div></div>
      <div class="prBar"><button id="prTry" class="more">试试「${esc(c.example[0])}」</button><button class="more" id="prReset">还原起始写法</button><button class="more" id="prSyntax">支持的语法</button></div>
      <div class="prBar"><button id="prPreview" class="primary">${ic('Search',16)}检查写法</button><button id="prRun" class="sub">${ic('Play',16)}仿真两组</button></div>
      <div class="prBar"><button id="prStarter" class="more">${ic('FileText',16)}起始实测</button><button id="prHint" class="more">${ic('Lightbulb',16)}提示与参考</button></div>
      <p class="prSmall">检查写法会按题目模型推演。只有本机实跑同时通过规则检查和两组 RTL 检验才计分。归档随时可读。</p>
      <p id="prError" role="alert"></p><p id="prBusy" role="status"></p>
      <div id="prOutput"></div>
      <div class="prBar">${returnTo?link(returnTo,origin[1]==='lesson'?'回到原课':'回到原项目','more'):''}${link('lesson/'+c.lesson,returnTo?'配套原理':'回到本课','more')}${returnTo==='project/'+c.project?'':link('project/'+c.project,'关联项目','more')}${link('lesson/job-sva-review','断言评审','more')}${link('weeks/'+c.week,'第 '+c.week+' 周作品','more')}</div>
    </section><div class="nextrow">${link('review/wrong','回看错题','more')}${link(items[idx+1]?'properties/'+items[idx+1].id:'lesson/job-sva-review',(items[idx+1]?'下一题':'去做评审')+ic('ArrowRight',15),'primary')}</div></div>
    <aside class="card related judgeNav"><div class="titleline"><h2>SVA 编程</h2><small id="prCount">${progress()}</small></div><div id="prList">${menu(c)}</div></aside></div>`
 }
 function mount(host,c){
  const $=s=>host.querySelector(s),body=$('#prOutput'),code=$('#prCode'),error=$('#prError'),busy=$('#prBusy')
  const stack=[]
  let r,mode=1,t=c.last,epoch=0
  const same=()=>r&&r.code===code.value
  const update=()=>{
    const waiting=running.has(c.id)
    for(const id of ['prRun','prPreview','prStarter','prHint'])$('#'+id).disabled=waiting
    $('#prUndo').disabled=!stack.length
    if($('#prStale'))$('#prStale').hidden=!!same()
    for(const b of host.querySelectorAll('#prAttach,#prTicket'))b.disabled=!same()||waiting
    if($('#prLoad'))$('#prLoad').disabled=same()||waiting
  }
  function save(){
    epoch++;state.propDrafts[c.id]=code.value;active()
    error.textContent=''
    if(!running.has(c.id))busy.textContent=''
    $('#prSaved').textContent='草稿已存'
    update()
  }
  function fill(value){
    stack.push(code.value)
    if(stack.length>20)stack.shift()
    code.value=value;save()
    code.focus({preventScroll:true});code.scrollIntoView({block:'center'})
  }
  code.addEventListener('input',save)
  code.addEventListener('keydown',e=>{
    if((e.ctrlKey||e.metaKey)&&e.key==='Enter'){e.preventDefault();$('#prPreview').click()}
  })
  const vector=values=>Object.entries(values).map(([k,n])=>(k.startsWith('eq_')?k.slice(3)+(n?' 不变':' 改变'):k+'='+n)).join('　')
  function abstract(m){
    const n=2**Object.keys(c.flags).length,h=2**Object.keys(c.history).length
    const count='当前拍 '+n+' 种'+(m.size>n?' × 下一拍 '+n+' 种':'')+(h>1?' × 历史字段变化 '+h+' 种':'')
    let head=`<h3>对照规则的触发和判定</h3><p class="prSmall">${count} = ${m.size} 种组合。</p>
      <p>把题内开关逐一取 0 和 1${Object.keys(c.history).length?'，把历史字段分别看成改变或不变':''}。${m.size} 种组合中，${m.different} 种与题意不同。</p>
      <p class="prSmall">这是规则的逻辑检查，包含电路中未必会出现的组合。下面的 RTL 记录单独核对。</p>`
    if(!m.different)return head
    return head+`<div class="prBar">${Object.entries(m.counts).map(([k,n])=>n?'<b class="prBadge">'+issues[k]+' '+n+'</b>':'').join('')}</div>
      <p class="prSmall">每类最多列 3 个反例。点击展开查看。</p>`+m.examples.map((e,i)=>
      `<details class="prExample" ${i?'':'open'}><summary>${issues[e.reason]} · 反例 ${i+1}</summary>
      <div>当前拍　<code>${vector(e.current)}</code></div>
      ${Object.keys(e.following).length?'<div>下一拍　<code>'+vector(e.following)+'</code></div>':''}
      <div>计划要求<b>${labels[e.want]}</b>，当前写法<b>${labels[e.got]}</b>。</div>
      ${c.id==='keep-word'&&e.reason==='weak'&&e.following.eq_data&&!e.following.eq_src?'<p>即使两个入口送来的数据相同，也必须查出来源改变。</p>':''}</details>`).join('')
  }

  function paint(){
    const a=r.pair[mode],last=a.rows.length-1
    t=Math.min(last,Math.max(0,t))
    const row=a.rows[t],q=a.checks.find(v=>v.end===t),begin=q?.start??Math.max(0,t-1)
    const prev=a.rows[begin],due=a.checks.find(v=>v.start===t)
    const start=Math.max(0,Math.min(last-4,t-2))
    const names=Object.keys({...c.flags,...c.history})
    const metric=(title,x)=>`<div><b>${x}</b><small>${title}</small></div>`
    const text=(k,row)=>textValue(k,row.signals[k])
    const lines=r.log?.split('\n')
    const snippet=arr=>arr.map(i=>i+'  '+lines[i-1]).join('\n')
    const log=lines?snippet([...new Set([prev.line,row.line,...(q?[q.stamp,q.line]:[])])]):''
    const action=t===0?'复位，不启动检查。':due?'本拍触发，'+(due.end===t?'同拍检查。':'将在第 '+due.end+' 拍检查。'):a.pending.includes(t)?'第 '+t+' 拍触发新检查，应在第 '+(t+1)+' 拍判断。记录缺少这次采样，仍待定。':'本拍没有触发新的检查。'
    const changes=q&&begin<t?names.filter(k=>row.signals[k]!==prev.signals[k]).map(k=>k+' '+text(k,prev)+' → '+text(k,row)).join('，'):''
    const key=`<b class="${!q?'':q.passed?'prYes':'prNo'}">${q?checkName(q):'本拍没有到期的检查'}</b>`
    $('#prRows').innerHTML=`<div class="prBar prToggle">${r.pair.map((run,i)=>`<button data-pr-mode="${i}" aria-pressed="${i===mode}">${group(run)} · ${run.fails.length} 次违例</button>`).join('')}</div>
      <div class="prStats">${metric('触发',a.starts.length)}${metric('已通过',a.checks.length-a.fails.length)}${metric('违例',a.fails.length)}${metric('待定',a.pending.length)}</div>
      ${a.pending.length?'<p class="prSmall">第 '+a.pending.join('、')+' 拍还启动了一次检查，记录在后件采样前结束。待定不计成功。</p>':''}
      <div class="prBar">
        <button class="more" id="prFail" ${a.fails.length?'':'disabled'}>定位首个违例</button>
        <button class="more" id="prPlan">计划检查拍 ${c.last}</button>
        ${a.pending.length?'<button class="more" id="prPending">查看待定</button>':''}
      </div>
      <div class="prSeek"><button id="prPrev" aria-label="上一拍" ${t?'':'disabled'}>${ic('ChevronLeft',17)}</button>
        <select id="prTick" aria-label="选择采样拍">${a.rows.map(v=>`<option value="${v.t}" ${v.t===t?'selected':''}>第 ${v.t} 拍 · ${v.ns} ns</option>`).join('')}</select>
        <button id="prNext" aria-label="下一拍" ${t<last?'':'disabled'}>${ic('ChevronRight',17)}</button>
      </div>
      <p class="prSmall">拍号下方先看本拍到期的结果，再看本拍有没有新触发。待定表示已触发，记录结束时还没到检查拍。</p>
      <div class="prTrack">${a.rows.slice(start,start+5).map(v=>{
         const event=a.checks.find(k=>k.end===v.t)
         return `<button data-pr-tick="${v.t}" aria-pressed="${v.t===t}" class="${event?(event.passed?'passTick':'failTick'):''}"><b>${v.t}</b><small>${event?(event.passed?'通过':'违例'):v.t===0?'复位':'—'}</small><small class="prStart">${a.pending.includes(v.t)?'待定':a.starts.includes(v.t)?'触发':'—'}</small></button>`
      }).join('')}</div>
      <section id="prSample" data-mode="${mode}" data-tick="${t}" aria-live="polite">
      ${key}${changes?`<p>两拍的变化为 ${changes}。</p>`:'' }<p>${action}</p>
      <table><thead><tr><th>信号</th>${t!==begin?'<th>第 '+begin+' 拍</th>':''}<th>第 ${t} 拍</th></tr></thead>
        <tbody>${names.map(k=>`<tr><th>${k}</th>${t!==begin?'<td>'+text(k,prev)+'</td>':''}<td class="${row.signals[k]!==prev.signals[k]?'prChanged':''}">${text(k,row)}</td></tr>`).join('')}</tbody>
      </table>
      <p class="prSmall">${begin===t?'同拍只有一个采样值。':'蓝色标出两拍间改变的信号，是否违规取决于断言。'}${t===0?'第 0 拍取复位值。':''}</p>
      ${log?`<details id="prProof"><summary>查看本次日志的对应行</summary><pre>${esc(log)}</pre></details>`:''}</section>`
    $('#prRows').querySelector('#prTick').onchange=e=>{t=Number(e.target.value);paint();$('#prTick').focus({preventScroll:true})}
  }
  function render(data){
    r=data
    mode=r.pair[0].fails.length?0:1
    t=r.pair[mode].fails[0]??c.last
    const live=r.mode==='live',ok=r.passed&&live
    const archive=['starter','reference'].includes(r.mode)
    let verdict=ok?'实跑通过，已记录':r.matrix.different?'当前写法还有差异':r.mode==='preview'?'推演符合计划，等待实跑':r.passed?'参考写法符合计划':'实测未满足计划'
    const absent=!r.pair[1].starts.length
    const cause=absent?'注错组一次也没触发。没有违例不能说明它抓住了错误。'+(c.id==='idle-count'?'sv=1、sr=0 时也没有接收，单看 !sv 会漏掉这种等待。':''):
      r.pair[0].fails.length?'正常电路也报警了。先看正常组的第一个违例，确认触发条件是否过宽。':
      r.pair[1].fails.length===0?'这条规则漏掉了注错组。查触发时刻与后件需要覆盖的字段。':
      r.matrix.different?'两组波形中能看见故障，其他输入还可能误判。请展开规则反例。':
      '正常组没有违例，注错组的预期检查从第 '+c.first+' 拍到第 '+c.last+' 拍。'
    const title=r.mode==='preview'?'推演两条采样序列':'核对两组 XSim 结果'
    const file=(id,label)=>`<button class="more" id="${id}">${label}</button>`
    body.innerHTML=`<section id="prReport" data-mode="${r.mode}" data-state="${ok?'passed':r.matrix.different?'different':'exact'}">
      <div class="titleline"><b>${how[r.mode]}</b>${archive?'<small>归档不计分</small>':''}</div>
      <p id="prStale" hidden>编辑框与下方结果不同。请重新检查或载入这条写法。</p>
      <pre class="prSource">${esc(r.expression)}</pre>
      <div class="prBar">${file('prLoad','将这条写法放入编辑框')+file('prView','完整测试台与 RTL')+file('prSource','下载 SV')}</div>
      <h3 class="${r.matrix.different?'prNo':'prYes'}" id="prVerdict">${verdict}</h3>
      <p>${cause}</p>
      ${abstract(r.matrix)}
      <h3>${title}</h3><p>${esc(c.trace)}</p>
      <p class="prSmall">${r.mode==='preview'?'以下由课程波形和条件推演，尚未执行待测断言。':'以下是 XSim 重新驱动 RTL 的采样。'}沿间隔 10 ns，第 0 拍在 15 ns。以拍号对齐项目原记录，两个测试台的时间单位和停止位置可能不同。</p>
      <div id="prRows"></div>
      ${r.log?`<div class="prBar">${file('prLog','完整日志')+file('prDownload','下载日志')+file('prExport','下载实验报告')}</div>`:''}
      ${live?`<div class="prBar">${file('prAttach','加入第 '+c.week+' 周作品')}${ok&&c.id!=='idle-count'?file('prTicket','将实测断言附到项目排查记录'):''}</div>`:''}
      <details><summary>这次检查的范围</summary>
        <p>${esc(c.repair)}</p><p>本次只核对给出的两条序列和指定的布尔条件，不包含任意长历史或 X、Z 组合。单个断言通过不能证明整个设计正确。</p>
        <p>注错只在生成的第二个模块中进行。原文件 ${esc(r.file)} 保持不变。</p>
        <pre class="prSource">- ${esc(r.original)}\n+ ${esc(r.replacement)}</pre>
      </details>
    </section>`
    paint();update()
  }
  function wait(){
    busy.textContent='XSim 正在编译两份 RTL 并运行两个场景。可以切换课程，返回本页查看。'
    update()
  }
  function done(data,message){
    ++epoch;error.textContent=message;busy.textContent=''
    if(!data){body.replaceChildren();r=null;update();return}
    render(data)
    const pane=host.closest('.reading')
    pane.querySelector('#prList').innerHTML=menu(c)
    pane.querySelector('#prCount').textContent=progress()
    if(same())body.scrollIntoView({block:'start'})
  }
  async function solve(kind,follow=true){
    if(running.has(c.id))return
    const id=c.id,v=++epoch,live=kind==='live',preview=kind==='preview'
    error.textContent=''
    if(live){running.add(id);wait()}
    else busy.textContent=preview?'正在展开条件…':'正在核对日志…'
    let data=null,message=''
    try{
      data=await request(live?'':preview?'/preview':'/archive',live||preview?{id,code:code.value}:{id,kind})
    }catch(err){message=err.message}
    if(live){
      running.delete(id)
      if(data){
        cache.set(id,data)
        if(data.passed){state.predict[id]=true;delete state.wrong[id]}else state.wrong[id]=true
        active();view()
      }
      if(mounted?.host.isConnected&&mounted.id===id)mounted.done(data,message)
      else toast(c.title+' · '+(message?'运行未完成':data.passed?'通过':'有差异'))
    }else if(host.isConnected&&v===epoch){
      busy.textContent='';error.textContent=message
      if(data){render(data);if(follow)body.scrollIntoView({block:'start'})}
      else{body.replaceChildren();r=null;update()}
    }
  }

  function attach(analysis){
    if(!same()||r.mode!=='live')return
    const key=analysis?c.project:c.week-1,container=analysis?state.analysis:state.works
    const old=container[key]??(analysis?'':db.weeks[key].template),part=report(c,r)
    if(!old.includes(part)){
      const next=[old,part].filter(Boolean).join('\n\n')
      if(next.length>(analysis?6000:50000)){toast('记录长度超限，请单独下载报告。');return}
      container[key]=next;active();toast(analysis?'已附入项目排查记录。':'已加入周作品。')
    }else toast('已经包含这份记录。')
    if(analysis)location.hash='#/debug/'+c.project
  }
  host.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b||b.disabled)return
    const d=b.dataset
    if(d.prMode!==undefined){mode=+d.prMode;t=r.pair[mode].fails[0]??c.last;paint();return}
    if(d.prTick!==undefined){t=+d.prTick;paint();return}
    switch(b.id){
      case 'prUndo':code.value=stack.pop();save();break
      case 'prTry':fill(c.example[1]);break
      case 'prReset':fill(c.starter);break
      case 'prLoad':fill(r.code);break
      case 'prStarter':solve('starter');break
      case 'prRun':solve('live');break
      case 'prPreview':solve('preview');break
      case 'prHint':
        modal(`<h2>${esc(c.title)}</h2><p>${esc(c.hint)}</p>
          <details class="prRef"><summary>展开参考写法</summary><pre class="prSource">${esc(c.reference)}</pre>
          <div class="prBar"><button class="sub" id="prFill">放入编辑框</button><button class="more" id="prRead">查看参考实测</button></div></details>`)
        document.querySelector('#prFill').onclick=()=>{document.querySelector('#dialog').close();fill(c.reference)}
        document.querySelector('#prRead').onclick=()=>{document.querySelector('#dialog').close();solve('reference')}
        break
      case 'prSyntax':
        modal(`<h2>一条断言怎么写</h2>
        <p>左边写什么时候启动检查。右边写必须成立的条件。前件、后件各占一个采样点。</p>
        <pre class="prSource">req |-&gt; ack\nreq |=&gt; ack</pre>
        <p>上面用 req 和 ack 示意。第一行要求同拍应答，第二行要求下一拍应答。在编辑区使用本题给出的信号。</p>
        <p>支持 0、1、题内开关、!、&amp;&amp;、||、括号、与 0 或 1 的 == 或 != 比较。${Object.keys(c.history).length?`在 |=&gt; 右侧可写 $stable(${Object.keys(c.history)[0]}) 或 ${Object.keys(c.history)[0]} == $past(${Object.keys(c.history)[0]})。`:'本题无历史字段。'}只用一次蕴含符，末尾分号可省略。</p>
        <p>单条最多 320 字符、80 个词法单元、8 层括号。时钟、复位、断言外壳和打印动作由测试台提供。按 Ctrl + Enter 可检查写法。</p>`);break
      case 'prPrev':t--;paint();break
      case 'prNext':t++;paint();break
      case 'prFail':t=r.pair[mode].fails[0];paint();break
      case 'prPlan':t=c.last;paint();break
      case 'prPending':t=r.pair[mode].pending[0];paint();break
      case 'prSource':download(r.source,'work.sv');break
      case 'prDownload':download(r.log,c.id+'-'+r.mode+'.log');break
      case 'prView':modal('<h2>work.sv</h2><p>第 '+r.propertyLine+' 行是当前断言。下方包含原始 RTL、注错副本和上游许可。</p><div class="codebody full">'+lines(r.source,r.propertyLine,r.propertyLine,true)+'</div>',true);break
      case 'prLog':modal('<h2>XSim 实测 · '+esc(c.title)+'</h2><div class="codebody full">'+lines(r.log,0,0,true)+'</div>',true);break
      case 'prExport':download(report(c,r),c.id+'-'+r.mode+'.md');break
      case 'prAttach':attach(false);break
      case 'prTicket':attach(true);break
    }
  })
  mounted={id:c.id,host,done};host.dataset.state='ready'
  if(running.has(c.id))wait()
  else if(cache.has(c.id))render(cache.get(c.id))
  else solve('preview',false)
 }
 return {page}
}
