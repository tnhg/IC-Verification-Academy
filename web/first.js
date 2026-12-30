import {trafficRecords} from './traffic.js'

const headings=['预测灯色','定位首错','组合检查','保存证据']
const title=['原版','东西提前绿','南北仍是黄','两边同时绿']
const rules=['两路不能同时亮绿灯','南北必须是红灯','东西必须是红灯']
const lamps={'001':'绿','010':'黄','100':'红'}
const bit=(mask,n)=>!!(mask&(1<<n))
const ruleCode=n=>n.toString(2).padStart(3,'0')
const keys=['100','010','001']
const nsLabel=['南北','东西']
let token=0

function check(t){if(!t)throw new Error('Invalid evidence for first check')}

// Only restore known choices. A solved worksheet cannot grant credit for a simulator run.
export function firstDraft(p,commit){
  const d={commit,stage:0,ns:'',ew:'',obs:0,mask:1,solved:0,note:''}
  if(p?.commit!==commit)return d
  if(keys.includes(p.ns))d.ns=p.ns
  if(keys.includes(p.ew))d.ew=p.ew
  if(Number.isInteger(p.obs)&&p.obs>=1&&p.obs<=7)d.obs=p.obs
  if(Number.isInteger(p.mask)&&p.mask>=0&&p.mask<8)d.mask=p.mask
  if([6,7].includes(p.solved))d.solved=p.solved
  if(typeof p.note==='string')d.note=p.note.slice(0,800)
  if(Number.isInteger(p.stage)&&p.stage>=1&&d.ns==='100'&&d.ew==='100'){
    d.stage=1
    if(p.stage>=2&&d.obs===7)d.stage=p.stage===3&&d.solved?3:2
  }
  return d
}

export function firstNext(p,state){
  const ran=state.ran.traffic===p.commit,quiz=state.done.traffic
  return ran&&quiz?['project/traffic/replay','回看第 7 步']:quiz?['project/traffic/run','仅差本机重跑']:
   ['project/traffic/quiz',ran?'仅差随堂自测':'去做项目自测']
}

async function read(project,text){
  const key=project.files.find(f=>f.path==='logs/first_check.log')?.key
  check(key)
  const [[original,fault],raw]=await Promise.all([trafficRecords(project,text),text(key)])
  const lines=raw.replace(/\r\n/g,'\n').trimEnd().split('\n')
  check(lines.length===72&&lines[0]===project.commit)
  const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(lines.join('\n')+'\n'))
  check([...new Uint8Array(hash)].map(n=>n.toString(16).padStart(2,'0')).join('')==='cf20714c6af83e80b0f02343584765566b25376f5396e5de6f3e69473453ac18')
  const cases=['original','early','late','both'].map((id,k)=>{
    const base=4+17*k
    check(lines[base].startsWith('CASE '+id+' RTL_SHA256 '))
    for(let j=0;j<7;j++){
      const actual=(k===1?fault:original)[j]
      const pins=j===6&&k===2?'010/100':j===6&&k===3?'001/001':actual.got
      check(lines[base+1+j]==='LIGHT step='+(j+1)+' ns='+actual.ns+' got='+pins)
    }
    const pair=lines[base+7].split('got=')[1]
    const checks=Array.from({length:8},(_,i)=>{
      const n=base+8+i
      const row=lines[n].match(/^CHECK rules=([01]{3}) alarm=([01])$/)
      check(row&&row[1]===ruleCode(i))
      return {alarm:row[2]==='1',raw:lines[n],line:n+1}
    })
    return {name:title[k],pair,checks}
  })
  check(fault.findIndex((f,i)=>f.got!==original[i].got)===6)
  return {original,fault,cases}
}

function bulb(k){
  return `<span class="fcBulb" data-light="${k}">${lamps[k]||'？'}</span>`
}

