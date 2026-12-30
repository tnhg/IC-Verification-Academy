const PAGE=32
const hex=v=>'0x'+v.toString(16).toUpperCase().padStart(2,'0')
const show=(name,v)=>name==='addr'||name==='strb'?hex(v):v
const unpack=(c,k)=>{
 const row={}
 for(const [name,w] of Object.entries(c.fields).reverse()){
   row[name]=k%2**w
   k=Math.floor(k/2**w)
 }
 return Object.keys(c.fields).map(name=>[name,row[name]])
}
const describe=(c,k)=>unpack(c,k).map(([s,v])=>s+'='+show(s,v)).join('  ')
const keyLabel=(c,k)=>c.id==='addr-set'?hex(k):String(k)
function readable(c,k){
 const {addr,len,reg_id,wr,strb,used,rd}=Object.fromEntries(unpack(c,k))
 if(c.id==='byte-range')return (wr?'写':'读')+' '+len+' 字节。'+(len?'起点 '+addr+'，末字节 '+(addr+len-1)+(addr+len>16?'，超过 15。':'。'):'长度为 0，没有末字节。')
 if(c.id==='timer-mask')return (wr?'写 ':'读 ')+['RELOAD','COUNT','CTRL','STATUS'][reg_id]+'，字节选通为 '+strb.toString(2).padStart(4,'0')+'。'
 if(c.id==='addr-set')return '十进制 '+addr+'，二进制 '+addr.toString(2).padStart(8,'0')+'，低两位为 '+(addr%4).toString(2).padStart(2,'0')+'。'
 return '拍前占用 '+used+' 格，'+(rd&&wr?'同时读写':rd?'仅读':wr?'仅写':'空闲')+'。'
}
const typeOf=(r,k)=>r.extra.includes(k)?'extra':r.missing.includes(k)?'missing':!r.allowed.includes(k)?'off':
 !r.draws?'open':r.seen.includes(k)?'hit':r.supplement===k?'added':'hole'
const kinds={extra:'误放',missing:'误排',off:'按计划排除',open:'符合计划',hit:'随机见过',added:'定向补到',hole:'本轮未见'}
const linesOf=r=>r.log.split('\n')
function report(c,r){
 const out=['### 约束实验 · '+c.title,'',c.task,'',c.note,'',
  '记录来源为'+({starter:'起始写法归档',reference:'参考写法归档',live:'本机实跑'}[r.mode])+'。'+r.tool+'，种子 '+r.seed+'。',r.stamp,
  '完整源码 SHA-256　'+r.sha,'','~~~systemverilog',...r.terms.map(t=>t.sv),'~~~','',
  '全集 '+r.size+'，计划 '+r.target.length+'，允许 '+r.allowed.length+'，误放 '+r.extra.length+'，误排 '+r.missing.length+'。',
  '随机样本 '+r.draws.length+'，不同组合 '+r.seen.length+'，随机未见 '+r.unseen.length+'，补测后仍未见 '+r.after.length+'。']
 if(r.conflict.length)out.push('没有解。冲突条件所在行号为 '+r.conflict.map(i=>r.terms[i].line).join('、')+'。失败后未采样。')
 for(const [name,a] of [['误放',r.extra],['误排',r.missing]])if(a.length)out.push(name+'示例　'+describe(c,a[0]))
 out.push('', '编号按照字段声明顺序从高到低拼接。','', '| 样本 | 数值 | 是否在计划内 | 日志行 |','|---|---|---|---|')
 for(const d of r.draws)out.push('| '+d.n+(d.repeat?'（重复）':'')+' | '+describe(c,d.key)+' | '+(r.target.includes(d.key)?'是':'否')+' | '+d.line+' |')
 if(r.supplement!==null)out.push('| 定向 | '+describe(c,r.supplement)+' | '+(r.target.includes(r.supplement)?'是':'否')+' | '+(linesOf(r).indexOf('TARGET key='+r.supplement)+1)+' |')
 out.push('','本次检查只验证请求生成，没有驱动硬件。需另查接口实际握手、响应和错误处理。','',
   '~~~text','xvlog -sv work.sv','xelab -timescale 1ns/1ps -mt off classroom -s sim','xsim sim -sv_seed '+r.seed+' -runall','~~~')
 return out.join('\n')
}
async function request(path,obj){
 let reply,data
 try{
   reply=await fetch('/api/constraints'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(obj)})
   data=await reply.json()
 }catch{throw Error('没有收到完整结果。请检查本机课程服务。')}
 if(!reply.ok)throw Error(data.error||'本次运行没有完成。')
 return data
}

