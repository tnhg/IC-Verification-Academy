const titles={preview:'静态推演',live:'本机实跑',reference:'参考实测',starter:'起始实测'}
const directions=['空闲','读','写','同读写']
const groups={sel:'PSEL 被选中',en:'PENABLE 进入访问',ready:'PREADY 已就绪',ok:'!PSLVERR 没报错'}
const traceTag={SETUP:'准备',WAIT:'等待',COMPLETE:'完成'}
const percent=(h,n)=>Number((100*h/n).toFixed(2))+'%'
const clean=obj=>Object.fromEntries(Object.keys(obj).sort().map(k=>[k,Array.isArray(obj[k])?[...obj[k]].sort():obj[k]]))
const compare=(a,b)=>JSON.stringify(clean(a))===JSON.stringify(clean(b))
const sameKeys=(a,b)=>Object.keys(a).sort().join()===Object.keys(b).sort().join()
const cell=(c,k)=>c.rows[Math.floor(k/c.cols.length)]+' · '+c.cols[k%c.cols.length]
function scope(c){
 return c.project==='syncfifo'?'上升沿前确定读写能否获准。每拍先列读再列写，两行共用同一组沿前和沿后状态。两次记录的顺序不改变电路。实跑使用项目原始 RTL，深度 4、字宽 8。':
  c.id==='bin-gate'?'将两份独立 APB 日志按准备、等待和完成顺序送入覆盖组。labs/closure/tb.sv 第 61 行在准备前设置 PREADY=1、PSLVERR=0，第 88 行在等待期间拉低 PREADY。这两段的错误位不代表响应。两组的时间各自从零开始。':
   '以桥接器 34 笔基线和已选定向实测为输入。这里在 XSim 中重放交易并调用覆盖组。要重新驱动桥接器，请前往回归与覆盖。'
}
export function validBins(c,x){
 if(!x||typeof x!=='object'||Array.isArray(x)||!sameKeys(c.starter,x))return false
 const list=(xs,keys)=>Array.isArray(xs)&&xs.length===new Set(xs).size&&xs.every(t=>keys.includes(t))
 if(c.id==='bin-gate')return list(x.gate,Object.keys(groups))
 if(c.id==='bin-space')return typeof x.accepted==='boolean'&&typeof x.before==='boolean'&&list(x.omit,[0,2,3,5])
 if(c.id==='bin-twice')return [1,2,3].includes(x.least)&&typeof x.steps==='string'&&x.steps.length===12&&![...x.steps].some(n=>!'0123'.includes(n))
 return Number.isInteger(x.cut)&&x.cut>0&&x.cut<8&&list(x.more,c.extras)
}
function proof(c,r){
 const out=['### 功能覆盖 · '+c.title,'',c.task,scope(c),'采样条件、输入选择与源文件指纹','~~~json',JSON.stringify(r.settings),'~~~','cover.sv SHA-256 '+r.sha,
  titles[r.mode]+' · XSim 2023.2 · 种子 1','~~~systemverilog',r.model,'~~~',
  r.samples+' 次采样，交叉覆盖 '+r.hits+'/'+r.total+'，每格至少 '+r.threshold+' 次。',...(r.correct?['本题计划与结果一致。']:r.issues),
  '', '| 组合 | 当前命中 | 计划下的命中 |','| --- | --- | --- |']
 for(let i=0;i<r.counts.length;i++)out.push('| '+cell(c,i)+' | '+(r.omit.includes(i)?'忽略':r.counts[i])+' | '+(r.goalOmit.includes(i)?'不适用':r.goal[i])+' |')
 const first=r.rows.find(x=>x.diff)||r.rows.find(x=>x.pick)
 if(first){
  const snippets=r.log.split('\n')
  out.push('','核对第 '+first.i+' 项，'+cell(c,first.key),'~~~text')
  if(first.path)out.push(first.path+'  L'+first.line+'  '+first.raw)
  for(const i of [first.fifoLine,first.proof].filter(Boolean))out.push('L'+i+'  '+snippets[i-1])
  out.push('~~~')
 }
 out.push('','复现需要同时下载 cover.sv。在空目录依次执行下列命令。','~~~text',...r.log.split('\n').filter(t=>t.startsWith('$ ')).map(t=>t.slice(2)),'~~~','交叉覆盖率只描述当前计划的命中，数据正确性仍需独立检查。')
 return out.join('\n')
}
async function request(path,payload){
 let reply,result
 try{
   reply=await fetch('/api/bins'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)})
   result=await reply.json()
 }catch{throw Error('无法读取本地实验服务。请检查服务是否在运行。')}
 if(!reply.ok)throw Error(result.error||'请求未完成。')
 return result
}
export function makeBins({previewClosure,db,state,esc,ic,pad,heading,link,download,active,view,modal,lines,toast,tabs}){
 const items=db.bins||[],cache=new Map(),pending=new Set()
 let mounted,serial=0
 const count=()=>items.filter(c=>state.predict[c.id]).length+' / '+items.length
 const menu=c=>items.map((e,i)=>link('bins/'+e.id,'<span>'+pad(i+1)+'</span>'+esc(e.title)+(state.predict[e.id]?ic('CircleCheck',15):''),e===c?'here':'')).join('')
 function page(id){
   const c=items.find(x=>x.id===id)||items[0],j=items.indexOf(c),token=++serial
   requestAnimationFrame(()=>{
     const el=document.querySelector('#binLab[data-token="'+token+'"]')
     if(el)mount(el,c)
   })
   const follow=items[j+1]
   return heading('SV 实验台','使用真实的 SystemVerilog 覆盖组，从一次采样追到交叉表的分子和分母。')+tabs('bins')+
   `<div class="reading"><div class="readMain"><section class="card" id="binLab" data-id="${c.id}" data-token="${token}">
     <div class="titleline"><small>功能覆盖 ${pad(j+1)} / ${pad(items.length)}</small>${link('lesson/'+c.lesson,'读本课 '+ic('ArrowRight',15),'more')}</div>
     <h2>${esc(c.title)}</h2><p>${esc(c.task)}</p>
     <div id="bnControls"></div>
     <div class="bnBar"><button class="more" id="bnUndo">撤销</button><button class="more" id="bnReset">还原起始设置</button>
       <button class="more" id="bnHint">${ic('Lightbulb',15)}提示与参考</button></div>
     <div class="bnBar"><button id="bnRun" class="primary">${ic('Play',16)}运行 XSim</button>
       <button id="bnPreview" class="sub">按当前设置推演</button><button class="more" id="bnStarter">起始实测</button></div>
     <p class="bnSmall">修改会自动保存并推演。只有本机实跑符合本题计划才计分。${c.project==='syncfifo'?'实跑会编译原项目 FIFO。':'实跑根据已有项目日志验证覆盖组。'}</p>
     <p id="bnError" role="alert"></p><p id="bnBusy" role="status"></p>
     <div id="bnOutput"></div>
     <div class="bnBar">${link('project/'+c.project,'查看项目','more')+link('weeks/'+c.week,'第 '+c.week+' 周作品','more')+link('lesson/job-bins-review','覆盖率评审','more')+link(c.project==='syncfifo'?'wave':'runs/closure',c.project==='syncfifo'?'同步 FIFO 波形':'查看桥接回归资料','more')}</div>
   </section><div class="nextrow">${link('review/wrong','回看错题','more')+link(follow?'bins/'+follow.id:'lesson/job-bins-review',(follow?'下一题':'去做评审')+ic('ArrowRight',15),'primary')}</div></div>
   <aside class="card related judgeNav"><div class="titleline"><h2>功能覆盖</h2><small id="bnCount">${count()}</small></div><div id="bnList">${menu(c)}</div></aside></div>`
 }
 function mount(el,c){
  const $=s=>el.querySelector(s),id=c.id,stack=[],box=$('#bnOutput'),busy=$('#bnBusy'),err=$('#bnError')
  let draft=validBins(c,state.binDrafts[id])?state.binDrafts[id]:c.starter
  let r,idx=1,k=0,job=0,cutoff=false
  const selected=(key,n)=>draft[key]===n?' selected':''
  const toggle=(key,v,label)=>`<button data-bn-key="${key}" data-bn-value="${v}" aria-pressed="${Array.isArray(draft[key])?draft[key].includes(v):draft[key]===v}">${esc(label)}</button>`
  const stepLabel=i=>c.project==='syncfifo'?'第 '+i.t+' 拍 · '+(i.wr?'写':'读'):id==='bin-gate'?traceTag[i.tag]+' · '+i.ns+' ns':i.name+' · '+i.wait+' 拍'
  function editor(){
    let content=''
    if(id==='bin-gate')content=`<b>哪些条件必须同时成立？</b><div class="bnChoice">${Object.entries(groups).map(([k,t])=>toggle('gate',k,t)).join('')}</div>
      <pre id="bnClause">${esc('if ('+(Object.keys(groups).filter(t=>draft.gate.includes(t)).map(t=>groups[t].split(' ')[0].toLowerCase()).join(' && ')||"1\'b1")+') cov.sample();')}</pre>`
    if(id==='bin-space')content=`<b>何时采样</b><div class="bnChoice">${toggle('accepted',false,'发出请求')+toggle('accepted',true,'获准操作')}</div>
      <b>取哪个占用量</b><div class="bnChoice">${toggle('before',true,'沿前')+toggle('before',false,'沿后')}</div>
      <b>排除哪些组合（ignore_bins）</b><div class="bnChoice">${[0,2,3,5].map((k,i)=>toggle('omit',k,['空时读','满时读','空时写','满时写'][i])).join('')}</div>`
    if(id==='bin-twice')content=`<b>每格最少命中几次（option.at_least）</b>
      <div class="bnChoice">${[1,2,3].map(n=>toggle('least',n,n+' 次')).join('')}</div>
      <b>12 拍激励</b><div class="bnStim">${[...draft.steps].map((s,i)=>`<label>第 ${i+1} 拍<select data-bn-step="${i}">${directions.map((t,j)=>'<option value="'+j+'"'+(+s===j?' selected':'')+'>'+t+'</option>').join('')}</select></label>`).join('')}</div>`
    if(id==='bin-waits')content=`<label>短等待的上界 <select id="bnCut">${[1,2,3,4,5,6,7].map(n=>'<option value="'+n+'"'+selected('cut',n)+'>'+n+' 拍</option>').join('')}</select></label>
      <p>零等待 0 拍　短等待 1–${draft.cut} 拍　长等待 ${draft.cut+1}–8 拍</p>
      <b>补测 · 已选 ${draft.more.length} 笔 / 预算 4 笔</b><div class="bnChoice">${c.extras.map(n=>toggle('more',n,(n.includes('-r')?'读':'写')+'错误 · '+n.slice(-1)+' 拍')).join('')}</div>`
    $('#bnControls').innerHTML=content
    update()
  }
  function update(){
    const wait=pending.has(id),same=r&&compare(draft,r.settings)
    for(const x of el.querySelectorAll('#bnControls button,#bnControls select,#bnRun,#bnPreview,#bnHint,#bnStarter,#bnReset'))x.disabled=wait
    $('#bnUndo').disabled=wait||!stack.length
    if($('#bnLoad'))$('#bnLoad').disabled=wait||same
    if($('#bnStale'))$('#bnStale').hidden=!!same
    if($('#bnAttach'))$('#bnAttach').disabled=wait||!same
    if($('#bnBridge'))$('#bnBridge').disabled=wait||!same||r.settings.cut!==3||!r.settings.more.length
  }
  function change(next,keep=true,solve=true){
    if(!validBins(c,next))return
    if(keep){stack.push(draft);if(stack.length>35)stack.shift()}
    draft=next;state.binDrafts[id]=draft;active()
    editor()
    if(solve)run('preview',false)
  }
  function paint(){
    const wasOpen=$('#bnProof')?.open
    const x=r.rows[idx-1],n=c.cols.length,values=cutoff?x.counts:r.counts
    const target=r.goalOmit.includes(k)?'按计划，这一格不计入分母。':'按规定采样整段输入会命中 '+r.goal[k]+' 次，本题要求每格至少 '+(id==='bin-twice'?2:1)+' 次。'
    const grid=c.rows.map((row,i)=>'<strong>'+row+'</strong>'+c.cols.map((_,j)=>{
      const z=n*i+j,hit=values[z],skip=r.omit.includes(z)
      return `<button data-bn-cell="${z}" aria-pressed="${z===k}" class="${skip?'ignored':hit>=r.threshold?'hit':'miss'}" aria-label="${cell(c,z)} ${skip?'已忽略':hit+' 次'}"><b>${skip?'—':hit}</b><small>${skip?'忽略':hit>=r.threshold?'已达标':hit?'差 '+(r.threshold-hit)+' 次':'未命中'}</small></button>`
    }).join('')).join('')
    const observed=r.rows.filter(v=>v.key===k&&v.pick&&(!cutoff||v.i<=idx))
    const tags=observed.map(v=>`<button class="more" data-bn-number="${v.i}">${esc(stepLabel(v))}</button>`).join('')
    const stats=`<div class="bnSummary"><div><b>${cutoff?x.samples:r.samples}</b>采样次数</div><div><b>${r.threshold}</b>每格门槛</div><div><b>${cutoff?x.hits:r.hits} / ${r.total}</b>已达标格</div><div><b>${percent(cutoff?x.hits:r.hits,r.total)}</b>交叉覆盖率</div></div>`
    const selectedKey=x.pick?(r.omit.includes(x.key)?'已采样，该格被忽略':'计入 '+cell(c,x.key)):'跳过采样'
    const shown=r.log?.split('\n')
    const detail=c.project==='syncfifo'?`沿前有 ${x.pre} 项，读请求 ${x.rdReq}、写请求 ${x.wrReq}，获准读 ${x.pop}、获准写 ${x.push}。沿后有 ${x.post} 项，读口保留值为 ${x.dout}。本行检查${x.wr?'写':'读'}。`:
      id==='bin-gate'?`${x.name} · ${x.ns} ns · ${traceTag[x.tag]}。PSEL=${x.sel}，PENABLE=${x.en}，PREADY=${x.ready}，PSLVERR=${x.err}。${x.wr?'写':'读'}操作，${x.want?'传输在这里完成。':'这一拍没有完成传输，错误位此时无效。'}`:
      `地址 0x${x.addr}，${x.wr?'写':'读'}${x.err?'错误':'成功'}，等待 ${x.wait} 拍。`
    const proofLines=[x.raw?x.path+'  L'+x.line+'\n'+x.raw:'',...[x.fifoLine,x.proof].filter(Boolean).map(i=>'L'+i+'  '+shown[i-1])].filter(Boolean)
    const slot=x.pick&&!r.omit.includes(x.key)?'，该格累计 '+x.counts[x.key]+' 次':''
    const h=cutoff?'下表只统计前 '+idx+' 项':'整段序列'
    $('#bnData').innerHTML=`<div class="bnBar"><b>${h}</b><button class="more" id="bnRange" aria-pressed="${cutoff}">${cutoff?'恢复整段统计':'只统计到当前项'}</button></div>
      ${stats}<div class="bnGrid" style="--bn-cols:${n}"><small>点选格子</small>${c.cols.map((v,i)=>'<strong>'+esc(id==='bin-waits'&&i?(i===1?'1–'+r.settings.cut:r.settings.cut+1+'–8')+' 拍':v)+'</strong>').join('')}${grid}</div>
      <section class="bnBucket" id="bnBucket" data-key="${k}"><b>${cell(c,k)}</b>
       <p>${r.omit.includes(k)?'当前格被排除。':h+'共命中 '+values[k]+' 次。'}${target}</p>
       <div class="bnBar">${tags||'本统计范围没有采到这一格。'}</div></section>
      <h3>逐项核对</h3><div class="bnBar">
       <button class="more" id="bnFirst" ${r.rows.some(v=>v.diff)?'':'disabled'}>定位首个采样差异</button>
       <button class="more" id="bnLast">最后一项</button>
      </div>
      <div class="bnPicker"><button id="bnPrev" aria-label="上一项" ${idx<=1?'disabled':''}>${ic('ChevronLeft',16)}</button>
       <select id="bnRow" aria-label="选择采样记录">${r.rows.map(v=>'<option value="'+v.i+'" '+(idx===v.i?'selected':'')+'>'+v.i+' · '+esc(stepLabel(v))+'</option>').join('')}</select>
       <button id="bnNext" aria-label="下一项" ${idx>=r.rows.length?'disabled':''}>${ic('ChevronRight',16)}</button>
      </div>
      <section id="bnSample" data-item="${idx}" data-diff="${x.diff}"><p>${esc(detail)}</p>
        <b>${titles[r.mode]}${id==='bin-waits'?'（上界 '+r.settings.cut+'，补测 '+r.settings.more.length+' 笔）':''} · ${selectedKey}${slot}</b><p>计划要求 · ${x.want?'计入 '+cell(c,x.goal):'跳过采样'}</p>
        <p>到此项为止，已采样 ${x.samples} 次，达标 ${x.hits}/${r.total} 格。</p>
        ${proofLines.length?'<details id="bnProof" '+(wasOpen?'open':'')+'><summary>核对来源与日志行</summary><pre>'+esc(proofLines.join('\n'))+'</pre></details>':''}
      </section>`
    $('#bnRow').onchange=e=>{seek(+e.target.value);$('#bnRow').focus({preventScroll:true})}
  }
  function seek(n){
    idx=Math.max(1,Math.min(n,r.rows.length));k=r.rows[idx-1].key
    paint()
  }
  function render(result){
    r=result
    cutoff=false
    const live=r.mode==='live',archive=['starter','reference'].includes(r.mode)
    const msg=r.correct?(live?'本机实跑符合计划，已计入进度':archive?'归档符合计划':'推演符合计划，可进行实跑'):'还有需要修正的地方'
    const btn=(id,name)=>`<button id="${id}" class="more">${name}</button>`
    box.innerHTML=`<section id="bnReport" data-mode="${r.mode}" data-correct="${r.correct}">
      <div class="titleline"><b>${titles[r.mode]}${id==='bin-waits'?' · 短等待上界 '+r.settings.cut+' · 补测 '+r.settings.more.length+' 笔':''}</b><small>${live?'XSim 2023.2':archive?'归档不计分':'未调用仿真器'}</small></div>
      <div id="bnStale" hidden>下方使用了不同的设置。${btn('bnLoad','载入该设置')}</div>
      <h3 id="bnVerdict" class="${r.correct?'bnYes':'bnNo'}">整段 ${r.rows.length} 项 · ${r.hits}/${r.total} 格 · ${msg}</h3>
      ${r.issues.map(t=>'<p>'+esc(t)+'</p>').join('')}
      ${r.errors.length?`<details><summary>哪些信号组合会判错？</summary><p>按 PSEL、PENABLE、PREADY、PSLVERR 顺序列出。这张真值表也含实际总线可能走不到的输入。</p>
       <pre>${r.errors.map(e=>e.bits+'  当前 '+e.got+'  计划 '+e.want).join('\n')}</pre></details>`:''}
      ${id==='bin-gate'&&r.correct?'<p>两个项目用例均返回错误。成功响应两格目前没有样本，不能为追求满分提前采样。</p>':''}
      <div id="bnData"></div>
      ${id==='bin-waits'?`<section class="bnBucket"><b>把这次选择带到真实桥接回归</b><p>回归页的短等待上限固定为 3 拍。对齐上界并至少选一笔，就可以用下方结果替换回归页已有勾选。仍需在回归页主动点击重跑。</p>
          <button class="sub" id="bnBridge">带上这 ${r.settings.more.length} 笔，预览回归</button>
          <p>也可以直接看“资料”里的日志。以读错误 8 拍为例，数完八个 WAIT，再对照 RESPONSE 和两条 HOLD 的响应码。</p></section>`:''}
      <details id="bnModel"><summary>查看当前 covergroup</summary><pre>${esc(r.model)}</pre></details>
      <p class="bnSmall">${scope(c)}</p>
      <div class="bnBar">${btn('bnView','完整 SV')+btn('bnSource','下载 cover.sv')+(r.log?btn('bnLog','完整日志')+btn('bnDownload','下载日志')+btn('bnExport','下载报告'):'')+(live?btn('bnAttach','加入第 '+c.week+' 周作品'):'')}</div>
    </section>`
    const first=r.rows.find(v=>v.diff)||r.rows.find(v=>v.pick)
    seek(first?.i||1)
    update()
  }
  function done(data,message,scroll){
    err.textContent=message;busy.textContent=''
    if(data)render(data)
    else{r=null;box.replaceChildren();update()}
    const pane=el.closest('.reading')
    pane.querySelector('#bnCount').textContent=count()
    pane.querySelector('#bnList').innerHTML=menu(c)
    if(scroll)(data?box:err).scrollIntoView({block:'start'})
  }
  function wait(){
    busy.textContent='XSim 正在编译覆盖组并逐项核对采样结果。可以先去看另一课。'
    update()
  }
  async function run(mode,follow=true){
    if(pending.has(id))return
    const serial=++job,live=mode==='live',archive=mode==='starter'||mode==='reference'
    if(live){pending.add(id);wait()}else busy.textContent=archive?'核对归档中…':'正在推演…'
    err.textContent=''
    let data,message=''
    try{
      data=await request(live?'':archive?'/archive':'/preview',archive?{id,kind:mode}:{id,settings:draft})
    }catch(e){message=e.message}
    if(live){
      pending.delete(id)
      if(data){
        cache.set(id,data)
        if(data.passed){state.predict[id]=true;delete state.wrong[id]}else state.wrong[id]=true
        active();view()
      }
      if(mounted?.el.isConnected&&mounted.id===id)mounted.done(data,message,el.isConnected)
      else toast(c.title+' · '+(message?'未完成':data.passed?'通过':'有差异'))
    }else if(el.isConnected&&job===serial)done(data,message,follow)
  }
  function attach(){
    if(!r||r.mode!=='live'||!compare(draft,r.settings))return
    const key=c.week-1,old=state.works[key]??db.weeks[key].template,part=proof(c,r)
    if(old.includes(part)){toast('已包含这份记录。');return}
    const next=[old,part].filter(Boolean).join('\n\n')
    if(next.length>50000){toast('超出作品长度，请单独下载。');return}
    state.works[key]=next;active();toast('已加入周作品。')
  }
  el.addEventListener('change',e=>{
    const b=e.target,d=b.dataset
    if(b.id==='bnCut')change({...draft,cut:+b.value})
    if(d.bnStep!==undefined){
      const steps=[...draft.steps];steps[+d.bnStep]=b.value
      change({...draft,steps:steps.join('')})
      $('[data-bn-step="'+d.bnStep+'"]').focus({preventScroll:true})
    }
  })
  el.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b||b.disabled)return
    const d=b.dataset
    if(d.bnCell!==undefined){k=+d.bnCell;paint();$('[data-bn-cell="'+k+'"]').focus({preventScroll:true});return}
    if(d.bnNumber!==undefined){seek(+d.bnNumber);$('#bnSample').scrollIntoView({block:'center'});return}
    if(d.bnKey){
      const key=d.bnKey,raw=d.bnValue,old=draft[key]
      const v=key==='omit'?+raw:raw
      const value=Array.isArray(old)?(old.includes(v)?old.filter(x=>x!==v):[...old,v]):key==='least'?Number(raw):raw==='true'
      change({...draft,[key]:value})
      $('[data-bn-key="'+key+'"][data-bn-value="'+raw+'"]').focus({preventScroll:true})
      return
    }
    switch(b.id){
      case 'bnFirst':seek(r.rows.find(v=>v.diff).i);break
      case 'bnLast':seek(r.rows.length);break
      case 'bnRange':cutoff=!cutoff;paint();break
      case 'bnPrev':seek(idx-1);break
      case 'bnNext':seek(idx+1);break
      case 'bnUndo':change(stack.pop(),false);break
      case 'bnLoad':change(r.settings,true,false);break
      case 'bnReset':change(c.starter);break
      case 'bnRun':run('live');break
      case 'bnStarter':run('starter');break
      case 'bnPreview':run('preview');break
      case 'bnHint':
        modal(`<h2>${esc(c.title)}</h2><p>${esc(c.hint)}</p>
          <details class="bnHelp"><summary>查看一种参考方案</summary><p>${esc({
            'bin-gate':'同时要求 PSEL、PENABLE、PREADY。保留错误响应。',
            'bin-space':'用沿前占用量、获准操作，排除空时读和满时写。',
            'bin-twice':'门槛 2。十二拍依次安排 '+[...c.reference.steps||''].map(n=>directions[n]).join('、')+'。',
            'bin-waits':'短等待上限选 3。补读错误 0 和 4 拍，写错误 3 和 4 拍。还有其他可行组合。'
          }[id])}</p><div class="bnBar"><button id="bnFill" class="sub">载入参考设置</button>
          <button id="bnRead" class="more">查看参考实测</button></div></details>`)
        document.querySelector('#bnFill').onclick=()=>{document.querySelector('#dialog').close();change(c.reference)}
        document.querySelector('#bnRead').onclick=()=>{document.querySelector('#dialog').close();run('reference')}
        break
      case 'bnView':modal('<h2>cover.sv</h2><div class="codebody full">'+lines(r.source,0,0,true)+'</div>',true);break
      case 'bnLog':modal('<h2>XSim 采样记录</h2><div class="codebody full">'+lines(r.log,0,0,true)+'</div>',true);break
      case 'bnSource':download(r.source,'cover.sv');break
      case 'bnDownload':download(r.log,id+'-'+r.mode+'.log');break
      case 'bnExport':download(proof(c,r),id+'-'+r.mode+'.md');break
      case 'bnBridge':previewClosure(r.settings.more);break
      case 'bnAttach':attach();break
    }
  })
  mounted={el,id,done}
  editor();el.dataset.state='ready'
  if(pending.has(id))wait()
  else if(cache.has(id)&&compare(cache.get(id).settings,draft))render(cache.get(id))
  else run('preview',false)
 }
 return {page}
}
