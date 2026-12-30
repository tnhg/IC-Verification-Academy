// XSim UVM 1.2, one register. Evidence comes from this exact fixture and its five logs.
const lessons={
  normal:{
    name:'原版',question:'位 2 从 0 开始。把它翻转，读回，再翻转，读回。其他位保持 0，两次写入的整字依次是多少？',
    choices:['0x04、0x04','0x04、0x00'],answer:1,
    why:'第一次写 4 读回 4，第二次写 0 读回 0。看下方的高亮列，点「第二次」核对从 1 回到 0。',
    focus:[101,116],next:'stuck'
  },
  stuck:{
    name:'卡在 0',question:'现在把位 2 固定为 0。第一次写 4，却读回 0。若序列按读回后更新的模型继续翻转，第二次会写什么？',
    choices:['还是 0x04','改写 0x00'],answer:0,
    why:'读回的 0 更新了模型。再次翻转 0，写出的仍是 4。两次都没写成 1，两次都报错。两次尝试不能证明两个方向都成功。',
    focus:[156,162],next:'masked'
  },
  masked:{
    name:'屏蔽位 2',question:'仍用位 2 卡在 0 的电路，给这个字段设 UVM_NO_CHECK。位检报错数为 0。绕开寄存器模型单独写 4，读回会怎样？',
    choices:['读回 0x04','读回 0x00'],answer:1,
    why:'屏蔽后，位检从位 1 跳到位 3，未专门翻转位 2。独立写 4 读回 0，故障还在。下方先看第 5 对，再点「独立复查」。',
    focus:[107,116],next:'preload'
  },
  preload:{
    name:'先置 1',question:'换回原版，仍屏蔽位 2。这次先把位 2 置为 1，再做位检。若所有写值按位或后是 0x3F，能证明位 2 翻转过吗？',
    choices:['不能，可能一直为 1','能，低六位都有 1'],answer:0,
    why:'准备时读回 4 并同步模型。位检写 5、4、6、4……每个整字的位 2 都是 1。按位或只说明曾经写过 1。与原版的 0x3F 相同，翻转轨迹却不同。',
    focus:[174,185],next:'resource'
  },
  resource:{
    name:'资源为 0',question:'对位 2 卡在 0 的寄存器，登记名为 NO_REG_BIT_BASH_TEST 的资源，值填 0。这个版本的位检会发出多少对写入与读回？',
    choices:['12 对','0 对'],answer:1,
    why:'这版序列看能否找到该资源。即使值为 0，也会跳过整个寄存器。看 BASH_START 紧接 BASH_END，后面仅有独立复查的两笔访问。',
    focus:[141,155],next:'normal'
  }
}
const names=Object.keys(lessons)
const hex=n=>'0x'+n.toString(16).toUpperCase().padStart(2,'0')
const check=x=>{if(!x)throw Error('Invalid bit-bash evidence')}
const good=name=>name==='normal'||name==='preload'
const fileLabel=name=>name==='fixture'?'fixture.sv':name+'.log'
let serial=0

async function load(meta,text,name){
  const file=meta[name]
  check(file?.key&&file.sha)
  const raw=(await text(file.key)).replace(/\r\n?/g,'\n')
  const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(raw))
  check([...new Uint8Array(digest)].map(b=>b.toString(16).padStart(2,'0')).join('')===file.sha)
  return raw.split('\n').map((s,i)=>({s,n:i+1}))
}

