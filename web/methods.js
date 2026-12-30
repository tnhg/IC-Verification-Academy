function guideFor(id){
 return {
  'write-copy':'每轮先把目标字段清零，执行 b.copy(a)。随后改写 a，最后只读 b。每个字段都应保留原值。',
  'write-compare':'1 表示 compare 认为两者相同，0 表示不同。输入的四个字段依次是 lane、data、last 和 stamp。',
  'write-keep':'第 1 至 6 ns 用同一对象依次广播。第 7 ns 把原件改为 3、11101110、0、999，再依次检查 history。依次点第 1 项和第 6 项，比较两笔原始时间戳和第 7 ns 读出的值。',
  'write-reply':'按预设乱序检查发送前的响应。第 1 项对应清单里的第 2 号请求，末两列 3 和 22 分别是序列号和事务号。示例中的 -1 表示没有填入序列号。'
 }[id]
}
function explainRow(id,row){
 if(id==='write-compare'&&row.ok)return row.expected[0]==='0'?'判定正确。两个对象的业务内容不同，预期和实际都返回 0。':'判定正确。按题目约定，两个对象的业务内容相同。'
 if(row.ok)return '这一行与约定一致。也要检查其他行，特别是只改一个字段的情况。'
 if(id==='write-copy')return '标红字段和源对象原值不一致。看它是否仍是初始值，检查是否漏掉赋值或在后面覆盖了它。'
 if(id==='write-keep')return row.actual[3]==='999'?'队列中出现了结束后才写入的时间戳 999。检查入队的是广播用的原句柄，还是新建的独立副本。':'逐个核对保存的字段，检查创建、复制、放入队列的顺序。'
 if(id==='write-reply'){
   if(row.actual[3]!==row.expected[3])return '序列编号不同。先看响应应该交给哪一条序列，再核对这条序列里的事务编号。'
   if(row.actual[4]!==row.expected[4])return '序列正确，事务编号却不同。同一条序列可以同时有多笔未完成的请求。'
   return '核对响应的业务字段。复制请求编号不会自动填入数据。'
 }
 if(row.n===6)return '这里只有观测时间不同。按本题约定，时间戳不参与内容比较。'
 if(row.n>=7&&row.expected[0]==='1')return '两个值的未知位或高阻位相同。检查逻辑相等的结果，以及它转换成 bit 之后还能不能保留 X。'
 return row.expected[0]==='0'?'这对内容有差别，当前判断却返回 1。检查参与比较的字段和逻辑连接方式。':'应当相等的内容被拒绝了，请检查比较符号和返回条件。'
}
function methodReport(c,r){
 return ['### UVM 编程 · '+c.title,`${r.tool}　${r.simulatedAt}　${r.passed}/${r.total} 项符合约定`,
  `完整测试台 SHA-256　\`${r.sha}\``,
  '```systemverilog\n'+r.submitted+'\n```',guideFor(c.id),
  '字段顺序　'+r.fields.join('、'),
  '| 检查 | ns | 输入 | 预期 | 实测 | 结果 |\n|---|---|---|---|---|---|\n'+
  r.rows.map(row=>`| ${row.n} | ${row.ns} | ${row.input.replaceAll('\n',' / ')} | ${row.expected.join(' · ')} | ${row.actual.join(' · ')} | ${row.ok?'通过':'不同'} |`).join('\n'),
  r.first?'首处差异在第 '+r.first+' 项。'+explainRow(c.id,r.rows[r.first-1]):'所列用例通过。未覆盖其他输入、嵌套对象或外部接口时序。',
  '使用下载的 .sv 文件，在配置好 Vivado 的新目录中复跑。',
  '```text\nxvlog -sv -L uvm work.sv\nxelab -timescale 1ns/1ps -mt 4 -L uvm classroom -s sim\nxsim sim -sv_seed 1 -runall\n```'].join('\n\n')
}
function makeMethods({db,state,esc,ic,link,download,active,view,modal,toast,tabs,heading,pad}){
 const list=db.methods
 const queued=new Map()
 let live=null
 function menu(c){
   return list.map((row,i)=>link('methods/'+row.id,`<span>${pad(i+1)}</span>${esc(row.title)}${state.predict[row.id]?ic('CircleCheck',15):''}`,c===row?'here':'')).join('')
 }
 const count=()=>list.filter(c=>state.predict[c.id]).length
 async function request(path,body){
   let reply,data
   try{
     reply=await fetch('/api/methods'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
     data=await reply.json()
   }catch{throw Error('本机服务没有返回完整记录。请检查服务状态。')}
   if(!reply.ok)throw Error(data.error||'本次提交未能完成。')
   return data
 }
 function page(id){
   const c=list.find(x=>x.id===id)||list[0]
   const compare=c.id==='write-compare'
   const reply=c.id==='write-reply'
   const kinds=reply?['lane · 2 位通道','data · 8 位数据','last · 包尾','sequence_id · 序列号','transaction_id · 事务号']:
     ['lane · 2 位通道','data · 8 位数据','last · 包尾','stamp · 观测时间戳']
   requestAnimationFrame(()=>{
      const root=document.querySelector('#methodLab')
      if(root?.dataset.id===c.id)mount(root,c)
   })
   return heading('SV 实验台','UVM 编程从完整复制开始，接着比较业务内容、保存独立快照，最后在发送前补齐响应编号。')+tabs('methods')+
    `<div class="reading"><div class="readMain">
     <section id="methodLab" data-id="${c.id}" class="card article">
       <div class="titleline"><small>UVM 1.2　·　${esc(c.slot)}</small><small>${c.total} 项检查</small></div>
       <h2>${esc(c.title)}</h2>
       <p>${esc(c.task)}</p>
       <div class="mFields">${kinds.map(s=>`<span>${esc(s)}</span>`).join('')}</div>
       <div class="mIntro"><button class="more" id="methodArchive">${ic('FileText',16)}看带错示例实测</button><small>使用归档，查看不计分</small></div>
       <div class="mFrame">
        <div class="titleline"><label for="methodCode">方法主体</label><small id="methodSaved">自动保存草稿</small></div>
        <pre>${esc(c.context)}</pre>
        <textarea id="methodCode" rows="${compare?4:6}" aria-describedby="methodRules" aria-label="编辑 UVM 方法主体" maxlength="640" autocapitalize="off" autocomplete="off" spellcheck="false">${esc(state.methodDrafts[c.id]??c.starter)}</textarea>
        <pre>endfunction</pre>
        <div class="titleline"><small>${compare?'点击插入到光标位置':'点击插入一条语句'}</small>
         <div class="row"><button id="methodUndo" disabled>${ic('RotateCcw',15)}撤销</button><button id="methodStarter">恢复示例</button></div>
        </div>
        <div class="mKeys">${c.keys.map((key,i)=>`<button data-m-token="${i}">${esc(key)}</button>`).join('')}</div>
       </div>
       <div class="row wrap mActions">
         <button id="methodRun" class="primary">${ic('Play',16)}编译并仿真</button>
         <button id="methodPreview" class="sub">${ic('FileText',16)}检查语法与预览</button>
         <small>XSim 2023.2　·　Ctrl + Enter</small>
       </div>
       <div id="methodStatus" role="status"></div><div id="methodError" role="alert"></div>
       <div id="methodResult"></div>
       <div class="mGuides">
        <details><summary id="methodRules">本题支持哪些写法</summary><p>${esc(c.rules)}最多 640 个字符。预览会统一空格并移除注释。完整文件里仅本题方法主体由你填写，其余方法已提供。</p></details>
        <details><summary>怎样读这份实测</summary><p>${esc(guideFor(c.id))}</p><p>每条 OBS 记录的前两列是序号和仿真时间。最后的 SUMMARY 汇总差异条数。发现差异后，测试台会统一发出一条 CONTENT 报错。</p></details>
        <details><summary>给我一点提示</summary><p>${esc(c.hint)}</p></details>
        <details><summary>参考写法与解释</summary><pre>${esc(c.solution)}</pre><p>${esc(c.explain)}</p><button id="methodSolutionLog" class="more">查阅参考写法的实测记录</button></details>
       </div>
       <div class="row wrap">${link('lesson/'+c.lesson,ic('BookOpen',16)+' 回看源码课','inline')}${link('project/'+c.project,'关联实战 '+ic('ArrowRight',16),'inline')}${reply?link('practice/seq-id','看实际乱序取回','inline'):''}${c.id==='write-keep'?link('lesson/sv-value-ref','先读句柄','inline')+link('practice/object-snapshot','嵌套对象实验','inline'):''}${link('weeks/'+c.week,'第 '+c.week+' 周作品','inline')}</div>
      </section>
      <div class="nextrow">${link('review/wrong','回看错题','more')}${list[list.indexOf(c)+1]?link('methods/'+list[list.indexOf(c)+1].id,'下一题 '+ic('ArrowRight',16),'primary'):link('source','前往 UVM 源码 '+ic('ArrowRight',16),'primary')}</div>
     </div>
     <aside class="card related judgeNav"><div class="titleline"><h2>UVM 编程</h2><small id="methodCount">${count()} / ${list.length}</small></div><div id="methodLinks">${menu(c)}</div></aside>
    </div>`
 }
 function mount(root,c){
   const $=s=>root.querySelector(s)
   const input=$('#methodCode'), error=$('#methodError'),undo=$('#methodUndo'), output=$('#methodResult')
   const stack=[]
   let latest=state.methodRuns[c.id]
   if(latest?.version!==c.version)latest=null
   let visible=latest
   let cursor=0
   const save=()=>{
     error.textContent=''
     state.methodDrafts[c.id]=input.value
     $('#methodSaved').textContent='已保存草稿'
     active()
     versions()
   }
   function versions(){
     const label=$('#methodVersion')
     if(!label||!visible)return
     const stale=visible.submitted!==input.value
     label.textContent=visible.mode?'已存归档，未运行草稿':stale?'草稿已改，展示上次实测':'本次实测与草稿一致'
     label.classList.toggle('stale',stale||!!visible.mode)
     for(const b of root.querySelectorAll('[data-m-report]'))b.disabled=stale
   }
   function remember(){
     stack.push([input.value,input.selectionStart,input.selectionEnd])
     if(stack.length>80)stack.shift()
     undo.disabled=false
   }
   input.onbeforeinput=remember
   input.oninput=save
   input.onkeydown=e=>{
     if(e.ctrlKey||e.metaKey){
       if(e.key==='Enter'){e.preventDefault();$('#methodRun').click()}
       if(!e.shiftKey&&e.key.toLowerCase()==='z'){e.preventDefault();undo.click()}
     }
   }
   undo.onclick=()=>{
     if(!stack.length)return
     const [val,a,b]=stack.pop()
     input.value=val;input.focus();input.setSelectionRange(a,b)
     undo.disabled=!stack.length;save()
   }
   $('#methodStarter').onclick=()=>{
     remember();input.value=c.starter;save();input.focus()
   }
   for(const key of root.querySelectorAll('[data-m-token]')){
     key.onclick=()=>{
       let value=c.keys[+key.dataset.mToken]
       const a=input.selectionStart,b=input.selectionEnd
       if(c.id!=='write-compare'){
         if(a&&input.value[a-1]!=='\n')value='\n'+value
         if(b<input.value.length&&input.value[b]!=='\n')value+='\n'
       }
       if(input.value.length-b+a+value.length>640){error.textContent='最多输入 640 个字符。';return}
       remember();input.setRangeText(value,a,b,'end');save();input.focus()
     }
   }
   function source(data,title){
     modal(`<h2>${title}</h2><p>查找 BEGIN STUDENT 可定位方法。使用同一份源文件和 UVM 1.2 即可复跑。</p>
      <button id="methodDownload" class="sub">${ic('Download',15)}下载 work.sv</button><pre class="log">${esc(data.source)}</pre><small class="mHash">SHA-256　${esc(data.sha)}</small>`,true)
     document.querySelector('#methodDownload').onclick=()=>download(data.source,'work.sv')
   }
   $('#methodPreview').onclick=async()=>{
     const code=input.value
     error.textContent=''
     try{
       const data=await request('/preview',{id:c.id,code})
       if(root.isConnected&&code===input.value)source(data,'语法范围检查通过 · 尚未编译')
     }catch(e){if(root.isConnected&&code===input.value)error.textContent=e.message}
   }
   async function readArchive(mode){
     error.textContent=''
     try{
       const data=await request('/archive',{id:c.id,mode})
       if(!root.isConnected)return
       visible={...data,submitted:c[mode]}
       show(true)
     }catch(e){error.textContent=e.message}
   }
   $('#methodArchive').onclick=()=>readArchive('starter')
   $('#methodSolutionLog').onclick=()=>readArchive('solution')
   function select(n){
     cursor=n
     const row=visible.rows[n-1]
     for(const b of root.querySelectorAll('[data-m-row]'))b.setAttribute('aria-pressed',String(+b.dataset.mRow===n))
     const fields=visible.fields.map((field,i)=>{
       const diff=row.actual[i]!==row.expected[i]
       return `<div class="${diff?'mFail':''}"><b>${esc(field)}</b><code>${esc(row.expected[i])}</code><code>${esc(row.actual[i])}</code><small>${diff?'不同':'一致'}</small></div>`
     }).join('')
     $('#mDetail').innerHTML=`<div class="titleline"><b>第 ${n} 项 · ${row.ns} ns</b><div class="row">
       <button data-m-step="-1" aria-label="前一条检查" ${n===1?'disabled':''}>${ic('ChevronLeft',16)}</button>
       <button data-m-step="1" aria-label="后一条检查" ${n===visible.total?'disabled':''}>${ic('ChevronRight',16)}</button></div></div>
       <small>${c.id==='write-reply'?'输入顺序　lane、data、last、序列号、事务号':'输入顺序　lane、data、last、stamp'}</small>
       <pre class="mInput">${esc(row.input)}</pre><div class="mTable"><div><small>字段</small><small>预期</small><small>实测</small><small>${c.id==='write-compare'?'判定核对':'核对'}</small></div>${fields}</div>
       <p>${esc(explainRow(c.id,row))}</p>`
   }
   function show(scroll=false){
     if(!visible)return
     const r=visible
     const heading=r.mode?(r.mode==='starter'?'示例归档':'参考归档'):'我的实测'
     output.innerHTML=`<div class="mBox">
       <div class="titleline"><h3>${heading} · ${r.passed} / ${r.total} 通过</h3><small id="methodVersion"></small></div>
       <details ${r.mode?'open':''}><summary>本次方法主体</summary><pre>${esc(r.submitted)}</pre></details>
       <p>${esc(guideFor(c.id))}</p>
       <div class="mRows">${r.rows.map(row=>`<button data-m-row="${row.n}" class="${row.ok?'mOk':'mBad'}" aria-label="第 ${row.n} 项${row.ok?'一致':'不同'}">${row.n}${ic(row.ok?'Check':'X',13)}</button>`).join('')}</div>
       ${r.first?`<button id="methodFirst" class="more">首处差异 · 第 ${r.first} 项</button>`:'<small>所有预设检查均通过，其他输入仍需另行验证。</small>'}
       <div id="mDetail" aria-live="polite"></div>
       <div class="row wrap"><button class="sub" id="mLog">${ic('FileText',15)}实测日志</button>
       <button class="sub" id="mSource">完整测试台</button>
       ${r.mode?(latest?'<button id="methodReturn" class="more">回到我的实测</button>':''):`<button class="more" data-m-report="save">下载报告</button><button class="more" data-m-report="attach">加入第 ${c.week} 周作品</button>`}</div>
       <small>${esc(r.tool)}　${r.mode?'已存实测仅供对照':esc(r.simulatedAt)}</small></div>`
     select(r.first||1)
     versions()
     if(scroll)output.scrollIntoView({block:'start'})
   }
   output.onclick=e=>{
     const b=e.target.closest('button')
     if(!b||b.disabled||!visible)return
     if(b.dataset.mRow)select(+b.dataset.mRow)
     if(b.dataset.mStep){
       select(cursor+Number(b.dataset.mStep))
       $(`[data-m-row="${cursor}"]`).focus({preventScroll:true})
     }
     if(b.id==='methodFirst')select(visible.first)
     if(b.id==='methodReturn'){visible=latest;show()}
     if(b.id==='mSource')source(visible,'本次仿真测试台')
     if(b.id==='mLog'){
       const r=visible
       modal(`<h2>编译与仿真记录</h2><button id="methodLogDownload" class="sub">${ic('Download',15)}下载日志</button><pre class="log">${esc(r.log)}</pre>`,true)
       document.querySelector('#methodLogDownload').onclick=()=>download(r.log,c.id+'.log')
     }
     if(b.dataset.mReport&&!visible.mode&&visible.submitted===input.value){
       const md=methodReport(c,visible)
       if(b.dataset.mReport==='save')return download(md,c.id+'.md')
       const k=c.week-1
       const prev=state.works[k]??db.weeks[k].template
       if(prev.includes(md))return toast('这份实测已在周作品中。')
       const next=prev+'\n\n'+md
       if(next.length>50000)return toast('周作品篇幅过长，请单独下载报告。')
       state.works[k]=next
       active()
       toast('已追加到第 '+c.week+' 周作品。')
     }
   }
   function status(){
     const started=queued.get(c.id)
     const run=$('#methodRun')
     run.disabled=!!started
     root.dataset.state=started?'running':'ready'
     $('#methodStatus').textContent=started?`本机正在编译并仿真，已等待 ${Math.floor((Date.now()-started)/1000)} 秒。可以继续学习，请保留本页所在的标签。`:''
   }
   function finish(result,err){
     status()
     if(err){error.textContent=err;return}
     latest=visible=result
     document.querySelector('#methodCount').textContent=count()+' / '+list.length
     document.querySelector('#methodLinks').innerHTML=menu(c)
     show(input.value===result.submitted)
   }
   live={root,id:c.id,finish}
   $('#methodRun').onclick=async()=>{
     if(queued.has(c.id))return
     const submitted=input.value
     error.textContent=''
     const id=c.id
     queued.set(id,Date.now())
     status()
     let result,err
     try{
       const data=await request('',{id,code:submitted})
       result={...data,submitted,version:c.version}
       state.methodRuns[id]=result
       if(!result.first){state.predict[id]=true;delete state.wrong[id]}
       else if(!state.predict[id])state.wrong[id]=true
       active();view()
     }catch(e){err=e.message}
     finally{queued.delete(id)}
     if(live?.id===id&&live.root.isConnected)live.finish(result,err)
     else toast(c.title+' · '+(err?'仿真未完成':`${result.passed}/${result.total} 项通过，结果已保存`))
   }
   const timer=setInterval(()=>{if(root.isConnected)status();else clearInterval(timer)},1000)
   status();show()
 }
 return {page}
}
export {makeMethods}
