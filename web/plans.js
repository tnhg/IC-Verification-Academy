import {verifyExcerpt} from './core.js'
const $=s=>document.querySelector(s)
const fields={stimulus:'给什么输入',observe:'观察哪些信号',check:'怎样判定正确',cover:'什么才算命中'}
const finalFields={defect:'判断故障责任',gap:'还有什么没检查',action:'提出关闭条件'}
const labels={2:'二进制',10:'十进制',16:'十六进制'}
const kinds={rtl:'设计源码',tb:'验证代码',base:'正常日志',fault:'故障日志'}
const route=(t,j)=>'plans/'+t.id+'/'+(j+1)
const choice=(x,n)=>Number.isInteger(x)&&x>=0&&x<n
const clean=(v,n)=>typeof v==='string'?v.slice(0,n):''
const button=(key,label,cls='sub')=>`<button class="${cls}" data-plan="${key}">${label}</button>`
const empty=()=>({inputs:[],choices:{},reviewed:false,opinion:'',evidence:null})
export function numeric(s,radix){
 let x=String(s??'').trim()
 if(radix===2)x=x.replace(/^0b/i,'')
 if(radix===16)x=x.replace(/^0x/i,'')
 if(!x||x.length>32||!({2:/^[01]+$/,10:/^[0-9]+$/,16:/^[a-f0-9]+$/i})[radix]?.test(x))return null
 return x.replace(/^0+(?=.)/,'').toUpperCase()
}
export function marks(t,j,w){
 const p=t.points[j],q=p||t.closure
 const verdict={}
 if(p)verdict.spec=t.spec[w.spec]?.id===p.requirement
 for(const k of Object.keys(p?fields:finalFields))verdict[k]=q[k].answer===w.choices[k]
 if(p)p.expected.forEach((v,h)=>{verdict['v'+h]=numeric(w.inputs[h],v.radix)===numeric(v.answer,v.radix)})
 const hit=p?t.sources.find(s=>s.id===p.hit):t.closure.first
 const source=p?hit.id:hit.source
 verdict.evidence=w.evidence?.source===source&&w.evidence.line===hit.line&&w.evidence.digest===t.sources.find(s=>s.id===source).digest
 const votes=Object.values(verdict)
 return {verdict,ok:votes.filter(Boolean).length,total:votes.length,passed:w.reviewed&&votes.every(Boolean)&&!!(p||w.opinion.trim())}
}
const hasAnswers=w=>!!w&&(w.spec!==undefined||Object.keys(w.choices).length>0||
   w.inputs.some(v=>v?.trim())||w.opinion.trim()||!!w.evidence)
