// All numbers shown in the reader come from the pinned XSim UVM 1.2 logs.
const cases={
  normal:{name:'正常策略',step:5,answer:1,ask:'第 5 笔在忙时对 WDATA 写 FEEDFACE，APB 应答成功。旧值为 11223344，镜像该变成什么？',
    options:['FEEDFACE','11223344'],why:'这份 RTL 允许访问，但忙时不更新 WDATA。预测器在钩子里保留旧值。'},
  busy:{name:'漏判忙态',step:6,answer:0,ask:'第 5 笔忙时写入，预测器直接采用写数据。第 6 笔读回旧值且打开了读时检查，先发生什么？',
    options:['先比较，再更新','先更新，再比较'],why:'读时比较先发现差异。即使随后镜像恢复正确，也要追查第 5 笔。'},
  quiet:{name:'关闭读检',step:6,answer:1,ask:'仍让预测器漏判忙态，同时关闭读时检查。第 6 笔前镜像为 FEEDFACE，实际读回 11223344。UVM 会报几次错？',
    options:['1 次','0 次'],why:'关闭检查后，读操作仍会更新镜像。此处监视器另外保存了读前快照。'},
  alias:{name:'地址别名',step:1,answer:1,ask:'模块忽略最低两位地址。第 1 笔写 0F，预测器的映射只登记 0C。若把 0F 原样用于查表，会发布寄存器条目吗？',
    options:['发布一条','没有发布'],why:'硬件按 0C 处理，预测器却没找到 0F。第 2 笔用 0C 读回时才报告差异。'},
  reset:{name:'漏同步复位',step:9,answer:0,ask:'188 ns 时硬件复位，模型没有同步。复位前镜像为 55667788，硬件已清零。第 9、10 笔都是读，哪一笔报错？',
    options:['只有第 9 笔','两笔都报错'],why:'第 9 笔先报错，再把镜像更新为零。第 10 笔已无差异。'}
}
const names=Object.keys(cases)
let serial=0
const check=ok=>{if(!ok)throw Error('Prediction evidence mismatch')}
const hex=x=>'0x'+x.toUpperCase()
const pins=[[15,'11223344'],[12,null],[0,'00000001'],[0,'00000007'],[12,'feedface'],[12,null],[12,'55667788'],[0,'00000007'],[12,null],[12,null]]

