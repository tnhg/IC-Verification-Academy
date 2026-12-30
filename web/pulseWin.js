// Pin the displayed transcripts as well as the HDL in the source viewer.
let serial=0
const need=good=>{if(!good)throw Error('Unexpected VGA trace')}
async function verified(meta,names,text){
 const pairs=await Promise.all(names.map(async name=>{
   const {key,sha}=meta[name]
   const value=(await text(key)).replaceAll('\r','')
   const hash=new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(value)))
   need(Array.from(hash,x=>x.toString(16).padStart(2,'0')).join('')===sha)
   return [name,value]
 }))
 return Object.fromEntries(pairs)
}
function parse(raw){
 const cols=[],edges=[],rows=[]
 for(const [i,s] of raw.split('\n').entries()){
   const id=i+1, record=id+'   '+s
   if(s.startsWith('COL ')){
     const [,x,de,a,b]=s.match(/^COL x=(\d+) de=(\d) h=(\d)(\d)$/)
     need(+x===cols.length&&+de===+(x<640)&&+a===+(x<656||x>=752)&&+b===+(x<657||x>=753))
     cols.push({x:+x,de:+de,a:+a,b:+b,record})
   }else if(s.startsWith('EDGE ')){
     const [,n,en,old,now,x]=s.match(/^EDGE tick=(\d+) en=(\d) before=(\d\d) after=(\d\d) x=(\d+)$/)
     need(+n===edges.length+2619&&+en===+(n%4===3)&&(+en||old===now))
     edges.push({n:+n,en:+en,old,now,x:+x,record})
   }else if(s.startsWith('LINE ')){
     const [,y,v,diff]=s.match(/^LINE y=(\d+) vs=(\d) base=96 later=96 diffs=(\d+)$/)
     need(+y===rows.length&&+v===+(+y!==490&&+y!==491)&&+diff===2*(+y+1))
     rows.push({y:+y,v:+v,diff:+diff,record})
   }
 }
 need(cols.length===800&&edges.length===17&&rows.length===525)
 need(raw.includes('WRAP x=0 y=0 de=1 h=11 v=1\nRESULT accepted=420001 held=1260003 visible=307200 vs_low=1600 first=656 differences=1050'))
 return {cols,edges,rows}
}
const center=(x,n,w)=>Math.max(0,Math.min(n-w,x-Math.floor(w/2)))
function pulseWidget(root,files,{link,ic,esc,modal}){
 const {cols,edges,rows}=parse(files['window.log'])
 const q=s=>root.querySelector('#pw'+s)
 root.innerHTML=`<h3>同样是 96 个低电平</h3>
 <p>第一行实测。A 采用原始参数。B 的前沿消隐多一格、后沿消隐少一格。先写下两处不同的坐标，答案保留在本页。</p>
 <form id="pwGuess"><label>第一处<input id="pwG1" type="text" inputmode="numeric" maxlength="3" autocomplete="off" placeholder="0–799"></label>
 <label>第二处<input id="pwG2" type="text" inputmode="numeric" maxlength="3" autocomplete="off" placeholder="0–799"></label>
 <button type="submit" class="primary">核对预测</button><button type="button" id="pwHide">隐藏差异</button></form>
 <p id="pwVerdict" role="status"></p>
 <div class="pwButtons"><button id="pwVisible">可见区末格</button><button id="pwStart">同步开始</button><button id="pwEnd">同步结束</button><button id="pwReveal">显示差异</button></div>
 <div class="pwNav"><button id="pwPrev" aria-label="前一个像素">${ic('ChevronLeft',16)}</button>
 <output id="pwAt"></output><button id="pwNext" aria-label="后一个像素">${ic('ChevronRight',16)}</button></div>
 <input id="pwX" type="range" min="0" max="799" value="639" aria-label="选择第一行的像素位置">
 <div id="pwGraph"></div>
 <p id="pwCompare" aria-live="polite"></p>
 <details id="pwNumbers"><summary>核对原始记录与整帧计数</summary>
 <p>波形上 h 的两位依次是 A、B。de 只表示所选第一行的可见使能。下面的 y 轴控件另查每一行末尾的统计，vs 为低表示场同步有效。</p>
 <pre id="pwCol"></pre>
 <label>查整帧的行号 <output id="pwWhich"></output><input id="pwY" type="range" min="0" max="524" value="490"></label>
 <div class="pwButtons"><button id="pwLastVisible">最后可见行</button><button id="pwV">场同步起点</button><button id="pwLast">帧末</button></div>
 <p id="pwCount"></p><pre id="pwRow"></pre></details>
 <details id="pwClocks"><summary>放大第 656 格附近的 17 个时钟沿</summary>
 <p>tick 是从 0 开始的系统上升沿编号。先读取 en，再等 1 ps 读取 x 和两路同步。选取一个边沿，观察何时更新。</p>
 <div class="pwButtons"><button id="pwEnabled">允许推进</button><button id="pwFrozen">下一拍保持</button><button id="pwCatch">B 也变低</button></div>
 <label><output id="pwTick"></output><input id="pwClock" type="range" min="2619" max="2635" value="2627" aria-label="选择系统时钟沿"></label>
 <p id="pwTransition"></p><pre id="pwEdge"></pre></details>
 <div class="pwButtons"><button id="pwRtl">时序模块原件</button><button id="pwTb">XSim 检查器</button></div>
 ${link('lesson/job-first-pixel','继续核对第一格的引脚颜色 '+ic('ArrowRight',14),'inline')}`
 let shown=true
 function draw(x){
   q('X').value=x;root.dataset.x=x;root.dataset.shown=shown?'yes':'no'
   const hit=cols[x]
   q('At').textContent='x = '+x+' · '+(hit.de?'可见区':x<656?'A 前沿消隐':!hit.a?'A 同步区':'A 后沿消隐')
   q('Prev').disabled=x===0;q('Next').disabled=x===799
   const width=root.clientWidth<420?7:11,sub=cols.slice(center(x,800,width),center(x,800,width)+width)
   const rail=(key,title)=>{
     const hidden=key==='b'&&!shown
     const d=sub.map((r,j)=>`${j?'H'+10*j+' V':'M0 '}${r[key]?3:15} H${10*(j+1)}`).join(' ')
     return `<b>${title}</b><svg viewBox="0 0 ${width*10} 18" preserveAspectRatio="none" aria-hidden="true">
        ${hidden?'':`<path d="${d}" stroke="currentColor" vector-effect="non-scaling-stroke" fill="none" stroke-width="2.4"/>`}</svg>`
   }
   q('Graph').innerHTML=`<div style="--cols:${width}" class="pwTrace">
    <b>x</b>${sub.map((p,i)=>`<button type="button" data-pos="${p.x}" class="${p.x===x?'pwSelected':''}" aria-pressed="${p.x===x}" aria-label="像素 ${p.x}">${p.x}</button>`).join('')}
    ${sub.map((p,i)=>`<i class="${p.x===x?'pwSelected':''}" style="grid-column:${i+2}" aria-hidden="true"></i>`).join('')}
    ${rail('de','de')+rail('a','A')+rail('b','B')}
    </div>`
   q('Compare').textContent='de = '+hit.de+'，A = '+hit.a+(shown?'，B = '+hit.b+'。'+(hit.a===hit.b?'本格相同。':hit.a===0?'A 已经拉低，B 还没有开始。':'A 已经恢复高电平，B 仍为低。'):'。B 已隐藏，核对预测后再查看。')
   q('Col').textContent=shown?hit.record:'已隐藏两路记录'
   for(const name of ['Numbers','Clocks','Reveal','Hide'])q(name).hidden=(name==='Reveal'?shown:!shown)
 }
 function track(y){
   const r=rows[y];q('Y').value=y;root.dataset.y=y
   q('Which').textContent='y = '+y+' · '+(y<480?'含可见区':!r.v?'场同步有效':'场消隐')
   q('Count').textContent='第 '+(y+1)+' 行结束时，两路各有 96 个低电平。全帧截至本行共有 '+r.diff+' 处差异。'
   q('Row').textContent=r.record
 }
 function clock(n){
   const e=edges[n-2619];q('Clock').value=n;root.dataset.tick=n
   q('Tick').textContent='tick '+n+' · '+(n*10+5)+' ns 上升沿'
   q('Transition').textContent='沿前 en = '+e.en+'。'+(e.en?'推进到':'保持在')+' x = '+e.x+'。A 从 '+e.old[0]+' 到 '+e.now[0]+'，B 从 '+e.old[1]+' 到 '+e.now[1]+'。'
   q('Edge').textContent=e.record
 }
 for(const [id,n] of [['Visible',639],['Start',656],['End',752]])q(id).onclick=()=>draw(n)
 for(const [id,n] of [['LastVisible',479],['V',490],['Last',524]])q(id).onclick=()=>track(n)
 for(const [id,n] of [['Enabled',2627],['Frozen',2628],['Catch',2631]])q(id).onclick=()=>clock(n)
 q('Graph').onclick=e=>{const b=e.target.closest('button');if(b){draw(+b.dataset.pos);q('Graph').querySelector('[aria-pressed=true]').focus({preventScroll:true})}}
 q('Y').oninput=e=>track(+e.target.value)
 q('Clock').oninput=e=>clock(+e.target.value)
 q('X').oninput=e=>draw(+e.target.value)
 q('Prev').onclick=()=>draw(+q('X').value-1);q('Next').onclick=()=>draw(+q('X').value+1)
 q('Hide').onclick=()=>{shown=false;draw(639);q('Verdict').textContent='第二路及原始记录已隐藏。';q('G1').focus()}
 q('Reveal').onclick=()=>{shown=true;draw(+q('X').value);q('Verdict').textContent='已恢复 B 和原始记录。'}
 q('Guess').onsubmit=e=>{
   e.preventDefault()
   const pick=[q('G1').value,q('G2').value]
   if(pick.some(s=>!/^\d{1,3}$/.test(s)||+s>799)||+pick[0]>=+pick[1]){
     q('Verdict').textContent='请由小到大填写两个不同的 0 到 799 的整数。';return
   }
   const differences=cols.filter(p=>p.a!==p.b)
   const ok=pick.every((value,i)=>+value===differences[i].x)
   q('Verdict').textContent=ok?'正确。两处不同分别在 656、752。':'还不吻合。先看你填的位置，再点同步开始、同步结束核对两端。'
   shown=true;draw(+pick[0])
 }
 for(const [btn,file] of [['Rtl','vga_timing.v'],['Tb','window.sv']])q(btn).onclick=()=>modal('<h2>'+file+'</h2><pre class="pwCode">'+esc(files[file])+'</pre>')
 draw(639);track(490);clock(2627)
 const observer=new ResizeObserver(()=>{
   if(!root.isConnected){observer.disconnect();return}
   const count=root.clientWidth<420?7:11
   if(q('Graph').querySelectorAll('[data-pos]').length!==count)draw(+q('X').value)
 })
 observer.observe(root)
}
function bootWidget(root,files,{esc,modal,ic,link}){
 const names=['Icarus 12.0 · -g2005','Icarus 12.0 · -g2012','XSim 2023.2 · .v','XSim 2023.2 · -sv']
 const paths=['language.log','language.log','xsim-v.log','xsim-sv.log']
 const times=[10,40,80,120]
 const runs=paths.map((name,i)=>{
   const lines=files[name].split('\n')
   const cmd=lines.filter(s=>s.startsWith('$ iverilog ')||s.startsWith('$ xvlog '))[i===1?1:0]
   const data=lines.flatMap((line,num)=>{
     if(!line.startsWith('BOOT ns='))return []
     const [,time,x,de,col,bars,colour,rgb]=line.match(/^BOOT ns=(\d+) x=(\d+) active=(\d) col=(\w) bars=(\w\w) colour=(\w\w) rgb=(\w\w)$/)
     return [{time:+time,x,de,col,bars,colour,rgb,record:(num+1)+'   '+line}]
   })
   const values=data.slice(i===1?4:0,i===1?8:4)
   need(cmd&&values.length===4&&values.every((r,j)=>r.time===times[j]&&r.rgb===(j<2?'00':i===1&&j===2?'xx':'ff')))
   return {values,cmd}
 })
 const q=id=>root.querySelector('#bt'+id)
 root.innerHTML=`<h3>四次编译，同一个启动探针</h3>
 <p>先选观测时刻，再选一行看该次编译的原始命令。x 是像素坐标，col 是每 80 个像素划分的色带编号。active 表示时序级可见，colour 是内部组合颜色，RGB 取自顶层引脚。</p>
 <div class="pwButtons" id="btTimes">${times.map(t=>`<button data-time="${t}">${t} ns</button>`).join('')}</div>
 <div id="btRuns"></div><p id="btExplain" aria-live="polite"></p>
 <div id="btSelected"></div><pre id="btRaw"></pre><div id="btFailure" hidden><p>80 ns 已经采到首个错误值。探针记住它，等 120 ns 确认下一格后才报错。日志时间单位为 ps。</p><pre id="btError"></pre></div>
 <div class="pwButtons"><button id="btProbe">查看启动探针</button><button id="btCompare">核对 Icarus 的首格</button></div>
 ${link('lesson/sv-pulse-window','回到时序级，区分上升沿与像素推进 '+ic('ArrowRight',15),'inline')}`
 let index=1,tick=80
 function show(){
   root.dataset.t=tick;root.dataset.run=index
   const j=times.indexOf(tick)
   q('Times').querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(+b.dataset.time===tick)))
   let title=''
   if(tick===10)title='10 ns 尚未发出可见像素。第二组的像素坐标 x 为 0，色带编号 col 和组合颜色仍然未知。'
   if(tick===40)title='40 ns 时序级刚到第 0 列。引脚级仍输出黑色，不能用这一笔判定首个白色像素。'
   if(tick===80)title='80 ns 引脚对应第 0 列。四组的内部 colour 都为 FF，第二组的引脚却是 XX。'
   if(tick===120)title='120 ns 引脚对应第 1 列。各组都显示白色，不能据此排除第 0 列的问题。'
   q('Explain').textContent=title
   q('Runs').innerHTML=runs.map(({values},i)=>{
     const v=values[j]
     return `<button type="button" data-run="${i}" aria-pressed="${i===index}">
       <b>${names[i]}</b><small>x=${v.x}　col=${v.col}　active=${v.de}　colour=${v.colour.toUpperCase()}</small>
       <span class="${v.rgb==='xx'?'btUnknown':''}">RGB ${v.rgb.toUpperCase()}</span></button>`
   }).join('')
   const selected=runs[index]
   q('Selected').textContent=names[index]+' · '+paths[index]+' · 第 '+selected.values[j].record.split(' ')[0]+' 行'
   q('Failure').hidden=index!==1
   if(index===1)q('Error').textContent=files['language.log'].split('\n').map((s,i)=>[s,i+1])
     .filter(([s])=>s.startsWith('FATAL:')||s.includes('Time: 120000')).map(([s,i])=>i+'   '+s).join('\n')
   q('Raw').textContent=selected.cmd+'\n'+selected.values[j].record
 }
 q('Times').onclick=e=>{const b=e.target.closest('button');if(b){tick=+b.dataset.time;show()}}
 q('Runs').onclick=e=>{const b=e.target.closest('button');if(b){
   index=+b.dataset.run;show();q('Runs').children[index].focus({preventScroll:true})
 }}
 q('Probe').onclick=()=>modal('<h2>startup.v</h2><pre class="pwCode">'+esc(files['startup.v'])+'</pre>')
 q('Compare').onclick=()=>{tick=80;index=1;show();q('Times').scrollIntoView({block:'center'})}
 show()
}
export function pulseWin(data,boot,env){
 const instance=++serial,id=boot?'bootStudy':'pulseWin'
 requestAnimationFrame(async()=>{
   const root=document.querySelector('#'+id+'[data-id="'+instance+'"]')
   if(!root)return
   try{
     const keys=boot?['startup.v','language.log','xsim-v.log','xsim-sv.log']:['window.log','window.sv','vga_timing.v']
     const files=await verified(data,keys,env.text)
     if(!root.isConnected)return
     if(boot)bootWidget(root,files,env)
     else pulseWidget(root,files,env)
     root.dataset.state='ready'
   }catch{
     root.dataset.state='error'
     root.innerHTML='<p role="alert">无法核对 VGA 源码或测量记录，请检查本地归档。</p>'
   }
 })
 return `<section class="pwBox" id="${id}" data-id="${instance}" data-state="loading">正在核对 VGA 记录…</section>`
}
