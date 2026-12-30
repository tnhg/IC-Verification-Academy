// Compare measured runs only within one build configuration and test.
let serial=0
let pending=false
const labels={base:'原检查器',inline:'原位置加打印',side:'附加只读模块'}
const order=Object.keys(labels)
const tests=['add_test','random_test']
const label=['加法','按位与','按位异或','乘法']
const lines=v=>v.map((s,n)=>({s,n:n+1}))
const value=(line,field)=>line?.s.split(' ').find(x=>x.startsWith(field+'='))?.split('=')[1]
const select=(rows,k)=>rows.filter(l=>l.s.startsWith(k+' '))
const need=ok=>{if(!ok)throw Error('Invalid ALU observation')}
async function readIndex(data,text){
 const entries=Object.entries(data)
 need(entries.length===20)
 const records={}
 for(let j=0;j<entries.length;j+=4){
   await Promise.all(entries.slice(j,j+4).map(async([path,file])=>{
     const raw=(await text(file.key)).replaceAll('\r\n','\n')
     const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(raw))
     need([...new Uint8Array(bytes)].map(b=>b.toString(16).padStart(2,'0')).join('')===file.sha)
     records[path]=lines(raw.trimEnd().split('\n'))
   }))
 }
 const get=(mode,group,test)=>{
   const prefix='logs/'+mode+'.'+group+'.', path=prefix+test+'.log', all=records[path], build=records[prefix+'build.log']
   const logTest=all.find(l=>l.s.includes('[RNTST] Running test '))
   const req=select(all,mode==='side'?'PIN_REQ':'AT_REQ'),res=select(all,mode==='side'?'PIN_RES':'AT_RES')
   const passed=select(all,'ALU_TRACE'),ending=select(all,'ALU_CHECK')[0]
   const bad=all.find(l=>l.s.startsWith('Fatal: PROBE_FAIL ')),time=select(all,'Time:')[0]
   const n=Number(value(ending,'n')),pending=Number(value(ending,'pending'))
   need(logTest.s.endsWith('Running test '+test+'...')&&all[0].s===build[0].s+' '+test&&all[2].s==='$ xsim alu_lab -sv_seed 1 -runall -f plus.args')
   need(all.at(-1).s==='EXIT 0'&&n+pending===['add','and','xor','mul'].reduce((k,s)=>k+Number(value(ending,s)),0))
   need(group==='normal'?n===10000&&!pending&&!bad&&passed.length===5:bad&&n===passed.length&&pending===1)
   need(req.length===res.length&&req.length===(mode==='base'?0:group==='normal'?5:n+1))
   return {path,all,build,req,res,passed,n,pending,ending,logTest,bad,time}
 }
 const pairs={}
 for(const test of tests){
   pairs[test]={}
   for(const mode of order){
     const normal=get(mode,'normal',test),fault=get(mode,'fault',test),j=fault.n
     const bad=fault.bad.s.match(/^Fatal: PROBE_FAIL expected ([\da-f]{4}) got ([\da-f]{4})$/)
     need(bad&&Number(value(normal.passed[j],'result'))===parseInt(bad[1],16))
     if(mode!=='base'){
       need(fault.req.every((v,k)=>v.s===normal.req[k].s))
       need(value(fault.res[j],'result')===bad[2]&&value(fault.req[j],'op')==='0')
     }
     pairs[test][mode]={normal,fault,j,want:bad[1].toUpperCase(),got:bad[2].toUpperCase()}
   }
   const {base,inline,side}=pairs[test]
   need(base.normal.passed.every((r,i)=>r.s===inline.normal.passed[i].s)&&base.fault.bad.s===inline.fault.bad.s)
   need(base.normal.passed[0].s!==side.normal.passed[0].s)
 }
 return {records,pairs}
}
const printable=rows=>rows.filter(Boolean).sort((a,b)=>a.n-b.n).map(r=>'L'+r.n+'  '+r.s).join('\n')
const facts=[
 ['回看 add_test 原检查器。故障组停在第一笔，n=0、add=1、pending=1。哪个判断成立？',
 ['根本没发命令','接收过一笔加法，但还没通过一次检查','已经比对正确，剩下一笔在排队'],1,
 '收到命令就会累计 add。结果不符时，$fatal 位于 n++、打印和清 busy 之前。这里的 pending 是检查器停止时仍保留的标记。'],
 ['在原位置加打印后，两份记录都是 seed 1。哪一项足以作为本次故障输入的直接证据？',
 ['同种子的任意正常样本','旧日志里的 expected 和 got','同一次故障运行中，比较前保存的 AT_REQ'],2,
 '测试名和种子能帮助缩小范围。原检查器没有打印失败那一笔的输入，新插入的 AT_REQ 才直接记下这次重跑的操作码与操作数。'],
 ['附加只读模块后，第一笔输入改变。下一步如何判断被测逻辑有无退化？',
 ['在相同配置下重放同一组输入，逐笔比较','只看两份日志的 sample=1','直接把首笔输出的变化登记为硬件故障'],0,
 '这里观察到的是同种子下不同构建的激励差异。保存事务流、固定输入并检查握手，再比较同一笔的输出。']
]
export function aluProbe(db,{esc,ic,link,text,download,active,state,toast}){
 const key=++serial
 requestAnimationFrame(async()=>{
   const root=document.querySelector('#aluProbe[data-id="'+key+'"]')
   if(!root)return
   try{
     const rows=await readIndex(db.aluProbe,text)
     if(root.isConnected)mount(root,rows)
   }catch{
     root.dataset.state='error'
     root.innerHTML='<p role="alert">无法核对 ALU 源码或正反两组运行，已暂停对照。</p>'
   }
 })
 function mount(root,{records,pairs}){
   const $=s=>root.querySelector(s)
   const buttons=(attr,names)=>Object.entries(names).map(([k,v])=>`<button type="button" data-${attr}="${k}">${v}</button>`).join('')
   let test=tests[0],mode='base'
   const solved=new Set()
   const weekly=location.hash.split('/')[3]==='week-7'
   root.innerHTML=`<div class="apHead"><div><small>UVM · XSim 2023.2　/　种子 1</small><h2>先确认是哪一笔</h2></div><span>6 次构建 · 12 场仿真</span></div>
    <p>同一测试下，每种配置分别运行正确加法与误改成减法的副本。先找出第一笔出错的样本，再看哪份日志记录了它的输入。</p>
    <div class="apButtons" role="group" aria-label="测试类">${buttons('ap-test',{add_test:'add_test　全加法',random_test:'random_test　混合操作'})}</div>
    <div id="apBuilds" role="group" aria-label="观测方式"></div>
    <p id="apScope"></p><div id="apRuns"></div><div id="apInsight"></div>
    <details id="apCode"><summary>对照检查器与探针源码</summary><p></p><pre tabindex="0"></pre></details>
    <details id="apAll"><summary>展开当前两份仿真与构建日志</summary><div></div></details>
    <div class="apTasks"><h3>交接前核对三件事</h3>
     ${facts.map(([question,answers],q)=>`<fieldset><legend>${q+1}. ${question}</legend>${answers.map((a,k)=>`<button data-ap-choice="${q}-${k}" type="button">${a}</button>`).join('')}<p id="apHint${q}" role="status"></p></fieldset>`).join('')}
    </div>
    <div class="apButtons"><button type="button" id="apAdd" class="sub" disabled>写入 ALU 排查记录</button>
     <button type="button" id="apExport" class="sub">下载对照表</button>
     ${link('debug/uvm-alu'+(weekly?'/week-7':''),'去写缺陷单 '+ic('ArrowRight',14),'inline')}</div>
    <p id="apState" role="status">答对三项后，可将 add_test 的注错证据带到缺陷单。其他配置收在对照表里。</p>
    <details id="apLive"><summary>在本机重新执行 12 场仿真</summary>
      <p>需要 XSim，通常需数分钟。按顺序编译原检查器、增加两处打印、另加观测模块三种配置的正反两版。不会改写归档。本次操作单独验证课堂用例，不计为项目通关。</p>
      <button id="apRun" class="sub" type="button">开始全组复跑</button><p role="status" id="apReceipt"></p>
    </details>`
   function draw(){
     const pair=pairs[test][mode],{normal,fault,j,want,got}=pair
     root.dataset.mode=mode;root.dataset.test=test;root.dataset.index=j+1
     root.querySelectorAll('[data-ap-test]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.apTest===test))
     $('#apBuilds').innerHTML=order.map(m=>{
       const {normal:n,j:k}=pairs[test][m]
       const v=n.passed[0]
       return `<button type="button" data-ap-mode="${m}" aria-pressed="${mode===m}"><span>${labels[m]}</span><b>${value(v,'a')} · ${value(v,'b')}</b><small>正常首笔 A · B<br>　注错首差　第 ${k+1} 笔</small></button>`
     }).join('')
     $('#apScope').textContent='上方列出各配置的第一笔输入，下方对照最先出错的那一笔。'+(mode==='base'?'原检查器只在比较成功后打印 ALU_TRACE。注错版首差的输入未直接打印。切到「原位置加打印」，检查同名测试的重跑。':
       mode==='inline'?'在原检查器取到输入后、检查返回值前各增加一行打印。正常组前五笔、分类计数和注错组首差与原检查器相符。':
       '另编一个只读模块。下降沿已经能看到稳定结果，比原比较早半拍。这个构建连首笔输入都变了，要用同配置正常组对照。')
     function card(z,bad){
       const v=z.passed[j],a=z.req[j]||v,b=z.res[j]
       const picked=[z.all[2],z.logTest,z.req[j],b,v,z.bad,z.time,z.ending,z.all.at(-1)]
       if(bad&&j)picked.push(z.passed[j-1])
       const op=value(a,'op')
       return `<article><small>${bad?'注错组':'正常组'}　·　第 ${j+1} 笔</small>
         <h3>${a?value(a,'a')+' · '+value(a,'b'):'操作数未打印'}</h3>
         <p>${op===undefined?'操作码未直接记录':'本次操作为'+label[Number(op)]+'，'+value(a,'ns')+' ns 收到请求。'}</p>
         <div class="apValue ${bad?'wrong':''}"><b>0x${bad?got:want}</b><span>十进制 ${parseInt(bad?got:want,16)}</span></div>
         <p>${b?value(b,'ns')+' ns 记录到 done=1。':bad?'首差行给出期望与实际。':'首差对应的正常样本已通过。'}${bad?z.time.s.split(' ')[1]+' ns 报错。':''}</p>
         <b>${z.n} 次通过检查　·　pending=${z.pending}</b>
         <div><small>日志节选 · 可滚动查看</small></div><pre tabindex="0">${esc(printable(picked))}</pre><small>${esc(z.path)}</small></article>`
     }
     $('#apRuns').innerHTML=card(normal,false)+card(fault,true)
     const a=+value(normal.passed[j],'a'),b=+value(normal.passed[j],'b')
     $('#apInsight').innerHTML=`<b>${a} + ${b} = ${a+b}　·　${a} − ${b} = ${a-b}</b><p>${j?'第 1 笔异或没有用到加法分支，先通过一次检查。第 2 笔才是加法。':'首笔就命中加法分支。'}${mode==='base'?'此处用同配置正常样本推算，不能当成注错日志里直接打印了输入。':'两组都实际记录了上述输入。'} 末行 EXIT 0 只表示工具退出码，故障组仍有 Fatal。</p>`
     const side=mode==='side',source=side?'trace.sv':'inline.sv'
     $('#apCode p').textContent=side?'额外顶层只读引脚。下降沿的 PIN_RES 与上升沿的主检查分别计时。':'对照版只多两条 AT_REQ、AT_RES 打印，原检查器没有这两行。请按顺序找出 $fatal、n++ 和 busy 清零。'
     $('#apCode pre').textContent=printable(records[source])
     $('#apAll div').innerHTML=[normal,fault].map(r=>`<h3>${esc(r.path)}</h3><pre tabindex="0">${esc(printable(r.all))}</pre>
       <h3>对应的构建</h3><pre tabindex="0">${esc(printable(r.build))}</pre>`).join('')
   }
   function note(){
     const r=pairs.add_test.inline.fault
     return ['### ALU · add_test 首差复核','课堂归档，XSim 2023.2 · UVM 1.2 · seed 1。加打印重跑与原故障日志分别留证。',
       '原故障组 labs/uvm/faults/alu.fault.log L95 给出 0194 与 0008。未打印本笔输入。',
       '同位置加打印的对照组 labs/aluprobe/'+r.path,
       printedFor(r),'收到一笔加法，55 ns 的比较失败。终止位置早于 n++ 和 busy 清零。',
       '下一步　复测加法分支，并在相同输入上复查正常与注错输出。'].join('\n')
   }
   function printedFor(r){
     return printable([r.req.at(-1),r.res.at(-1),r.bad,r.ending])
   }
   function table(){
     return ['# 两个测试与三种观测配置','XSim 2023.2 · UVM 1.2 · 种子 1。下列各行对应归档中一对运行。','',
       '| 测试类 | 观测配置 | 正常首笔 A 与 B | 首差笔号 | 期望 | 实际 | 出错证据 |',
       '| --- | --- | --- | --- | --- | --- | --- |',
       ...tests.flatMap(t=>order.map(m=>{
         const {normal,fault,j,want,got}=pairs[t][m],v=normal.passed[0]
         return `| ${t} | ${labels[m]} | ${value(v,'a')} 和 ${value(v,'b')} | ${j+1} | 0x${want} | 0x${got} | labs/aluprobe/${fault.path} L${fault.bad.n} |`
       })),'','原位置加打印与原检查器的前五笔正常样本对应。附加模块的两份正常记录要另作基线。未比较全部随机输入序列。','',note()].join('\n')
   }
   function live(){
     $('#apRun').disabled=!db.xsim||pending
     $('#apReceipt').textContent=pending?'本机复跑中，可离开本页，服务忙时其他实验需要等待。':db.xsim?'这里展示的是归档，复跑将另行生成记录。':'未检测到 XSim，可继续用归档完成练习。'
   }
   async function rerun(){
     if(!db.xsim||pending)return
     pending=true;live()
     let result=''
     try{
       const r=await fetch('/api/run',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:'aluprobe-compare',fault:false})})
       const data=await r.json()
       if(!r.ok)throw Error(data.error||'重跑失败')
       const expected=[]
       for(const config of order){
         for(const group of ['normal','fault']){
           for(const name of tests){
             const rows=pairs[name][config][group].all.filter(r=>/^(AT_|PIN_|ALU_CHECK|Fatal:)/.test(r.s))
             expected.push(name,config+'.'+group,...rows.map(r=>r.s))
           }
         }
       }
       expected.push('PASS 6 builds | 12 ALU UVM runs | 6 negative controls | confirmed command and return timing')
       need(typeof data.output==='string'&&data.output.trimEnd().replaceAll('\r','')===expected.join('\n'))
       result='本机已复核 12 场仿真，6 场正常组全部通过，6 场注错组均检出了首差。'
     }catch(e){
       result='本次未完成核验。'+String(e.message).slice(-320)
     }finally{
       pending=false
       const view=document.querySelector('#aluProbe[data-state=ready]')
       if(view)view.dispatchEvent(new CustomEvent('ap-receipt',{detail:result}))
       if(!root.isConnected)toast(result.slice(0,72))
     }
   }
   root.addEventListener('ap-receipt',event=>{live();$('#apReceipt').textContent=event.detail})
   root.addEventListener('click',event=>{
     const b=event.target.closest('button')
     if(!b||b.disabled)return
     const d=b.dataset
     if(d.apTest){test=d.apTest;draw()}
     if(d.apMode){mode=d.apMode;draw()}
     if(d.apChoice){
       const [q,v]=d.apChoice.split('-').map(Number),ok=facts[q][2]===v
       const msg=$('#apHint'+q)
       msg.textContent=(ok?'正确。':'再看一下。')+facts[q][3]
       msg.dataset.result=ok?'right':'retry'
       b.parentElement.querySelectorAll('button').forEach(el=>el.setAttribute('aria-pressed',el===b))
       if(ok)solved.add(q)
       else solved.delete(q)
       $('#apAdd').disabled=solved.size!==facts.length
       $('#apState').textContent=`本次已答对 ${solved.size} / 3。`+(solved.size===facts.length?'可以写入 add_test 的排查记录。':'只在此页记录选择。')
     }
     if(b.id==='apAdd'){
       const old=state.analysis['uvm-alu']||'',doc=note()
       const msg=$('#apState')
       if(old.includes(doc)){msg.textContent='已有相同内容，未重复写入。';return}
       const next=(old?old+'\n\n':'')+doc
       if(next.length>6000){msg.textContent='排查记录空间不足，请下载对照表。';return}
       state.analysis['uvm-alu']=next
       try{active();msg.textContent='已追加到 ALU 故障排查记录，项目状态和工单未改变。'}
       catch{state.analysis['uvm-alu']=old;msg.textContent='保存失败，请下载对照表。'}
     }
     if(b.id==='apExport')download(table(),'ALU-运行对照.md')
     if(b.id==='apRun')rerun()
   })
   draw();live()
   root.dataset.state='ready'
 }
 return `<section id="aluProbe" data-id="${key}" data-state="loading">正在核对 6 份构建、12 份运行与两份探针源码…</section>`
}
