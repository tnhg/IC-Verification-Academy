// Selecting archives is an offline recomputation. No new simulations are inferred.
const hashes={
 'coverage.csv':'65c3b2c21add13a2f3dc690bc6f90ba321156e8c8c0d2f1422a6862802ba7188',
 'credit.full.log':'ab057acca4a8a421f015269a01bccc29fc951eab8ac4d019c8bdfe266acf343c',
 'uvm-order.log':'1ab65707fb31ce31091431a5175ebe86736b4cbb3b44651802c5addd886250ce',
 'uvm-infra.log':'127d29e177f5d19f8387fa8b3e5cf6f7acde9efaf8e80f298d47f7e8c4e29c22'
}
const titles={smoke:'冒烟',random:'随机',coverage_stress:'压力',reset:'复位',credit_return:'归还',coverage_target:'定向',coverage_cross:'交叉',backpressure_one:'单拍等待'}
const decisions={pass:'正常通过',issue:'检出设计变异',infra:'测试未启动'}
let serial=0
function check(ok){if(!ok)throw Error('Coverage receipt mismatch')}
function wanted(list,pattern){
 const i=list.findIndex(row=>pattern.test(row))
 check(i>=0)
 return 'L'+(i+1)+'  '+list[i]
}
async function read(project,text){
 const raw=await Promise.all(Object.entries(hashes).map(async([path,hash])=>{
   const files=project.files.filter(f=>f.path==='logs/'+path)
   check(files.length===1)
   const body=(await text(files[0].key)).replaceAll('\r\n','\n')
   const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(body))
   check([...new Uint8Array(digest)].map(x=>x.toString(16).padStart(2,'0')).join('')===hash)
   return body.trimEnd().split('\n')
 }))
 const [csv,full,order,infra]=raw
 const names=csv.shift().split(',').slice(7)
 check(new Set(names).size===52&&csv.length===19)
 const seen=new Set()
 const runs=csv.map((line,j)=>{
    const [test,id,a,b,c,p,total,...hits]=line.split(',')
    check(titles[test]&&hits.length===52&&hits.every(v=>/^\d+$/.test(v)))
    hits.forEach((n,i)=>{if(Number(n)>0)seen.add(names[i])})
    check(seen.size===+total&&Number(a)===Number(b)+Number(c)&&p==='0')
    const entry='UVM PASS '+test+' seed='+id+' accepted='+a+' outputs='+b+' flushed='+c+' pending=0 merged='+total+'/52'
    check(full.includes(entry))
    return {test,id,hits:hits.map(Number),a,b,c,line:j+2}
 })
 check(seen.size===52&&new Set(runs.map(r=>r.id)).size===19)
 const evidence={
   order:[wanted(full,/^DETECTED_FUNCTIONAL fifo_order/),wanted(order,/^UVM_ERROR .* \[SB_MISMATCH\]/),
     wanted(order,/^UVM_INFO .* \[SB_ACTIVITY\]/),wanted(order,/^UVM_ERROR\s+:\s+75$/)],
   infra:[wanted(full,/^INFRASTRUCTURE_FAILURE unknown_test/),wanted(infra,/^UVM_FATAL .* \[INVTST\]/),
     wanted(infra,/^UVM_FATAL\s+:\s+1$/),wanted(infra,/^UVM_FATAL .* \[NOCOMP\]/)]
 }
 return {runs,names,evidence}
}
function mount(root,project,{runs,names,evidence},{esc,ic,state,active,toast,download,db}){
 const $=s=>root.querySelector(s)
 const review=(k,title,filename)=>`<div data-case="${k}"><h3>${title}</h3>
   <small>首行来自 credit.full.log，其余来自 ${filename}</small>
   <pre>${esc(evidence[k].join('\n'))}</pre>
   <label>该怎样归类 <select aria-label="${title}的归类"><option value="">先选一个结论</option>${Object.entries(decisions).map(([id,s])=>`<option value="${id}">${s}</option>`).join('')}</select></label></div>`
 root.innerHTML=`<div class="titleline"><h2>选一组值得保留的回归</h2><small>第 9 周 · 归档推演</small></div>
  <p>先在 19 份实测里选出尽量少的测试，合并命中全部 52 个功能桶。再按本次评审要求，保留种子 710 的复位记录。勾选只重新统计归档。</p>
  <div class="row wrap cpButtons"><button id="cpRandom">11 份随机</button><button id="cpNone">清空</button><button id="cpAll">全选</button><button id="cpSample">看四份示例</button></div>
  <div id="cpStats" aria-live="polite"><div>已选 <b id="cpCount"></b></div><div>命中 <b id="cpHits"></b></div>
    <div>缺口 <b id="cpMissing"></b></div><div>复位 710 <b id="cpReset"></b></div></div>
  <small>每个格子代表一个桶。数字是命中它的测试份数，× 表示未命中。</small><div id="cpMarks"></div>
  <p id="cpNote"></p>
  <div id="cpRows">${runs.map(r=>`<label><input type="checkbox" data-seed="${r.id}"><span>${titles[r.test]} ${r.id}</span><small></small></label>`).join('')}</div>
  <p>未选项显示加进来能补多少个桶。已选项显示移除后会缺多少个原有桶。这个数字不包括时序、复位清理和错误检测能力。</p>
  <label class="cpLabel" for="cpBin">查一个桶由谁命中</label>
  <select id="cpBin">${names.map(n=>`<option value="${esc(n)}">${esc(n)}</option>`).join('')}</select>
  <div id="cpWitness"></div>
  <details><summary>怎样读命中和缺口</summary><p>从 coverage.csv 第 8 列开始，每列对应一个桶。选中测试中任一份计数大于零，就把它算一次。下面的行号指向原始 CSV。总行覆盖 28.7% 来自原版合并报告，不能据此估算子集的行覆盖。</p></details>
  <h2>两个退出码都是 0 的对照</h2><p>判断故障是否被检测到，以及测试是否真正启动。这两次受控实验不参加上方的功能覆盖合并。</p>
  <div id="cpReview">${review('order','对照 A · 顺序变化','uvm-order.log')}${review('infra','对照 B · 测试名变化','uvm-infra.log')}</div>
  <div class="row wrap cpButtons"><button class="primary" id="cpCheck">检查评审</button>
    <button id="cpExport">${ic('Download',16)}下载选测报告</button><button id="cpAttach">加入第 9 周作品</button></div>
  <div role="status" id="cpVerdict"></div>`
 const selected=()=>runs.filter(r=>$('[data-seed="'+r.id+'"]').checked)
 const options=()=>Object.fromEntries(['order','infra'].map(k=>[k,$('[data-case="'+k+'"] select').value]))
 function summary(){
   const items=selected()
   const counts=names.map((_,i)=>items.reduce((count,r)=>count+Number(r.hits[i]>0),0))
   const missing=names.filter((_,i)=>!counts[i])
   const reset=items.some(r=>r.id==='710'&&r.c==='1')
   return {items,counts,missing,reset}
 }
 function witness(){
   const i=names.indexOf($('#cpBin').value)
   const chosen=selected().filter(r=>r.hits[i])
   const possible=runs.filter(r=>r.hits[i])
   $('#cpWitness').textContent=chosen.length?'所选命中　'+chosen.map(r=>r.id+'（L'+r.line+'，'+r.hits[i]+' 次）').join('、'):
     '未命中。可查看种子 '+possible.map(r=>r.id).join('、')+'。'
   for(const b of root.querySelectorAll('[data-bucket]'))b.setAttribute('aria-pressed',String(+b.dataset.bucket===i))
 }
 function render(){
   const {items,counts,missing,reset}=summary()
   $('#cpCount').textContent=items.length+' / '+runs.length
   $('#cpHits').textContent=(names.length-missing.length)+' / '+names.length
   $('#cpMissing').textContent=String(missing.length)
   $('#cpReset').textContent=reset?'已包含':'未包含'
   $('#cpNote').textContent=missing.length?'还缺 '+missing.length+' 个桶。点任一带 × 的方格，找能补上它的测试。':
     !reset?'已命中全部 52 个桶，但未包含种子 710。仅凭复位为高的采样，不能证明复位清掉过在途请求。':
     '两项要求都满足。'+(items.length===5?'五份是本题的最少数量。':'试着减少重复的命中，保留复位证据。')
   $('#cpMarks').innerHTML=names.map((name,i)=>`<button data-bucket="${i}" title="${esc(name)}" aria-label="${esc(name)} ${counts[i]?'已命中':'未命中'}" class="${counts[i]?'got':'miss'}">${counts[i]||'×'}</button>`).join('')
   for(const r of runs){
     const box=$('[data-seed="'+r.id+'"]')
     const delta=r.hits.filter((n,i)=>n>0&&counts[i]===(box.checked?1:0)).length
     box.nextElementSibling.nextElementSibling.textContent=box.checked?'独占 '+delta:'可补 '+delta
   }
   witness()
   $('#cpVerdict').textContent=''
 }
 function choose(id){
   for(const r of runs){
     $('[data-seed="'+r.id+'"]').checked=id==='cpAll'||id==='cpRandom'&&r.test==='random'||
       id==='cpSample'&&['202','404','713','714'].includes(r.id)
   }
   render()
 }
 function evaluate(){
   const {items,missing,reset}=summary(),choice=options()
   if(!choice.order||!choice.infra)return '请先判断两个对照的结果。'
   if(choice.order!=='issue')return '重看对照 A。75 次输入都得到了输出，但每次核对都报告 SB_MISMATCH。'
   if(choice.infra!=='infra')return '重看对照 B。INVTST 说明没有找到指定测试，不能拿它评判设计。'
   if(missing.length||!reset)return '两份归类正确。再检查选测要求，'+(missing.length?'还有 '+missing.length+' 个桶未命中。':'缺少复位取消的日志证据。')
   return '评审通过。'+items.length+' 份记录覆盖全部 52 个桶，含复位取消证据。顺序变异被检出，未知测试名属于运行环境问题。'
 }
 function report(){
   const {items,missing,reset}=summary(),choice=options()
   return ['### 信用流控桥 · 归档选测评审',
    '固定提交 '+project.commit+'。对既有记录重新统计，本次未启动仿真。',
    '选取 '+items.length+' / '+runs.length+' 份记录，命中 '+(names.length-missing.length)+' / '+names.length+' 个功能桶。',
    '| 测试 | 种子 | 接收 | 发送 | 复位取消 | coverage.csv 行号 |\n|---|---|---|---|---|---|\n'+
      items.map(r=>'| '+[r.test,r.id,r.a,r.b,r.c,r.line].join(' | ')+' |').join('\n'),
    '未命中　'+(missing.join('、')||'无'),
    reset?'复位种子 710 接收 11 笔、发出 10 笔，依据 uvm-reset.log 的 t=45 与 t=55 推断清除了 A0000002。':'没有选入专门检查复位取消的种子 710。',
    ...['order','infra'].map((k,i)=>'对照 '+(i?'B':'A')+'　'+(decisions[choice[k]]||'尚未分类')+'\n\n```text\n'+evidence[k].join('\n')+'\n```'),
    '验收反馈　'+evaluate(),'合并范围　仅按这 52 个功能桶的非零命中计算。未核算所选子集的行覆盖，也未验证其他参数组合。'].join('\n\n')
 }
 root.onchange=e=>{
   if(e.target.dataset.seed)render()
   if(e.target.id==='cpBin')witness()
   if(e.target.closest('#cpReview'))$('#cpVerdict').textContent=''
 }
 root.onclick=e=>{
   const button=e.target.closest('button')
   if(!button)return
   const key=button.id
   if(['cpNone','cpAll','cpRandom','cpSample'].includes(key))choose(key)
   if(button.hasAttribute('data-bucket')){
     $('#cpBin').selectedIndex=+button.dataset.bucket
     witness()
     $('#cpBin').scrollIntoView({block:'center'})
     $('#cpBin').focus({preventScroll:true})
   }
   if(key==='cpCheck')$('#cpVerdict').textContent=evaluate()
   if(key==='cpExport')download(report(),'credit-selection.md')
   if(key==='cpAttach'){
     const old=state.works[8]??db.weeks[8].template,md=report()
     if(old.includes(md))return toast('本次选测报告已加入作品。')
     if(old.length+md.length+2>50000)return toast('周作品篇幅过长，请单独下载。')
     state.works[8]=old+'\n\n'+md;active();toast('已加入第 9 周作品。')
   }
 }
 choose('cpRandom')
 root.dataset.state='ready'
}
export function selectionWidget(project,env){
 const token=++serial
 requestAnimationFrame(async()=>{
   const root=document.querySelector('#creditPlan[data-token="'+token+'"]')
   if(!root)return
   try{
     const data=await read(project,env.text)
     if(root.isConnected)mount(root,project,data,env)
   }catch{
     root.dataset.state='error'
     root.innerHTML='<p role="alert">覆盖记录与归档版本不符或未能读取。已停止合并，请检查四份原始文件。</p>'
   }
 })
 return `<section id="creditPlan" data-token="${token}" data-state="loading">正在核对 19 份覆盖记录和两份对照…</section>`
}