// The intersection is an illustration. Values and evidence come exclusively from the logs.
function intersection(north,east){
  const strip=(x,y,code)=>`<g transform="translate(${x} ${y})">
    <rect width="88" height="34" rx="10" fill="#111c32" stroke="#52617a" stroke-width="1.4"/>
    ${keys.map((k,i)=>`<circle cx="${18+i*26}" cy="17" r="9" fill="${code===k?['#ff6a63','#ffc04a','#40dc9e'][i]:'#384762'}"/>`).join('')}
    </g>`
  return `<svg class="fcJunction" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 336 192" aria-hidden="true">
    <rect width="336" height="192" fill="#d7e5fa"/>
    <path d="M128 0h80v56h128v80H208v56h-80v-56H0V56h128z" fill="#56667e"/>
    <path d="M168 0v51m0 90v51M0 96h123m90 0h123" stroke="#ffda83" stroke-width="2" stroke-dasharray="9 6"/>
    <g stroke="#dde8f7" stroke-width="4">${Array.from({length:9},(_,i)=>`<path d="M${136+i*8} 45v9m0 84v9M117 ${64+i*8}h9m84 0h9"/>`).join('')}</g>
    <g fill="#3d5e93" font-size="14" font-weight="600"><text x="18" y="34">南北 NS</text><text x="254" y="169">东西 EW</text></g>
    ${strip(18,61,north)}${strip(230,98,east)}
    <g fill="#f2f6ff"><path d="M146 150h5v22h-5zM141 157l7-10 8 10zm44-115h-5V20h5zM190 34l-7 10-8-10zM80 115h27v5H80zm20-5 11 7-11 8zM252 77h-25v-5h25zm-19 5-11-7 11-8z"/></g>
    ${[[26,162],[54,172],[284,26],[306,35]].map(([x,y])=>`<circle cx="${x}" cy="${y}" r="12" fill="#85bea8"/><circle cx="${x-2}" cy="${y-3}" r="9" fill="#ace2c3"/>`).join('')}
    </svg>`
}
const colorTag=k=>`${bulb(k)}<code>${k||'---'}</code>`
const sampleRow=(label,cells)=>`<div class="fcLine"><b>${label}</b>${cells.map(value=>`<span>${value}</span>`).join('')}</div>`
function lampPicker(field,i,d){
  return `<div class="fcPicker" role="group" aria-label="${nsLabel[i]}灯色"><b>${nsLabel[i]}</b>
   ${keys.map(k=>`<button type="button" aria-pressed="${d[field]===k}" data-fc="${field}" data-value="${k}">${colorTag(k)}</button>`).join('')}</div>`
}
function forecast(data,d){
  const rows=data.original.slice(0,6)
  return `<h2>换方向前，该亮什么灯？</h2>
   <p>南北先亮 4 步绿灯，再亮 2 步黄灯。换方向前，两边要留 1 步全红。第 1 步是复位刚解除的读数，之后每个时钟上升沿过后再读一次。</p>
   <div class="fcSheet">
     ${sampleRow('步骤',[1,2,3,4,5,6,'?'])}
     ${sampleRow('南北',[...rows.map(r=>bulb(r.north)),bulb(d.ns)])}
     ${sampleRow('东西',[...rows.map(r=>bulb(r.east)),bulb(d.ew)])}
   </div>
   <h3>预测第 7 步的两组信号</h3><p>三位数字依次表示红、黄、绿。1 表示亮，0 表示灭。</p>
   ${lampPicker('ns',0,d)}${lampPicker('ew',1,d)}`
}

