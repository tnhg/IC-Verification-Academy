function pulseComparison(pattern,shift){
 const measured=[...pattern]
 const shifted=measured.map((_,i)=>measured[(i-shift+measured.length)%measured.length])
 const count=bits=>bits.filter(c=>c==='1').length
 const differences=measured.flatMap((v,i)=>shifted[i]!==v?[i]:[])
 return {measured,shifted,countA:count(measured),countB:count(shifted),differences}
}

function renderPWM(container,frames,duty,shift,choice,esc){
 const data=pulseComparison(frames[duty],shift)
 const first=data.differences[0]??-1
 const slots=data.measured.map((v,i)=>`<button class="slot${choice===i?(first===i?' yes':' no'):''}" data-slot="${i}" aria-label="第 ${i} 拍，实测 ${v}，移位 ${data.shifted[i]}"><b>${i}</b>${[v,data.shifted[i]].map(n=>`<span class="digit${n}">${n}</span>`).join('')}</button>`).join('')
 container.innerHTML=`<div class="titleline"><h3>高电平一样多，波形就一样吗？</h3><small>4 位计数器 · 16 拍</small></div>
   <div class="numInputs">
    <label>高电平拍数 <output>${duty}</output><input id="duty" type="range" min="0" max="15" value="${duty}" aria-label="高电平拍数"></label>
    <label>向右循环移位 <output>${shift} 拍</output><input id="delay" type="range" min="0" max="15" value="${shift}" aria-label="右移拍数"></label>
   </div>
   <div class="slotScroll" tabindex="0" aria-label="逐拍比较，可左右滑动"><div class="slotGrid"><div><b>拍号</b><span>实测</span><span>移位</span></div>${slots}</div></div>
   <small>实测行取自项目日志中的 SLOTS。移位行由浏览器生成，超出末尾的位绕回开头。拍号从 0 开始。</small>
   <div class="pulsePrompt"><b>点出第一处差异</b><button class="sub ${choice===-1?(first===-1?'yes':'no'):''}" data-slot="-1">完全相同</button></div>
   <div class="pulseNote" aria-live="polite">实测高 ${data.countA} 拍，移位后高 ${data.countB} 拍，占空比均为 ${data.countA*6.25}%。${
      choice===undefined?'两个计数相同，再看位置。':choice===first?first<0?'判断正确，两行逐拍相同。':
        `判断正确，第 ${first} 拍最早不同。全部差异在第 ${esc(data.differences.join('、'))} 拍。`:
        '继续对照上下两行，从左边第 0 拍开始。'}</div>`
}
async function setupPWM(host,key,text,esc){
 try{
   const log=await text(key)
   const frames={}
   for(const m of log.matchAll(/^FRAME width=4 duty=(\d+) .*\r?\nSLOTS ([01]{16})\r?$/gm)){
     frames[Number(m[1])]=m[2]
   }
   for(let i=0;i<16;i++){
     if(frames[i]!=='1'.repeat(i)+'0'.repeat(16-i))throw Error()
   }
   if(!host.isConnected)return
   let duty=4,shift=1
   const draw=(slot)=>{
     const before=host.querySelector('.slotScroll')?.scrollLeft??0
     renderPWM(host,frames,duty,shift,slot,esc)
     host.querySelector('.slotScroll').scrollLeft=before
   }
   draw()
   host.addEventListener('input',e=>{
     const t=e.target
     if(t.id==='duty')duty=t.valueAsNumber
     else if(t.id==='delay')shift=t.valueAsNumber
     else return
     const scratch=document.createElement('div')
     renderPWM(scratch,frames,duty,shift,undefined,esc)
     t.previousElementSibling.textContent=scratch.querySelector('#'+t.id).previousElementSibling.textContent
     for(const name of ['.slotGrid','.pulseNote','.pulsePrompt'])host.querySelector(name).replaceWith(scratch.querySelector(name))
   })
   host.addEventListener('click',e=>{
     const target=e.target.closest('[data-slot]')
     if(!target)return
     const s=Number(target.dataset.slot)
     draw(s)
     host.querySelector(`[data-slot="${s}"]`).focus({preventScroll:true})
   })
 }catch{host.textContent='没有读到完整的 16 档实测波形，请核对本地 PWM 日志。'}
}

function quantize(x){
 // Values in this exercise are small integers, far below the saturation limits.
 const legacy=Math.floor((x+128)/256)
 const fixed=Math.sign(x)*Math.floor((Math.abs(x)+128)/256)
 return {legacy,fixed:fixed||0}
}
function rounding(host){
 const samples=[-385,-384,-383,-129,-128,-127,127,128,129,383,384,385]
 host.innerHTML=`<h3>半个最低有效位怎样舍入？</h3><p class="fileHint">选择累加器里的有符号整数。量化时要去掉 8 位小数，相当于先除以 256。</p>
 <div class="row wrap">${samples.map(n=>`<button class="sub" data-wide="${n}">${n}</button>`).join('')}</div>
 <div class="quantOut" aria-live="polite"></div>
 <small>浏览器按两条公式计算。这组数字远离饱和边界，显示的都是原始整数码。</small>`
 function calculate(n){
   const {legacy,fixed}=quantize(n)
   host.querySelectorAll('[data-wide]').forEach(b=>b.setAttribute('aria-pressed',Number(b.dataset.wide)===n))
   host.querySelector('.quantOut').innerHTML=`<div class="numResult">
   <span>未舍入的数<b>${n/256}</b></span><span>统一加 128<b>${legacy}</b></span><span>中点远离零<b>${fixed}</b></span></div>
   <div class="pulseNote">${legacy===fixed?'两种结果相同。试试负数恰好落在相邻整数中间的情形。':`相差一个最低有效位。旧公式对 ${n} 加上 128，再除以 256 向下取整，结果是 ${legacy}。规格要求中点远离零，结果应为 ${fixed}。`}</div>`
 }
 host.addEventListener('click',e=>{const btn=e.target.closest('[data-wide]');if(btn)calculate(Number(btn.dataset.wide))})
 calculate(-128)
}
function numericWidget(id,projects,text,esc){
 const pwm=['pwm','pwm-phase'].includes(id)
 if(!pwm&&!['systolic','fixed-round'].includes(id))return ''
 const project=projects.find(p=>p.id===(pwm?'pwm':'systolic'))
 if(!project)return ''
 requestAnimationFrame(()=>{
   const host=document.querySelector('#numeric')
   if(host?.dataset.for===id){
     if(pwm)setupPWM(host,project.logKey,text,esc)
     else rounding(host)
   }
 })
 return `<div class="numeric" id="numeric" data-for="${id}">正在读取实验…</div>`
}

export { numericWidget, pulseComparison, quantize }
