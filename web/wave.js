const presets=[
 ['满时读写','111110101010','000011011111'],
 ['空时读写','101100000100','111011110001'],
 ['连续传输','111111110000','000111111110'],
 ['覆盖空洞','111111100000','000000100000']
]
let a=presets[0][1],b=presets[0][2],tick=4,scenario=0
let d='0110',pos=1,sim=null,busy=false,error=''
const flip=(s,n)=>s.slice(0,n)+(s[n]==='1'?'0':'1')+s.slice(n+1)
const btn=(act,text,cls='',desc='')=>'<button class="'+cls+'" data-action="'+act+'" '+(desc?'aria-label="'+desc+'"':'')+'>'+text+'</button>'
function timing(name,values,sel,action,color){
 const width=values.length===12?70:120, h=46
 let path=''
 for(let [i,v] of [...values].entries()){
   const y=v==='1'?9:h-9
   path+=(i?'L':'M')+(width*i)+' '+y+'H'+(width*i+width)
 }
 if(name==='CLK') path=[...values].map((_,i)=>'M'+i*width+' 37h'+width/2+'V9h'+width/2+'V37').join('')
 if(name==='Q') path='M0 37'+[...values].map(v=>'h'+width/2+'V'+(v==='1'?9:37)+'h'+width/2).join('')
 return '<div class="sig" style="--n:'+values.length+';--sig:'+color+'"><b>'+name+'</b><div class="trace"><svg viewBox="0 0 '+values.length*width+' 46" preserveAspectRatio="none"><path d="'+path+'" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linejoin="round" vector-effect="non-scaling-stroke"/></svg>'+[...values].map((v,i)=>btn(action+':'+i,action.includes('Flip')?v:'',i===sel?'sel':'',name+' 第'+(i+1)+'拍 '+(name==='CLK'?'定位':v))).join('')+'</div></div>'
}
function line(label,values,sel,act){
 return '<div class="sig" style="--n:'+values.length+'"><b>'+label+'</b><div class="trace linevalues">'+values.map((v,i)=>btn(act+':'+i,v,i===sel?'sel':'',label+' 第'+(i+1)+'拍 '+v)).join('')+'</div></div>'
}
function stepper(prefix,ic,t,limit){
 return '<div class="stepper">'+btn(prefix+'Back',ic('ChevronLeft',16),'icon','上一拍')+'<span>第 '+(t+1)+' / '+limit+' 拍</span>'+btn(prefix+'Next',ic('ChevronRight',16),'icon','下一拍')+'</div>'
}
export function validEdge(value){
 return typeof value?.d==='string'&&/^[01]{4}$/.test(value.d)&&Number.isInteger(value.pos)&&value.pos>=0&&value.pos<4
}
export function edgeWidget(ic,initialize=false,saved=null){
 if(initialize){
   const snapshot=validEdge(saved)?saved:{d:'0110',pos:1}
   d=snapshot.d
   pos=snapshot.pos
 }
 const old='0'+d.slice(0,3)
 const changed=d==='0100'
 const tip=changed?'已改对。第 2 拍沿后 Q 为 1，第 3 拍沿前仍是 1，采到 0 才更新。':
   d==='0110'?'试着点 D 行的第 3 格，把 1 变成 0。':'还改了其他位置。点「还原」，只切换第 3 拍的 D，才能单独观察这一次变化。'
 return '<div id="edge"><div class="titleline"><b>点击 D 切换电平</b>'+btn('edgeReset',ic('RotateCcw',15)+'还原','more')+stepper('edge',ic,pos,4)+'</div><div class="scope">'+
 line('拍号',[1,2,3,4],pos,'edgePick')+timing('CLK',d,pos,'edgePick','#94a8c5')+
 timing('D',d,pos,'edgeFlip','#88a2ff')+timing('Q',d,pos,'edgePick','#5be5bd')+
 line('沿前 Q',[...old],pos,'edgePick')+line('沿后 Q',[...d],pos,'edgePick')+'</div><p>第 '+(pos+1)+' 拍上升沿前 Q = '+old[pos]+'。采到 D = '+d[pos]+'，Q '+(old[pos]===d[pos]?'保持为 ':'更新为 ')+d[pos]+'，直到下一个上升沿。</p><div class="fcNudge '+(changed?'done':'')+'" role="status">'+tip+'</div></div>'
}
function reference(){
 let queue=[],out=0
 return [...a].map((v,i)=>{
   const before=queue.length,push=v==='1'&&before<4,pop=b[i]==='1'&&before>0
   if(pop)out=queue.shift()
   if(push)queue.push(i+1)
   return {out,used:queue.length,before,push,pop,data:queue.slice()}
 })
}
function coverage(rows){
 const bins=[0,0,0,0]
 rows.forEach((r,i)=>bins[Number(r.before===4)*2+Number(a[i])]++)
 const hits=bins.filter(Boolean).length
 return '<section class="card article rules coverage"><div class="titleline"><h2>交叉覆盖 · 满标志 × 写请求</h2><b>'+hits+'/4 · '+hits*25+'%</b></div><p>每个上升沿统计一次。每格按沿前是否已满、当前是否请求写入分类。命中只代表看到了该场景。</p>'+
 '<div class="bins">'+bins.map((n,i)=>'<div class="'+(n?'hit':'miss')+'"><span>'+['未满 · 未写','未满 · 请求写','已满 · 未写','已满 · 请求写'][i]+'</span><b>'+n+' 次</b></div>').join('')+'</div>'+
 '<a class="inline" href="#/lesson/coverage">如何分析覆盖空洞 →</a></section>'
}
function status(available){
 if(error)return '<div class="feedback bad"><p id="waveError"></p></div>'
 if(!available)return '<small>当前使用浏览器参考模型。改一拍 WR 或 RD，检查 USED 和 DOUT 的变化。</small>'
 if(!sim)return '<small>当前为浏览器参考模型，点击仿真可核对真实 RTL。</small>'
 const ref=reference()
 const bad=sim.rows.find(([i,u,o])=>ref[i-1].out!==o||ref[i-1].used!==u)
 return '<div class="feedback '+(bad?'bad':'right')+'"><b>'+(bad?'第 '+bad[0]+' 拍不一致':'XSim 已完成 · 12 拍占用量与读出值全部一致')+'</b>'+btn('waveLog','查看仿真日志','more')+'</div>'
}
export function wavePage(ic,available){
 const rows=reference(),curr=rows[tick]
 const prompt=['试着把第 5 拍的 RD 改成 0，再预测第 6 拍会读出哪个数。','观察第 1 拍。空时同时请求读写，为何读出值仍是 0？试着撤销第 2 拍的读请求。','比较第 4、5 拍。占用量保持不变，为什么读出的值一直在变？','第 7 拍开始时已满。将这一拍的 WR 改为 0，观察下方四个覆盖组合的变化。'][scenario]
 return '<div class="heading"><h1>FIFO 波形实验室</h1><p>点选写请求 WR 和读请求 RD，预测队列变化，'+(available?'再用本地 XSim 核对 12 拍。':'用浏览器参考模型逐拍检查。')+'</p></div><section class="card labwave">'+
 '<div class="titleline"><div class="tabs">'+presets.map(([name],i)=>btn('wavePreset:'+i,name,i===scenario?'active':'')).join('')+'</div>'+btn('waveReset',ic('RotateCcw',16)+'还原','more')+'</div>'+
 '<div class="waveScroll"><div class="scope">'+line('拍号',rows.map((_,i)=>i+1),tick,'wavePick')+timing('CLK',a,tick,'wavePick','#92a9c7')+timing('WR',a,tick,'waveFlipA','#5be5bd')+timing('RD',b,tick,'waveFlipB','#9eaaff')+
 line('USED',rows.map(r=>r.used),tick,'wavePick')+line('DOUT',rows.map(r=>r.out),tick,'wavePick')+(sim?line('RTL 量',sim.rows.map(r=>r[1]),tick,'wavePick')+line('RTL 值',sim.rows.map(r=>r[2]),tick,'wavePick'):'')+'</div></div>'+
 '<div class="titleline wavebar">'+stepper('wave',ic,tick,12)+btn('waveCode',ic('FileCode',16)+'查看 RTL','more')+'</div>'+
 '<div class="queue"><div><b>本拍结束后的队列</b><div class="slots">'+[0,1,2,3].map(i=>'<div class="'+(i<curr.used?'filled':'')+'">'+(curr.data[i]||'–')+'</div>').join('')+'</div><small>左侧先读出 · 容量 4</small></div><div><h3>第 '+(tick+1)+' 拍 · 占用量从 '+curr.before+' 变为 '+curr.used+'</h3><p>'+(curr.push?'写入数据 '+(tick+1):a[tick]==='1'?'队列已满，拒绝写入':'没有写请求')+'。'+(curr.pop?'读出队头 '+curr.out:b[tick]==='1'?'队列为空，拒绝读取':'没有读请求')+'。</p></div></div>'+
 '<div class="runbar"><button data-action="waveRun" class="primary" '+(!available||busy?'disabled':'')+'>'+ic('Play',16)+(busy?'正在仿真…':available?'运行 XSim 仿真':'未检测到 XSim')+'</button>'+status(available)+'</div>'+
 '</section>'+coverage(rows)+'<section class="card article rules"><h2>本实验的规则</h2><p>初始队列为空。第 n 拍写入的数据就是 n。每拍用上升沿前的占用量判断是否接受请求，满时拒写，空时拒读。USED 是这拍更新后的占用量，DOUT 在成功读取时更新，否则保持上一次的值，初值为 0。</p><p>'+prompt+'点击任意拍号能查看队列。</p><a href="#/lesson/fifo" class="inline">回到 FIFO 基础课 →</a></section>'
}
export async function waveAction(k,s,ic,available,text,esc,modal){
 const i=Number(s),step=k.endsWith('Next')?1:k.endsWith('Back')?-1:0
 if(k.startsWith('edge')){
   if(k==='edgeFlip')d=flip(d,i)
   pos=step?Math.min(3,Math.max(0,pos+step)):i
   document.querySelector('#edge').outerHTML=edgeWidget(ic,k==='edgeReset')
   return {d,pos}
 }
 const refresh=()=>{
  if(document.querySelector('.labwave')){
    const old=document.querySelector('.waveScroll').scrollLeft
    document.querySelector('main').innerHTML=wavePage(ic,available)
    const scroll=document.querySelector('.waveScroll')
    scroll.scrollLeft=old
    const label=scroll.querySelector('.sig>b').getBoundingClientRect()
    const cell=scroll.querySelector('.sel').getBoundingClientRect()
    const right=scroll.getBoundingClientRect().right
    if(cell.right>right)scroll.scrollLeft+=cell.right-right+2
    if(cell.left<label.right)scroll.scrollLeft-=label.right-cell.left+2
    if(error)document.querySelector('#waveError').textContent=error
  }
 }
 if(k==='waveCode'){modal('<h2>实验源码 · wave.sv</h2><pre class="log">'+esc(await text('wave'))+'</pre>',true);return}
 if(k==='waveLog'&&sim){modal('<h2>本次 XSim 仿真</h2><p>TRACE 各列依次为拍号、占用量、读出值。</p><pre class="log">'+esc(sim.log)+'</pre>',true);return}
 if(k==='wavePick')tick=i
 if(step)tick=Math.min(11,Math.max(0,tick+step))
 if(k.startsWith('waveFlip')||k==='wavePreset'||k==='waveReset'){
   if(busy)return
   sim=null;error=''
   if(k==='waveFlipA'){a=flip(a,i);tick=i}
   else if(k==='waveFlipB'){b=flip(b,i);tick=i}
   else {
     if(k==='wavePreset')scenario=i
     a=presets[scenario][1];b=presets[scenario][2];tick=scenario===1?0:scenario===3?6:4
   }
 }
 if(k==='waveRun'&&!busy){
   busy=true;sim=null;error='';refresh()
   try{
     const r=await fetch('/api/wave',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({write:a,read:b})})
     const data=await r.json()
     if(!r.ok)throw Error(data.error)
     sim=data
   }catch(e){error=e.message}
   finally{busy=false}
 }
 refresh()
}
