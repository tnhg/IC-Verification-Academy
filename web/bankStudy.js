// Measured T12 acceptance cycles, with bank loads reconstructed from stimulus.
let serial=0
const need=ok=>{if(!ok)throw Error('Bad T12 evidence')}
const names={contiguous:'连续地址',column_read:'列读，步长 32，首址 5',padded_column:'填充列，步长 33，首址 5',random:'随机抽样',hot_bank:'集中到 B0'}
const label=key=>names[key]||'步长 '+key.split('_')[1]
const modeName=['线性','异或']
const bank=(a,m)=>(a%32)^(m?Math.floor(a/32)%32:0)
async function readTable(meta,text){
 const [csv,json]=await Promise.all(['study.md','inputs.json'].map(async name=>{
    const value=(await text(meta[name].key)).replaceAll('\r','')
    const data=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(value))
    need(Array.from(new Uint8Array(data),n=>n.toString(16).padStart(2,'0')).join('')===meta[name].sha)
    return value
 }))
 const inputs=JSON.parse(json),rows=new Map()
 for(const [i,line] of csv.split('\n').entries()){
    const p=line.match(/^\| (\w+) \| (\d+) \| (\d+) \|$/)
    if(!p)continue
    const [,key,l,x]=p,cycles=[+l,+x],addr=inputs[key]
    need(addr.length===2&&!rows.has(key))
    const same=addr[0].every((a,c)=>addr[1][c]===a)
    need(same===(key!=='hot_bank'))
    const dist=addr.map((batch,m)=>{
      need(batch.length===32&&batch.every(a=>Number.isInteger(a)&&a>=0&&a<4096))
      const bins=Array.from({length:32},()=>[])
      batch.forEach((a,c)=>bins[bank(a,m)].push(c))
      need(Math.max(...bins.map(b=>b.length))===cycles[m])
      return bins
    })
    rows.set(key,{key,cycles,addr,dist,same,line,i:i+1})
 }
 need(rows.size===16&&Object.keys(inputs).length===16)
 return rows
}
function mount(root,rows,{link,ic,download}){
 const options=[...rows.keys()].map(k=>`<option value="${k}">${label(k)} · ${k}</option>`).join('')
 root.innerHTML=`<h3>哪一个分区要忙到最后？</h3>
 <p>32 个客户端同时各读一个字。这里看所有请求获准需要几拍。两种映射分开运行，响应端一直就绪。</p>
 <label>选择一批请求<select id="bsLoad">${options}</select></label>
 <div class="bsBtns"><button id="bs32">步长 32 · 首址 0</button><button id="bs33">步长 33 · 首址 0</button><button id="bs5">步长 33 · 首址 5</button><button id="bsHot">都挤在 B0</button></div>
 <p id="bsPair"></p>
 <div class="bsLegend">每根柱代表一个分区 B0 至 B31。纵轴为 0 至 32 笔，每格 8 笔。<b>带边框的橙色柱</b>标出当前客户端访问的分区。</div>
 <div class="bsTwin">${modeName.map((s,m)=>`<section><small>${s}映射 · T12 实测</small><strong id="bsCycles${m}"></strong>
  <div class="bsBars" id="bsBars${m}" role="img"></div><div class="bsAxis"><small>B0</small><small>分区编号</small><small>B31</small></div>
  <p id="bsBusiest${m}"></p></section>`).join('')}</div>
 <label>追踪客户端 <output id="bsWhich"></output><input type="range" id="bsClient" value="1" min="0" max="31" step="1"></label>
 <div id="bsPaths"></div>
 <p id="bsReason"></p>
 <details id="bsDetails"><summary>查看原始测量和推算输入</summary>
 <p>原始表格来自本地完整回归的 logs/study.md。地址和柱高根据同一版本的激励代码重建，柱高表示该分区收到几笔请求。</p>
 <pre id="bsLine"></pre><div id="bsInputs"></div></details>
 <details id="bsMix"><summary>做一次评审 · 10 批读请求该用哪种映射</summary>
 <p>只考虑步长 32 和 33，首址均为 0。把每批实测的获准拍数相加，估计不重叠执行时的开销。这里只做算术推算，不含响应、批间间隔和时钟频率差异。</p>
 <label><output id="bsRatio"></output><input id="bsN" type="range" min="0" max="10" value="6" step="1" aria-label="步长 32 的批数"></label>
 <p id="bsCost" aria-live="polite"></p>
 <button class="sub" id="bsSave">导出评审记录</button></details>
 ${link('lesson/sv-bank-map','回到四路映射实验 '+ic('ArrowRight',16),'inline')}`
 const q=s=>root.querySelector('#bs'+s)
 let selected
 function trace(){
   const c=+q('Client').value
   q('Which').textContent='C'+c
   q('Paths').innerHTML=selected.addr.map((batch,m)=>{
      const a=batch[c],b=bank(a,m)
      const set=selected.dist[m][b]
      for(const [j,col] of [...q('Bars'+m).children].entries())col.classList.toggle('bsMarked',b===j)
      const formula=(a%32)+(m?' XOR '+(Math.floor(a/32)%32):'')
      return `<div><b>${modeName[m]} · 字地址 ${a}</b><p>${formula} → B${b}，共 ${set.length} 笔</p></div>`
   }).join('')
 }
 function show(key){
    const r=rows.get(key)
    selected=r;q('Load').value=key;root.dataset.load=key
    q('Pair').textContent=r.same?'同一批字地址。柱子越高，落在该分区的请求越多。':'两边的字地址不同。激励按各自的映射挑出都落在 B0 的 32 个字，适合测极端争用。'
    for(const [m,bins] of r.dist.entries()){
       const h=r.cycles[m],b=bins.findIndex(v=>v.length===h),n=bins.filter(v=>v.length===h).length
       q('Cycles'+m).textContent=h+' 拍'
       q('Bars'+m).innerHTML=bins.map((v,i)=>`<i style="--n:${v.length}" data-load="${v.length}" title="B${i} · ${v.length} 笔"></i>`).join('')
       q('Bars'+m).setAttribute('aria-label',bins.map((v,i)=>'B'+i+' 有 '+v.length+' 笔').join('，'))
       q('Busiest'+m).textContent=(n===1?'B'+b:'B'+b+' 等 '+n+' 个分区')+(n===1?' 最忙，共 '+h+' 笔。':'并列最多，各 '+h+' 笔。')
    }
    const diff=r.cycles[0]-r.cycles[1]
    q('Reason').textContent=(!r.same?'两种极端场景各用 32 拍。无法用这组样本对比同一批地址的表现。':diff===0?'本批两种映射的获准拍数相同。':(diff>0?'异或':'线性')+'映射在本批少用 '+Math.abs(diff)+' 拍。')+
       (key==='padded_column'?'对比步长 33。起点从 0 移到 5，进位会改变参与异或的两段地址。':'')
    q('Line').textContent=r.i+'  '+r.line
    q('Inputs').innerHTML=r.addr.map((a,m)=>`<p><b>${modeName[m]} · C0 至 C31</b><br>${a.join('、')}</p>`).join('')
    trace()
 }
 function mix(){
    const n=+q('N').value,a=rows.get('stride_32'),b=rows.get('stride_33')
    const [l,x]=modeName.map((_,i)=>n*a.cycles[i]+(10-n)*b.cycles[i])
    q('Ratio').textContent='步长 32 占 '+n+' 批，步长 33 占 '+(10-n)+' 批'
    q('Cost').textContent='线性 '+l+' 拍，异或 '+x+' 拍。'+(l===x?'当前打平。':(l<x?'线性':'异或')+'少用 '+Math.abs(l-x)+' 拍。')
    q('Save').onclick=()=>download(['# 四千零九十六字暂存存储器的映射评审',
      '32 个客户端，32 个单端口分区。响应端始终就绪，按每批最后一次请求获准计时。',
      '## 当前样本',label(selected.key)+'。'+q('Pair').textContent, q('Reason').textContent,
      '## 十批开销推算','只用步长 32 和 33，首址均为 0。',q('Ratio').textContent+'。'+q('Cost').textContent,
      '各批不重叠，只加总原始获准拍数。未测混合执行、最终响应时延及实现后的时钟频率。',
      '## 实测依据','labs/banks/logs/study.md（依次是负载、线性拍数、异或拍数）',
      ...[...new Set([selected,a,b])].map(r=>'    '+r.i+'   '+r.line)].join('\n\n')+'\n','T12-映射评审.md')
 }
 q('Load').onchange=e=>show(e.target.value)
 for(const [id,key] of [['32','stride_32'],['33','stride_33'],['5','padded_column'],['Hot','hot_bank']])q(id).onclick=()=>show(key)
 q('Client').oninput=trace;q('N').oninput=mix
 show('stride_32');mix()
 root.dataset.state='ready'
}
export function bankStudy(meta,env){
 const id=++serial
 requestAnimationFrame(async()=>{
   const root=document.querySelector('#bankStudy[data-instance="'+id+'"]')
   if(!root)return
   try{const rows=await readTable(meta,env.text);if(root.isConnected)mount(root,rows,env)}
   catch{root.dataset.state='error';root.innerHTML='<p role="alert">测量表和地址无法核对，请检查 T12 归档。</p>'}
 })
 return `<section id="bankStudy" data-instance="${id}" data-state="loading">正在核对 16 组地址与实测拍数…</section>`
}