function locate(data,d){
  const target=data.fault[d.obs-1]
  return `<h2>找出第一次不一样的读数</h2>
    <p>左边是南北灯，右边是东西灯。逐行对照两列，选中最早有差异的一行。每个 ns 代表十亿分之一秒。</p>
    <div class="fcFind"><div><b>步骤</b><b>时间</b><b>预期</b><b>实测</b></div>
     ${data.fault.map(r=>`<button data-fc="obs" data-value="${r.n}" aria-pressed="${d.obs===r.n}" aria-label="第 ${r.n} 步，预期 ${r.expected}，实测 ${r.got}">
       <b>${r.n}</b><span>${r.ns} ns</span>${[r.expected,r.got].map(p=>`<span>${p.split('/').map(bulb).join('')}</span>`).join('')}</button>`).join('')}
    </div>
    ${target?`<div class="fcLog"><b>注错日志第 ${target.line} 行</b><code>${target.raw}</code></div>`:''}`
}
function choose(data,d){
  const cases=data.cases, seen=cases.slice(1).filter(c=>c.checks[d.mask].alarm).length
  return `<h2>怎样才能查出三种错？</h2>
   <p>只检查第 7 步。试着开关下面的条件，让三个注错版本都报警，原版保持安静。任一条件被违反，就会报警。</p>
   <div class="fcSwitches">${rules.map((r,i)=>`<button type="button" data-fc="toggle" data-value="${i}" aria-pressed="${bit(d.mask,i)}">
    <i aria-hidden="true"></i>${r}</button>`).join('')}</div>
   <div class="titleline"><h3>实测对照</h3><strong role="status">检出 ${seen} / 3</strong></div>
   <div class="fcMatrix">${cases.map(({name,pair,checks},k)=>{
     const alarm=checks[d.mask].alarm
     return `<div><b>${name}</b><span>${pair.split('/').map(bulb).join('')}</span><code>${pair}</code>
       <span class="${alarm===!!k?'fcPass':'fcMiss'}">${alarm?'报警':k?'漏检':'正常'}</span></div>`
   }).join('')}</div>
   <details><summary>查看这组检查的仿真日志</summary>
    <p>rules 从右到左是上方三项，1 代表开启。alarm 为 1 代表报警。共仿真过 8 种组合，切换时读取已存结果。</p>
    <div class="fcLog">${cases.map(c=>c.checks[d.mask]).map(r=>`<code>${r.line}　${r.raw}</code>`).join('')}</div>
   </details>`
}
function receipt(data,d,project,state,ic,esc,link){
  const {fault}=data, end=fault[6]
  const [route,cta]=firstNext(project,state)
  return `<h2>你的第一份缺陷记录</h2>
    <p>第 7 步，南北红灯已亮，东西却提前转绿。只查双绿会漏掉这个错误。</p>
    <div class="fcLog"><b>traffic.fault.log · 第 ${end.line} 行</b><code>${end.raw}</code></div>
    <p>你用“${rules.filter((_,i)=>bit(d.solved,i)).join('、')}”在这一拍查出 3 种错误。还要检查其他时刻，才能判断整轮配时是否正确。</p>
    <label for="firstNote">还想查什么？<small>　选填，自动保存</small></label>
    <textarea id="firstNote" rows="2" maxlength="800" placeholder="例如，交换行车方向后，也有一步全红吗？">${esc(d.note)}</textarea>
    <div class="row wrap"><button class="primary" data-fc="export">${ic('Download',16)}下载记录</button>
    ${link('project/traffic/replay','看第 7、8 步 '+ic('ArrowRight',15),'more')}</div>
    <div class="fcLater"><b>今天可以停在这里</b><p>这次使用了实测归档。${state.done.traffic&&state.ran.traffic===project.commit?'交通灯项目也已通关。':'项目通关需答对自测并在本机重跑成功。'}</p>
     <div class="row wrap">${link(route,cta+ic('ArrowRight',15),'more')}${link('lesson/binary','下一课 · 读懂字节','more')}</div></div>`
}
function report(data,d,project){
  const f=data.fault[6]
  return ['# 交通灯交接检查','',project.repo+'/tree/'+project.commit,'',
    '依据平台 Icarus 12.0 仿真归档。只判断绿 4、黄 2、全红 1 的第 7 步。','',
    '## 最早偏差','',
    '南北应为红，东西也应为红。第 7 步（77 ns）已读到东西绿灯，单独检查双绿没有报警。',
    'labs/traffic/logs/traffic.fault.log 第 '+f.line+' 行','', '    '+f.raw,'',
    '## 选择的检查条件','',...rules.map((s,i)=>'- ['+(bit(d.solved,i)?'x':' ')+'] '+s),'',
    'labs/traffic/logs/first_check.log 内四次独立仿真，依次核对原版和三个临时注错副本。','',
    ...data.cases.map(c=>{const r=c.checks[d.solved];return '- '+c.name+' '+c.pair+'，第 '+r.line+' 行 '+r.raw}),
    '', '复跑命令为 python labs/traffic/first_check.py，项目正常回归另行执行。','',
    '## 后续检查','',d.note.trim().split(/\r?\n/).map(l=>'    '+l).join('\n'),''].join('\n')
}

