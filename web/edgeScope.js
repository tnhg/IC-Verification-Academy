// Optional first-lesson comparison. The trace is produced by XSim and read locally.
import {validEdge} from './wave.js'

const signatures={
  sv:'3741d172e212929e0493e3ea1014ac9449d97d216e2c2ec58e0d1b9feadda8eb',
  log:'1822c2e8ae1658705a7b2803593dd43ec93794a67755be07ca0e0d9e3993265f'
}
const initial={d:'0110',pos:1}
const require=ok=>{if(!ok)throw Error('Invalid edge experiment')}
async function fetchPair(keys,text){
 const rows=new Map()
 const [source,log]=await Promise.all(['sv','log'].map(async name=>{
   const raw=(await text(keys[name])).replaceAll('\r','')
   const sha=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(raw))
   require(Array.from(new Uint8Array(sha),v=>v.toString(16).padStart(2,'0')).join('')===signatures[name])
   return raw
 }))
 let differs=0
 for(const [index,line] of log.split('\n').entries()){
   if(!line.startsWith('SAMPLE '))continue
   const fields=Object.fromEntries(line.slice(7).split(' ').map(p=>p.split('=')))
   const {bits,step,before,zero,after,d,edge_ns,read_ns}=fields
   const tick=Number(step)-1,pattern=parseInt(bits,2)
   require(validEdge({d:bits,pos:tick})&&pattern*4+tick===rows.size)
   require(d===bits[tick]&&before===(tick?bits[tick-1]:'0')&&before===zero&&d===after)
   require(+edge_ns===50*pattern+15+tick*10&&+read_ns===+edge_ns+1)
   if(zero!==after)differs++
   rows.set(bits+'-'+tick,{...fields,line,n:index+1})
 }
 require(rows.size===64&&differs===32)
 return {source,rows}
}
let serial=0
export function edgeScope(keys,saved,{text,link}){
 const n=++serial
 queueMicrotask(()=>{
   const host=document.querySelector('#edgeScope[data-id="'+n+'"]')
   if(!host)return
   const q=id=>host.querySelector('#es'+id)
   let point=validEdge(saved)?saved:initial,db=null,choice=null
   function paint(){
     if(!db||!host.isConnected)return
     const row=db.rows.get(point.d+'-'+point.pos)
     host.dataset.bits=row.bits
     host.dataset.step=row.step
     const diff=row.zero!==row.after
     q('When').textContent='D 输入 '+row.bits+' · 第 '+row.step+' 拍 · 上升沿在 '+row.edge_ns+' ns'
     q('Numbers').innerHTML=[
       ['沿上读取',row.before,row.edge_ns],['等 #0',row.zero,row.edge_ns],['等 1 ns',row.after,row.read_ns]
     ].map(([name,value,time])=>`<span>${name}<b>${value}</b><small>${time} ns</small></span>`).join('')
     q('Caption').textContent=diff?'这拍 Q 发生了变化。#0 读到的仍是旧值 '+row.zero+'，1 ns 后复查读到 '+row.after+'。':'这拍 Q 保持为 '+row.after+'。三次读数一样，单看这拍无法分辨谁读得早。'
     q('Witness').hidden=diff||row.bits==='0000'
     q('Zero').hidden=row.bits!=='0000'
     q('Raw').textContent='edge.log  第 '+row.n+' 行\n'+row.line
     q('Answer').textContent=choice===null?'':choice===0?'判断正确。在这个模块里，#0 后的进程先执行，非阻塞赋值稍后才更新 Q。':'看看中间一格的时间。#0 让进程在同一时刻稍后继续，此时 Q 还没有完成非阻塞更新。'
     host.querySelectorAll('[data-es-answer]').forEach(b=>b.setAttribute('aria-pressed',String(+b.dataset.esAnswer===choice)))
   }
   host.addEventListener('edge-input',e=>{
     if(!validEdge(e.detail))return
     point=e.detail
     paint()
   })
   host.addEventListener('click',e=>{
     const b=e.target.closest('[data-es-answer]')
     if(b){choice=+b.dataset.esAnswer;paint()}
     if(e.target.closest('#esWitness')){
       const i=Array.from(point.d).findIndex((v,j)=>v!==(j?point.d[j-1]:'0'))
       // A zero vector has no transitions. Only change the cursor, never change inputs here.
       if(i>=0)document.querySelector('[data-action="edgePick:'+i+'"]')?.click()
     }
   })
   const read=async()=>{
     if(!host.open||host.dataset.state!=='idle')return
     host.dataset.state='loading'
     try{
       db=await fetchPair(keys,text)
       if(!host.isConnected)return
       q('Code').textContent=db.source
       q('Loading').hidden=true
       q('Body').hidden=false
       paint()
       host.dataset.state='ready'
     }catch{
       host.dataset.state='error'
       q('Loading').textContent='无法核对 XSim 源码和日志。请刷新重试。上方四拍练习仍可使用。'
       q('Loading').hidden=false
       q('Body').hidden=true
     }
   }
   host.addEventListener('toggle',read)
   if(host.open)read()
 })
 return `<details id="edgeScope" data-id="${n}" data-state="idle">
  <summary>对照 XSim 实测 · 等 #0 能看到新的 Q 吗？</summary>
  <p id="esLoading" role="status">正在核对源码和归档…</p>
  <div id="esBody" hidden>
    <p>在上面的 D 行改输入，或点拍号选一拍。这里读取已运行的 16 组记录，每组开始前都用一次复位把 Q 清零。每串 D 从左往右读。</p>
    <div id="esPanel" aria-live="polite">
      <strong id="esWhen"></strong><div id="esNumbers"></div><p id="esCaption"></p>
      <button type="button" id="esWitness">跳到本组首个变化</button>
      <p id="esZero" hidden>整组都为 0。试着点 D 行第 3 格，让 Q 出现一次变化。</p>
    </div>
    <p>本例用 <code>q &lt;= d</code>，Q 在上升沿所在的仿真时刻内完成更新。1 ns 是复查间隔。遇到 Q 变化的那一拍，等 #0 后读到哪个值？</p>
    <div class="esChoices"><button data-es-answer="0">旧值</button><button data-es-answer="1">新值</button></div>
    <p id="esAnswer" role="status"></p>
    <details><summary>展开原始记录和完整测试台</summary>
      <pre id="esRaw"></pre>
      <p>before 是上升沿刚到时的读数，zero 是等 #0 的读数，after 是此处等 1 ns 的读数。后两个读数在 64 拍中有 32 拍不同。这里时钟周期为 10 ns，D 只在下降沿切换。换协议时要重新选择采样点。</p>
      <pre id="esCode"></pre>
    </details>
    ${link('lesson/nba','读懂非阻塞赋值','inline')}
  </div></details>`
}
