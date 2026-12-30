// A learner report cites the immutable classroom archives, never a claimed repair.
let serial=0
const fields=[
  ['expect','ticketExpect','期望行为','按规格写出触发条件、信号或数据和预期结果。'],
  ['actual','ticketActual','实际行为','记录最早能证明偏差的时刻、事务或输入，注明证据行。'],
  ['close','ticketClose','复测与关闭标准','要重跑哪些用例？正常组应满足什么，注错组应检出什么？']
]
const need=ok=>{if(!ok)throw Error('Inconsistent ticket evidence')}
const fenced=(value,lang='text')=>{
  const s=String(value)
  const fence='`'.repeat(Math.max(3,...(s.match(/`+/g)||[]).map(t=>t.length+1)))
  return fence+lang+'\n'+s+'\n'+fence
}
const scope=r=>r.kind==='汇总'?'正常组仅有汇总，不能据此判定某一拍或某一笔的值。':'正常对照范围为'+r.kind+'。'
const span=e=>'L'+e.line+(e.lines.length>1?'–L'+(e.line+e.lines.length-1):'')
const safe=s=>typeof s==='string'&&s.trim().length>0
async function validateSpan(e,key,get){
  need(e&&Number.isSafeInteger(e.line)&&e.line>0&&Array.isArray(e.lines)&&e.lines.length>0&&
       e.lines.every(safe)&&/^[0-9a-f]{64}$/.test(e.sha)&&/^[0-9a-f]{24}$/.test(key))
  const {text}=await get('/api/text/'+key)
  const raw=text.replace(/\r\n/g,'\n')
  const buffer=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(raw))
  const sha=Array.from(new Uint8Array(buffer),n=>n.toString(16).padStart(2,'0')).join('')
  const rows=raw.split('\n')
  need(sha===e.sha&&e.lines.every((s,i)=>s===rows[e.line-1+i]))
}
async function resolve(project,f,get){
  const r=await get('/api/tickets/'+encodeURIComponent(project.id))
  need(r.id===project.id&&r.id===f.project&&r.commit===project.commit&&/^[0-9a-f]{40}$/.test(r.commit))
  need(r.normalCommand===project.command&&r.faultCommand===(r.id==='uart'?'python labs/rtl/mutation.py':project.command+' --fault'))
  need(r.fault.path===f.path&&r.normal.path===f.path.split('/').slice(0,2).join('/')+'/'+project.log)
  need(safe(r.kind)&&safe(r.tip)&&safe(f.lines[f.answer]))
  await Promise.all([validateSpan(r.normal,project.logKey,get),validateSpan(r.fault,f.key,get)])
  const lengths=({router2:[2,3],rle:[1,2],power:[2,2],'uvm-bridge':[1,2]})[r.id]||[1,1]
  need(r.normal.lines.length===lengths[0]&&r.fault.lines.length===lengths[1])
  need(r.fault.lines[0].includes(f.lines[f.answer]))
  need((r.kind==='汇总')===/^(?:SWEEP )?PASS /.test(r.normal.lines[0].trim()))
  return r
}


const closing='关闭前需另附修订版本、实际复跑命令和结果，确认正常组符合预期，注错组仍能检出该偏差。'
const versionLabel=n=>' · 第 '+n+' 版'
const numbered=(body,n)=>body.replace('\n',versionLabel(n)+'\n')
const plain=body=>body.replace(/^([^\n]+) · 第 \d+ 版\n/,'$1\n')

// Locate the generated Markdown sections in the editable work itself. Do not keep
// offsets in storage: adding student text or restoring an older export shifts them.
export function ticketSections(value){
 const groups=new Map(),rows=String(value||'').split('\n')
 let offset=0,fence='',pending=null
 for(let i=0;i<rows.length;i++){
   const s=rows[i].replace(/\r$/,''),start=offset
   offset+=rows[i].length+1
   if(fence){
     if(s.trim().startsWith(fence)&&/^(?:`+|~+)$/.test(s.trim()))fence=''
     continue
   }
   const opening=/^ {0,3}(`{3,}|~{3,})(.*)$/.exec(s)
   if(opening&&(!opening[1].startsWith('`')||!opening[2].includes('`'))){
     fence=opening[1];continue
   }
   if(/^### \[教学注错\] \S/.test(s)){
     const match=/^项目　`([a-z0-9-]+)`　｜　状态　待复测，未关闭$/.exec((rows[i+2]||'').trimEnd())
     pending=match&&rows[i+1]?.trim()===''?{id:match[1],start}:null
   }else if(s===closing&&pending){
     const {id}=pending,entries=groups.get(id)||[]
     const end=start+s.length
     const raw=value.slice(pending.start,end).replaceAll('\r\n','\n')
     const v=Number(/ · 第 (\d{1,9}) 版\n/.exec(raw.split('\n')[0]+'\n')?.[1])||entries.length+1
     entries.push({start:pending.start,end,body:plain(raw),version:v})
     groups.set(id,entries)
     pending=null
   }
 }
 return groups
}

export function ticketShelf(value,db,esc,ic){
 const groups=ticketSections(value)
 const items=[]
 for(const [id,entries] of groups){
   const project=db.projects.find(p=>p.id===id)
   if(!project||!db.faults.some(f=>f.project===id))continue
   const last=entries.at(-1)
   const earlier=entries.slice(0,-1).map((entry,i)=>
     `<button type="button" data-ticket-previous="${i}" class="more">第 ${entry.version} 版</button>`).join('')
   items.push(`<section data-ticket-entry="${id}">
      <b>${esc(project.title)}</b>
      <div class="tkLinks"><button type="button" data-ticket-locate="${id}" class="sub">${ic('FileText',15)}定位第 ${last.version} 版</button>
       <a class="more" data-ticket-open="${id}" href="#/debug/${id}/week-7">回到缺陷单 ${ic('ArrowRight',14)}</a></div>
      ${earlier?'<details><summary>较早的版本</summary><div class="tkLinks">'+earlier+'</div></details>':''}
     </section>`)
 }
 return `<div id="ticketVersions"${items.length?'':' hidden'}><h2>已收录的缺陷单</h2>
   <p>定位会在下方作品中选中整份记录。回到缺陷单修改草稿后，再次加入即可保留一个新版本。</p>
   ${items.join('')}</div>`
}

export function locateTicket(target){
 const b=target.closest('[data-ticket-locate],[data-ticket-previous]')
 if(!b)return false
 const input=document.querySelector('#work[data-week="6"]')
 const group=b.closest('[data-ticket-entry]')?.dataset.ticketEntry
 const entries=input&&group&&ticketSections(input.value).get(group)
 const item=entries?.[b.hasAttribute('data-ticket-locate')?entries.length-1:Number(b.dataset.ticketPrevious)]
 if(item){
   input.focus({preventScroll:true})
   input.setSelectionRange(item.start,item.end,'backward')
   // Measure the wrapped prefix in a copy. Preserve the user's actual text and undo stack.
   const mirror=input.cloneNode(false)
   mirror.removeAttribute('id')
   Object.assign(mirror.style,{position:'fixed',visibility:'hidden',left:'0',top:'0',
     boxSizing:'border-box',width:input.offsetWidth+'px',minHeight:'0',height:'1px',overflowY:'scroll'})
   input.after(mirror)
   mirror.value=input.value.slice(0,item.start)
   input.scrollTop=Math.max(0,mirror.scrollHeight-56)
   mirror.remove()
   input.scrollIntoView({block:'center'})
 }
 return true
}

function report(project,f,r,draft,notes,level=''){
  const part=(label,e)=>[
    level+'### '+label+' · '+span(e),
    '归档路径　`'+e.path+'`',
    'SHA-256　`'+e.sha+'`',
    fenced(e.lines.map((s,i)=>(e.line+i)+'  '+s).join('\n'))
  ].join('\n\n')
  const answer=s=>safe(s)?fenced(s):'（待填写）'
  return [
    level+'# [教学注错] '+project.title+' · '+f.title,
    '项目　`'+project.id+'`　｜　状态　待复测，未关闭',
    '来源　平台归档复盘。本单未执行本机复跑，教学注错来自受控实验。',
    '固定提交　`'+r.commit+'`',
    '工具　'+project.tool,
    level+'## 复现步骤',
    '从平台根目录依次运行正常组、注错组。',fenced(r.normalCommand+'\n'+r.faultCommand,'text'),
    level+'## 对照证据',
    scope(r)+r.tip,
    part('正常组 · '+r.kind,r.normal),part('注错组 · 关键记录',r.fault),
    level+'## 学员判断',
    level+'### 期望行为',answer(draft.expect),
    level+'### 实际行为',answer(draft.actual),
    level+'### 排查记录与断言草稿',answer(notes),
    '以上排查记录来自学员笔记。若含断言草稿，需另附运行记录才能证明其实际命中。',
    level+'## 复测与关闭标准',answer(draft.close),
    '课程复测建议　'+f.fix,
    closing
  ].join('\n\n')+'\n'
}

function mount(host,project,f,r,{state,db,esc,ic,link,download,modal,toast,active}){
  const id=project.id
  const q=s=>host.querySelector(s)
  const previous=state.ticketDrafts?.[id]
  const draft=Object.fromEntries(fields.map(([key])=>[key,typeof previous?.[key]==='string'?previous[key].slice(0,1200):'']))
  const notes=()=>typeof state.analysis?.[id]==='string'?state.analysis[id].slice(0,6000):''
  const piece=(k,label)=>{
    const e=r[k]
    return `<section data-ticket-source="${k}">
      <div class="tkRow"><b>${label}</b><small>${span(e)}</small></div>
      <small class="tkPath">${esc(e.path)}</small>
      ${e.lines.map((s,i)=>{
        const key=f.lines[f.answer],at=k==='fault'&&i===0?s.indexOf(key):-1
        const body=at>=0?esc(s.slice(0,at))+'<mark>'+esc(key)+'</mark>'+esc(s.slice(at+key.length)):esc(s)
        return `<div class="tkEvidence" data-line="${e.line+i}"><i>${e.line+i}</i><code>${body}</code></div>`
      }).join('')}
    </section>`
  }
  host.innerHTML=`<div class="tkRow"><h2>${ic('ClipboardCheck',19)}此项目缺陷单</h2><span class="tkTag">教学注错 · 待复测</span></div>
    <p id="ticketScope">${esc(scope(r))}${esc(r.tip)}</p>
    <div class="tkSources">${piece('normal','正常组 · '+esc(r.kind))}${piece('fault','注错组 · 关键记录')}</div>
    <details id="ticketDetails"><summary>固定版本与复现命令 · ${esc(r.commit.slice(0,8))}</summary>
      <p>${esc(project.title)} · ${esc(project.tool)}</p><code>${esc(r.commit)}</code>
      <p>从平台根目录执行，依次对应正常组和注错组。</p><code>${esc(r.normalCommand)}\n${esc(r.faultCommand)}</code>
    </details>
    <div class="tkRow tkNotes"><span>${ic('FileText',16)}带入上方故障排查记录</span><button type="button" id="ticketEditAnalysis" class="more">${ic('Pencil',14)}编辑记录</button></div>
    <div class="tkDrafts">${fields.map(([key,input,label,hint])=>`<label for="${input}"><span>${label}<small data-ticket-count="${key}">${draft[key].length} / 1200</small></span><textarea rows="3" maxlength="1200" data-ticket-field="${key}" id="${input}" placeholder="${hint}">${esc(draft[key])}</textarea></label>`).join('')}</div>
    <p id="ticketSync" role="status"></p>
    <div class="tkActions"><button type="button" class="sub" id="ticketPreview">${ic('Eye',16)}预览</button>
      <button type="button" class="primary" id="ticketDownload">${ic('Download',16)}下载缺陷单</button>
      <button type="button" class="sub" id="ticketAppend">加入第 7 周作品</button></div>
    <div class="tkRow"><small id="ticketStatus" role="status">仅引用已核对的归档，生成草稿不会关闭缺陷。</small>${link('weeks/7','查看第 7 周作品 '+ic('ArrowRight',14),'more')}</div>`
  const status=message=>{q('#ticketStatus').textContent=message}
  const edition=()=>{
    const entries=ticketSections(state.works[6]).get(id)||[]
    const latest=entries.at(-1)
    const md=report(project,f,r,draft,notes(),'##').trimEnd()
    const same=latest?.body===md
    const version=latest?.version||0
    const nextVersion=entries.reduce((n,item)=>Math.max(n,item.version),0)+1
    return {same,version,nextVersion}
  }
  const sync=()=>{
    const {same,version,nextVersion}=edition()
    const box=q('#ticketSync')
    box.dataset.sync=!version?'new':same?'saved':'changed'
    box.textContent=!version?'当前草稿尚未加入第 7 周作品。':same?'第 7 周作品已收录第 '+version+' 版。':
      '当前草稿与作品中的第 '+version+' 版不同，修改尚未同步。再次加入将保留旧稿，并追加第 '+nextVersion+' 版。'
    q('#ticketAppend').textContent=version&&!same?'追加第 '+nextVersion+' 版':'加入第 7 周作品'
  }
  sync()
  host.addEventListener('ticket-notes',sync)
  host.addEventListener('input',e=>{
    const k=e.target.dataset.ticketField
    if(!k||!Object.hasOwn(draft,k))return
    draft[k]=e.target.value.slice(0,1200)
    q('[data-ticket-count="'+k+'"]').textContent=draft[k].length+' / 1200'
    state.ticketDrafts??={}
    state.ticketDrafts[id]={...draft}
    sync()
    try{active();status('缺陷单草稿已保存在本机。')}
    catch{status('本机存储空间不足，请先下载缺陷单。')}
  })
  host.addEventListener('click',e=>{
    const button=e.target.closest('button')
    if(!button)return
    if(button.id==='ticketEditAnalysis'){
      const box=host.closest('.article')?.querySelector('#diagnosis')
      box?.focus({preventScroll:true})
      box?.scrollIntoView({block:'center'})
      return
    }
    const md=report(project,f,r,draft,notes(),button.id==='ticketAppend'?'##':'')
    if(button.id==='ticketPreview'){
      modal('<h2>缺陷单预览 · '+esc(project.title)+'</h2><pre id="ticketMarkdown">'+esc(md)+'</pre>',true)
    }else if(button.id==='ticketDownload'){
      download(md,id+'-ticket.md')
      status('已生成项目专属 Markdown，复测结果仍需补充。')
    }else if(button.id==='ticketAppend'){
      const before=state.works[6]
      const prev=before??db.weeks[6].template
      const {same,nextVersion}=edition()
      const addition=numbered(md.trimEnd(),nextVersion)
      if(same){
        status('相同内容已在第 7 周作品中。')
        toast('已加入过这份记录。')
        return
      }
      const next=prev+(prev?'\n\n':'')+addition+'\n'
      if(next.length>50000){
        status('追加后超过 50000 字，原作品已保留。可先下载单独的缺陷单。')
        return
      }
      if(ticketSections(next).get(id)?.at(-1)?.start!==next.length-addition.length-1){
        status('本次没有加入。请回第 7 周作品检查是否有未闭合的代码块，补上结束标记后再试。')
        return
      }
      const oldWeek=state.study.lastWork
      state.works[6]=next
      state.study.lastWork=6
      try{active()}
      catch{
        state.study.lastWork=oldWeek
        if(before===undefined)delete state.works[6]
        else state.works[6]=before
        status('保存失败，未加入作品。请先下载缺陷单。')
        return
      }
      sync()
      status('已追加到第 7 周作品，原有文字保留。')
      toast('已加入第 7 周作品。')
    }
  })
  host.dataset.state='ready'
}

export function ticketWidget(project,f,env){
  const id=env.esc(project.id)
  if(!env.state.diagnosed[project.id]){
    return `<section id="ticketLab" data-project="${id}" data-state="locked"><h2>${env.ic('ClipboardCheck',18)}此项目缺陷单</h2><p>先选对上方的关键证据，再核对两组归档，写出可复查的缺陷单。</p></section>`
  }
  const token=++serial
  // The host is rendered synchronously. Evidence must load even if a background tab stops painting.
  queueMicrotask(async()=>{
    const host=document.querySelector('#ticketLab[data-ticket-token="'+token+'"]')
    if(!host)return
    try{
      const r=await resolve(project,f,env.get)
      if(host.isConnected)mount(host,project,f,r,env)
    }catch{
      if(!host.isConnected)return
      host.dataset.state='error'
      host.innerHTML='<h2>此项目缺陷单</h2><p role="alert">无法核对归档版本或关键记录，当前不能生成缺陷单。请重新加载本页。</p>'
    }
  })
  return `<section id="ticketLab" data-project="${id}" data-ticket-token="${token}" data-state="loading">正在核对本项目的两份归档…</section>`
}
