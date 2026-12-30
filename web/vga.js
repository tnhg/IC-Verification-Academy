let serial=0
const hashes=[
  'b33fa5445abff203bd44001e606eef3f54f462b3ddfcf8bdc36242159b48ca12',
  '8076f98a73769b968a2e7c7db0098524d4837b5b582e9a3f0452ee6d5b2e8e0d',
  'ff20cbe78c0ca6092ff7645ea78943950b5cb2352dbb7a6686d0bfa5cfa7c30b',
  'd3210923e1cec327c839469bc633fc8d4037fb1a81a6a8eb3227b8b24643dfe1'
]
const names=['彩条','渐变','网格','棋盘格','边框与十字','纯白','纯黑','三色分区']
const hex=value=>value.toString(16).padStart(2,'0').toUpperCase()
const rgb=p=>[Math.floor((p>>5)*255/7),Math.floor(((p>>2)&7)*255/7),(p&3)*85]
const palette=Array.from({length:256},(_,i)=>[...rgb(i),255])
function check(ok){if(!ok)throw new Error('vga evidence')}
async function read(raw,i){
  const body=raw.replaceAll('\r\n','\n')
  const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(body))
  check([...new Uint8Array(digest)].map(x=>hex(x)).join('').toLowerCase()===hashes[i])
  return body
}

function decode(body,log,fault){
  const data=JSON.parse(body)
  check(data.width===640&&data.height===480&&data.frames.length===8&&data.mode===(fault?'fault':'normal'))
  const rows=data.rows.map(s=>{
    check(/^[0-9a-f]{1280}$/.test(s))
    return Uint8Array.from(s.match(/../g),p=>parseInt(p,16))
  })
  const frames=data.frames.map((f,i)=>{
    check(f.pattern===i&&f.rows.length===480&&log.includes('sha256='+f.sha256+'\n'))
    return {...f,rows:f.rows.map(n=>rows[n])}
  })
  const trace=[],lines=log.split('\n')
  lines.forEach((line,n)=>{
    if(!line.startsWith('TRACE '))return
    const r=Object.fromEntries(line.split(' ').slice(1).map(kv=>kv.split('=')))
    const stop=fault&&trace.length===4
    check(+r.tick===trace.length&&+r.ns===80+(+r.frame*420000+ +r.y*800+ +r.x)*40&&(r.rgb!==r.expected)===stop)
    r.excerpt=lines.slice(n,n+(stop?4:1)).map((l,i)=>(n+i+1)+'   '+l).join('\n')
    trace.push(r)
  })
  check(trace.length===(fault?5:28))
  return {frames,trace}
}

function drawImage(canvas,frame){
  const ctx=canvas.getContext('2d'),image=ctx.createImageData(640,480)
  let pos=0
  for(const row of frame.rows){
    for(const p of row){
      image.data.set(palette[p],pos)
      pos+=4
    }
  }
  check(pos===640*480*4)
  ctx.putImageData(image,0,0)
}

function gallery(root,sets,get,esc){
  let k=0,x=3,y=240
  const current=()=>sets.map(s=>s.frames[k])
  function inspect(){
    const frames=current(),[a,b]=frames.map(f=>f.rows[y][x])
    get('X').value=x
    get('Y').value=y
    get('Frames').style.setProperty('--vg-x',((x+.5)/6.4)+'%')
    get('Frames').style.setProperty('--vg-y',((y+.5)/4.8)+'%')
    for(const [key,p] of [['Good',a],['Bad',b]]){
      get(key+'Hex').textContent=hex(p)
      get(key+'Swatch').style.background=`rgb(${rgb(p).join(',')})`
    }
    get('Compare').dataset.different=String(a!==b)
    get('Compare').textContent=`(${x}, ${y}) · ${a===b?'两幅同色':'两幅不同'} · 正常 ${hex(a)}，注错 ${hex(b)}`
    root.dataset.x=String(x)
    root.dataset.y=String(y)
  }
  function first(){
    const [,f]=current()
    x=f.first[0]
    y=f.first[1]
    inspect()
  }
  function render(){
    const [a,b]=current()
    drawImage(get('Good'),a)
    drawImage(get('Bad'),b)
    root.dataset.pattern=String(k)
    get('Pattern').value=k
    get('Count').textContent=`第 ${k} 幅 · ${b.differences.toLocaleString('en-US')} 个像素不同 · 首处 (${b.first[0]}, ${b.first[1]})`
    get('Transition').innerHTML=`帧中途把开关从 <b>${esc(names[k])}</b> 切到 <b>${esc(names[(k+1)%8])}</b>。${k===4?'中心横线恰好也是白色，下一行才看得出撕裂。':'本帧应保持原图，注错图的下半部分提前切换。'}`
    get('FrameInfo').textContent=[a,b].map((f,i)=>(i?'注错':'正常')+` pattern_${k}.ppm\nSHA-256 ${f.sha256}`).join('\n\n')
    first()
  }
  for(const id of ['Good','Bad']){
    const canvas=get(id)
    canvas.addEventListener('click',e=>{
      const r=canvas.getBoundingClientRect()
      x=Math.max(0,Math.min(639,Math.floor(640*(e.clientX-r.left)/r.width)))
      y=Math.max(0,Math.min(479,Math.floor(480*(e.clientY-r.top)/r.height)))
      inspect()
    })
  }
  get('Pattern').onchange=e=>{k=+e.target.value;render()}
  get('First').onclick=first
  get('Locate').onsubmit=e=>{
    e.preventDefault()
    if(!get('Locate').checkValidity())return
    x=get('X').valueAsNumber
    y=get('Y').valueAsNumber
    inspect()
  }
  render()
}

