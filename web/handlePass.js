// Compare the same two sources in both simulators. Only expose observations from pinned logs.
let nextId=0
async function readFiles(meta,text){
 const names=['handle-input','handle-inout'].flatMap(n=>[n+'.sv','xsim-'+n+'.log','verilator-'+n+'.log'])
 return Object.fromEntries(await Promise.all(names.map(async name=>{
   const {key,sha}=meta[name]
   const src=(await text(key)).replaceAll('\r','')
   const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(src))
   if(Array.from(new Uint8Array(digest),v=>v.toString(16).padStart(2,'0')).join('')!==sha)throw Error(name)
   return [name,src]
 })))
}
function init(root,files,{link,esc,modal}){
 const modes=['handle-input','handle-inout']
 const tests=[
  {title:'改字段，再换对象',intro:'两只独立的包从 6 开始。两个任务都先改旧包，再把形参指向新包。local 是任务内的形参，caller 是调用者的变量，old 是另存的旧句柄。对照 caller 和返回后打印的 a、b。',code:'via_input(a)   via_ref(b)\np.data = 9;    p.data = 9;\np = new;       p = new;\np.data = 17;   p.data = 17;',labels:['a · input','b · ref'],old:9,value:17,
   question:'我想确认 ref 重新赋值后，调用者是否马上看见新包。应该先查哪一行？',
   explain:'INPUT 中 local 读到 17，两边 caller 都是 9。看 REF 的同一列才发现差别。p.data 改了旧包，p = new 换了指向，两个动作要分开读。'},
  {title:'等到 2 ns 才返回',intro:'调用 replace_both(a, b) 时，a 传给 x，b 传给 y。先把两个旧包从 3 改到 8，再换成值为 12 的新包。另一条线程在 1 ns 取样。任务在 2 ns 结束，父线程等两个分支都返回后再打一次。',code:'replace_both(a, b)\ninout x        ref y\nx.data = 8;    y.data = 8;\nx = new;       y = new;\nx.data = 12;   y.data = 12;\n#2;  // 另一线程在 #1 采样',labels:['a · inout','b · ref'],old:8,value:12,
   question:'两份最终报告相同，要定位中途是否曾经不同，先看哪一行？',
   explain:'inout 先拷入句柄，返回时拷回。中途就能通过 a 看见旧包改到 8。ref 按语言语义直接关联 b，这里的 XSim 记录却到返回后才看到 12。保留版本、最小输入和两个采样点。'}
 ]
 const results=modes.map(name=>['xsim','verilator'].map(sim=>{
   const log=sim+'-'+name+'.log'
   const data=files[log].split('\n').map((line,i)=>({line,i:i+1})).filter(r=>['INPUT','REF','DURING','RESULT'].includes(r.line.split(' ')[0]))
   const get=(row,k)=>Number(row.line.split(' ').find(x=>x.startsWith(k+'=')).split('=')[1])
   const tail=data[data.length-1]
   return {log,rows:[data.slice(0,-1),[tail]],values:[
     data.length===3?data.slice(0,2).map(r=>get(r,'caller')):['a','b'].map(k=>get(data[0],k)),
     ['a','b'].map(k=>get(tail,k))
   ]}
 }))
 const context=modes.indexOf(location.hash.split('/')[3])
 let group=Math.max(0,context),at=context<0?1:0
 root.innerHTML=`<h3>这两份日志真的一样吗</h3>
 <div class="hpBtns"><button data-hp-group="0">input 与 ref</button><button data-hp-group="1">inout 与 ref</button></div>
 <p id="hpIntro"></p><pre id="hpSource"></pre>
 <p id="hpQuestion"></p><div class="hpBtns"><button data-hp-at="0"></button><button data-hp-at="1"></button></div>
 <div aria-live="polite"><b id="hpVerdict"></b><div id="hpRows"></div><p id="hpExplain"></p></div>
 <details><summary>核对原始行号与证据</summary><div id="hpRaw"></div>
 <div class="hpBtns"><button data-hp-file="0">完整 SV</button><button data-hp-file="1">XSim 日志</button><button data-hp-file="2">Verilator 日志</button></div></details>
 <div id="hpLink"></div>`
 const q=id=>root.querySelector('#hp'+id)
 const mark=(k,v)=>root.querySelectorAll('[data-hp-'+k+']').forEach((b,i)=>b.setAttribute('aria-pressed',String(i===v)))
 function paint(){
  const t=tests[group],d=results[group]
  root.dataset.group=group
  root.dataset.at=at
  mark('group',group);mark('at',at)
  q('Intro').textContent=t.intro
  q('Source').textContent=t.code
  q('Question').textContent=t.question
  root.querySelector('[data-hp-at="0"]').textContent=group?'1 ns · DURING':'返回前 · INPUT / REF'
  root.querySelector('[data-hp-at="1"]').textContent=group?'2 ns · RESULT':'返回后 · RESULT'
  const same=d[0].values[at].every((v,i)=>v===d[1].values[at][i])
  q('Verdict').textContent=same?'这个采样点一致。再看任务返回前。':'找到差异了。看 b 指向的包。'
  q('Rows').innerHTML=d.map(({values},i)=>`<div><strong>${i?'Verilator 5.052':'XSim 2023.2'}</strong>${values[at].map((v,j)=>`<span class="${v===t.value?'hpNew':''}">${t.labels[j]}<b>${v} · ${v===t.value?'新':'旧'}包</b></span>`).join('')}</div>`).join('')
  q('Explain').textContent=same?'两个任务结束后，b 都指向新包。旧句柄保留了改字段的结果 '+t.old+'。只看这行，无法确认 b 在返回前指向哪里。':t.explain
  q('Raw').innerHTML=d.map(({log,rows})=>`<small>${log}</small><pre>${esc(rows[at].map(r=>r.i+'  '+r.line).join('\n'))}</pre>`).join('')
  q('Link').innerHTML=link('practice/'+modes[group],'换到预测题，用 XSim 复跑这段代码','inline')
 }
 root.onclick=e=>{
  const b=e.target.closest('button')
  if(!b)return
  if(b.hasAttribute('data-hp-group')){group=+b.dataset.hpGroup;at=1}
  else if(b.hasAttribute('data-hp-at'))at=+b.dataset.hpAt
  else if(b.hasAttribute('data-hp-file')){
   const name=[modes[group]+'.sv',...results[group].map(x=>x.log)][+b.dataset.hpFile]
   return modal('<h2>'+name+'</h2><pre class="hpFile">'+esc(files[name])+'</pre>')
  }else return
  paint()
 }
 paint()
 if(context>=0)requestAnimationFrame(()=>{if(root.isConnected)q('Question').scrollIntoView({block:'center'})})
}
export function handlePass(meta,env){
 const id=++nextId
 requestAnimationFrame(async()=>{
  const root=document.querySelector('#handlePass[data-id="'+id+'"]')
  if(!root)return
  try{
   const files=await readFiles(meta,env.text)
   if(!root.isConnected)return
   init(root,files,env)
   root.dataset.state='ready'
  }catch{
   root.dataset.state='error'
   root.innerHTML='<p role="alert">无法核对两个实验的源码或日志。请检查本地归档。</p>'
  }
 })
 return `<section id="handlePass" data-id="${id}" data-state="loading">正在核对两份源码和四份日志…</section>`
}