function mount(host,project,data,{state,esc,ic,link,active,download}){
  let d=firstDraft(state.first,project.commit),hint=''
  function save(){
    const other=firstDraft(state.first,project.commit)
    if(other.solved&&!d.solved)d.solved=other.solved
    state.first={...d}
    active()
  }
  function draw(){
    const i=d.stage
    const r=i===0?{north:d.ns,east:d.ew}:data.fault[i===1?(d.obs||1)-1:6]
    const caption=i===0?'你的预测 · 第 7 步':`注错实测 · 第 ${r.n} 步 · ${r.ns} ns`
    host.dataset.stage=i
    host.innerHTML=`<ol class="fcSteps">${headings.map((s,n)=>`<li class="${n<i?'fcDone':''}" ${n===i?'aria-current="step"':''}><b>${n<i?ic('Check',15):n+1}</b>${s}</li>`).join('')}</ol>
    <div class="fcBoard"><aside class="card fcPane">
      <h3>${caption}</h3>${intersection(r.north,r.east)}
      <div class="fcPair"><span>南北 ${colorTag(r.north)}</span><span>东西 ${colorTag(r.east)}</span></div>
      <p>${['先按规则选灯色，再核对电路。','点击一行就能在路口看到当时的灯色。','路口显示第一种故障。再看另外两种故障能否被同一组条件发现。','发现故障时，记录时间和端口读数。再把问题交给设计同事复核。'][i]}</p>
      <small>${ic('FileCheck2',16)} Icarus 12.0 · 已存仿真</small>
    </aside>
    <section class="card fcPane fcMain">
     ${[forecast,locate,choose,receipt][i](data,d,project,state,ic,esc,link)}
     <div id="fcHint" role="status">${hint}</div>
     <div class="fcActions">
       ${i?`<button class="more" data-fc="back">${ic('ArrowLeft',15)}上一步</button>`:link('lesson/edge','回到第一课','more')}
       ${i<3?`<button class="primary" data-fc="next">${['核对预测','核对证据','检查并记录'][i]}${ic('ArrowRight',15)}</button>`:link('home','回学习总览','more')}
     </div>
    </section></div>`
  }
  host.addEventListener('input',e=>{
    if(e.target.id==='firstNote'){d.note=e.target.value;save()}
  })
  host.addEventListener('click',e=>{
    const b=e.target.closest('[data-fc]')
    if(!b)return
    const {fc:k,value:v}=b.dataset
    const previous=d.stage
    hint=''
    if(k==='export')return download(report(data,d,project),'第一次找错-交通灯.md')
    if(k==='ns'||k==='ew')d[k]=v
    if(k==='obs')d.obs=+v
    if(k==='toggle')d.mask^=1<<+v
    if(k==='back')d.stage--
    if(k==='next'){
      if(d.stage===0){
        if(!d.ns||!d.ew)hint='请分别选出南北和东西的灯色。'
        else if(d.ns+'/'+d.ew!==data.original[6].got)hint=d.ns!=='100'?'南北已走完 4 步绿和 2 步黄。换向前，它还要亮什么灯？':'东西方向还要等一次全红，下一步才会转绿。'
      }else if(d.stage===1){
        if(!d.obs)hint='先选择一行，看看两个方向的读数。'
        else if(data.fault[d.obs-1].got===data.original[d.obs-1].got)hint='第 '+d.obs+' 步两边都符合预期。再往下找找看。'
      }else{
        const missed=data.cases.slice(1).find(c=>!c.checks[d.mask].alarm)
        if(missed)hint='还漏掉了“'+missed.name+'”。试着分别检查两个方向的红灯。'
        else d.solved=d.mask
      }
      if(!hint)d.stage++
    }
    save()
    draw()
    if(d.stage!==previous){
      const h=host.querySelector('h2')
      h.tabIndex=-1
      h.focus({preventScroll:true})
      host.scrollIntoView({block:'start'})
    }else{
      const again=host.querySelector('[data-fc="'+k+'"]'+(v?'[data-value="'+v+'"]':''))
      again?.focus({preventScroll:true})
      if(hint)host.querySelector('#fcHint').scrollIntoView({block:'nearest'})
    }
  })
  draw()
  host.dataset.state='ready'
}

export function firstPage(project,env){
  const serial=++token
  requestAnimationFrame(async()=>{
    const host=document.querySelector('#firstLab[data-serial="'+serial+'"]')
    if(!host)return
    try{
      const data=await read(project,env.text)
      if(host.isConnected)mount(host,project,data,env)
    }catch{
      if(!host.isConnected)return
      host.dataset.state='error'
      host.innerHTML='<p role="alert">无法核对交通灯实测记录，请重新加载或从交通灯项目查看归档。</p>'
    }
  })
  return env.heading('第一次找错','约 8 分钟 · 用交通灯体验一次 IC 验证。无需安装工具，随时可以回来继续。')+
    `<section id="firstLab" data-state="loading" data-serial="${serial}">正在核对灯色和检查器日志…</section>`
}