function note(r,stop){
  const t=+r.tick
  if(stop)return '首处偏差。x=80 应从白色切到黄色 FC，实测仍是白色 FF。开关值 5 在可见区提前生效了。'
  if(t<=1)return '帧 0 是彩条。前 80 列为白色，从 x=80 起才是黄色。'
  if(t===2)return '读完这个像素后，将开关从 0 改到 5，要求下一帧显示纯白。'
  if(t===3)return '开关已经是 5，但这一列本来就是白色。只看 FF 无法判定图案有无提前切换。'
  if(t<=5)return '正常保持彩条，黄色 FC 如期出现。对比注错记录，看提前切到纯白会怎样。'
  if(t<=10)return '该位置在行消隐区，引脚输出黑色。这里的黑色与图案选择无关。'
  if(t===11)return '新一行仍是彩条。即使开关已经改变，开头仍应为白色。'
  if(t===12)return '第 0 帧最后一个可见像素。这是彩条末端的黑色，仍属于可见区。'
  if(t<=14)return '场消隐已经开始，彩色引脚为零。场同步尚未拉低，图案寄存器暂不更新。'
  if(t<=16)return '低电平场同步窗口内，图案寄存器可以接收同步后的开关值 5。画面仍处于消隐。'
  if(t===17)return '场同步窗口已结束。采完这一点才把开关改为 3，新值要等下一次场同步。'
  if(t===18)return '开关已经是 3，但本次窗口里锁存的是 5，马上出现的第 1 帧仍会是白色。'
  if(t<=21)return '第 1 帧显示纯白，说明上一个窗口内的开关值生效。现在开关虽为 3，还没有到下一次更新窗口。'
  if(t===22)return '当前 x=640 进入行消隐，白色被替换为黑色。'
  if(t<=24)return '第 1 帧的场同步窗口接收了开关值 3。等待下一帧可见区。'
  return '第 2 帧显示棋盘格。前 32 列黑色，从 x=32 起变白，符合图案 3。'
}