export function handleFeedback(name,pick,meta,{text,esc,link}){
 const id=++nextId
 requestAnimationFrame(async()=>{
  const root=document.querySelector('#hpFeedback[data-id="'+id+'"]')
  if(!root)return
  try{
   const files=await readFiles(meta,text)
   if(!root.isConnected)return
   const special=name==='handle-inout'&&pick===1
   root.innerHTML=(special?'<p>你选的是 ref 的语义预期，也符合 Verilator 的记录。这道题指定读取 XSim 本次实测。</p>':'')+
   ['xsim','verilator'].map((sim,i)=>{
     const log=files[sim+'-'+name+'.log']
     const lines=log.split('\n').map((s,n)=>/^(INPUT |REF |DURING |RESULT )/.test(s)?'L'+(n+1)+'  '+s:'').filter(Boolean)
     return '<b>'+(i?'Verilator 5.052':'XSim 2023.2')+'</b><pre>'+esc(lines.join('\n'))+'</pre>'
   }).join('')+
   link('lesson/sv-handle-pass/'+name,'回到课程，定位返回前的差异','inline')
   root.dataset.state='ready'
  }catch{
   root.dataset.state='error'
   root.innerHTML='<p role="alert">无法核对两台模拟器的日志，请检查本地归档。</p>'
  }
 })
 return '<div id="hpFeedback" data-id="'+id+'" data-state="loading" aria-live="polite">正在读取原始行号…</div>'
}
