// Read-only classroom drill pinned to raw per-test observations in research/round26/branch.
let serial=0
const files=['logs/coverage.log','vendor/apbi2s/apb_i2s/rtl/verilog/apb_i2s.v','vendor/apbi2s/apb_i2s/rtl/verilog/apb_i2s_core.v','logs/sweep.log']
const digests=[
 "734cad0cf42e8c9ae04eefd608ce95f5294ffa4b7aad2e5dbb8f7c5a5149241a",
 "64b0f84d07f9a6ffe13bd60e1390d6f5da4ed4d453fd25fa0a84ff013fd146c7",
 "ab3bb004d9eff367eaf615cfac4ef6784710d2699d1c33619faa25018dbfe491",
 "e8947ee256bb478b8171f5585ea4334f95194f8e9137fbe99a295122d104c8e0",
 "2b9226b803d2faf9a98f4ac688f432e41ceb089ff88227c9b0ea398a619c72bd"
]
const need=ok=>{if(!ok)throw Error('Unexpected coverage evidence')}
async function read(meta,project,text){
 const keys=[meta,...files.map(path=>project.files.find(f=>f.path===path).key)]
 return Promise.all(keys.map(async (key,i)=>{
  const s=(await text(key)).replaceAll('\r','')
  const bytes=new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(s)))
  need(Array.from(bytes,v=>v.toString(16).padStart(2,'0')).join('')===digests[i])
  return i?s.split('\n'):JSON.parse(s)
 }))
}
function show(root,[data,summary,top,core,sweep],{esc,link}){
 const {rows,missing,inst,acc}=data,records=[...rows,...missing]
 const names=Object.keys(inst)
 need(records.length===325&&names.length===4&&rows.length===275&&core[313].trim()===data.source)
 const config=Array.from(new Set(records.map(r=>r[0]))).sort()
 const cases=Array.from(new Set(records.map(r=>r[1]))).sort()
 need(config.length===13&&cases.length===25)
 const formatOptions=a=>a.map(s=>`<option value="${esc(s)}">${esc(s)}</option>`).join('')
 const cnt=x=>x.toLocaleString('en-US')
 const q=id=>root.querySelector('#bc'+id)
 let grouped=true
 root.innerHTML=`<h3>把第 314 行拆成四份看</h3>
 <p>左列检查取内部发送值 sd_q 的分支，右列检查取外部引脚 i2s_sd_i 的分支。这里用覆盖数据库的完整 page 字段区分四种实现。</p>
 <pre>${esc(data.source)}</pre>
 <div class="bcButtons"><button id="bcAcc">按源码合并</button><button id="bcInst">保留实例</button></div>
 <div id="bcMeter" aria-live="polite"></div>
 <div id="bcGrid"></div>
 <p>每格给出单个数据库中出现过的最大计数。有计数的库按文件数统计，包含初始化留下计数的 10 个 SKIP，不能当作通过次数。同一格有多个测试命中也只算一个覆盖点。选择实例行可查看对应配置。</p>
 <h4>核对一个测试</h4>
 <div class="bcFilter"><label>构建配置<select id="bcConfig">${formatOptions(config)}</select></label><label>测试名<select id="bcCase">${formatOptions(cases)}</select></label></div>
 <div class="bcButtons"><button data-bc="default/loopback">默认环回</button><button data-bc="rx_only/rx_formats">只接收</button>
 <button data-bc="rx_only/loopback">不适用</button><button data-bc="tx_only/tx_formats">无此点</button></div>
 <div id="bcTest" aria-live="polite"></div>
 <details><summary>对照参数、源码和覆盖报告</summary><p>第一行取自同配置的 Icarus 参数扫描。两段 RTL 和覆盖率统计另列。</p><pre id="bcLines"></pre></details>
 <h4>评审会上怎么解释未命中</h4>
 <div class="bcButtons"><button data-bc-judge="all">源码通过，所有配置都已命中</button><button data-bc-judge="seed">继续给只接收配置加随机种子</button><button data-bc-judge="scope">核对发送开关和环回使能，再限定结论</button></div>
 <div id="bcAnswer" role="status"></div>
 ${link('lesson/apbi2s-irq','回到欠载与中断的实际访问','inline')}`
 const tags=['内部环回','外部输入']
 function paint(){
  const table=grouped?[['源码位置',acc]]:Object.entries(inst)
  const hit=table.reduce((sum,[,cells])=>sum+cells.filter(c=>c[0]>0).length,0)
  q('Acc').setAttribute('aria-pressed',String(grouped))
  q('Inst').setAttribute('aria-pressed',String(!grouped))
  q('Meter').textContent=hit+' / '+(2*table.length)+' 个分支点命中 · 该行未豁免'
  root.dataset.view=grouped?'source':'instance'
  q('Grid').innerHTML=table.map(([label,cells],i)=>{
   const configs=Array.from(new Set(rows.filter(r=>r[3]===label).map(r=>r[0])))
   const heading=grouped?'<b>只保留文件、位置与分支</b>':`<button data-bc-group="${i}">${esc(label)}</button><small>${esc(configs.join(' · '))}</small>`
   return `<div class="bcGroup">${heading}<div class="bcPair">${cells.map(([v,n],j)=>`<span class="${v?'bcHit':'bcMiss'}">${tags[j]}<b>${cnt(v)}</b>${n?'有计数的库 '+n:'未命中'}</span>`).join('')}</div></div>`
  }).join('')
 }
 function detail(cfg,name){
  if(cfg)q('Config').value=cfg
  if(name)q('Case').value=name
  const a=q('Config').value,b=q('Case').value
  const r=records.find(row=>row[0]===a&&row[1]===b)
  const base='cov_'+a+'__'+b+'.dat'
  const skipped=r[2]==='SKIP'
  let info=skipped?'这次测试被列为不适用。即使初始化留下了计数，也不能把它计入通过项。':'该测试通过。通过的含义限于这个测试执行的检查。'
  if(r.length===3)info+=' 这个构建没有生成这对接收分支。没有记录和记录为零要分开。'
  else if(a.startsWith('rx_only'))info+=' TX_EN=0，控制寄存器写入时强制关闭内部环回。'
  q('Test').innerHTML=`<strong>${r[2]} · ${esc(base)}</strong>
   ${r.length===3?'<p>本库没有第 314 行对应的分支记录。</p>':`<p>${esc(r[3])}</p><div class="bcPair">${tags.map((t,j)=>`<span>${t}<b>${cnt(r[4+j])}</b>dat 第 ${r[6+j]} 行</span>`).join('')}</div>`}
   <p>${info}</p>`
  const i=sweep.findIndex(s=>{const p=s.trim().split(/\s+/);return p[0]===a&&p[1]===b})
  need(i>=0)
  q('Lines').textContent=['sweep.log L'+(i+1)+'  '+sweep[i],
   'apb_i2s.v L111  '+top[110].trim(),'apb_i2s.v L112  '+top[111].trim(),
   'apb_i2s.v L343  '+top[342].trim(),'apb_i2s.v L398  '+top[397].trim(),
   'apb_i2s_core.v L314  '+core[313].trim(),
   ...summary.map((s,n)=>/^\s*(?:waived|accumulated|per-instance)\s+/.test(s)?'coverage.log L'+(n+1)+'  '+s.trim():'').filter(Boolean)].join('\n')
  root.dataset.config=a
  root.dataset.case=b
 }
 root.addEventListener('click',e=>{
  const btn=e.target.closest('button')
  if(!btn)return
  if(btn.id==='bcAcc'||btn.id==='bcInst'){grouped=btn.id==='bcAcc';paint()}
  else if(btn.dataset.bcGroup!==undefined){
   const group=names[+btn.dataset.bcGroup]
   const row=rows.find(r=>r[3]===group&&r[1]===(group.includes('__Tz')?'rx_formats':'loopback'))
   detail(row[0],row[1])
   q('Config').scrollIntoView({block:'center'})
  }else if(btn.dataset.bc)detail(...btn.dataset.bc.split('/'))
  else if(btn.dataset.bcJudge){
   const kind=btn.dataset.bcJudge
   q('Answer').dataset.correct=String(kind==='scope')
   q('Answer').textContent={
    all:'请切到保留实例。合并视图里只要一份命中，相同位置就记作已覆盖。',
    seed:'随机化不能打开被参数固定关闭的发送器。选“只接收”，再看第 343 行。',
    scope:'可以提交限定范围的说明。两组只接收配置中，TX_USE 为 0，环回不可达。该行仍记为 6/8，若要调整分母还需单独评审，不能据此关闭其他未命中点。'
   }[kind]
  }
 })
 q('Config').onchange=()=>detail()
 q('Case').onchange=()=>detail()
 paint()
 detail('default','loopback')
}
export function branchCase(meta,project,env){
 const n=++serial
 requestAnimationFrame(async()=>{
  const root=document.querySelector('#branchCase[data-id="'+n+'"]')
  if(!root)return
  try{
   const input=await read(meta,project,env.text)
   if(!root.isConnected)return
   show(root,input,env)
   root.dataset.state='ready'
  }catch{
   root.dataset.state='error'
   root.innerHTML='<p role="alert">覆盖表、运行日志或 RTL 不一致，请检查原始文件。</p>'
  }
 })
 return `<section id="branchCase" data-id="${n}" data-state="loading">正在核对第 314 行的覆盖点…</section>`
}
