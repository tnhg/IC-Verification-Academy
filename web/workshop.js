import {attachPreview,firePanel} from './firePreview.js'

function makeWorkshop({db,state,esc,ic,button,link,download,view,active,pad,heading,tabs,modal,lines}){
 const list=db.workshop
 const count=()=>list.filter(c=>state.predict[c.id]).length
 function entry(c,i,selected){
   return link('workshop/'+c.id,`<span>${pad(i+1)}</span>${esc(c.title)}${state.predict[c.id]?ic('Check',16):''}`,selected?'here':'')
 }
 function page(id){
   const c=list.find(x=>x.id===id)||list[0],index=list.indexOf(c)
   const signals=Object.entries(c.signals).map(([key,[width,meaning]])=>
     `<div><button data-insert="${key}" title="插入 ${key}">${key}</button><small>${width} 位</small><span>${esc(meaning)}</span></div>`).join('')
   const operators=({
     'div-check':["8'd0","'","*","+","<","==","&&","(",")"],
     'one-grant':['&','-','==','!=','&&','||','(',')','0','1'],
     response:["2'b00","2'b10","'","!","===","&&","||","(",")"]
   })[c.id]||['&&','||','!','==','===','!=','(',')']
   const details=Object.keys(c.signals).join(' / ')
   requestAnimationFrame(()=>{
     const root=document.querySelector('#writeSV')
     if(root&&root.dataset.question===c.id)attach(root,c)
   })
   return heading('SV 实验台','亲手修复一个检查条件。先跑带错示例，找出第一组反例，再修改并验证。')+
    tabs('workshop')+`<div class="reading"><div class="readMain"><section id="writeSV" data-question="${c.id}" class="card article">
     <div class="titleline"><small>${c.level}　${pad(index+1)} / ${pad(list.length)}</small><small>遍历 ${c.total.toLocaleString('zh-CN')} 组输入</small></div>
     ${c.id==='fire'?'<div id="fireGuide"><span></span><button type="button" id="fireJump" class="more"></button></div>':''}
     <h2>${esc(c.title)}</h2><p>${esc(c.task)}</p>
     <div class="judgeSignals">${signals}</div>
     <div class="editorFrame"><div class="titleline"><label for="expr">写一个判断条件</label><small id="editStatus">自动保存草稿</small></div>
       ${c.id==='fire'?'<details class="fireOps"><summary>点按插入光标处 · 符号怎么读？</summary>先算括号里的内容。<code>!</code> 把 0 和 1 互换，<code>&amp;&amp;</code> 要求两边都真，<code>||</code> 只要一边真。没有括号时按这个顺序计算。试试第 5 组，复位已解除，但有效和就绪都是 0。</details>':''}
       <div class="editorKeys">${operators.map(token=>`<button data-insert="${esc(token)}">${esc(token)}</button>`).join('')}</div>
       <div class="editorBody"><code>got = (</code><textarea id="expr" maxlength="240" rows="3" autocapitalize="off" autocomplete="off" spellcheck="false" aria-describedby="judgeRules">${esc(state.drafts[c.id]??c.starter)}</textarea><code>);</code></div>
       <div class="titleline editorBottom"><small id="judgeRules">只填表达式，结果赋给 1 位 got</small>
         <div class="row"><button id="undoExpr" disabled>${ic('RotateCcw',14)}撤销</button><button id="restoreExpr">恢复示例</button></div></div>
     </div>
     ${c.id==='fire'?firePanel:''}
     <div class="row wrap"><button id="judge" class="primary">${ic('Play',16)}编译并验证</button><small>Icarus Verilog 11.0 · Ctrl + Enter</small></div>
     <div id="judgeError" role="alert"></div><div id="judgeResult" aria-live="polite"></div>
     <div class="judgeGuide">
      <details><summary>语法与输入范围</summary><p>点击信号名或运算符可插入光标处。可用 ${esc(details)}、括号、非负十进制数和 1 到 32 位的常量，如 3'b010、4'd1、8'hFF。运算符支持 <code>! ~ &amp; | ^ + - * &amp;&amp; || == === != !== &lt; &lt;= &gt; &gt;=</code>。不支持写入语句、函数或注释。上限 240 字符。多位结果赋给 got 时只留最低位。</p><p>平台用独立课堂数据检查表达式，所有向量在仿真时刻 0 依次计算。通过后仍要在项目中验证真实 RTL 和时序。</p></details>
      <details><summary>给我一点提示</summary><p>${esc(c.hint)}</p></details>
      <details><summary>查看一种写法与解释</summary><pre>${esc(c.solution)}</pre><p>${esc(c.explain)}</p></details>
     </div>
     <div class="row wrap">${link('lesson/'+c.lesson+(location.hash==='#/workshop/fire/core-1-5'?'/core-1-5':''),ic('BookOpen',16)+' 回看原理','inline')}${link('project/'+c.project,ic('Blocks',16)+' 关联实战','inline')}</div>
     </section>
     <div class="nextrow">${link('review/wrong','回看错题','more')}${index+1<list.length?link('workshop/'+list[index+1].id,'下一题 '+ic('ArrowRight',16),'primary'):link('runs','开始项目回归 '+ic('ArrowRight',16),'primary')}</div></div>
     <aside class="card related judgeNav"><div class="titleline"><h2>检查器工坊</h2><small id="judgeCount">已通过 ${count()} / ${list.length}</small></div><div id="judgeLinks">${list.map((x,i)=>entry(x,i,c.id===x.id)).join('')}</div></aside></div>`
 }
 function attach(root,c){
   const get=s=>root.querySelector(s)
   const input=get('#expr'),run=get('#judge'),out=get('#judgeResult'),save=get('#editStatus')
   const reset=get('#restoreExpr'),undo=get('#undoExpr'),error=get('#judgeError')
   const guide=get('#fireGuide')
   const invalidate=guide?attachPreview(root,input,esc):null
   function goToEditor(){
     get('.editorFrame').scrollIntoView({block:'center'})
   }
   function nextAction(status){
     if(!guide)return
     const suggestions={
       starter:['先点「推演 8 组输入」，无需仿真器。点「编译并验证」才能记录通过。','找到可编辑行'],
       draft:['草稿已保存。只填括号内的一行，改完再验证。','回到编辑区'],
       error:['这次没有新的仿真结果，先看运行提示。','查看提示'],
       miss:['已跑完。用首个反例检查漏掉的条件。','查看首个反例'],
       pass:['当前条件通过全部输入。可以看完整测试台或试下一题。','查看通过记录']
     }
     const [msg,title]=suggestions[status],jump=get('#fireJump')
     guide.dataset.step=status
     guide.querySelector('span').textContent=msg
     jump.textContent=title
     const dest=({error,miss:get('#counterExample'),pass:out})[status]
     jump.onclick=dest?()=>dest.scrollIntoView({block:'center'}):goToEditor
   }
   function failed(message){
     error.innerHTML='<div class="feedback bad">'+esc(message)+'</div>'
     if(!guide||!root.isConnected)return
     nextAction('error')
     const marker=get('#judgeVersion')
     if(marker&&input.value===state.judged[c.id]?.expr){
       marker.textContent='本次未取得结果，仅供参考'
       marker.closest('.judgeReceipt').classList.add('firePast')
     }
     const n=Number(/第 (\d+) 个字符/.exec(message)?.[1]),chars=Array.from(input.value)
     if(n>0&&n<=chars.length){
       const b=document.createElement('button')
       b.type='button';b.id='fireLocate';b.className='more'
       b.textContent='定位第 '+n+' 个字符'
       b.onclick=()=>{
         const offset=chars.slice(0,n-1).join('').length
         goToEditor()
         input.focus({preventScroll:true})
         input.setSelectionRange(offset,offset+chars[n-1].length)
       }
       error.append(b)
     }
     error.scrollIntoView({block:'nearest'})
   }
   const history=[]
   function capture(){
     history.push([input.value,input.selectionStart,input.selectionEnd])
     if(history.length>80)history.shift()
     undo.disabled=false
   }
   function updateStatus(){
     const marker=get('#judgeVersion')
     const last=state.judged[c.id],same=input.value===last?.expr
     nextAction(same?(last.r.errors?'miss':'pass'):input.value===c.starter?'starter':'draft')
     if(!marker)return
     marker.textContent=same?'与当前草稿一致':'草稿已修改，等待验证'
     marker.classList.toggle('pending',!same)
     if(guide)marker.closest('.judgeReceipt').classList.toggle('firePast',!same)
   }
   function changed(){
     invalidate?.()
     error.replaceChildren()
     state.drafts[c.id]=input.value
     save.textContent='草稿已保存'
     updateStatus()
     active()
   }
   undo.onclick=()=>{
     if(input.readOnly||!history.length)return
     const [value,a,b]=history.pop()
     input.value=value;input.focus();input.setSelectionRange(a,b)
     undo.disabled=!history.length;changed()
   }
   input.onbeforeinput=capture
   input.oninput=changed
   input.onkeydown=e=>{
     if(!(e.ctrlKey||e.metaKey))return
     if(e.key==='Enter'){e.preventDefault();run.click()}
     if(!e.shiftKey&&e.key.toLowerCase()==='z'){e.preventDefault();undo.click()}
   }
   root.querySelectorAll('[data-insert]').forEach(b=>b.onclick=()=>{
     const v=b.dataset.insert
     if(input.value.length-input.selectionEnd+input.selectionStart+v.length>240||input.readOnly)return
     capture();input.setRangeText(v,input.selectionStart,input.selectionEnd,'end')
     input.focus();changed()
   })
   reset.onclick=()=>{
     if(input.value!==c.starter)capture()
     input.value=c.starter
     changed()
     input.focus()
   }
   if(state.judged[c.id])renderLast(state.judged[c.id])
   else updateStatus()
   run.onclick=async()=>{
     if(run.disabled)return
     const expr=input.value
     run.disabled=input.readOnly=reset.disabled=true
     error.innerHTML='<p class="running">正在编译并遍历输入…</p>'
     try{
       const reply=await fetch('/api/judge',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:c.id,expr})})
       const r=await reply.json()
       if(!reply.ok){failed(r.error||'本次未能运行。');return}
       error.replaceChildren()
       const passed=!r.errors
       if(passed){state.predict[c.id]=true;delete state.wrong[c.id]}
       else state.wrong[c.id]=true
       state.judged[c.id]={r,expr}
       active();view()
       if(!root.isConnected)return
       document.querySelector('#judgeCount').textContent=`已通过 ${count()} / ${list.length}`
       document.querySelector('#judgeLinks').innerHTML=list.map((x,i)=>entry(x,i,c.id===x.id)).join('')
       renderLast({r,expr})
       out.scrollIntoView({block:'nearest'})
     }catch{failed('连接中断，未取得完整仿真结果。请确认本机服务仍在运行。')}
     finally{run.disabled=input.readOnly=reset.disabled=false}
   }
   function renderLast({r,expr}){
       const passed=!r.errors
       out.innerHTML=`<div class="judgeReceipt ${passed?'success':'miss'}">
        <div class="titleline"><small>上次仿真</small><small id="judgeVersion"></small></div>
        <pre id="testedExpr">${esc(expr)}</pre>
        <div class="titleline"><b>${ic(passed?'CircleCheck':'Bug',18)}${passed?'全部符合预期':`找到 ${r.errors} 组反例`}</b><small>通过 ${r.total-r.errors} / ${r.total}</small></div>
        ${passed?`<p>${esc(c.explain)}</p>`:`<div class="row wrap">${r.misses.map((m,i)=>`<button data-miss="${i}">${i?'反例 '+(i+1):'首个反例'}</button>`).join('')}</div><div id="counterExample"></div>`}
        <div class="row wrap"><button id="showJudge" class="more">${ic('FileText',15)}原始输出</button><button id="showTB" class="more">${ic('SquareTerminal',15)}完整测试台</button><button id="exportTB" class="more">${ic('Download',15)}下载 .sv</button></div></div>`
       function select(index){
         const m=r.misses[index]
         get('#counterExample').innerHTML=`<small>第 ${m.index} 组输入 · 二进制</small>
           <div class="judgeBits">${[...Object.keys(c.signals),'want','got'].map(k=>`<div class="${k==='got'?'badBit':''}"><small>${({want:'应得',got:'实得'})[k]||k}</small><code>${m[k].length}'b${esc(m[k].toUpperCase())}</code></div>`).join('')}</div>
           <p>${esc(diagnose(c.id,m))}</p>
           <p>${m.got==='x'||m.got==='z'?'检查结果含未知态或高阻态。请给出确定的 0 或 1。':m.want==='1'?'这组应该满足条件，但被拒绝了。':'这组应该被拒绝，但条件放行了。'}${r.errors>4?'这里只列前 4 组。':''}</p>`
         root.querySelectorAll('[data-miss]').forEach(b=>b.setAttribute('aria-pressed',String(+b.dataset.miss===index)))
       }
       if(!passed){
         root.querySelectorAll('[data-miss]').forEach(b=>b.onclick=()=>select(+b.dataset.miss))
         select(0)
       }
       if(guide){
         const next=passed?link('workshop/write-hit','下一题 · 读写地址相同时 '+ic('ArrowRight',14),'more'):
           '<button type="button" id="fireRetry" class="more">回去改条件，再验证</button>'
         get('.judgeReceipt').insertAdjacentHTML('beforeend','<div id="fireFollow">'+next+'</div>')
         if(!passed)get('#fireRetry').onclick=goToEditor
       }
       get('#showJudge').onclick=()=>modal('<h2>仿真器原始输出</h2><p>'+esc(r.tool)+'</p><pre class="log">'+esc(r.output)+'</pre>',true)
       get('#showTB').onclick=()=>modal('<h2>可单独编译的测试台</h2><pre class="log">iverilog -g2012 -s workshop -o sim '+c.id+'.sv\nvvp sim</pre><div class="codebody full">'+lines(r.source,0,0,true)+'</div>',true)
       get('#exportTB').onclick=()=>download(r.source,c.id+'.sv')
       updateStatus()
   }
 }
 function diagnose(id,m){
   const n=k=>parseInt(m[k],2)
   switch(id){
     case 'fire':return !n('rst_n')?'复位仍然有效，即使双方准备就绪也不能计数。':!n('valid')?'发送方没有给出有效数据。':!n('ready')?'接收方还没准备好。':'已退出复位，收发双方同时就绪。'
     case 'write-hit':return !n('we')?'此时写使能为 0，地址相同也不会发生写入。':m.wa===m.ra?'写使能有效且读写指向同一单元。':'写入另一个地址，读口所指的单元不变。'
     case 'strict':return /[xz]/.test(m.observed)?'X 表示未知，Z 表示高阻。若其他位没有已知差异，== 无法确定相等与否，结果为 X。题目要求明确判 0。':'两组数据都已知，请逐位核对。'
     case 'response':return n('err')?'外设报错，响应应当是二进制 10。':'外设成功，响应应当是二进制 00。'
     case 'one-grant':return !n('req')?'无人请求时应保持空闲。':!n('grant')?'至少一路正在请求，应恰好选中一路。':(n('grant')&(n('grant')-1))?'授权里出现多个 1，违反互斥。':(n('grant')&n('req'))?'本拍只授权给了一路有效请求。':'授权给了没有请求的端口。'
     case 'div-check':{
       const full=n('q')*n('d')+n('r')
       return `${n('q')} × ${n('d')} + ${n('r')} = ${full}，被除数是 ${n('n')}。`+(full>15?`只保留四位会变成 ${full&15}。`:'')+(n('r')>=n('d')?'余数还必须小于除数。':'')
     }
   }
 }
 return {page}
}

export { makeWorkshop }