function mount(root,sets,{esc,ic}){
  root.innerHTML=`<h3>实测画面 · 哪一列先变色</h3>
    <p>原测试台每帧中途换一次开关。左右两图都取自仿真写出的 PPM，像素坐标从 0 开始。点图或输入坐标即可取色。</p>
    <div class="vgLine">
      <label>图案 <select id="vgaPattern">${names.map((name,i)=>`<option value="${i}">${i} · ${esc(name)}</option>`).join('')}</select></label>
      <button id="vgaFirst">画面首处差异</button>
    </div>
    <div id="vgaFrames">${['Good','Bad'].map((id,i)=>`<figure>
      <figcaption>${i?'注错':'正常'} <span><i id="vga${id}Swatch"></i><b id="vga${id}Hex"></b></span></figcaption>
      <div><canvas id="vga${id}" width="640" height="480" aria-label="${i?'注错':'正常'}实测画面，亦可在下方输入像素坐标"></canvas><i aria-hidden="true"></i></div>
    </figure>`).join('')}</div>
    <div id="vgaCount"></div>
    <form class="vgLine" id="vgaLocate">
      <label>列 x <input id="vgaX" required type="number" min="0" max="639" step="1"></label>
      <label>行 y <input id="vgaY" required type="number" min="0" max="479" step="1"></label>
      <button type="submit" id="vgaPick">取色</button>
    </form>
    <div id="vgaCompare" role="status"></div>
    <p id="vgaTransition"></p>
    <details id="vgaProvenance"><summary>这幅图从哪里来</summary>
      <p>每幅图有 640 × 480 个像素。RGB332 用 3 位红、3 位绿、2 位蓝表示颜色，FF 是白，FC 是黄，00 是黑。原测试台在 y=240 的首列采样后改变开关，原图案应持续到整帧结束。下面是两份实测 PPM 文件的摘要。</p>
      <pre id="vgaFrameInfo"></pre>
    </details>
    <h3>独立引脚短测 · 开关何时生效</h3>
    <p>另一组激励在第 0 帧的x=78 采样后改成纯白。只列出选取的停点，停点之间未必相差一个像素。看 ns 和坐标判断位置。</p>
    <div class="vgLine">
      <div><button id="vgaNormal">正常</button><button id="vgaFault">注错</button></div>
      <div><button id="vgaDiff">短测首错</button><button id="vgaWhite">纯白帧</button><button id="vgaGrid">棋盘帧</button></div>
    </div>
    <div class="vgLine vgNav">
      <button id="vgaPrev" aria-label="上个停点">${ic('ChevronLeft',16)}</button>
      <strong id="vgaNow" aria-live="polite"></strong>
      <button id="vgaNext" aria-label="下个停点">${ic('ChevronRight',16)}</button>
    </div>
    <input type="range" id="vgaRange" min="0" step="1" aria-label="独立探针停点">
    <div id="vgaPins"></div>
    <div id="vgaWindow"></div>
    <p id="vgaExplain"></p>
    <p id="vgaHalt" hidden>独立探针已在 3280 ns 停止，没有后续注错停点。上面的八幅完整图来自另一场仿真。</p>
    <details id="vgaEvidence"><summary>查看该停点原始日志</summary>
      <p>sw 是外部开关，hs 和 vs 是同步引脚，active 是根据采样时刻计算的可见位置标志。rgb 和 expected 均按十六进制显示。</p>
      <pre id="vgaRaw"></pre>
    </details>`
  const get=k=>root.querySelector('#vga'+k)
  gallery(root,sets,get,esc)
  let t=0,bug=false
  function render(){
    const trace=sets[+bug].trace,last=trace.length-1
    t=Math.max(0,Math.min(t,last))
    const r=trace[t],stop=r.rgb!==r.expected
    root.dataset.tick=String(t)
    root.dataset.mode=bug?'fault':'normal'
    get('Normal').setAttribute('aria-pressed',String(!bug))
    get('Fault').setAttribute('aria-pressed',String(bug))
    get('Prev').disabled=t===0
    get('Next').disabled=t===last
    get('Range').max=last
    get('Range').value=t
    get('Now').textContent=`停点 ${t} / ${last} · ${r.ns} ns`
    get('Pins').innerHTML=[['帧',r.frame],['x, y',r.x+', '+r.y],['开关',r.sw],['期望',r.expected],['实测',r.rgb]]
      .map(([name,v],i)=>`<div class="${i===4&&stop?'vgBad':''}">${name}<b>${esc(v.toUpperCase())}</b></div>`).join('')
    get('Window').textContent=`${+r.active?'可见区':'消隐区'} · 行同步 hs=${r.hs} · 场同步 vs=${r.vs}`
    get('Explain').className=stop?'vgBad':''
    get('Explain').textContent=note(r,stop)
    get('Halt').hidden=!stop
    get('Raw').textContent=r.excerpt
  }
  const stops={Diff:[true,4],White:[false,19],Grid:[false,25]}
  root.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b||b.disabled)return
    const key=b.id.slice(3)
    if(key==='Normal'||key==='Fault')bug=key==='Fault'
    else if(key==='Prev'||key==='Next')t+=key==='Next'?1:-1
    else if(Object.hasOwn(stops,key)){bug=stops[key][0];t=stops[key][1]}
    else return
    render()
  })
  get('Range').oninput=e=>{t=+e.target.value;render()}
  render()
  root.dataset.state='ready'
}

export function vgaWidget(project,{text,esc,ic}){
  if(project?.id!=='vga')return ''
  const id=++serial
  requestAnimationFrame(async()=>{
    const root=document.querySelector(`#vgaLab[data-instance="${id}"]`)
    if(!root)return
    try{
      const keys=[project.logKey,...['vga.fault.log','vga.frames.json','vga.fault.frames.json'].map(name=>{
        const files=project.files.filter(f=>f.path==='logs/'+name)
        check(files.length===1)
        return files[0].key
      })]
      check(keys.every(Boolean)&&new Set(keys).size===4)
      const [normal,mutant,good,bad]=await Promise.all(keys.map(async(k,i)=>read(await text(k),i)))
      const sets=[decode(good,normal,false),decode(bad,mutant,true)]
      if(root.isConnected)mount(root,sets,{ic,esc})
    }catch{
      root.dataset.state='error'
      root.innerHTML='<p role="alert">无法核对 VGA 实测画面和引脚日志。请检查两组记录是否完整。</p>'
    }
  })
  return `<section id="vgaLab" data-state="loading" data-instance="${id}" aria-label="VGA 画面与引脚回放">正在核对两组画面与独立探针记录…</section>`
}