export function makeConstraints({db,state,esc,link,ic,pad,heading,modal,lines,tabs,active,view,download,toast}){
 const all=db.constraints||[],history=new Map(),pending=new Map()
 let mounted=null,serial=0
 const tally=()=>all.filter(c=>state.predict[c.id]).length+' / '+all.length
 const menu=c=>all.map((v,i)=>link('constraints/'+v.id,`<span>${pad(i+1)}</span>${esc(v.title)}${state.predict[v.id]?ic('CircleCheck',15):''}`,c===v?'here':'')).join('')
 function page(id){
   const c=all.find(t=>t.id===id)||all[0],n=all.indexOf(c)
   const d=state.ruleDrafts[c.id]||{code:c.starter,seed:c.seed}
   const current=++serial
   requestAnimationFrame(()=>{
     const host=document.querySelector('#constraintLab[data-token="'+current+'"]')
     if(host)mount(host,c)
   })
   const fields=Object.entries(c.fields).map(([s,w],i)=>`<div><code>${s}</code><span>${c.fieldNotes[i]}</span><small>${w} 位 · 0 至 ${2**w-1}</small></div>`).join('')
   return heading('SV 实验台','写下约束，先看哪些请求被允许，再用 XSim 抽样和定向补测。')+tabs('constraints')+
   `<div class="reading"><div class="readMain"><section id="constraintLab" class="card" data-token="${current}" data-id="${c.id}">
     <div class="titleline"><small>约束练习 ${pad(n+1)} / ${pad(all.length)}</small><small>${c.total} 种输入</small></div>
     <h2>${c.title}</h2><p>${c.task}</p><div class="csFields">${fields}</div>
     <div class="csEditor">
       <div><label for="csCode">constraint student {</label><span id="csSaved">自动保存草稿</span></div>
       <textarea id="csCode" spellcheck="false" autocorrect="off" autocapitalize="off" autocomplete="off" aria-label="编辑 SystemVerilog 约束" maxlength="720" rows="${Math.max(3,c.starter.split('\n').length+1)}">${esc(d.code)}</textarea>
       <div><code>}</code><button id="csUndo" disabled>${ic('RotateCcw',14)}撤销</button><button id="csReset">恢复起始写法</button></div>
     </div>
     <div class="csOptions">${c.examples.map(([name],idx)=>`<button class="more" data-cs-example="${idx}">试试「${name}」</button>`).join('')}</div>
     <div class="csControls"><label>种子 <input type="number" id="csSeed" min="1" max="999999" step="1" value="${esc(d.seed)}"></label>
       <button id="csPreview" class="primary">${ic('Search',16)}列举解集</button>
       <button id="csRun" class="sub">${ic('Play',16)}编译并仿真</button>
     </div>
     <div class="csTools"><button class="more" id="csStartLog">${ic('FileText',16)}起始实测</button><button class="more" id="csHint">${ic('Lightbulb',16)}提示与参考</button>
     <button class="more" id="csSyntax">支持的语法</button></div>
     <p class="csMuted">每次仿真尝试 ${c.samples} 笔，求解失败立即停止。若仍有未见的允许组合，自动定向补 1 笔。也可以在结果中指定另一笔，重跑时会替换原补测。仅实跑且解集与计划完全一致才计分。</p>
     <div id="csMessage" role="status"></div><div id="csError" role="alert"></div>
     <div id="csOutput"></div>
     <div class="csFoot"><p>${esc(c.note)}</p><div class="csTools">${link('lesson/'+c.lesson,'回到本课','more')}${link('lesson/uvm-item','请求如何交给驱动器','more')}${link('lesson/uvm-seq-seed','复现种子','more')}${link('project/'+c.project,'关联项目','more')}${link('weeks/'+c.week,'第 '+c.week+' 周作品','more')}${c.id==='fifo-legal'?link('wave','打开同步 FIFO','more'):''}</div></div>
    </section><div class="nextrow">${link('review/wrong','待复习','more')}${all[n+1]?link('constraints/'+all[n+1].id,'下一题 '+ic('ArrowRight',16),'primary'):link('lesson/job-constraints','学习权重分配 '+ic('ArrowRight',16),'primary')}</div>
    </div><aside class="card related judgeNav"><div class="titleline"><h2>约束练习</h2><small id="csCount">${tally()}</small></div><div id="csList">${menu(c)}</div></aside></div>`
 }

 function mount(host,c){
   const $=s=>host.querySelector(s)
   const code=$('#csCode'),seed=$('#csSeed'),out=$('#csOutput'),error=$('#csError'),msg=$('#csMessage')
   const stack=[]
   let index=0,filter='allowed',pageNo=0,epoch=0,visible=null
   const validSeed=()=>Number.isInteger(seed.valueAsNumber)&&seed.valueAsNumber>0&&seed.valueAsNumber<1000000
   const payload=()=>({id:c.id,code:code.value,seed:seed.valueAsNumber})
   const changed=()=>visible&&(code.value!==visible.code||seed.valueAsNumber!==visible.seed)
   const flags=()=>{
     const stale=changed()
     if($('#csStale'))$('#csStale').hidden=!stale
     if($('#csForce'))$('#csForce').disabled=!!stale||pending.has(c.id)
     if($('#csAttach'))$('#csAttach').disabled=!!stale
     host.querySelectorAll('[data-cs-drop]').forEach(b=>b.disabled=!!stale)
     for(const id of ['#csStartLog','#csHint','#csPreview'])$(id).disabled=pending.has(c.id)
     $('#csRun').disabled=pending.has(c.id)
     $('#csUndo').disabled=!stack.length
   }
   const save=()=>{
     ++epoch
     state.ruleDrafts[c.id]={code:code.value,seed:validSeed()?seed.valueAsNumber:c.seed}
     $('#csSaved').textContent=validSeed()?'已保存草稿':'种子待修正'
     active();error.textContent=''
     if(!pending.has(c.id))msg.textContent=''
     flags()
   }
   const fill=(value,resetSeed=false)=>{
     stack.push([code.value,seed.value])
     if(stack.length>20)stack.shift()
     code.value=value
     if(resetSeed)seed.value=String(c.seed)
     save()
     code.focus({preventScroll:true})
   }
   code.addEventListener('input',save)
   seed.addEventListener('input',save)
   code.addEventListener('keydown',e=>{
     if((e.ctrlKey||e.metaKey)&&e.key==='Enter'){e.preventDefault();$('#csPreview').click()}
   })
   function groups(r){
     const all=Array.from({length:r.size},(_,k)=>k)
     return {allowed:['允许',r.allowed],extra:['误放',r.extra],missing:['误排',r.missing],
       ...(r.draws?{unseen:['随机未见',r.unseen],seen:['随机见过',r.seen],after:['补测后未见',r.after]}:{}),
       off:['按计划排除',all.filter(k=>typeOf(r,k)==='off')],all:['全集',all]}
   }
   function select(k,kind=filter){
     const r=visible
     let list=groups(r)[kind]?.[1]
     if(!list?.includes(k)){kind='all';list=groups(r).all[1]}
     index=k;filter=kind;pageNo=Math.floor(list.indexOf(k)/PAGE)
     paint()
   }
   function paint(){
     const r=visible,g=groups(r),list=g[filter][1]
     const status=typeOf(r,index),records=r.draws?.filter(d=>d.key===index)||[]
     const fails=r.rejects[index]
     const fields=unpack(c,index)
     const last=pageNo*PAGE
     $('#csFilters').innerHTML=Object.entries(g).map(([k,[name,list]])=>`<button data-cs-filter="${k}" aria-pressed="${filter===k}" ${list.length?'':'disabled'}>${name} ${list.length}</button>`).join('')
     $('#csEntries').innerHTML=list.slice(last,last+PAGE).map(k=>`<button data-cs-cell="${k}" data-kind="${typeOf(r,k)}" aria-pressed="${index===k}" aria-label="${describe(c,k)}，${kinds[typeOf(r,k)]}">${keyLabel(c,k)}</button>`).join('')
     $('#csPages').innerHTML=list.length<=PAGE?'':`<button class="more" id="csPrev" ${pageNo===0?'disabled':''}>${ic('ChevronLeft',15)}上一页</button><small>${pageNo+1} / ${Math.ceil(list.length/PAGE)}</small><button class="more" id="csNext" ${last+PAGE>=list.length?'disabled':''}>下一页${ic('ChevronRight',15)}</button>`
     $('#csPick').innerHTML=fields.map(([name,v])=>`<label>${name} <select data-cs-field="${name}">${Array.from({length:2**c.fields[name]},(_,x)=>`<option value="${x}" ${x===v?'selected':''}>${show(name,x)}</option>`).join('')}</select></label>`).join('')
     const targeted=r.supplement===index
     $('#csDetail').innerHTML=`<div class="titleline"><b>${c.id==='addr-set'?'地址 '+hex(index):'组合 '+index}</b><b data-kind="${status}">${kinds[status]}</b></div>
       <p>${readable(c,index)}${r.target.includes(index)?'计划要求此组合。':'计划不包含此组合。'}</p>
       <p>${fails.length?'被条件 '+fails.map(i=>i+1).join('、')+' 排除。':'满足你看到的全部条件。'}${r.draws?(records.length?'随机记录第 '+records.map(d=>d.n).join('、')+' 笔。':r.allowed.includes(index)?'本轮随机阶段未抽到。':'')+(targeted?'定向阶段已命中。':''):''}</p>
       ${r.draws&&r.mode==='live'&&r.after.includes(index)?`<button id="csForce" class="sub">${ic('Target',15)}同种子重跑，指定补测此项</button>`:''}`
     let remaining=r.size
     $('#csRules').innerHTML=r.terms.map((t,i)=>{
       remaining=r.rejects.filter(js=>!js.some(n=>n<=i)).length
       return `<div class="csRule ${r.conflict.includes(i)?'csCore':''}" data-cs-term="${i}">
         <div><b>条件 ${i+1} · 第 ${t.line} 行</b><span>累积剩余 ${remaining} 种</span></div>
         <code>${esc(t.sv)}</code><p>${esc(t.text)}</p>
         <span class="${fails.includes(i)?'csBad':'csOk'}">${fails.includes(i)?'排除所选输入':'允许所选输入'}</span>
         <button class="more" data-cs-drop="${i}">移除此条件</button>
       </div>`
     }).join('')
     flags()
   }
   function render(r){
     visible=r
     const real=r.mode==='live',archive=['starter','reference'].includes(r.mode)
     const title={starter:'起始写法 · 实测归档',reference:'参考写法 · 实测归档',preview:'草稿预览 · 未运行 XSim',live:'本机实跑 · XSim 2023.2'}[r.mode]
     const verdict=!r.allowed.length?'没有解':!r.exact?'解集与计划不符':r.passed&&real?'实跑通过，已记录':'解集符合计划'
     const info=r.conflict.length?'条件 '+r.conflict.map(i=>i+1).join('、')+' 不能同时成立。下面标出一组冲突，在这组中去掉任一条件就有解。':
       r.exact?'没有误放或误排。'+(r.draws?'随机抽到哪些值还要看下面的样本。':'下一步可以运行真实的随机化。'):
       '误放表示你的约束允许了计划外输入，误排表示计划要求的输入被挡住了。点下面的编号，查出哪条规则导致差异。'
     const stats=rows=>`<div class="csStats">${rows.map(([t,n])=>`<div><b>${n}</b><small>${t}</small></div>`).join('')}</div>`
     const samples=r.draws?.length?`
       <h3>随机样本与定向补测</h3>
       ${stats([['随机笔数',r.draws.length],['不同组合',r.seen.length],['重复',r.draws.length-r.seen.length],['随机未见',r.unseen.length]])}
       <p>${r.supplement===null?'所有允许组合都已抽到，没有额外补测。':`${r.pick!==undefined?'指定':'自动'}补测了 ${describe(c,r.supplement)}，${r.target.includes(r.supplement)?'在计划内':'属于误放'}。补测后仍有 ${r.after.length} 种允许组合未见。`}</p>
       <p class="csMuted">以当前约束允许的 ${r.allowed.length} 种为分母。${r.exact?'':'其中含 '+r.extra.length+' 种误放，不能直接当作计划覆盖率。'}每次重跑单独统计。</p>
       <details class="csRows"><summary>逐笔核对字段与原始行号</summary>
         ${[...r.draws,...(r.supplement!==null?[{n:'补',key:r.supplement,line:linesOf(r).indexOf('TARGET key='+r.supplement)+1}]:[])].map(d=>`<button data-cs-draw="${d.key}"><b>${d.n}</b><span><code>${describe(c,d.key)}</code><small>${r.target.includes(d.key)?'计划内':'误放'} · ${d.repeat?'重复':d.n==='补'?'定向':'首次'} · 第 ${d.line} 行</small></span>${ic('ChevronRight',15)}</button>`).join('')}
       </details>`:r.draws?`<p class="csWarn">第 1 次 randomize() 返回 0。没有有效样本，未做定向补测。</p>`:''
     out.innerHTML=`<section id="csReport" data-mode="${r.mode}" data-state="${r.passed&&real?'passed':r.exact?'exact':r.allowed.length?'different':'empty'}">
       <div class="titleline"><b>${title}</b><small>种子 ${r.seed}</small></div>
       <p id="csStale" hidden>下方结果与编辑框或种子不同。可重新列举，或先载入对应写法。</p>
       ${archive?`<p class="csMuted">读取已存日志，不计分。<button class="more" id="csLoad">将这份写法放入编辑框</button></p>`:''}
       <h3 id="csVerdict" class="${r.exact?'csOk':'csBad'}">${verdict}</h3>
       ${stats([['计划',r.target.length],['允许',r.allowed.length],['误放',r.extra.length],['误排',r.missing.length]])}
       <p>${info}</p>${samples}
       <h3>逐个检查输入</h3>
       <p class="csMuted">${c.id==='addr-set'?'格内是十六进制地址。':'格内是把 '+Object.keys(c.fields).join('、')+' 从高到低拼成的十进制编号。'}点击一格或用下方字段选值。切换字段会回到全集。</p>
       <div id="csFilters"></div><div id="csEntries"></div><div id="csPages"></div>
       <div id="csPick"></div><div id="csDetail" aria-live="polite"></div>
       <h3>对照每一条条件</h3><div id="csRules"></div>
       <div class="csTools"><button class="more" id="csView">完整测试台</button><button class="more" id="csSource">下载 SV</button>
       ${r.draws?`<button class="more" id="csLog">实测日志</button><button class="more" id="csDownload">下载日志</button><button class="more" id="csExport">下载报告</button>`:''}
       ${real?`<button class="more" id="csAttach">加入第 ${c.week} 周作品</button>`:''}</div></section>`
     const first=r.extra[0]??r.missing[0]??r.after?.[0]??c.focus
     select(first,r.extra.length?'extra':r.missing.length?'missing':r.after?.length?'after':'allowed')
   }

   async function inspect(kind,follow=true){
     if(pending.has(c.id))return
     const v=++epoch
     error.textContent=''
     if(!kind&&!validSeed()){msg.textContent='';error.textContent='种子必须是 1 至 999999 的整数。';return}
     msg.textContent=kind?'正在核对归档…':'正在逐一列举…'
     try{
       const r=await request(kind?'/archive':'/preview',kind?{id:c.id,kind}:payload())
       if(!host.isConnected||v!==epoch)return
       render(r)
       msg.textContent=''
       if(follow)out.scrollIntoView({block:'start'})
     }catch(ex){
       if(!host.isConnected||v!==epoch)return
       error.textContent=ex.message
       msg.textContent=''
       visible=null;out.replaceChildren()
     }
   }
   const waiting=()=>{msg.textContent='XSim 正在编译和求解。可以离开本页，返回后看结果。';flags()}
   const complete=(r,message)=>{
     ++epoch
     msg.textContent=''
     error.textContent=message
     if(r){
       render(r)
       const reading=host.closest('.reading')
       reading.querySelector('#csList').innerHTML=menu(c)
       reading.querySelector('#csCount').textContent=tally()
       if(!changed())out.scrollIntoView({block:'start'})
     }else{
       visible=null;out.replaceChildren()
     }
     flags()
   }
   async function run(custom){
     if(pending.has(c.id))return
     if(!validSeed()){error.textContent='种子必须是 1 至 999999 的整数。';return}
     const req=payload()
     if(custom){
       if(!visible||changed()||!visible.after.includes(index))return
       req.pick=index
     }
     ++epoch;error.textContent='';pending.set(c.id,req);waiting()
     let r=null,message=''
     try{
       r=await request('',req)
       history.set(c.id,r)
       if(r.passed){state.predict[c.id]=true;delete state.wrong[c.id]}
       else state.wrong[c.id]=true
       active();view()
     }catch(ex){message=ex.message}
     finally{
       pending.delete(c.id)
       if(mounted?.id===c.id&&mounted.host.isConnected)mounted.complete(r,message)
       else toast(c.title+' · '+(message?'运行失败':r?.passed?'实跑通过':'已得到实测结果'))
     }
   }
   host.addEventListener('change',e=>{
     if(!e.target.hasAttribute('data-cs-field'))return
     let k=0
     for(const el of host.querySelectorAll('[data-cs-field]'))k=k*2**c.fields[el.dataset.csField]+Number(el.value)
     const name=e.target.dataset.csField
     select(k,'all')
     $('[data-cs-field="'+name+'"]').focus({preventScroll:true})
   })
   host.addEventListener('click',e=>{
     const b=e.target.closest('button')
     if(!b||b.disabled)return
     const d=b.dataset,r=visible
     if('csExample' in d)return fill(c.examples[Number(d.csExample)][1])
     if('csCell' in d){
       select(+d.csCell)
       $('[data-cs-cell="'+d.csCell+'"]').focus({preventScroll:true})
       return
     }
     if('csFilter' in d){select(groups(r)[d.csFilter][1][0],d.csFilter);return}
     if('csDraw' in d){
       select(+d.csDraw,'allowed')
       $('#csDetail').scrollIntoView({block:'center'})
       return
     }
     if('csDrop' in d){
       const values=r.code.split(/\r?\n/).map(line=>line.split('//')[0]).join('\n').split(';').map(s=>s.trim()).filter(Boolean)
       values.splice(+d.csDrop,1)
       fill(values.map(s=>s+';').join('\n'))
       code.scrollIntoView({block:'center'})
       return
     }
     switch(b.id){
       case 'csHint':
         modal(`<h2>${c.title}</h2><p>${esc(c.hint)}</p><details class="csSolution"><summary>展开参考写法</summary><pre>${esc(c.reference)}</pre>
           <div class="row wrap"><button class="sub" id="csAnswer">放入编辑框</button><button class="more" id="csRefLog">查看参考实测</button></div></details>`)
         document.querySelector('#csAnswer').onclick=()=>{document.querySelector('#dialog').close();fill(c.reference)}
         document.querySelector('#csRefLog').onclick=()=>{document.querySelector('#dialog').close();inspect('reference')}
         break
       case 'csSyntax':
         modal(`<h2>从一条条件开始</h2><p>逐条写条件，用半角分号结束。换行与 // 行注释不影响结果。所有条件要同时为真。多条独立条件不必再用 &amp;&amp; 相连。</p>
           <pre class="csExample">addr inside {[16:31]};\naddr[1:0] == 0;\nwr == 1 -> len &lt;= 2;</pre>
           <p>前两行以第一题为例，第三行适用于连续访问题。箭头前件为真时要求后件成立。前件为假时，该条件不会排除输入。</p>
           <p>支持本题所列字段、常量、固定位选和切片、加法、==、!=、&lt;、&lt;=、&gt;、&gt;=、inside、&amp;&amp;、||、!(条件) 和一层 -&gt;。请把括号用于逻辑条件。常量可用十进制或指定位宽的二、十、十六进制。</p>
           <p>字段为无符号两态数。预览将常量化为十进制，并在加法前加 32'd0 以避免窄位宽截断。最多 12 条约束，720 个字符，不接受完整类定义。</p>`)
         break
       case 'csLoad':fill(r.code);seed.value=r.seed;save();code.scrollIntoView({block:'center'});break
       case 'csUndo':{
         const last=stack.pop()
         if(last){[code.value,seed.value]=last;save()}
         break
       }
       case 'csReset':fill(c.starter,true);break
       case 'csPreview':inspect();break
       case 'csStartLog':inspect('starter');break
       case 'csRun':run(false);break
       case 'csForce':run(true);break
       case 'csPrev':case 'csNext':select(groups(r)[filter][1][(pageNo+(b.id==='csNext'?1:-1))*PAGE]);break
       case 'csView':modal('<h2>work.sv</h2><p>仿真命令中的种子为 '+r.seed+'。文件中 student 是生成的约束，accepts 用于逐个检查输入。</p><div class="codebody full">'+lines(r.source,0,0,true)+'</div>',true);break
       case 'csSource':download(r.source,'work.sv');break
       case 'csLog':modal('<h2>第 1 行起 · '+esc(r.tool)+'</h2><div class="codebody full">'+lines(r.log,0,0,true)+'</div>',true);break
       case 'csDownload':download(r.log,c.id+'-'+r.seed+'.log');break
       case 'csExport':download(report(c,r),c.id+'-'+r.seed+'.md');break
       case 'csAttach':{
         if(changed()||r.mode!=='live')break
         const n=c.week-1,old=state.works[n]??db.weeks[n].template,part=report(c,r)
         if(old.includes(part)){toast('作品已包含这次记录。');break}
         const next=old+'\n\n'+part
         if(next.length>50000){toast('作品已达到长度上限，请单独下载报告。');break}
         state.works[n]=next;active();toast('已加入第 '+c.week+' 周作品。');break
       }
     }
   })
   mounted={host,id:c.id,complete}
   host.dataset.state='ready'
   if(pending.has(c.id))waiting()
   else if(history.has(c.id))render(history.get(c.id))
   else inspect('',false)
 }
 return {page}
}