async function read(scope,text,name){
  const file=scope?.[name]
  check(file?.key&&/^[0-9a-f]{64}$/.test(file.sha))
  const raw=(await text(file.key)).replace(/\r\n?/g,'\n')
  const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(raw))
  check(Array.from(new Uint8Array(hash),b=>b.toString(16).padStart(2,'0')).join('')===file.sha)
  const lines=raw.trimEnd().split('\n').map((s,i)=>({s,line:i+1}))
  const only=re=>{
    const found=lines.filter(row=>re.test(row.s))
    check(found.length===1)
    return found[0]
  }
  only(/^UVM_INFO @ 0: reporter \[RNTST\] Running test prediction_test\.\.\.$/)
  only(/^UVM-1\.2$/)
  check(lines.filter(x=>x.s==='EXIT 0').length===3&&lines.at(-1).s==='EXIT 0')
  const begin=only(/^PRED_START /),end=only(/^PRED_END /)
  const flags={normalize:name!=='alias',guard:!['busy','quiet'].includes(name),check:name!=='quiet',sync:name!=='reset'}
  check(begin.s===`PRED_START case=${name} normalize=${+flags.normalize} guard=${+flags.guard} check=${+flags.check} sync=${+flags.sync}`)
  let cursor=begin.line,mirror='00000000',published=0,errors=0,stale=0
  const take=target=>{
    const r=lines[cursor++]
    check(r.s===target)
    return r
  }
  const transfers=pins.map(([addr,request],i)=>{
    const n=i+1,ns=45+i*20+(n>=9?20:0)
    const start=cursor
    let reset=null
    if(n===1||n===9){
      const sync=n===1||flags.sync
      const next=sync?'00000000':mirror
      reset=take(`PRED_RESET ns=${n===1?2:188} index=${n===1?1:2} sync=${+sync} before=${mirror} after=${next}`)
      mirror=next
    }
    const p=lines[cursor]
    const match=p.s.match(/^PRED_PIN ns=(\d+) n=(\d+) wr=([01]) addr=(\w{2}) data=([a-f\d]{8}) ready=1 err=0 busy=([01]) before=([a-f\d]{8}) stale=([01])$/)
    check(match)
    const [,time,no,write,offset,data,busy,old,st]=match
    const wr=write==='1',diff=!wr&&data!==old
    check(+time===ns&&+no===n&&wr===(request!==null)&&parseInt(offset,16)===addr&&old===mirror)
    check(data===(request??(n>=9?'00000000':'11223344'))&&+busy===+(n===5)&&+st===+diff)
    if(diff)stale++
    cursor++
    const mapped=flags.normalize&&addr===15?'0c':offset
    const map=take(`PRED_MAP n=${n} addr=${mapped} data=${data}`)
    let hook=null,pub=null,fail=null
    const hit=mapped==='0c',keep=hit&&wr&&busy==='1'&&flags.guard
    if(hit){
      if(diff&&flags.check){
        const row=lines[cursor++],field=lines[cursor++]
        check(row.s.startsWith('UVM_ERROR ')&&row.s.includes(`@ ${ns*1000}: reporter [RegModel]`)&&row.s.endsWith(`value read from DUT (0x00000000${data}) does not match mirrored value (0x00000000${old})`))
        check(field.s.startsWith('UVM_INFO ')&&field.s.includes(`@ ${ns*1000}: reporter [RegModel] Field payload`))
        fail=row
        errors++
      }
      const value=keep?mirror:data
      hook=take(`PRED_HOOK n=${n} raw=${data} keep=${+keep} value=${value} before=${old}`)
      mirror=value
      pub=take(`PRED_PUB n=${n} wr=${+wr} value=${value} mirror=${mirror}`)
      published++
    }
    const after=take(`PRED_AFTER n=${n} published=${+hit} after=${mirror}`)
    return {n,ns,wr,offset,data,old,diff,keep,hit,reset,p,map,mapped,hook,pub,fail,after,mirror,rows:lines.slice(start,cursor)}
  })
  check(end.line===cursor+1&&end.s===`PRED_END pins=10 hooks=${published} published=${published} stale_reads=${stale} errors=${errors} final=${mirror}`)
  const summary=only(/^UVM_ERROR\s*:/),fatal=only(/^UVM_FATAL\s*:\s*0$/)
  check(+summary.s.split(':')[1]===errors&&summary.line>end.line&&fatal.line>summary.line)
  check(lines.filter(l=>l.s.startsWith('UVM_ERROR <')).length===errors)
  check(lines.filter(l=>l.s.startsWith('PRED_PIN ')).length===10)
  const byId=errors?[only(/^\[RegModel\]\s+2$/)]:[]
  return {name,flags,transfers,published,stale,errors,proof:[begin,end,summary,fatal,...byId,lines.at(-1)]}
}

// Decide which reading to guide in this transfer.
function explain(t){
  if(!t.hit&&t.offset==='0f')return '硬件忽略地址最低两位。当前适配器却按 0F 查表，映射中只有 0C，因此少了一次发布。'
  if(!t.hit)return ({3:'写 CTRL 打开使能。模型只登记了 WDATA，因此这里没有发布。',4:'旧 EN 为 1，105 ns 启动。三拍后到 135 ns 才完成，第 5 笔正落在忙窗口内。',8:'再次启动，紧接着在 188 ns 被硬件复位中断。请看第 9 笔之前的复位记录。'})[t.n]
  if(t.diff)return t.fail?'读前值不同。先报寄存器错误，再进入读预测钩子。最后镜像已更新为读回值。':'读前值不同。读时检查关闭，只有监视器的额外记录能指出差异。发布后镜像也已更新。'
  if(t.n===5)return t.keep?'忙时写 WDATA，外设保留旧值。钩子把预测条目改回 11223344，总线记录仍是 FEEDFACE。':'写入已获 APB 应答，但外设忙时会忽略这笔写。此处漏判，镜像采用了总线数据。去第 6 笔查读回值。'
  if(t.n===1)return '模块用地址高六位译码。此处把 0F 映射为 0C，将同一寄存器的两个地址对齐。'
  if(t.n===9)return '188 ns 的复位使 WDATA 回到零，监视器也同步了模型。硬件复位不需要发出 APB 写操作。'
  if(t.n===10)return '这是复位后第二次读取。五组实验此刻的镜像都是零，单凭末值看不到之前的差异。'
  if(t.wr)return '此刻不忙，WDATA 的写入应生效。比较引脚值与发布后的镜像。'
  return '读回值与读前镜像一致。保留读前快照，才能判断更新前有没有差异。'
}