export function mergePlans(db,state,plans){
 if(!plans||typeof plans!=='object')return
 for(const t of db.plans){
   for(const [i,p] of [...t.points,null].entries()){
     const saved=plans[t.id]?.[i]
     if(!saved||typeof saved!=='object'||hasAnswers(state.plans[t.id]?.[i]))continue
     const w=empty(),e=saved.evidence
     if(choice(saved.spec,t.spec.length))w.spec=saved.spec
     for(const k of Object.keys(p?fields:finalFields)){
        if(choice(saved.choices?.[k],3))w.choices[k]=saved.choices[k]
     }
     if(p)w.inputs=p.expected.map((_,j)=>clean(saved.inputs?.[j],32))
     else w.opinion=clean(saved.opinion,3000)
     const src=t.sources.find(s=>s.id===e?.source&&s.kind===(p?'base':'fault'))
     if(src&&e.digest===src.digest&&Number.isInteger(e.line)&&e.line>=src.start&&e.line<=src.end){
       w.evidence={source:src.id,line:e.line,digest:src.digest}
     }
     if(!hasAnswers(w))continue
     w.reviewed=saved.reviewed===true
     ;(state.plans[t.id]??={})[i]=w
   }
 }
}
export function makePlans({db,state,items,ic,esc,link,bar,pad,heading,toast,text,download,active}){
 const all=db.plans,byId=new Map(items.map(x=>[x.id,x]))
 const read=(t,j)=>state.plans[t.id]?.[j]||empty()
 const get=(t,j)=>(state.plans[t.id]??={})[j]??=empty()
 const completed=(t,j)=>marks(t,j,read(t,j)).passed
 const count=t=>t.points.concat(null).filter((_,j)=>completed(t,j)).length
 const back=t=>Math.max(0,t.points.concat(null).findIndex((_,j)=>!completed(t,j)))
 const jump=t=>route(t,back(t))
 const related=id=>{
   const row=all.find(t=>t.project===id||t.lessonIds.includes(id))
   return row?link(id==='plan'?'plans':jump(row),'写测试计划 · '+(id==='plan'?'三个项目':esc(byId.get(row.project).title))+ic('ArrowRight',16),'inline'):''
 }
 let current
 function shelf(){
   return heading('测试计划实训','读验收约定，为每个测试点选激励、观测和检查方法。先算期望，再到真实记录里找证据。')+
     `<div id="planShelf" class="plShelf">${all.map((t,j)=>`<section class="card plBox">
        <div class="titleline"><small>实训 ${pad(j+1)} · ${esc(t.level)}</small><small>约 ${t.minutes} 分钟</small></div>
        <h2>${esc(t.title)}</h2><p>${esc(t.goal)}</p>
        <div class="plGoals">${t.points.map((p,k)=>link(route(t,k),ic(completed(t,k)?'CircleCheck':'Circle',16)+esc(p.title))).join('')}
          ${link(route(t,t.points.length),ic(completed(t,t.points.length)?'CircleCheck':'Circle',16)+'审查未覆盖项与关闭条件')}</div>
        <div class="plEnd">${bar(count(t),t.points.length+1)}
        <div class="titleline"><small>${count(t)} / ${t.points.length+1} 步</small>
          ${link(jump(t),(count(t)===t.points.length+1?'回顾':state.plans[t.id]?'继续':'开始')+ic('ArrowRight',15),'primary')}</div></div>
       </section>`).join('')}</div>
      <section class="card plBox"><h2>练完能交付什么？</h2>
       <p>把每个需求编号连到一组输入、一个独立的预期、对应检查点与一行命中记录。最后指出哪一种错误被检出，哪些风险还没有检查。导出的 Markdown 会保留自己的选择、评审结果、归档路径与行号。</p>
       <p>练习使用已固定版本的课堂资料，不产生新的仿真成绩。批改以本题约定为准，文字意见需要自行复核。</p></section>`
 }
 const sourceProject=(t,s)=>{
   const p=byId.get(t.project)
   if(s.kind!=='fault')return p
   const f=db.faults.find(f=>f.project===t.project)
   return {...p,logKey:f.key}
 }
 const path=(t,s)=>s.path||(s.kind==='fault'?db.faults.find(f=>f.project===t.project).path:byId.get(t.project).log)
 async function verify(t){
   const pending=new Map()
   const request=key=>{
     if(!pending.has(key))pending.set(key,text(key))
     return pending.get(key)
   }
   const result=await Promise.all(t.sources.map(async s=>[s.id,await verifyExcerpt(sourceProject(t,s),s,request)]))
   return new Map(result)
 }
 function form(t,j){
   const p=t.points[j],q=p||t.closure,answers=read(t,j)
   const block=(key,question,options,selected)=>`<fieldset class="plChoices"><legend>${esc(question)}</legend>${options.map((opt,k)=>
     `<label><input type="radio" data-pl-option="${key}" name="pl-${key}" value="${k}" ${selected===k?'checked':''}><span>${esc(opt)}</span></label>`).join('')}</fieldset>`
   const questions=Object.entries(p?fields:finalFields).map(([key,label])=>block(key,label,q[key].options,answers.choices[key])).join('')
   const numbers=p?`<h3>先写期望值</h3><div class="plInputs">${p.expected.map((a,k)=>`<label><span>${esc(a.label)}</span>
     <span><input type="text" data-pl-number="${k}" maxlength="32" spellcheck="false" autocapitalize="off"
       autocomplete="off" inputmode="${a.radix===16?'text':'numeric'}" value="${esc(answers.inputs[k])}" placeholder="${labels[a.radix]}">
       <small>${labels[a.radix]} · ${esc(a.unit)}</small></span></label>`).join('')}</div>`:''
   return `<section class="card plBox plForm" id="plForm">
     <div class="titleline"><small>${p?'测试点 '+pad(j+1):'最后一步 · 关闭评审'}</small><small id="plSaved">本机自动保存</small></div>
     <h2>${p?esc(p.title):'故障在哪里，哪些风险还在？'}</h2>
     ${p?block('spec','选一条验收约定',t.spec.map(s=>s.id+'　'+s.text),answers.spec):
       '<p>检查教学负例。在故障片段中选出最早能直接判断违反本组约定的一行，再写出验收意见。</p>'}
     ${questions}${numbers}
     <h3>${p?'找出本测试点的正常命中记录':'找到首条直接证据'}</h3>
     <div id="plSelected"></div>
     ${button('locate',ic('FileText',16)+(p?'去正常日志选一行':'去故障日志选一行'),'inline')}
     ${!p?`<label class="plOpinion"><b>我的关闭意见</b><textarea id="plOpinion" rows="5" maxlength="3000" placeholder="已验证哪一条？依据在哪里？缺什么证据？下一步怎样补测？">${esc(answers.opinion)}</textarea></label>`:''}
     <div class="plActions">${button('grade',ic('CircleCheck',16)+(p?'检查测试点':'检查关闭意见'),'primary')}
       ${button('export',ic('Download',16)+'导出计划')}</div>
     <div id="plResult" aria-live="polite"></div></section>`
 }
 function missing(t,j,w){
   const p=t.points[j],list=[]
   if(p&&w.spec===undefined)list.push(['spec','选一条验收约定'])
   for(const [k,name] of Object.entries(p?fields:finalFields)){
     if(!choice(w.choices[k],3))list.push([k,name])
   }
   if(p)p.expected.forEach((v,h)=>{
     if(numeric(w.inputs[h],v.radix)===null)list.push(['v'+h,'请用'+labels[v.radix]+'填写「'+v.label+'」'])
   })
   if(!w.evidence)list.push(['line',p?'选择一条正常命中记录':'选择一条故障证据'])
   if(!p&&!w.opinion.trim())list.push(['opinion','再写一段自己的关闭意见'])
   return list
 }
 function summary(t,j,w){
   if(!w.reviewed)return ''
   const p=t.points[j],q=p||t.closure
   const {verdict:v,ok,total,passed}=marks(t,j,w)
   const widthNote=p?.expected.find((a,h)=>a.radix===2&&v['v'+h]&&w.inputs[h].trim().replace(/^0b/i,'').length<a.answer.length)
   const line=(k,name,why)=>`<details ${v[k]?'':'open'}><summary class="${v[k]?'pass':'plMiss'}">${ic(v[k]?'CircleCheck':'Circle',16)} ${esc(name)} · ${v[k]?'符合':'再核对'}</summary><p>${esc(why)}</p></details>`
   return `<div class="plReview"><h3>${passed?'该步已核对':'还有项目需要核对'}　${ok} / ${total}</h3>
    ${widthNote?'<p>数值正确。画时序图时请按 '+widthNote.answer.length+' 位写全 '+esc(widthNote.answer)+'，前导零也占用采样位置。</p>':''}
    ${p?line('spec','验收约定',p.requirement+'　'+t.spec.find(s=>s.id===p.requirement).text):''}
    ${Object.entries(p?fields:finalFields).map(([k,name])=>line(k,name,q[k].why)).join('')}
    ${p?p.expected.map((a,k)=>line('v'+k,a.label,labels[a.radix]+' '+a.answer+'。'+a.why)).join(''):''}
    ${line('evidence',p?'命中证据':'首条直接证据',p?p.why:t.closure.first.why)}
    ${p?'':`<p>${w.opinion.trim()?'已记录你的意见。系统只核对选择和行号，请自行对照文字。':'再写一段自己的关闭意见。'}</p>
      <details><summary>对照示范意见</summary><p>${esc(t.closure.example)}</p></details>`}
    ${j<t.points.length?link(route(t,j+1),(j+1===t.points.length?'进入关闭评审':'下一个测试点')+ic('ArrowRight',16),'primary'):
      link('plans','返回实训目录 '+ic('ArrowRight',15),'primary')}</div>`
 }
 function navigation(t,j){
   return t.points.concat(null).map((point,k)=>link(route(t,k),ic(completed(t,k)?'CircleCheck':point?'SquareActivity':'ClipboardCheck',16)+
     (point?'测试点 '+pad(k+1):'关闭评审'),j===k?'active':'')).join('')
 }
 function sourceView(){
   const {t,j,lines,source}=current
   const s=t.sources.find(a=>a.id===source),w=read(t,j)
   const kind=t.points[j]?'base':'fault'
   const eligible=s.kind===kind
   const available=t.sources.filter(z=>z.kind===kind)
   const ix=available.indexOf(s)
   const skip=step=>button('source:'+available[(Math.max(ix,0)+step+available.length)%available.length].id,step===1?'下一段':'上一段','more')
   const names={tb:'查看验证方法',rtl:'查看实现',base:'选择正常证据',fault:'选择故障证据'}
   const menu=Object.entries(kinds).map(([k,v])=>{
     const list=t.sources.filter(a=>a.kind===k)
     return list.length?`<optgroup label="${v}">${list.map(z=>`<option value="${z.id}" ${z.id===s.id?'selected':''}>${v} · ${esc(z.title)}</option>`).join('')}</optgroup>`:''
   }).join('')
   return `<div class="titleline wrap"><h2>证据查看器</h2><span class="pass">${ic('CircleCheck',15)}${s.commit.slice(0,10)}</span></div>
     <select id="plSource" aria-label="切换原始记录">${menu}</select>
     <div class="plSwitch"><small>共 ${available.length} 段${kinds[kind]}${eligible?' · 第 '+(ix+1)+' 段':''}</small>
      <div class="row">${!eligible?button('source:'+available[0].id,'查看可选记录','more'):available.length>1?skip(-1)+skip(1):''}</div></div>
     <small>${esc(path(t,s))} · L${s.start}–${s.end}</small>
     <div class="plLines" aria-label="${names[s.kind]}">${lines.get(source).map((line,k)=>{
       const l=s.start+k
       const active=w.evidence?.line===l&&w.evidence.source===s.id
       return `<button data-pl-line="${l}" aria-pressed="${active}" ${!eligible||!line.trim()?'disabled':''}><span>${l}</span><code>${esc(line)}</code></button>`
     }).join('')}</div>
     <p>${eligible?'选一行作为这一步的直接证据。可以切换上方记录再比较。':'这段仅供对照。请切到'+(t.points[j]?'正常':'故障')+'日志选择证据。'}</p>
     <div class="plActions">${button('back','回到作答位置 '+ic('ArrowDown',15),'more')}${link('project/'+t.project+'/plan-'+t.id+'-'+(j+1),'完整项目 '+ic('ArrowRight',15),'more')}</div>`
 }
 function selected(){
   const {t,j,lines}=current
   const e=read(t,j).evidence
   const s=t.sources.find(v=>v.id===e?.source)
   return s?`<div class="plQuote">${button('reveal',esc(s.title)+' · L'+e.line,'more')}<code>${esc(lines.get(s.id)[e.line-s.start])}</code></div>`:
     '<p>尚未选择。可核对多份原始记录，再选出最能支持本步判断的一行。</p>'
 }
 function refresh(){
   const {t,j}=current
   $('#plResult').innerHTML=summary(t,j,read(t,j))
   $('#plSelected').innerHTML=selected()
   $('#plNav').innerHTML=navigation(t,j)
   $('#plSaved').textContent='已自动保存'
   $('#plMark').textContent=count(t)+' / '+(t.points.length+1)+' 步已核对'
   active()
 }
 function move(where){$(where)?.scrollIntoView({block:'center'})}
 function goSource(id,line){
   current.source=id
   $('#plEvidence').innerHTML=sourceView()
   if(line!==undefined)move('[data-pl-line="'+line+'"]')
   else $('#plEvidence').scrollIntoView({block:'start'})
 }
 async function setup(t,j){
   const root=$('#planBench')
   if(!root||root.dataset.key!==t.id||root.dataset.index!==String(j+1))return
   try{
     const lines=await verify(t)
     if(!root.isConnected)return
     const w=read(t,j)
     const source=w.evidence?.source||t.sources.find(s=>s.kind===(t.points[j]?'base':'fault')).id
     current={t,j,lines,source}
     root.innerHTML=`<div class="plStage"><div class="tabs" id="plNav">${navigation(t,j)}</div>
       <small id="plMark">${count(t)} / ${t.points.length+1} 步已核对</small></div>
       <div class="plGrid"><div>${form(t,j)}</div><aside>
       <section class="card plBox" id="plEvidence">${sourceView()}</section>
       <section class="card plBox plSpec"><h3>本练习的验收约定</h3>
       ${t.spec.map(v=>`<p><b>${esc(v.id)}</b> ${esc(v.text)}</p>`).join('')}
       <div class="plActions">${t.lessonIds.map(id=>link('lesson/'+id+'/plan-'+t.id+'-'+(j+1),esc(byId.get(id).title),'more')).join('')}</div></section>
       </aside></div>`
     $('#plSelected').innerHTML=selected()
     $('#plResult').innerHTML=summary(t,j,w)
     root.dataset.state='ready'
   }catch(err){
     if(!root.isConnected)return
     root.dataset.state='error'
     root.textContent='未能核对所有文件和固定版本，已暂停作答和导出。原有草稿仍在，请检查本地资料。'
   }
 }
 function page(arg){
   current=null
   const t=all.find(u=>u.id===arg)
   if(!t)return shelf()
   const pos=Number(location.hash.split('/')[3])-1
   const j=choice(pos,t.points.length+1)?pos:back(t)
   requestAnimationFrame(()=>setup(t,j))
   return `<div class="coNav">${link('plans',ic('ChevronLeft',16)+'测试计划实训','more')}<small>${esc(t.level)} · 约 ${t.minutes} 分钟</small></div>`+
     heading(t.title,t.goal)+`<div id="planBench" data-key="${t.id}" data-index="${j+1}" data-state="loading">正在核对原始文件…</div>`
 }
 function backLink(){
   const key=location.hash.split('/')[3]||''
   if(!key.startsWith('plan-')||$('#plReturn'))return
   const t=all.find(t=>key.startsWith('plan-'+t.id+'-'))
   const j=Number(key.split('-').at(-1))-1
   if(!t||!choice(j,t.points.length+1))return
   $('#main').insertAdjacentHTML('afterbegin',`<div class="coNav" id="plReturn">${link(route(t,j),ic('ChevronLeft',16)+'回到测试计划 · '+esc(t.title),'more')}</div>`)
 }
 async function exportPlan(){
   const {t}=current,hash=location.hash
   try{
     const lines=await verify(t)
     if(hash!==location.hash)return
     const body=['# 测试计划 · '+t.title,'项目　'+byId.get(t.project).repo+'\n\n固定提交　'+byId.get(t.project).commit,
       '以下为基于课堂归档的个人练习，未发起新的仿真。','## 本次约定',...t.spec.map(s=>s.id+'　'+s.text)]
     for(const [i,p] of [...t.points,null].entries()){
       const w=read(t,i),q=p||t.closure,r=marks(t,i,w)
       const flag=k=>!w.reviewed?'未评审':r.verdict[k]?'符合':'待核对'
       const note=(k,label,value)=>body.push('- ['+flag(k)+'] '+label+'　'+(value||'未填写'))
       body.push('## '+(p?pad(i+1)+'  '+p.title:'关闭意见'),w.reviewed?'客观项 '+r.ok+' / '+r.total:'尚未评审')
       if(p)note('spec','规格',t.spec[w.spec]?.id)
       for(const [k,label] of Object.entries(p?fields:finalFields))note(k,label,q[k].options[w.choices[k]])
       if(p)p.expected.forEach((v,h)=>note('v'+h,v.label+'（'+labels[v.radix]+'）',w.inputs[h]))
       if(w.evidence){
         const e=w.evidence,s=t.sources.find(a=>a.id===e.source)
         if(s.digest!==e.digest||!lines.get(s.id)[e.line-s.start]?.trim())throw Error()
         note('evidence',kinds[s.kind],path(t,s)+' L'+e.line)
         body.push('    '+lines.get(s.id)[e.line-s.start])
       }else note('evidence','支持记录','')
       if(!p)body.push('### 我的意见',w.opinion||'尚未填写')
     }
     download(body.join('\n\n'),'测试计划-'+t.id+'.md')
   }catch{toast('证据文件核对失败，已取消导出')}
 }
 function ready(){return current&&$('#planBench')?.dataset.state==='ready'}
 document.addEventListener('change',e=>{
   if(!ready())return
   const key=e.target.dataset.plOption
   if(e.target.id==='plSource')return goSource(e.target.value)
   if(!key)return
   const {t,j}=current,w=get(t,j)
   if(key==='spec')w.spec=Number(e.target.value)
   else w.choices[key]=Number(e.target.value)
   w.reviewed=false
   refresh()
 })
 document.addEventListener('input',e=>{
   if(!ready()||e.target.id!=='plOpinion'&&e.target.dataset.plNumber===undefined)return
   const {t,j}=current,w=get(t,j)
   if(e.target.id==='plOpinion')w.opinion=e.target.value
   else w.inputs[Number(e.target.dataset.plNumber)]=e.target.value
   w.reviewed=false
   refresh()
 })
 document.addEventListener('click',e=>{
   const b=e.target.closest('[data-plan],[data-pl-line]')
   if(!b||!ready())return
   const {t,j,source}=current,w=b.dataset.plLine?get(t,j):read(t,j),p=t.points[j],k=b.dataset.plan||''
   if(k==='export')return exportPlan()
   if(k==='grade'){
     const gaps=missing(t,j,w)
     if(gaps.length){
       $('#plResult').innerHTML=`<div class="plReview plGaps"><h3>还需要填写 ${gaps.length} 项</h3><p>补齐信息再检查。点下方任一项回到对应位置。</p>${gaps.map(([key,msg])=>button('gap:'+key,esc(msg),'more')).join('')}</div>`
     }else{
       w.reviewed=true
       refresh()
     }
     $('#plResult').scrollIntoView({block:'start'})
   }
   if(k.startsWith('source:'))goSource(k.split(':')[1])
   if(k.startsWith('gap:')){
     const field=k.split(':')[1]
     const selector=field==='line'?'[data-plan=locate]':field==='opinion'?'#plOpinion':
       /^v[0-9]+$/.test(field)?'[data-pl-number="'+field.slice(1)+'"]':'[data-pl-option="'+field+'"]'
     $(selector)?.focus({preventScroll:true})
     move(selector)
   }
   if(k==='locate'){
     const eligible=t.sources.find(s=>s.id===source).kind===(p?'base':'fault')
     if(eligible)$('#plEvidence').scrollIntoView({block:'start'})
     else goSource(w.evidence?.source||t.sources.find(s=>s.kind===(p?'base':'fault')).id,w.evidence?.line)
   }
   if(k==='reveal')goSource(w.evidence.source,w.evidence.line)
   if(k==='back')move('#plSelected')
   if(b.dataset.plLine){
     const s=t.sources.find(a=>a.id===source),line=Number(b.dataset.plLine)
     if(s.kind!==(p?'base':'fault')||!current.lines.get(source)[line-s.start]?.trim())return
     w.evidence={source,line,digest:s.digest}
     w.reviewed=false
     for(const el of document.querySelectorAll('[data-pl-line]'))el.setAttribute('aria-pressed',String(el===b))
     refresh()
     toast('已选第 '+line+' 行，回到作答位置可查看')
   }
 })
 return {page,related,backLink,merge:incoming=>mergePlans(db,state,incoming)}
}