function parse(name,lines){
  function each(re){
    return lines.flatMap(({s,n})=>{
      const match=re.exec(s)
      return match?[{s,n,m:match.slice(1)}]:[]
    })
  }
  function one(re){
    const found=each(re)
    check(found.length===1)
    return found[0]
  }
  one(/^UVM_INFO @ 0: reporter \[RNTST\] Running test bash_test\.\.\.$/)
  const start=one(/^BASH_START case=(\w+) mask_bit2=(\d) resource_zero=(\d) initial=([0-9a-f]{8})$/)
  const end=one(/^BASH_END writes=(\d+) reads=(\d+) write_or=([0-9a-f]{8}) desired=([0-9a-f]{8}) errors=(\d+)$/)
  const direct=one(/^BASH_DIRECT expected=00000004 actual=([0-9a-f]{8}) match=([01]) total=(\d+)$/)
  const severity=one(/^UVM_ERROR\s*:\s*(\d+)$/)
  const fatal=one(/^UVM_FATAL\s*:\s*0$/)
  const exit=each(/^EXIT 0$/).at(-1)
  const failures=each(/^UVM_ERROR .* \[uvm_reg_bit_bash_seq\] Writing a 1 in bit #2 /)
  const pins=each(/^BASH_PIN ns=(\d+) n=(\d+) source=(SETUP|BASH|DIRECT) wr=([01]) addr=14 strb=([0f]) data=([a-f0-9]{8})$/)
  const masked=name==='masked'||name==='preload',skip=name==='resource',initial=name==='preload'?4:0
  check(start.m[0]===name&&+start.m[1]===+masked&&+start.m[2]===+skip&&parseInt(start.m[3],16)===initial)
  check(lines[1].s.startsWith(good(name)?'SOURCE apb_i2s.v ':'MUTANT IRQ_EN_STUCK0_BIT2 '))
  check(start.n<end.n&&end.n<direct.n&&direct.n<severity.n&&severity.n<fatal.n&&fatal.n<exit.n)
  check(pins.length===+direct.m[2]&&pins.length===each(/^BASH_PIN /).length&&pins.length%2===0)
  const targets=skip?[]:[0,1,2,3,4,5].filter(b=>!masked||b!==2).flatMap(b=>[b,b])
  const groups=[...(initial?['SETUP']:[]),...targets.map(()=>'BASH'),'DIRECT']
  check(groups.length*2===pins.length)
  let prev=initial,written=0,j=0
  const pairs=groups.map((stage,i)=>{
    const [w,r]=pins.slice(i*2,i*2+2)
    for(const [k,p] of [w,r].entries()){
      const [ns,no,from,wr,strb,data]=p.m
      check(+ns===95+30*(2*i+k)&&+no===2*i+k+1&&from===stage&&+wr===1-k&&strb===(k?'0':'f'))
      check(stage==='BASH'?p.n>start.n&&p.n<end.n:stage==='SETUP'?p.n<start.n:p.n>end.n&&p.n<direct.n)
      Object.assign(p,{time:+ns,no:+no,data:parseInt(data,16)})
    }
    const bit=stage==='BASH'?targets[j++]:2
    // Infer the selected bit from the previous read and the word on the bus.
    check(w.data===(stage==='BASH'?(prev^(1<<bit)):4))
    check(r.data===(good(name)?w.data:w.data&~4))
    const fail=failures.find(f=>f.n===r.n+1)
    if(stage==='BASH'){
      check(!!fail===(w.data!==r.data))
      written|=w.data
      prev=r.data
    }
    return {i,stage,w,r,bit,fail,num:stage==='BASH'?j:0}
  })
  const seq=pairs.filter(x=>x.stage==='BASH')
  const [nw,nr,or,desired,errors]=end.m
  check(+nw===seq.length&&+nr===seq.length&&parseInt(or,16)===written&&parseInt(desired,16)===prev)
  check(failures.length===+errors&&+errors===+severity.m[0]&&+errors===(name==='stuck'?2:0))
  check(parseInt(direct.m[0],16)===pairs.at(-1).r.data&&+direct.m[1]===+good(name))
  check(!skip||end.n===start.n+1)
  return {name,lines,start,end,direct,severity,fatal,exit,seq,pairs,written,initial,errors:+errors,
          targets:seq.filter(x=>x.bit===2),final:pairs.at(-1)}
}

const bitText=(v,b)=>(v>>b)&1
function word(label,p){
  return `<div class="bsWord"><span>${label} <b>${hex(p.data)}</b></span>${[5,4,3,2,1,0].map(k=>
    `<span${k===2?' class="bsBit"':''}>${bitText(p.data,k)}</span>`).join('')}</div>`
}
function label(p){
  if(p.stage==='DIRECT')return '独立复查'
  if(p.stage==='SETUP')return '准备'
  return '第 '+p.num+' 对 · 位 '+p.bit
}
function source(rows,esc){
  return '<pre>'+rows.map(row=>`<span data-bash-line="${row.n}"><b>L${row.n}</b> ${esc(row.s)}</span>`).join('\n')+'</pre>'
}
const pairButton=(p,caption,id='')=>`<button type="button" data-bash-pair="${p.i}"${id?' id="'+id+'"':''}>${caption}</button>`

function inspect(db,fixture,esc,link){
  const {name,seq,pairs,start,end,direct,targets,final,severity,exit}=db
  const [a,b]=lessons[name].focus
  const initial=db.initial?'先把位 2 置 1，准备的两笔另计。':'初值 0。'
  const keys=targets.length?targets.map((x,i)=>pairButton(x,i?'第二次':'第一次')).join(''):
    name==='preload'?pairButton(pairs[0],'准备')+pairButton(seq[0],'看写 5'):
    name==='masked'?pairButton(seq[3],'位 1 结束')+pairButton(seq[4],'转到位 3'):''
  const refs=[['运行条件',a,b],['APB 引脚采样',26,41],['序列与独立复查',186,198]]
  return `<div id="bsTotals">
    <span>位检 <b>${seq.length} 写 · ${seq.length} 读</b></span>
    <span>UVM_ERROR <b class="${db.errors?'bsBad':''}">${db.errors} 次</b></span>
    <span>独立复查 <b class="${+direct.m[1]?'':'bsBad'}">${+direct.m[1]?'一致':'不一致'}</b></span>
  </div>
  <p id="bsSummary">${initial}位检中专门翻转位 2 的尝试有 <strong>${targets.length} 次</strong>。${seq.length?'写值按位或为 '+hex(db.written)+'。':'没有位检写入，统计初值为 0。'}</p>
  <div id="bsPinPair">
    <div class="bsBtns">${keys}${pairButton(final,'独立复查','bsDirect')}</div>
    <div class="bsNav">
      <button type="button" id="bsPrev" aria-label="上一对">‹</button>
      <select id="bsSelect" aria-label="选择写入和读回">${pairs.map(p=>`<option value="${p.i}">${label(p)}</option>`).join('')}</select>
      <button type="button" id="bsNext" aria-label="下一对">›</button>
    </div>
    <div id="bsTransfer" aria-live="polite"></div>
    <details id="bsRaw"><summary>核对这两笔的原始行</summary><div></div></details>
  </div>
  <p id="bsIndependent">绕开寄存器模型，单独写 ${hex(final.w.data)}，读回 ${hex(final.r.data)}。这两笔记为 DIRECT，不计入位检。${+direct.m[1]?'这次一致只说明写 4 后能读回 4。':'测试台把差异打印为 match=0，不额外增加 UVM_ERROR。'}</p>
  <details id="bsLedger"><summary>按时间查全部 ${pairs.length*2} 笔访问</summary>
    <p>每行先写后读。数字为十六进制，选择一行查看两笔实测。</p>
    ${pairs.map(p=>pairButton(p,`<span>${label(p)}</span><b>${hex(p.w.data)} → ${hex(p.r.data)}</b>`)).join('')}
  </details>
  <details id="bsProof"><summary>${name}.log · 条件、计数和退出码</summary>
    <p>记录头说明电路版本。BASH_END 在独立复查之前打印。进程退出码与 UVM 报错数分开读。</p>
    ${source([db.lines[1],start,end,direct,severity,db.fatal,exit],esc)}
  </details>
  <details id="bsSource"><summary>fixture.sv · 对照测试台</summary>
    ${refs.map(([caption,from,to])=>`<div><strong>${caption}</strong>${source(fixture.slice(from-1,to),esc)}</div>`).join('')}
  </details>
  <div class="bsBtns bsFooter">
    <button type="button" data-bash-next="${lessons[name].next}">${name==='resource'?'回看':'下一组'} · ${lessons[lessons[name].next].name}</button>
    ${link('project/apbi2s','回看 APB 实战','more')}
  </div>`
}

function showPair(host,db,p,esc){
  const q=s=>host.querySelector(s)
  host.dataset.pair=p.i
  q('#bsPrev').disabled=p.i===0
  q('#bsNext').disabled=p.i===db.pairs.length-1
  q('#bsSelect').value=p.i
  for(const btn of host.querySelectorAll('[data-bash-pair]'))btn.setAttribute('aria-pressed',String(+btn.dataset.bashPair===p.i))
  const lines=[p.w,p.r]
  if(p.fail)lines.push(p.fail)
  q('#bsRaw div').innerHTML=source(lines,esc)
  const message=p.stage==='BASH'?'这次尝试翻转位 '+p.bit:p.stage==='SETUP'?'只做准备，令模型跟随读回值':'绕开模型的整字检查'
  q('#bsTransfer').innerHTML=`<p>${p.stage} · ${message}</p>
    <div class="bsWord bsLabel"><span>低六位</span>${[5,4,3,2,1,0].map(k=>`<span>${k}</span>`).join('')}</div>
    ${word('写',p.w)}${word('读',p.r)}
    <p class="bsTime">写 ${p.w.time} ns · L${p.w.n}<br>读 ${p.r.time} ns · L${p.r.n}${p.fail?'<br><b>UVM_ERROR · L'+p.fail.n+'</b>':''}</p>`
}

export function bashScope(meta,{text,ic,esc,link}){
  const tag=++serial
  queueMicrotask(async()=>{
    const host=document.querySelector('#bashScope[data-id="'+tag+'"]')
    if(!host)return
    const q=s=>host.querySelector(s)
    const data={}
    let db
    const answers=new Map()
    try{
      await Promise.all([...names,'fixture'].map(async name=>{
        const rows=await load(meta,text,name)
        if(name==='fixture'){
          check(rows[114]?.s.includes('flags[2].set_compare(UVM_NO_CHECK)')&&rows[153]?.s.includes('"NO_REG_BIT_BASH_TEST",0,this)'))
          check(rows[196]?.s.includes('BASH_DIRECT'))
          data.fixture=rows
        }else data[name]=parse(name,rows)
      }))
      if(!host.isConnected)return
      host.innerHTML=`<div class="bsHead"><b>位 2 写进去了吗？</b><small>XSim · UVM 1.2</small></div>
      <p>只看地址 0x14 的中断使能寄存器 IRQ_EN。一次写、一次读组成一对。位号从右往左数，最右是位 0，只有位 2 为 1 时整字是 0x04。</p>
      <div id="bsModes" role="group" aria-label="选择一组实测">${names.map((name,i)=>`<button type="button" data-bash-case="${name}">${i+1} ${lessons[name].name}</button>`).join('')}</div>
      <div id="bsQuestion"></div><div id="bsOutcome"></div>`
      function switchCase(name){
        db=data[name]
        host.dataset.case=name
        delete host.dataset.pair
        for(const b of host.querySelectorAll('[data-bash-case]'))b.setAttribute('aria-pressed',String(b.dataset.bashCase===name))
        const task=lessons[name]
        q('#bsQuestion').innerHTML=`<small>${fileLabel(name)} · 先猜一次，不计分</small>
          <p>${task.question}</p>
          <div class="bsAnswers">${task.choices.map((s,i)=>`<button type="button" data-bash-answer="${i}">${s}</button>`).join('')}</div>
          <button type="button" id="bsReveal">直接看实测</button><div id="bsFeedback" role="status"></div>`
        q('#bsOutcome').innerHTML=''
        if(answers.has(name))reveal(answers.get(name))
      }
      function reveal(choice){
        const task=lessons[db.name]
        answers.set(db.name,choice)
        for(const b of host.querySelectorAll('[data-bash-answer]'))b.setAttribute('aria-pressed',String(+b.dataset.bashAnswer===choice))
        q('#bsReveal').hidden=true
        q('#bsFeedback').innerHTML=`<strong>${choice===null?'实测结果':choice===task.answer?'判断正确':'再看一次'} · ${task.choices[task.answer]}</strong><p>${task.why}</p>`
        q('#bsOutcome').innerHTML=inspect(db,data.fixture,esc,link)
        showPair(host,db,db.targets[0]||(db.name==='masked'?db.seq[4]:db.seq[0])||db.final,esc)
      }
      host.addEventListener('click',e=>{
        const b=e.target.closest('button')
        if(!b)return
        if(b.dataset.bashCase)return switchCase(b.dataset.bashCase)
        if(b.dataset.bashNext){
          switchCase(b.dataset.bashNext)
          q('#bsModes').scrollIntoView({block:'start'})
          return
        }
        if(b.id==='bsReveal')return reveal(null)
        if(b.hasAttribute('data-bash-answer'))return reveal(+b.dataset.bashAnswer)
        if(b.hasAttribute('data-bash-pair')||b.id==='bsPrev'||b.id==='bsNext'){
          const n=b.hasAttribute('data-bash-pair')?+b.dataset.bashPair:+host.dataset.pair+(b.id==='bsPrev'?-1:1)
          if(db.pairs[n])showPair(host,db,db.pairs[n],esc)
          if(b.closest('#bsLedger'))q('#bsPinPair').scrollIntoView({block:'start'})
        }
      })
      host.addEventListener('change',e=>{
        if(e.target.id==='bsSelect')showPair(host,db,db.pairs[+e.target.value],esc)
      })
      switchCase('normal')
      host.dataset.state='ready'
    }catch{
      host.dataset.state='error'
      host.innerHTML='<p role="alert">位检日志或测试台未通过核对，暂不展示结果。请刷新后重试。</p>'
    }
  })
  return `<section id="bashScope" aria-label="位检实测对照" data-id="${tag}" data-state="loading">正在核对五组实测和测试台…</section>`
}