export function predScope(scope,{text,ic,esc,link},lessonId){
  const id=++serial
  queueMicrotask(async()=>{
    const host=document.querySelector(`#predScope[data-pred-id="${id}"]`)
    if(!host)return
    const alive=()=>host.isConnected&&document.getElementById('predScope')===host
    const q=s=>host.querySelector(s)
    const lines=rows=>rows.map(r=>`<span data-pred-line="${r.line}">L${r.line} ${esc(r.s)}</span>`).join('\n')
    const href=lessonId==='uvm-pred-check'?'uvm-pred-hook':'uvm-pred-check'
    try{
      const runs=await Promise.all(names.map(name=>read(scope,text,name)))
      if(!alive())return
      const all=Object.fromEntries(runs.map(r=>[r.name,r]))
      const guesses=new Map()
      host.innerHTML=`<div class="psHead"><b>一次写入，两份记录</b><small>XSim · UVM 1.2</small></div>
        <p>WDATA 暂存要写入 SRAM 的数据。五组实验都跑了相同的十笔 APB 访问，只改变验证环境。先猜一题，再比对引脚、读前镜像和预测结果。</p>
        <div id="psModes" role="group" aria-label="选择预测策略">${names.map(name=>`<button type="button" data-pred-mode="${name}">${cases[name].name}</button>`).join('')}</div>
        <div id="psQuiz"></div><div id="psResult"></div>`
      function choose(name,step=cases[name].step,compare=false){
        const item=cases[name]
        host.dataset.mode=name
        host.dataset.step=String(step)
        for(const b of host.querySelectorAll('[data-pred-mode]'))b.setAttribute('aria-pressed',String(b.dataset.predMode===name))
        q('#psQuiz').innerHTML=`<small>${name}.log · 练习不计分</small><p>${item.ask}</p>
          <div class="psChoice">${item.options.map((a,i)=>`<button type="button" data-pred-answer="${i}">${a}</button>`).join('')}</div>
          <button type="button" id="psReveal">直接看实测</button><div id="psFeedback" role="status"></div>`
        q('#psResult').innerHTML=''
        if(compare||guesses.has(name))reveal(guesses.get(name)??null,compare)
      }
      function reveal(choice,compare=false){
        const name=host.dataset.mode,item=cases[name],record=all[name]
        guesses.set(name,choice)
        for(const b of host.querySelectorAll('[data-pred-answer]'))b.setAttribute('aria-pressed',String(+b.dataset.predAnswer===choice))
        q('#psReveal').hidden=true
        q('#psFeedback').innerHTML=`<b>${choice===null?'实测结论':choice===item.answer?'判断正确':'再对照一次'} · ${item.options[item.answer]}</b><p>${item.why}</p>`
        q('#psResult').innerHTML=`<div id="psTotals">${[['发布次数',record.published],['读前不同',record.stale],['UVM 错误',record.errors]].map(([k,v],i)=>`<div><span>${k}</span><strong class="${i&&v?'psWarn':''}">${v}</strong></div>`).join('')}</div>
          <div id="psTimeline">
            <div class="psNav"><button id="psPrev" type="button" aria-label="上一笔">‹</button><b id="psClock" aria-live="polite"></b><button id="psNext" type="button" aria-label="下一笔">›</button></div>
            <div id="psSteps" role="group" aria-label="按访问编号切换">${record.transfers.map(t=>`<button type="button" data-pred-step="${t.n}" aria-label="第 ${t.n} 笔，${t.ns} ns，${t.wr?'写':'读'}${t.offset==='00'?' CTRL':' WDATA'}" class="${t.diff?'psWarn':''}">${t.n}<small>${t.wr?'写':'读'}${t.diff?' !':''}</small></button>`).join('')}</div>
            <div id="psDetail"></div><details id="psRaw"><summary>查看这一笔的日志原文</summary><pre></pre></details>
          </div>
          <details id="psCross" ${compare?'open':''}><summary>对齐五种策略的同一笔</summary><div id="psMatrix"></div></details>
          <details id="psProof"><summary>核对整组报告与退出码</summary><p>RegModel 的 ID 次数可能包含一条错误和一条字段说明。错误数单独看 UVM_ERROR。</p><pre>${lines(record.proof)}</pre></details>
          <div class="psLinks">${link('project/apbsram','回到 APB3 项目')}${link('lesson/'+href,href==='uvm-pred-check'?'精读读时比较':'精读预测钩子')}</div>`
        show(+host.dataset.step)
      }
      function show(n){
        const name=host.dataset.mode,record=all[name],t=record.transfers[n-1]
        if(!t)return
        host.dataset.step=String(n)
        for(const b of host.querySelectorAll('[data-pred-step]'))b.setAttribute('aria-pressed',String(+b.dataset.predStep===n))
        q('#psPrev').disabled=n===1
        q('#psNext').disabled=n===10
        q('#psClock').textContent=`第 ${n} 笔 · ${t.ns} ns`
        const label=t.offset==='00'?'CTRL':'WDATA'
        const data=(title,value,at,mode='')=>`<div><span>${title}</span><b class="${mode}">${value}</b><small>${at?'L'+at.line:''}</small></div>`
        const rows=[
          ...(t.reset?[data('此前复位',n===1||record.flags.sync?'同步模型':'仅硬件',t.reset)]:[]),
          data('引脚'+(t.wr?'写入':'读回'),hex(t.data),t.p),
          data('更新前镜像',hex(t.old),t.p,t.diff?'psWarn':''),
          data('地址映射',hex(t.offset)+(t.offset===t.mapped?'':' → '+hex(t.mapped)),t.map),
          ...(!t.wr?[data('读时比较',!record.flags.check?'已关闭':t.fail?'不一致':'一致',t.fail,t.diff?'psWarn':'')]:[]),
          data('钩子处理',!t.hit?'未进入':t.keep?'保持旧值':'采用原值',t.hook),
          data('预测发布',t.hit?hex(t.mirror):'无条目',t.pub),
          data('更新后镜像',hex(t.mirror),t.after)
        ]
        q('#psDetail').innerHTML=`<div class="psCond"><strong>${label} · ${t.wr?'写':'读'}</strong><span>${n===5?'SRAM 忙':'SRAM 空闲'} · APB 无错</span></div>
          <div class="psFlow">${rows.join('')}</div><p>${explain(t)}</p><small>! 表示引脚读值与读前镜像不同。L 后的数字是 ${name}.log 行号。</small>`
        q('#psRaw pre').innerHTML=lines(t.rows)
        q('#psMatrix').innerHTML=`<p>第 ${n} 笔 · ${t.ns} ns。点一行可切换策略，保留此访问编号。</p>${names.map(mode=>{
          const sample=all[mode].transfers[n-1]
          const status=sample.fail?'报错':sample.diff?'未报错':!sample.hit?'未发布':'已发布'
          return `<button type="button" data-pred-compare="${mode}" aria-pressed="${mode===name}"><span>${cases[mode].name}</span><b>${hex(sample.old)} → ${hex(sample.mirror)}</b><span class="${sample.diff?'psWarn':''}">${status}</span></button>`
        }).join('')}<small>箭头两边是更新前、后的镜像。CTRL 的三笔操作未登记到此模型中。</small>`
      }
      host.addEventListener('click',e=>{
        const b=e.target.closest('button')
        if(!b||b.disabled)return
        if(b.dataset.predMode)return choose(b.dataset.predMode)
        if(b.hasAttribute('data-pred-answer'))return reveal(+b.dataset.predAnswer)
        if(b.id==='psReveal')return reveal(null)
        if(b.dataset.predStep)return show(+b.dataset.predStep)
        if(b.id==='psNext'||b.id==='psPrev')return show(+host.dataset.step+(b.id==='psNext'?1:-1))
        if(b.dataset.predCompare){
          choose(b.dataset.predCompare,+host.dataset.step,true)
          q('#psTimeline').scrollIntoView({block:'start'})
        }
      })
      choose(lessonId==='uvm-pred-check'?'busy':'normal')
      host.dataset.state='ready'
    }catch{
      if(!alive())return
      host.dataset.state='error'
      host.innerHTML='<p role="alert">预测记录未通过核对，暂不显示结果。请刷新后重试。</p>'
    }
  })
  return `<section id="predScope" data-pred-id="${id}" data-state="loading" aria-label="APB 显式预测对照">正在核对五份实测日志…</section>`
}
