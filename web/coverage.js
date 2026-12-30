const outcomes=['读成功','读错误','写成功','写错误']
const bins=['无等待','1–3 拍','4–8 拍']
function cell(row){
 const {write,err,wait}=row
 if(![0,1].includes(write)||![0,1].includes(err)||!Number.isInteger(wait)||wait<0||wait>8)
   throw Error('采样超出本课的三个等待区间。')
 return (write*2+err)*3+(wait===0?0:wait<=3?1:2)
}
function countMatrix(base,more){
 const cells=Array.from({length:12},()=>({base:[],add:[]}))
 base.forEach(x=>cells[cell(x)].base.push(x))
 more.forEach(x=>cells[cell(x)].add.push(x))
 const start=cells.filter(c=>c.base.length).length
 const hit=cells.filter(c=>c.base.length||c.add.length).length
 return {cells,start,hit,extra:more.length-(hit-start),size:base.length+more.length}
}
function makeCoverage({esc,link,ic,button,db}){
 let focus=3
 function details(grid,i,preview){
   const g=grid.cells[i]
   const samples=g.base.map(r=>`<span>第 ${r.n} 笔 · 0x${esc(r.addr)} · 等待 ${r.wait} 拍</span>`)
   const extras=g.add.map(r=>`<span>${preview?'拟补':'实测'} ${esc(r.id)} · 等待 ${r.wait} 拍</span>`)
   return `<div class="binDetails" aria-live="polite"><b>${outcomes[Math.floor(i/3)]} · ${bins[i%3]}</b>
     <div>${samples.concat(extras).join('')||'没有命中。检查响应端要返回的错误标志与等待拍数。'}</div></div>`
 }
 function matrix(base,more,preview=false){
   const info=countMatrix(base,more)
   const {start,hit,cells}=info
   const fmt=v=>v===12?'100%':(v*100/12).toFixed(1)+'%'
   const title=preview?'选择后预计':'本批实测'
   return `<section class="card covMatrix runCard"><div class="titleline"><h2>交易交叉覆盖</h2>
      <small>${preview?'归档基线＋方案预演':'本次通过的仿真记录'}</small></div>
     <div class="covStats">
       <div><small>基线 · ${base.length} 笔</small><strong>${start} / 12</strong><em>${fmt(start)}</em></div>
       ${ic('ArrowRight',22)}
       <div><small>${title} · ${info.size} 笔</small><strong id="coverageTotal">${hit} / 12</strong><em>${fmt(hit)}</em></div>
     </div>
     <p class="runSub">同一笔交易同时命中方向、结果、等待区间才计入一格。大字是总次数，右上角的 +n 是已包含在内的补测次数。</p>
     <div class="heat">
       <div class="heatAxis">结果</div>${bins.map(name=>`<div class="heatAxis">${name}</div>`).join('')}
       ${outcomes.map((label,r)=>`<b>${label}</b>`+bins.map((bin,j)=>{
          const n=r*3+j,{base:b,add:a}=cells[n],sum=a.length+b.length
          const status=b.length?'base':a.length?'gain':'gap'
          return `<button class="heatCell ${status}" data-action="batchCell:${n}" aria-pressed="${n===focus}"
            aria-label="${label}，${bin}，${sum} 笔"><strong>${sum}</strong>${a.length?`<small>+${a.length}</small>`:''}</button>`
       }).join('')).join('')}
     </div>
     <div class="heatLegend"><span class="base">基线命中</span><span class="gain">${preview?'预计新增':'实测新增'}</span><span class="gap">未覆盖</span></div>
     <div id="binEvidence">${details(info,focus,preview)}</div>
     <div class="coverageTip ${hit===12?'full':''}"><b>${hit===12?info.extra?'已覆盖全部组合，可再精简':'12 个组合已齐，补测无重复':'还差 '+(12-hit)+' 个组合'}</b>
        <p>${info.extra?'新增交易中有 '+info.extra+' 笔未扩大本矩阵的覆盖范围。不同等待值仍可能有其他验证价值。':
          '仅统计这个 12 格模型。地址、并发、数据等风险需要另外检查。'}</p></div></section>`
 }
 function board(selected){
   const chosen=db.closure.filter(x=>selected.has(x.id))
   return `<div class="runGrid coverageGrid"><div id="coverageLeft">${matrix(db.baseTrace,chosen,true)}</div>
     <section class="card runCard"><div class="titleline"><h2>选择补测场景</h2>${button('batchClear','清空选择','more')}</div>
       <p class="runSub">目标是用最少的额外交易补齐空格。每个场景只产生一笔交易。外设按计划报错、桥接器正确转发就算通过。点击矩阵可查证据。</p>
       <div class="choices">${db.closure.map(c=>`<div><label>
         <input type="checkbox" data-cover="${esc(c.id)}" ${selected.has(c.id)?'checked':''}>
         <span><strong>${c.write?'写':'读'}错误 · 等待 ${c.wait} 拍</strong><small>${esc(c.id)}</small></span></label>
         ${button('batchCase:'+c.id,ic('FileText',15)+'资料','more')}</div>`).join('')}</div>
       <div id="coverageAction">${callToAction(chosen.length)}</div>
       <p class="runSub">重跑会先执行 UVM 的 34 笔基线，再逐个执行勾选的 SV 定向测试。两者复用相同的桥接 RTL 和协议检查器。</p>
       <div class="inlineLinks">${link('lesson/job-coverage','覆盖表怎么读 '+ic('ArrowUpRight',14),'more')}${link('project/uvm-bridge','桥接源码 '+ic('ArrowUpRight',14),'more')}${link('bins/bin-waits','练习设置交叉分箱 '+ic('ArrowUpRight',14),'more')}</div>
     </section></div>`
 }
 function callToAction(n){
   return `<button data-action="batchStart:closure" class="primary" ${n?'':'disabled'}>${ic('Play',16)}重跑基线和 ${n} 个补测</button>`
 }
 function report(batch){
   const [baseline,...more]=batch.jobs
   if(baseline.status!=='passed'||!baseline.trace?.length)return '<div class="card runCard">当前没有完整通过的基线，不能汇总覆盖率。</div>'
   return matrix(baseline.trace,more.filter(j=>j.status==='passed').flatMap(j=>j.trace.map(t=>({...t,id:j.id}))))
 }
 function choose(n,selected,batch){
   focus=n
   const root=document.querySelector('#coverageLeft')
   root.innerHTML=batch?report(batch):matrix(db.baseTrace,db.closure.filter(x=>selected.has(x.id)),true)
   if(!batch)document.querySelector('#coverageAction').innerHTML=callToAction(selected.size)
 }
 return {board,report,choose}
}

export { makeCoverage, countMatrix, cell }
