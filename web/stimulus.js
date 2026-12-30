import {driveGuide} from './driveguide.js'

function validPlan(c,rows){
 return Array.isArray(rows)&&rows.length>=1&&rows.length<=12&&rows.every(row=>
   Array.isArray(row)&&row.length===c.signals.length&&row.every((v,i)=>Number.isInteger(v)&&v>=0&&v<2**c.signals[i][1]))
}
function randomPlan(c,seed,size){
 let value=seed
 function word(bits){
   value^=value<<13;value^=value>>>17;value^=value<<5
   return (value>>>0)%(2**bits)
 }
 return Array.from({length:size},()=>c.signals.map(([,bits])=>word(bits)))
}
const killed=r=>r.first.filter(Boolean).length
const copy=rows=>rows.map(r=>[...r])
const variant=i=>'ABC'[i]
const mask=(n,bits)=>n.toString(2).padStart(bits,'0')
const format=(c,n)=>c.project==='rr'?mask(n,3):String(n)
function asReport(c,result,note,seed){
 const heading=[
  `### 激励实验 · ${c.title} · ${killed(result)}/3 个变体检出`,`本机仿真时间 ${result.simulatedAt}　工具 ${result.tool}`,
  `工程 ${result.project}　固定提交 \`${result.commit}\``,
  `上游 RTL 摘要 \`${result.sha}\``,`设计与测试台摘要 \`${result.signature}\``, c.timing,
  `输入顺序为 ${c.signals.map(x=>x[0]).join('、')}。计划文件里的数值都用十进制表示。`+
   (seed?`输入按 xorshift32 种子 ${seed} 生成。`:''),
  '```json\n'+JSON.stringify({id:c.id,vectors:result.vectors})+'\n```',
  `将上面这段 JSON 存成 ${c.id}.json，在课程目录执行 \`python labs/stimulus/run.py --plan ${c.id}.json\`。`,
  `| 拍号 | 采样时间 ns | 原版 | A | B | C |\n|---|---|---|---|---|---|\n`+
   result.trace.map((r,i)=>`| ${i+1} | ${result.sample0+i*10} | ${r.map(n=>format(c,n)).join(' | ')} |`).join('\n'),
  result.first.map((t,i)=>`- ${variant(i)} ${c.faults[i][0]}　`+(t?`第 ${t} 拍首次不同，原版 ${format(c,result.trace[t-1][0])}，注错 ${format(c,result.trace[t-1][i+1])}`:'没有观察到差异')).join('\n'),
  result.bins.map(([name,hits])=>`- ${name}　${hits.length} 次`+(hits.length?`，对应第 ${hits.join('、')} 拍`:'')).join('\n')
 ]
 if(result.reduced) {
   const red=result.reduced
   heading.push(red.replay?`保留原第 ${red.keep.join('、')} 拍并重新起跑，实际检出的变体集合保持一致。这是从本次输入只删拍且保持顺序所能得到的最短复现。`:'只删拍且保持原顺序时，无法进一步缩短并保留完全相同的检出集合。')
   if(red.replay){
     const r=red.replay
     heading.push('#### 缩短后复跑',
       '```json\n'+JSON.stringify({id:c.id,vectors:r.vectors})+'\n```',
       '缩短后使用新的拍号。下表保留每一拍在原输入中的位置。每个变体都与本次复跑的原版比较。',
       '| 新拍号 | 原位置 | 时间 ns | 原版 | A | B | C |\n|---|---|---|---|---|---|---|\n'+
       r.trace.map((row,i)=>[i+1,red.keep[i],r.sample0+10*i,...row.map(n=>format(c,n))].join(' | ')).map(line=>'| '+line+' |').join('\n'))
   }
 }
 heading.push('以上范围限于本次输入、三个指定故障及本练习的采样条件。', '#### 我的分析',note.trim()||'尚未填写。')
 return heading.join('\n\n')
}
function createStimulus(ui){
 const {db,state,esc,ic,pad,heading,link,download,active,view,modal,toast,tabs}=ui
 const list=db.stimulus
 function menu(selected){
  return list.map((c,i)=>link('stimulus/'+c.id,`<span>${state.predict[c.id]?ic('CircleCheck',17):pad(i+1)}</span>${esc(c.title)}`,c===selected?'current':'')).join('')
 }
 function page(id){
   const c=list.find(x=>x.id===id)||list[0]
   requestAnimationFrame(()=>{
     const el=document.querySelector('#driveLab')
     if(el?.dataset.id===c.id)mount(el,c)
   })
   return heading('SV 实验台','自己安排每一拍的输入，用同一组激励找出三个故障。每次运行都重新初始化硬件。')+
   tabs('stimulus')+`<div id="driveLab" data-id="${c.id}">
    <nav class="driveMenu">${menu(c)}</nav>
    ${driveGuide(c,{ic,esc,link})}
    <div class="driveSplit">
      <section class="card driveCard">
       <div class="titleline"><h2>${esc(c.title)}</h2><b class="driveSize"></b></div>
       <p>${esc(c.timing)}</p>
       <div class="driveTools">
         <div><button data-d="undo">${ic('RotateCcw',15)}撤销</button><button data-d="starter">恢复示例</button>
           <label>${ic('Upload',14)}导入计划<input type="file" id="driveImport" accept=".json"></label></div>
         <div><label for="driveSeed">种子</label><input type="number" id="driveSeed" min="1" max="4294967295" inputmode="numeric">
           <button data-d="random">随机生成</button></div>
       </div>
       <div id="driveEditor"></div>
       <div class="driveActions"><button class="sub" data-d="append">＋ 增加一拍</button>
        <button class="more" data-d="save">${ic('Download',15)}保存输入 JSON</button></div>
       <div id="driveNotice" role="alert"></div>
       <div class="driveRun"><button id="driveRun" data-d="run" class="primary">${ic('Play',16)}运行四路仿真</button>
        <small id="driveSource"></small></div>
      </section>
      <aside class="card driveCard driveGoals"><h2>要找的故障</h2>
       <p>从示例开始，先点击运行。改一拍再试，观察哪一种错误开始显现。</p>
       ${c.faults.map(([name,risk,hint],i)=>`<div class="driveGoal">
         <b><i>${variant(i)}</i>${esc(name)}</b><p>${esc(risk)}</p>
         <details><summary>查看提示</summary><p>${esc(hint)}</p></details></div>`).join('')}
       <div class="driveLinks">${link('lesson/'+c.lesson,'回看课程 '+ic('BookOpen',15),'more')}${link('project/'+c.project,'完整项目 '+ic('Blocks',15),'more')}</div>
      </aside>
    </div>
    <div id="driveResult" aria-live="polite"></div>
    <section class="card driveCard driveWrite"><div class="titleline"><h2>写一段复现说明</h2><small>第 ${c.week} 周作品</small></div>
     <p>写下暴露错误的输入、最早的异常输出，以及这组激励还没检查的情况。</p>
     <textarea id="driveNote" rows="3" maxlength="2000" aria-label="复现说明" placeholder="我在第几拍改变了什么？想排除哪些其他原因？"></textarea>
     <div class="row wrap"><button class="sub" data-d="report">${ic('Download',15)}下载实验报告</button>
        <button class="sub" data-d="attach">${ic('ClipboardCheck',15)}加入本周作品</button>${link('weeks/'+c.week,'打开作品 '+ic('ArrowRight',14),'more')}</div>
     <small id="attachNote"></small>
    </section></div>`
 }
 function mount(root,c){
   const $=selector=>root.querySelector(selector)
   const item=state.drives[c.id]??={}
   const stored=state.measured[c.id]
   let result=stored?.commit===db.projects.find(p=>p.id===c.project)?.commit?stored:null
   let rows=copy(validPlan(c,item.vectors)?item.vectors:c.starter),seed=item.seed||null
   let at=0,short=false,running=false
   const stack=[]
   const input=(i,j,v)=>{
     const [name,bits]=c.signals[j],label=`第 ${i+1} 拍 ${name}`
     if(bits===1)return `<button class="logicBit" data-d="bit" data-i="${i}" data-j="${j}" aria-label="${label}" aria-pressed="${v===1}">${v}</button>`
     if(name==='req')return `<div class="reqMask">${[2,1,0].map(bit=>`<button data-d="bit" data-i="${i}" data-j="${j}" data-bit="${bit}" aria-label="${label} 第 ${bit} 位" aria-pressed="${!!(v&(1<<bit))}">${v>>bit&1}</button>`).join('')}</div>`
     return `<input type="number" required data-i="${i}" data-j="${j}" min="0" max="${2**bits-1}" value="${v}" aria-label="${label}" inputmode="numeric">`
   }
   const report=$('#driveResult')
   const note=$('#driveNote')
   note.value=item.note||''
   $('#driveSeed').value=seed||17
   note.oninput=()=>{item.note=note.value;if(!item.vectors)item.vectors=copy(rows);active()}
   const announce=msg=>$('#driveNotice').textContent=msg
   function checkEdited(){
     const invalid=$('#driveEditor input:invalid')
     const stale=!!invalid||!result||JSON.stringify(result.vectors)!==JSON.stringify(rows)
     if($('#driveFresh')){
       $('#driveFresh').textContent=stale?'输入已变更，下方保留上次结果':short?'当前显示删拍复跑，编辑器保留原输入':'与编辑器输入一致'
       $('#driveFresh').classList.toggle('pending',stale)
     }
     for(const a of ['report','attach'])$(`[data-d="${a}"]`).disabled=stale
     $('#driveRun').disabled=!!invalid||running
     $('#attachNote').textContent=stale?'请先运行当前输入。写进作品的实测记录会单独保存。':result?.reduced?.replay?'作品和报告同时收录原始输入与删拍复跑。日志和 VCD 对应当前显示的波形。':'可加入作品，也可单独保存 Markdown 报告。'
     $('#driveSource').textContent=(seed?'随机种子 '+seed:'自编输入')+' · Icarus 11.0'
   }
   function save(){
     item.vectors=copy(rows);item.seed=seed
     active()
     checkEdited()
     $('[data-d=undo]').disabled=!stack.length
   }
   function draw(){
     $('.driveSize').textContent=`${rows.length} / 12 拍`
     const grid=c.signals.map(([name,bits,meaning])=>`<div><b>${name}</b><small>${meaning}${bits>1&&name!=='req'?' 0–'+(2**bits-1):''}</small></div>`).join('')
     $('#driveEditor').innerHTML=`<div class="driveTable" style="--size:${c.signals.length}"><div class="diHeader"><small>拍</small>${grid}<small>复制 / 删拍</small></div>
      ${rows.map((row,i)=>`<div class="diRow"><small>${pad(i+1)}</small>${row.map((v,j)=>input(i,j,v)).join('')}
       <div class="diBtns">${[['dup','Copy','复制',rows.length>=12],['del','Trash2','删除',rows.length<=1]].map(([action,icon,t,d])=>`<button data-i="${i}" data-d="${action}" aria-label="${t}第 ${i+1} 拍" title="${t}第 ${i+1} 拍" ${d?'disabled':''}>${ic(icon,15)}</button>`).join('')}</div></div>`).join('')}</div>`
     $('[data-d=append]').disabled=rows.length>=12
     $('[data-d=undo]').disabled=!stack.length
     checkEdited()
   }
   function remember(){
     stack.push([copy(rows),seed])
     if(stack.length>40)stack.shift()
   }
   function replace(newRows,fromSeed=null){
     remember();rows=copy(newRows);seed=fromSeed;announce('');draw();save()
   }
   $('#driveEditor').oninput=e=>{
     const el=e.target
     if(!el.matches('input'))return
     if(!el.validity.valid){
       announce('请填写表头给定范围内的整数。')
       checkEdited()
       return
     }
     remember();rows[+el.dataset.i][+el.dataset.j]=el.valueAsNumber
     seed=null
     save()
     if(!$('#driveEditor input:invalid'))announce('')
   }
   $('#driveImport').onchange=async e=>{
     const file=e.target.files[0]
     if(!file)return
     e.target.value=''
     try{
       if(file.size>4096)throw Error()
       const body=JSON.parse(await file.text())
       if(body.id!==c.id||Object.keys(body).length!==2||!validPlan(c,body.vectors))throw Error()
       replace(body.vectors);toast('输入已载入，请点运行验证。')
     }catch{announce('无法读取计划。请导入本题导出的 JSON 文件，最多 12 拍。')}
   }
   function lane(name,xs,single=false,ref=null){
     return `<div><b>${name}</b>${xs.map((v,i)=>{
       const high=single&&Number(v)===1
       return `<button data-d="time" data-i="${i}" aria-pressed="${at===i}" aria-label="${name} 第 ${i+1} 拍 ${v}" class="${at===i?'selected ':''}${ref&&ref[i]!==v?'delta ':''}${single?high?'hi':'lo':''}">${v}</button>`
     }).join('')}</div>`
   }
   function drawTrace(){
     const sample=short?result.reduced.replay:result
     const n=sample.vectors.length
     const {vectors,trace,first}=sample
     const times=trace.map((_,i)=>i+1)
     const base=trace.map(x=>format(c,x[0]))
     const port=c.output[0]
     const iRows=c.signals.map(([key,bits],j)=>lane(key,vectors.map(x=>key==='req'?mask(x[j],3):x[j]),bits===1)).join('')
     const oRows=['原版','A','B','C'].map((name,j)=>lane(name,trace.map(row=>format(c,row[j])),c.output[1]===1,j?base:null)).join('')
     const label=c.signals.map(([key],j)=>key+'='+(key==='req'?mask(vectors[at][j],3):vectors[at][j])).join(' · ')
     const detail=trace[at].map((v,i)=>`<span class="${v!==trace[at][0]?'hot':''}">${i?variant(i-1):'原版'} <b>${format(c,v)}</b></span>`).join('')
     const area=$('#driveTrace')
     area.innerHTML=`<div class="driveSummary">${c.faults.map(([name],i)=>`<button data-d="time" data-i="${(first[i]||1)-1}" ${first[i]?'':'disabled'}><b>${variant(i)} · ${name}</b>
       <span>${first[i]?ic('CircleCheck',15)+'第 '+first[i]+' 拍检出':'尚未检出'}</span></button>`).join('')}</div>
      <small>点击任意格查看采样。下方高亮为与原版不同的 ${port}。${c.project==='rr'?'掩码按二进制显示。':''}</small>
      <div class="driveScroll"><div class="driveChart" style="--count:${n}">${lane('拍号',times)}${iRows}${oRows}</div></div>
      <div class="driveCursor"><div><b>第 ${at+1} 拍 · ${sample.sample0+10*at} ns</b><small>${label}</small></div>
       <div class="row"><button data-d="prev" aria-label="前一拍" ${at?'':'disabled'}>${ic('ChevronLeft',16)}</button><button data-d="next" aria-label="后一拍" ${at+1<n?'':'disabled'}>${ic('ChevronRight',16)}</button></div>
       <div class="driveSamples">${detail}</div></div>
      <div class="driveBins">${sample.bins.map(([name,hits])=>`<button data-d="time" data-i="${(hits[0]||1)-1}" ${hits.length?'':'disabled'}><span>${esc(name)}</span><b>${hits.length} 次</b></button>`).join('')}</div>
      <small>场景计数取自本轮输入。场景出现过，仍可能没有观察到输出差异。</small>`
     const wrap=$('.driveScroll'),focus=$('.driveChart .selected')
     if(wrap.scrollWidth>wrap.clientWidth)wrap.scrollLeft=focus.getBoundingClientRect().left-wrap.getBoundingClientRect().left+(focus.clientWidth-wrap.clientWidth)/2
   }
   function show(){
     if(!result)return
     const red=result.reduced
     const msg=!red?'三种错误都没有显现。试着改变输入顺序或数值，再查看故障提示。':red.replay?
       `按原顺序只保留第 ${red.keep.join('、')} 拍，重新初始化后复跑，检出的变体集合相同。共比较 ${red.trials} 个删拍候选。`:
       `检查了 ${red.trials} 个更短的非空子序列。只删拍、保持顺序时，已经无法缩短并保持相同的检出集合。`
     report.innerHTML=`<section class="card driveCard">
       <div class="titleline"><h2>实测检出 ${killed(result)} / 3</h2><small id="driveFresh"></small></div>
       <div class="driveRule">四路输出都已与模型核对。只统计本题设置的 3 个故障。${state.predict[c.id]&&killed(result)<3?'你曾全部检出，已保留完成标记。本次输入仍有遗漏。':''}</div>
       <div class="driveReduce"><b>${red?'删拍复验':'继续设计激励'}</b><p>${msg}</p>
       ${red?.replay?`<div class="row wrap"><button class="sub" data-d="short" aria-pressed="${short}">${short?'返回原输入':'查看 '+red.keep.length+' 拍实测'}</button>
          <button data-d="use" class="more">载入缩短后的输入</button></div>`:''}</div>
       <div class="titleline"><h3>${short?'缩短后复跑':'上次提交'} · ${short?red.keep.length:result.trace.length} 拍</h3>
       <div class="row wrap"><button data-d="log" class="more">采样日志</button><button data-d="tb" class="more">查看测试台</button>
       <button data-d="vcd" class="more">${ic('Download',14)}波形 VCD</button></div></div>
       <div id="driveTrace"></div></section>`
     drawTrace()
     checkEdited()
   }
   async function execute(){
     if(running)return
     running=true
     const submitted=copy(rows),submittedSeed=seed
     announce('')
     checkEdited()
     $('#driveRun').textContent='仿真进行中…'
     try{
       const reply=await fetch('/api/stimulus',{method:'POST',headers:{'Content-Type':'application/json'},
           body:JSON.stringify({id:c.id,vectors:submitted})})
       const r=await reply.json()
       if(!reply.ok){announce(r.error||'仿真没有返回完整记录。');return}
       result={...r,seed:submittedSeed}
       state.measured[c.id]=result
       if(killed(r)===3){state.predict[c.id]=true;delete state.wrong[c.id]}else if(!state.predict[c.id])state.wrong[c.id]=true
       active();view()
       if(!root.isConnected){toast(c.title+'仿真结束，结果已保存。');return}
       $('.driveMenu').innerHTML=menu(c)
       at=0;short=false;show()
       report.scrollIntoView({block:'start',behavior:'instant'})
     }catch{announce('未收到完整的仿真结果，请检查本机服务和仿真环境。')}
     finally{
       running=false
       $('#driveRun').innerHTML=ic('Play',16)+'运行四路仿真'
       checkEdited()
     }
   }
   root.onclick=e=>{
     const b=e.target.closest('button[data-d]')
     if(!b||b.disabled)return
     const {d,i,j,bit}=b.dataset
     const invalid=$('#driveEditor input:invalid')
     if(invalid&&['bit','append','dup','del','save','run'].includes(d)){invalid.reportValidity();return}
     if(d==='run')return execute()
     if(d==='undo'){
       if(!stack.length)return
       ;[rows,seed]=stack.pop()
       if(seed)$('#driveSeed').value=seed
       announce('');draw();save()
       return
     }
     if(d==='starter')return replace(c.starter)
     if(d==='save')return download(JSON.stringify({id:c.id,vectors:rows},null,2),c.id+'.json')
     if(d==='random'){
       const n=$('#driveSeed').valueAsNumber
       if(!Number.isInteger(n)||n<1||n>4294967295)return announce('随机种子请填写 1 到 4294967295 的整数。')
       return replace(randomPlan(c,n,rows.length),n)
     }
     if(d==='append')return replace([...rows,c.blank])
     if(d==='dup'||d==='del'){
       const next=copy(rows)
       if(d==='dup')next.splice(+i+1,0,rows[+i]);else next.splice(+i,1)
       return replace(next)
     }
     if(d==='bit'){
       remember()
       rows[+i][+j]^=1<<(Number(bit)||0)
       seed=null
       const value=(rows[+i][+j]>>(Number(bit)||0))&1
       b.textContent=value;b.setAttribute('aria-pressed',String(!!value))
       announce('');save()
       return
     }
     if(!result)return
     const r=short?result.reduced.replay:result
     if(['prev','next','time'].includes(d)){
       at=d==='time'?+i:at+(d==='next'?1:-1)
       drawTrace()
       const next=$('#driveTrace [aria-label="'+b.getAttribute('aria-label')+'"]')||$('.driveChart .selected')
       next?.focus({preventScroll:true})
       return
     }
     if(d==='short'){short=!short;at=0;show();$('[data-d=short]').focus({preventScroll:true})}
     if(d==='use'){
       replace(result.reduced.replay.vectors)
       $('.driveTools').scrollIntoView({block:'start'})
     }
     if(d==='log')modal(`<h2>端口采样与仿真时间</h2><p>顺序为拍号、时间（ns）、原版、故障 A、B、C，均为十进制。</p><pre class="log">${esc(r.tool)}\n${esc(r.transcript)}</pre><small>上游固定提交 ${esc(result.commit)}</small>`,true)
     if(d==='tb')modal(`<h2>本次实测测试台</h2><p>四路设计由 labs/stimulus/hdl.py 从固定源码生成。保存 JSON 输入即可通过 run.py 重建并运行。</p><pre class="log">${esc(r.tb)}</pre>`,true)
     if(d==='vcd')download(r.vcd,c.id+(short?'-short':'')+'.vcd')
     if(d==='attach'||d==='report'){
       const md=asReport(c,result,note.value,result.seed)
       if(d==='report')return download('# 激励实验报告\n\n'+md,c.id+'.md')
       const k=c.week-1
       const prev=state.works[k]??db.weeks[k].template
       if(prev.includes(md+'\n\n<!-- /drive-report -->'))return toast('相同的记录已写入本周作品。')
       const next=prev+'\n\n'+md+'\n\n<!-- /drive-report -->'
       if(next.length>50000)return toast('作品已达到长度上限，请单独下载本次报告。')
       state.works[k]=next
       active()
       toast('已追加到第 '+c.week+' 周作品，原文保留。')
     }
   }
   draw()
   show()
   root.dataset.state='ready'
 }
 return {page}
}
export {createStimulus,validPlan,randomPlan}
