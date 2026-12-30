// Compare the same matrix of tool, FIFO, seed and repeat in the two simulators.
const digest='f51637fb69063a7047033522265c19fd67893f222579df033019925782d84a0c'
const tools=['Verilator','Icarus']
let serial=0
function check(ok){if(!ok)throw Error('CDC evidence mismatch')}
async function recover(project,text){
 const source=project.files.find(f=>f.path==='logs/upstream.log')
 const raw=(await text(source.key)).replaceAll('\r\n','\n')
 const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(raw))
 check([...new Uint8Array(bytes)].map(x=>x.toString(16).padStart(2,'0')).join('')===digest)
 const rows=raw.trimEnd().split('\n')
 const data=new Map()
 for(let i=0;i<rows.length;i++){
   const m=rows[i].match(/^\$ (\.\/obj_dir\/sim_v|vvp sim_iv) \+MODE=([34]) \+SEED=(\d+)$/)
   if(!m||+m[3]>12)continue
   const key=[m[1]==='vvp sim_iv'?1:0,m[2],m[3]].join('-')
   let end=i+1
   while(end<rows.length&&!rows[end].startsWith('EXIT '))end++
   check(rows[end]==='EXIT 0')
   const lines=rows.slice(i,end+1)
   const result=lines.findIndex(s=>s.startsWith('CDC_RESULT: '))
   const hit=lines[result]?.match(/^CDC_RESULT: (PASS|FAIL) mode=([34]) seed=(\d+) (?:transfers=400|errors=(\d+))$/)
   check(hit&&hit[2]===m[2]&&hit[3]===m[3]&&(hit[1]==='FAIL')===!!hit[4])
   const errors=+(hit[4]||0)
   const loss=lines.findIndex(s=>s.startsWith('LOSS/DUP '))
   const phantom=lines.findIndex(s=>s.startsWith('PHANTOM read #401:'))
   check(!errors||m[2]==='4'&&phantom>0)
   const evidence=[0,loss,phantom,result,lines.length-1].filter(n=>n>=0)
   const item={errors,loss:loss>=0,phantom:phantom>=0,line:i+result+1,
     evidence:evidence.map(n=>'L'+(i+n+1)+'  '+lines[n]).join('\n'),
     signature:lines.filter(s=>/^(?:LOSS\/DUP |PHANTOM |CDC_RESULT: )/.test(s)).join('\n')}
   if(!data.has(key))data.set(key,[])
   const runs=data.get(key)
   check(!runs.length||runs[0].signature===item.signature)
   runs.push(item)
   i=end
 }
 check(data.size===48&&[...data.values()].every(r=>r.length===5))
 return Array.from({length:12},(_,i)=>{
   const seed=i+1
   const sides=tools.map((name,j)=>{
     const gray=data.get(j+'-3-'+seed),bad=data.get(j+'-4-'+seed)
     check(gray[0].errors===0)
     return {name,gray,bad,...bad[0]}
   })
   const type=Number(sides[0].errors>0)+2*Number(sides[1].errors>0)
   return {seed,sides,type,tail:sides.some(s=>s.phantom&&!s.loss)}
 })
}
function mount(root,p,rows,{ic,esc,active,toast,download,db,state}){
 const $=s=>root.querySelector(s)
 const totals=tools.map((name,j)=>rows.filter(r=>r.sides[j].errors).length)
 const types=['均未检出','仅 Verilator','仅 Icarus','两边都检出']
 let pick=2,trial=0
 const chosen=new Set()
 const short=s=>s.errors?s.errors+' 错':'未检出'
 root.innerHTML=`<div class="titleline wrap"><b>复核两份回归结果</b><small>12 个种子 × 两种工具</small></div>
 <p>对照组使用 Gray 指针。故障组使用错误指针。先看两个工具各自抓到了哪些种子，再选最少的例子提交评审。</p>
 <div class="cxTotals">${tools.map((name,j)=>`<span>${name}<b>${totals[j]} / 12</b>检出故障</span>`).join('')}</div>
 <div class="cxLegend"><b>故障组</b>　每格上行为 Verilator，下行为 Icarus。数字为一次运行报告的错误数。</div>
 <div class="cxGrid">${rows.map(r=>`<button type="button" data-cx-seed="${r.seed}" aria-pressed="false" aria-label="种子 ${r.seed}，Verilator ${short(r.sides[0])}，Icarus ${short(r.sides[1])}">
 <b>#${r.seed}</b>${r.sides.map(s=>`<span class="${s.errors?'cxCaught':''}">${short(s)}</span>`).join('')}</button>`).join('')}</div>
 <div class="cxView"><div class="titleline wrap"><b id="cxTitle"></b><label>第 <select id="cxTrial" aria-label="重复运行编号">${[1,2,3,4,5].map(i=>`<option>${i}</option>`).join('')}</select> 次运行</label></div>
 <div id="cxData"></div><button id="cxPick" class="sub"></button></div>
 <b>用最少的种子解释结果</b><p>保留一例只有 Verilator 检出、一例只有 Icarus 检出，以及一例双方都检出且有一边只在排空后暴露问题的记录。</p>
 <div class="cxChosen" id="cxChosen"></div>
 <div class="row wrap"><button id="cxGrade" class="primary">检查选样</button><button id="cxEmpty" class="more">清空选样</button></div>
 <p id="cxVerdict" role="status"></p>
 <div class="row wrap"><button id="cxAttach" class="sub">加入第 7 周作品</button><button id="cxExport" class="more">${ic('Download',15)}下载复核记录</button></div>
 <small>每格固定条件复跑 5 次。240 份实测来自两种 FIFO、两种工具和 12 个种子。每一格按种子计一次。这里只读取归档，不写入项目通关。</small>`
 const selected=()=>rows.filter(r=>chosen.has(r.seed))
 const verdict=()=>{
   const list=selected()
   if(!list.some(r=>r.type===1))return '还缺一项仅 Verilator 检出。找下行写着“未检出”的格子。'
   if(!list.some(r=>r.type===2))return '还缺一项仅 Icarus 检出。找上行写着“未检出”的格子。'
   if(!list.some(r=>r.type===3&&r.tail))return '再找双方都检出的例子。其中一边在前 400 笔没有报 LOSS/DUP，却多读了第 401 笔。'
   if(list.length>3)return '证据齐了。每种结论留一例就够了，试着移除重复证据。'
   return '通过 · 三种互斥的结果至少需要三个种子。两份检出总数相同，逐项结论却不同。'
 }
 const report=()=>['# 跨时钟 FIFO 复核','提交 '+p.commit,'来源为 logs/upstream.log。每个配置实跑 5 次，摘录第 '+(trial+1)+' 次。',verdict(),
   ...selected().map(r=>['## 种子 '+r.seed+' · '+types[r.type],
     ...r.sides.map(s=>['### '+s.name,'对照组','```text',s.gray[trial].evidence,'```','故障组','```text',s.bad[trial].evidence,'```'].join('\n'))].join('\n\n')),
   '实测计数只适用于这些仿真配置。不能据此计算硬件失效率。'].join('\n\n')
 function paint(){
   const r=rows[pick-1]
   for(const b of root.querySelectorAll('[data-cx-seed]')){
     b.setAttribute('aria-pressed',String(+b.dataset.cxSeed===pick))
     b.classList.toggle('cxSaved',chosen.has(+b.dataset.cxSeed))
   }
   $('#cxTitle').textContent='种子 '+pick+' · '+types[r.type]
   $('#cxData').innerHTML=r.sides.map(s=>{
     const bad=s.bad[trial],good=s.gray[trial]
     const clue=s.errors?(s.loss?'先有丢失或重复，排空后又读出了旧数据。':'前 400 笔无次序报错。第 401 笔读出了旧数据。'):'本次未检出坏指针，不能据此断定无缺陷。'
     return `<section><b>${s.name}</b><p>对照组 400 笔通过 · L${good.line}<br>故障组 ${short(s)} · L${bad.line}</p>
       <p>${clue}</p><details><summary>查看命令和原始行</summary><pre>${esc(good.evidence+'\n\n'+bad.evidence)}</pre></details></section>`
   }).join('')
   $('#cxPick').textContent=chosen.has(pick)?'移除种子 '+pick:'选入种子 '+pick
   $('#cxChosen').innerHTML=chosen.size?selected().map(v=>`<button class="more" data-cx-clear="${v.seed}" aria-label="移除种子 ${v.seed}">#${v.seed} · ${types[v.type]} ${ic('X',14)}</button>`).join(''):'尚未选入种子'
 }
 $('#cxTrial').onchange=e=>{trial=e.target.selectedIndex;paint()}
 root.onclick=e=>{
   const b=e.target.closest('button')
   if(!b)return
   if(b.dataset.cxSeed){pick=+b.dataset.cxSeed;paint();return}
   if(b.id==='cxGrade'){$('#cxVerdict').textContent=verdict();return}
   if(b.id==='cxExport')return download(report(),'cdc-review.md')
   if(b.id==='cxAttach'){
     if(!chosen.size)return toast('请先选入种子。')
     const md=report(),old=state.works[6]??db.weeks[6].template
     if(old.includes(md))return toast('本次复核已经加入作品。')
     if(old.length+md.length+2>50000)return toast('作品篇幅过长，请单独下载。')
     state.works[6]=old+'\n\n'+md;active();toast('已加入第 7 周作品。');return
   }
   if(b.id==='cxEmpty')chosen.clear()
   if(b.dataset.cxClear)chosen.delete(+b.dataset.cxClear)
   if(b.id==='cxPick')chosen.has(pick)?chosen.delete(pick):chosen.add(pick)
   $('#cxVerdict').textContent=''
   paint()
 }
 paint()
 root.dataset.state='ready'
}
export function cdcReview(project,env){
 const id=++serial
 requestAnimationFrame(async()=>{
   const root=document.querySelector('#cdcReview[data-view="'+id+'"]')
   if(!root)return
   try{
     const rows=await recover(project,env.text)
     if(root.isConnected)mount(root,project,rows,env)
   }catch{
     root.dataset.state='error'
     root.innerHTML='<p role="alert">未能核对本版实测记录，已停止评审。请检查原始文件 logs/upstream.log。</p>'
   }
 })
 return `<section id="cdcReview" data-state="loading" data-view="${id}">正在核对两种工具的实测记录…</section>`
}
