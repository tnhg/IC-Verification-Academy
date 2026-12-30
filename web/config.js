// Align by action, not log line position. An absent read or pin sample stays empty.
const plan={
  'cfg-route':{
    task:'drv0 发 A5 到 0 号，drv1 发 3C 到 1 号。两笔分开发送。',
    steps:['接线','读取','发 A5','采 A5','发 3C','采 3C','小结'],
    rows:[[1,2],[3,4],[5],[6],[7],[8],[9]],first:0,pin:3,
    notes:[
      '测试从同一层写了两项配置。注错组的第二个目标是 *，也能匹配 drv0。先猜哪个驱动器会拿错接口。',
      'ok=1 只表示找到了匹配项。继续核对 cached。注错组两个驱动器都拿到 1 号，读取成功却接错了线。',
      '1 ns 时，drv0 把 A5 放上自己的接口。这时还没有到采样沿。',
      '5 ns 时 A5 第一次被采到。两组的第一个接收通道不同，第一笔已经走错。',
      '11 ns 时第二个驱动器发送 3C。两边都走 1 号，这一笔的目的地没有变化。',
      '15 ns 时，1 号口都收到 3C。请比较它在两组的累计次数，而非只看最后一个字节。',
      '两个 get 都成功，两个端口末值却不足以证明收发配对。核对次数和顺序，才能发现少收一笔或多收一笔。'
    ]},
  'cfg-type':{
    task:'drv0 原来接 0 号，现要求接 1 号，并向该口发 3C。',
    steps:['旧值','发布','查询','读取','发送','采样','小结'],
    rows:[[1],[2],[3],[4],[5],[6],[7]],fault:[[1],[2],[3],[4],[5],[],[6]],first:1,pin:5,
    notes:[
      '这里先刻意保留了一条合法旧连接。cached=0 表示连接 0 号口。',
      '两边 value 都是 1。正常组写入的是接口句柄，注错组只写入一个整数。注意 kind 的变化。',
      'exists 按参数类型查找。lane 一栏为 1 才表示存在对应的虚接口配置，这里的 1 是真假值。',
      '注错组按虚接口读取失败。ok=0，手里的旧句柄仍指向 0 号。不能拿它冒充新配置。',
      '本例按返回值决定是否发送。CFG_BLOCK 是测试台主动阻止了驱动。它不是接收端返回的错误。',
      '正常组在 5 ns 从 1 号口采到 3C。注错组缺少采样行。结合上一步的阻止记录和最后的计数判断原因。',
      '没有收到任何字节时，last 保持初始值 00。先查 hits，避免误以为接收了两个 00。'
    ]},
  'cfg-handle':{
    task:'接线保持在 0 号，发送内容应从 31 改成 72。字节均按十六进制读。',
    steps:['发布','读取','改值','看句柄','发送','采样','小结'],
    rows:[[1,2],[3,4],[5],[6],[7],[8],[9]],first:2,pin:5,
    notes:[
      '测试分别写入接口和 profile 对象。对象里的 token 初始为 31。',
      '测试类用 drv0 的路径读出对象，另存当时的字节 saved。保存引用和复制数据是两个动作。',
      '正常组改原对象的字段，注错组把另一个对象放进配置库。新读者都能看到 72，原来的读者呢？',
      'saved 是原来的字节。cached 与 fresh 分别来自先前的句柄和再次查询的句柄。same=1 才表示这里两个句柄指向同一对象。',
      '本次发送使用先前拿到的句柄。注错组新读者看到 72，实际发送的仍是 31。',
      '5 ns 两边都在 0 号接收，但字节已经不同。只查连接关系会漏掉数据错误。',
      '次数与通道均一致。把两笔数据也放进检查条件，才能捕捉对象替换后仍在使用旧值的问题。'
    ]},
  'cfg-refresh':{
    task:'drv0 向 0 号发送 A5，再改接 1 号发送 3C。注意 12 ns 的三个动作。',
    steps:['接线','发送','采样','等待','改线','唤醒','重读','再发','再采','小结'],
    rows:[[1,2],[3],[4],[5],[6],[7],[8],[9],[10],[11]],fault:[[1,2],[3],[4],[5],[6],[7],[],[8],[9],[10]],first:6,pin:8,
    notes:[
      '初始化时，两个版本都正确读到 0 号口。',
      '1 ns 时首次发送 A5。驱动发生在接收采样之前。',
      '5 ns 时两组的 0 号口都接收了 A5。',
      '第一笔已结束，10 ns 时 drv0 开始等待配置写入。此时本地仍保存 0 号接口。',
      '12 ns 测试写入新接口。下面按日志先后拆开同一仿真时刻的动作。',
      '通知确实发生了。wait_modified 返回的瞬间，两个版本的 cached 都是 0。',
      '正常组又读了一次，取得 1 号口。注错组少了这一条 CFG_GET，仍将使用之前的接口。',
      '13 ns 发出 3C。两组使用的接口不同，但此刻接收端的计数还没改变。',
      '15 ns 时核对第二个字节。注错组的 0 号口第二次接收，1 号依然空着。',
      '把“收到通知”和“重新读取”分别记入检查表。最后用实际端口的接收次数和字节判断切换是否生效。'
    ]}
}
let token=0
const need=value=>{if(!value)throw Error('Invalid dual lane evidence')}
async function decode(ex,raw,fault){
  const normalized=raw.replace(/\r\n/g,'\n')
  const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(normalized))
  const hex=[...new Uint8Array(digest)].map(c=>c.toString(16).padStart(2,'0')).join('')
  need(ex.logDigests[+fault]===hex)
  const rows=[]
  normalized.split('\n').forEach((str,i)=>{
    if(!/^(CFG_[A-Z]+|RESULT) /.test(str))return
    const [tag,...fields]=str.split(' ')
    rows.push({tag,raw:str,line:i+1,...Object.fromEntries(fields.map(p=>p.split('=')))})
  })
  const p=plan[ex.id], order=fault&&p.fault?p.fault:p.rows
  need(rows[0].tag==='CFG_BEGIN'&&+rows[0].fault===+fault&&rows.at(-1).tag==='RESULT')
  need(order.flat().length===rows.length-1&&order.flat().every((n,i)=>n===i+1))
  return order.map(group=>group.map(n=>rows[n]))
}
function explain(r){
  const who=r.who?.split('.').at(-1)
  const data=v=>v.toUpperCase()
  switch(r.tag){
    case 'CFG_CACHE':return who+' 原先接在 '+r.cached+' 号'
    case 'CFG_SET':return r.target+' 的 '+r.key+' ← '+(r.kind==='lane'?r.value+' 号口':r.kind==='int'?'整数 '+r.value:'对象，字段为 '+data(r.value))
    case 'CFG_GET':return who+(r.ok==='1'?' 读到 ':' 读取失败，旧值为 ')+(r.kind==='lane'?r.cached+' 号口':data(r.cached))
    case 'CFG_EXISTS':return '虚接口'+(+r.lane?'存在':'缺失')+'，整数'+(+r.int?'存在':'缺失')
    case 'CFG_EDIT':return '原对象改为 '+data(r.value)
    case 'CFG_VIEW':return '副本 '+r.saved+'，原句柄 '+r.cached+'，重读 '+r.fresh
    case 'CFG_WAIT':return (r.stage==='wake'?'刚唤醒':'开始等待')+'，仍接 '+r.cached+' 号'
    case 'CFG_DRIVE':return who+' → '+r.lane+' 号，送出 '+data(r.data)
    case 'CFG_BLOCK':return who+' 停止发送'
    case 'CFG_PIN':return r.lane+' 号采到 '+data(r.data)+'，累计 '+r.hits+' 笔'
    case 'RESULT':return '0 号 '+r.hits0+' 笔，1 号 '+r.hits1+' 笔'
    default:throw Error('Unexpected event')
  }
}
function mount(host,ex,logs,fixture,{esc,ic,lines,modal}){
  const p=plan[ex.id]
  let step=0
  const q=s=>host.querySelector(s)
  const nav=(id,path,label)=>`<button class="sub" id="${id}">${ic(path,15)}${label}</button>`
  host.innerHTML=`
    <div class="cfgTitle"><h3>${ic('Workflow',18)}双通道实测回放</h3><button class="more" id="cfgFixture">${ic('FileCode',15)}共用测试台</button></div>
    <p>${p.task}</p>
    <div class="cfgSteps" role="group" aria-label="配置事件">${p.steps.map((s,i)=>`<button data-cfg-event="${i}">${s}</button>`).join('')}</div>
    <div class="cfgTop">
     <button id="cfgPrev" class="sub" aria-label="前一个事件">${ic('ChevronLeft',16)}</button>
     <b id="cfgStamp"></b>
     <button id="cfgNext" class="sub" aria-label="后一个事件">${ic('ChevronRight',16)}</button>
     ${nav('cfgDiff','Crosshair','首处分歧')}${nav('cfgPin','Activity','采样差异')}
    </div>
    <div class="cfgStreams"></div>
    <p id="cfgNote" role="status"></p>
    <details id="cfgRaw"><summary>对照这一步的原始日志</summary><div></div></details>
    <small>来自 XSim 2023.2 · UVM 1.2。按动作对齐两次仿真。接收记录只累计到当前事件。字节使用十六进制。</small>`
  function render(){
    const here=logs.map(groups=>groups[step])
    const r=here[0][0]
    host.dataset.step=step
    host.dataset.tag=r.tag
    host.dataset.change=String(step===p.first)
    host.dataset.pinDelta=String(step===p.pin)
    q('#cfgStamp').textContent=(step+1)+' / '+p.steps.length+' · '+(r.ns!==undefined?r.ns+' ns':'结果')
    for(const el of host.querySelectorAll('[data-cfg-event]'))el.setAttribute('aria-pressed',String(+el.dataset.cfgEvent===step))
    q('#cfgPrev').disabled=step===0
    q('#cfgNext').disabled=step===p.steps.length-1
    const empty=ex.id==='cfg-type'?'没有 CFG_PIN 采样记录':'没有这次 CFG_GET 重读'
    const labels=['正常组','故障组']
    q('.cfgStreams').innerHTML=here.map((rows,j)=>{
      const pins=logs[j].slice(0,step+1).flat().filter(r=>r.tag==='CFG_PIN')
      const changed=j&&rows.map(r=>r.raw).join()!==here[0].map(r=>r.raw).join()
      return `<div class="cfgBox" data-changed="${!!changed}">
       <div class="cfgLine"><b>${labels[j]}</b><small>${rows.map(r=>r.tag.replace('CFG_','')).join(' · ')||'缺少事件'}</small></div>
       <div class="cfgAct">${rows.length?rows.map(r=>`<div>${esc(explain(r))}</div>`).join(''):empty}</div>
       ${[0,1].map(lane=>{
         const hits=pins.filter(r=>+r.lane===lane)
         return `<div class="cfgLane" data-channel="${lane}" data-count="${hits.length}"><b>${lane} 号</b><div>${hits.map(hit=>`<span class="${rows.includes(hit)?'cfgNew':''}">${hit.data.toUpperCase()} <i>${hit.ns} ns</i></span>`).join('')||'暂无'}</div><small>${hits.length} 笔</small></div>`
       }).join('')}
      </div>`
    }).join('')
    q('#cfgNote').textContent=p.notes[step]
    q('#cfgRaw div').innerHTML=here.map((rows,j)=>`<div><b>${labels[j]}</b>${rows.map(r=>`<code>${r.line}　${esc(r.raw)}</code>`).join('')||`<p>${empty}</p>`}</div>`).join('')
  }
  host.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b||b.disabled)return
    if(b.id==='cfgFixture'){
      const range=[['CFG_PIN',8,16],['CFG_GET',46,53],['CFG_DRIVE',55,62],['CFG_SET',88,92],['RESULT',94,100]].find(([tag])=>tag===logs[0][step][0].tag)
      modal('<h2>fixture.sv · 双通道测试台</h2><p>第 3–17 行是接收端，第 46–62 行负责读取和发送，第 88–100 行发布配置并核对端口。</p><div class="codebody full">'+lines(fixture,range?.[1]||0,range?.[2]||0,true)+'</div>',true)
      const lit=document.querySelector('#dialog .lit')
      if(lit)document.querySelector('#dialog .codebody').scrollTop=lit.offsetTop-55
      return
    }
    const to={cfgDiff:p.first,cfgPin:p.pin,cfgPrev:step-1,cfgNext:step+1}[b.id]??Number(b.dataset.cfgEvent)
    if(!Number.isInteger(to)||!p.steps[to])return
    step=to
    render()
  })
  render()
  host.dataset.state='ready'
}

export function configWidget(ex,env){
  const id=++token
  requestAnimationFrame(async()=>{
    const host=document.querySelector('#configLab[data-token="'+id+'"]')
    if(!host)return
    try{
      const [normal,fault,fixture]=await Promise.all([ex.logKey,ex.faultLogKey,ex.fixtureKey].map(k=>env.text(k)))
      const [a,b]=await Promise.all([decode(ex,normal,false),decode(ex,fault,true)])
      const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(fixture.replace(/\r\n/g,'\n')))
      const hex=[...new Uint8Array(digest)].map(v=>v.toString(16).padStart(2,'0')).join('')
      need(normal.includes('SOURCE src/fixture.sv SHA256 '+hex)&&fault.includes('SOURCE src/fixture.sv SHA256 '+hex))
      if(host.isConnected)mount(host,ex,[a,b],fixture,env)
    }catch{
      if(host.isConnected){
        host.dataset.state='error'
        host.innerHTML='<p role="alert">无法核对测试台或正常与故障日志，请重新加载后再试。</p>'
      }
    }
  })
  return `<section id="configLab" data-token="${id}" data-state="loading">正在核对两份通道日志…</section>`
}
