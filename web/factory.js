// The rule selection is reconstructed from the registration order.
// The component type and operation result are observed independently.
let serial=0
const sites=['ctrl','left','right']
const chips={ctrl:'对照',left:'左路',right:'右路'}
const operations={
  and_tester:['按位与','6 & 3',2],add_tester:['加法','6 + 3',9],
  mul_tester:['乘法','6 × 3',18],xor_tester:['异或','6 ^ 3',5]
}
const plans={
  'fac-type':{
    task:'先创建 ctrl，再登记加法替换。对照后创建的 left 和 right，哪一路真正经过了工厂？',
    intro:'三个句柄都声明成 and_tester。操作数固定为 6 和 3。注意 0 ns 的记录也有先后顺序。',
    ctrl:'ctrl 创建时还没有类型规则。登记规则不会改写它已经指向的对象。',
    left:'两组路径一样。正常组的 left 经过工厂，故障组直接 new，实际类型仍是 and_tester。',
    right:'两组的 right 都经过工厂。它们都命中加法规则，可以排除规则没有登记的猜想。',
    final:'只改了 left 的创建方式。对照路和右路结果不变。'
  },
  'fac-path':{
    task:'类型规则要求加法，左路另有乘法例外。请把登记的相对路径与实际组件路径逐段对齐。',
    intro:'实际环境名是创建时传入的 env_h。by_path 的父参数是测试组件 this，完整名为 uvm_test_top。',
    ctrl:'ctrl 是测试组件的直接子组件。两组的实例规则都没有选中它，继续走类型规则。',
    left:'故障组登记的是 env.left，而实际路径包含 env_h.left。左路没有命中实例规则，仍能通过类型规则创建加法组件。',
    right:'实例规则针对左路。检查右路也很重要，能确认例外没有波及其他组件。',
    final:'两组都登记了乘法例外，但只有路径正确的一组在左路执行乘法。'
  },
  'fac-order':{
    task:'左路要求乘法，环境里的其他组件要求异或。比较两条实例规则的登记次序，找出先命中的一条。',
    intro:'三个句柄都请求 and_tester。通配符 * 可以匹配多个名字。先写下你认为左路会采用的规则。',
    ctrl:'ctrl 的父级是测试组件，不在 env_h 下。两条实例规则都没有命中，采用加法类型规则。',
    left:'两条实例规则都能匹配 left。普通创建按登记顺序采用第一条匹配项。故障组先遇到通配规则，左路改做异或。',
    right:'右路只命中通配规则。两组右路都做异或，说明要核对的不只是规则是否存在。',
    final:'两组的规则集合相同。先登记精确规则，才能把左路从这条通配规则中单独区分出来。'
  }
}
const check=ok=>{if(!ok)throw Error('Invalid factory evidence')}
const normal=s=>s.replace(/\r\n/g,'\n')
async function digest(s){
  const buf=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(normal(s)))
  return Array.from(new Uint8Array(buf),v=>v.toString(16).padStart(2,'0')).join('')
}
function decode(raw,ex,j){
  const rows=[]
  normal(raw).split('\n').forEach((s,i)=>{
    let tag=''
    if(/^FAC_\w+ /.test(s))tag=s.split(' ')[0].slice(4)
    else if(/^RESULT /.test(s))tag='RESULT'
    else if(/^UVM_ERROR .*\[FAC_CHECK\]/.test(s))tag='CHECK'
    if(tag)rows.push({tag,line:i+1,raw:s,...Object.fromEntries([...s.matchAll(/\b(\w+)=(\S+)/g)].map(m=>[m[1],m[2]]))})
  })
  check(rows[0].case===ex.id&&+rows[0].fault===j&&rows[0].requested==='and_tester')
  const actions=[],rules=[],made={},answers={}
  let instances=0
  for(const r of rows){
    let site='',title=''
    if(r.tag==='CHECK'){
      check(j&&rows.at(-1)===r)
      actions.at(-1).raw.push(r)
      continue
    }
    if(r.tag==='BEGIN')title='环境'
    else if(r.tag==='RULE'){
      const isType=r.kind==='type'
      title=isType?'类型':'实例 '+(++instances)
      rules.push({name:title,target:r.target,path:isType?'':r.parent+'.'+r.rel})
    }else if(r.tag==='CREATE'){
      site=r.path.split('.').at(-1)
      check(sites.includes(site)&&!made[site])
      title='建'+chips[site]
      const selected=r.via==='new'?null:rules.find(rule=>rule.path&&
        (rule.path.endsWith('*')?r.path.startsWith(rule.path.slice(0,-1)):rule.path===r.path))||rules.find(rule=>!rule.path)
      check((selected?.target||'and_tester')===r.actual)
      made[site]={type:r.actual,via:r.via,selected,path:r.path}
    }else if(r.tag==='CALL'){
      site=r.site
      title='算'+chips[site]
      check(made[site]&&operations[made[site].type][2]===+r.y&&answers[site]===undefined)
      answers[site]=r.y
    }else if(r.tag==='RESULT'){
      check(r.raw===(j?ex.faultResult:ex.result)&&sites.every(k=>r[k]===answers[k]))
      title='核对'
    }else throw Error('Unknown factory event')
    actions.push({r,title,site,raw:[r],rules:[...rules],made:{...made},answers:{...answers}})
  }
  check(actions.at(-1).r.tag==='RESULT'&&actions.at(-1).raw.length===j+1)
  return actions
}
function panel(s,j,esc){
  const {site,r,made,answers,rules}=s,current=made[site]
  const chosen=current?.selected
  let note=''
  if(r.tag==='BEGIN')note='请求 and_tester · 环境 '+r.env
  if(r.tag==='RULE')note=r.kind==='type'?'登记类型规则':'登记实例规则，父级为 '+r.parent
  if(r.tag==='CREATE')note=r.path+' · '+(r.via==='new'?'直接 new，未查工厂':chosen?'工厂选中'+chosen.name+'规则':'工厂保留请求类型')
  if(r.tag==='CALL')note=site+' · '+operations[current.type][1]+' = '+r.y
  if(r.tag==='RESULT')note=j?'FAC_CHECK 报错，左路偏离计划':'三路运算均符合计划'
  const rule=(v,i)=>`<div class="facRule" data-picked="${v===chosen}"><b>${esc(v.name)}</b><span>${esc(v.path?v.path.slice('uvm_test_top.'.length):'and_tester')} → ${esc(v.target)}</span></div>`
  const component=k=>{
    const item=made[k]
    return `<div class="facItem" data-site="${k}" data-active="${k===site}" data-type="${item?.type||''}">
      <b>${k}</b><span>${item?esc(item.type):'未创建'}</span><strong>${answers[k]??'—'}</strong></div>`
  }
  return `<div class="facBox">
    <div class="facHead"><b>${j?'故障组':'正常组'}</b><small>${r.ns??r.end_ns} ns</small></div>
    <div class="facRules">${rules.map(rule).join('')||'<small>还没有登记替换</small>'}</div>
    <div class="facItem facLabels"><span>组件</span><span>实际类型</span><span>结果</span></div>
    ${sites.map(component).join('')}
    <p class="facAction">${esc(note)}</p>
  </div>`
}
function explain(s,plan){
  const {r,site,made}=s
  if(r.tag==='BEGIN')return plan.intro
  if(r.tag==='RULE'){
    if(r.kind==='type')return '登记完成。之后工厂收到 and_tester 请求时，若没有适用的实例替换，就会选 add_tester。'
    if(plan===plans['fac-path'])return '规则中的相对路径要接在 uvm_test_top 后面。两条记录只差 _h，创建左路时再检查是否匹配。'
    return '实例规则按登记顺序列出。每次创建先查实例规则，再考虑类型规则。判断哪一条最早匹配当前路径。'
  }
  if(r.tag==='CREATE')return plan[site]
  if(r.tag==='CALL')return chips[site]+'开始调用虚方法。正常组的 '+made[site].type+' 执行'+operations[made[site].type][0]+'。对照两组的运算和结果。'
  return plan.final+' 以上均为测试台中的固定运算，没有驱动项目的硬件。'
}
function mount(host,ex,logs,fixture,{ic,esc,modal,lines}){
  const plan=plans[ex.id],steps=logs[0],last=steps.length-1
  const diff=steps.findIndex((s,i)=>i&&s.r.raw!==logs[1][i].r.raw)
  const create=steps.findIndex(s=>s.site==='left'&&s.r.tag==='CREATE')
  const call=steps.findIndex(s=>s.site==='left'&&s.r.tag==='CALL')
  check(diff>0&&diff<=create&&create<call&&call<last&&logs[1].length===steps.length)
  const q=s=>host.querySelector(s)
  let step=0
  const nav=(id,name,label)=>`<button id="${id}" class="sub" aria-label="${label}">${ic(name,16)}</button>`
  host.innerHTML=`<div class="facTitle"><h3>${ic('Workflow',18)}工厂选择与实际运算</h3><button id="facFixture" class="more">${ic('FileCode',15)}共用测试台</button></div>
    <p>${plan.task}</p>
    <div class="facSteps" role="group" aria-label="选择一条创建或调用记录">${steps.map((s,i)=>`<button data-fac-step="${i}">${s.title}<small>${s.r.ns??s.r.end_ns} ns</small></button>`).join('')}</div>
    <div class="facNav">${nav('facPrev','ChevronLeft','上一步')}<b id="facStamp"></b>${nav('facNext','ChevronRight','下一步')}
      <button id="facDiff" class="sub">首处分歧</button><button id="facCreate" class="sub">创建左路</button><button id="facCall" class="sub">左路运算</button><button id="facResult" class="sub">最终检查</button></div>
    <div class="facStreams"></div>
    <p id="facNote" role="status"></p>
    <details id="facRaw"><summary>核对这一步的原始日志</summary><div></div></details>
    <small>XSim 2023.2 · UVM 1.2　规则路径省略共同前缀 uvm_test_top.。高亮规则根据登记顺序推演，实际类型和十进制结果取自日志。</small>`
  function render(){
    const here=logs.map(log=>log[step])
    for(const [key,i] of Object.entries({change:diff,create,call,report:last}))host.dataset[key]=String(step===i)
    host.dataset.step=String(step)
    for(const b of host.querySelectorAll('[data-fac-step]'))b.setAttribute('aria-pressed',String(+b.dataset.facStep===step))
    q('#facPrev').disabled=step===0
    q('#facNext').disabled=step===last
    q('#facStamp').textContent=(step+1)+' / '+steps.length+' · '+steps[step].title
    q('.facStreams').innerHTML=here.map((s,j)=>panel(s,j,esc)).join('')
    q('.facBox:last-child').dataset.changed=String(step>=diff)
    q('#facNote').textContent=explain(here[0],plan)
    q('#facRaw>div').innerHTML=here.map((s,j)=>`<div><b>${j?'故障组':'正常组'}</b>${s.raw.map(r=>`<code>${r.line}　${esc(r.raw)}</code>`).join('')}</div>`).join('')
  }
  host.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b||b.disabled)return
    if(b.id==='facFixture'){
      const tag=steps[step].r.tag
      const [a,z]=tag==='RULE'?[69,78]:tag==='CREATE'?[64,67]:tag==='CALL'?[108,118]:tag==='RESULT'?[121,129]:[93,106]
      modal('<h2>fixture.sv · 共用测试台</h2><p>第 6–44 行定义四种运算，第 64–87 行记录类型、登记规则和创建组件，第 108–129 行执行并检查。</p><div class="codebody full">'+lines(fixture,a,z,true)+'</div>',true)
      const lit=document.querySelector('#dialog .lit')
      if(lit)document.querySelector('#dialog .codebody').scrollTop=lit.offsetTop-55
      return
    }
    const to={facPrev:step-1,facNext:step+1,facDiff:diff,facCreate:create,facCall:call,facResult:last}[b.id]??Number(b.dataset.facStep)
    if(!Number.isInteger(to)||to<0||to>last)return
    step=to
    render()
  })
  render()
  host.dataset.state='ready'
}
export function factoryWidget(ex,env){
  const token=++serial
  requestAnimationFrame(async()=>{
    const host=document.querySelector('#factoryLab[data-fac-token="'+token+'"]')
    if(!host)return
    try{
      const [a,b,fixture,source]=await Promise.all([ex.logKey,ex.faultLogKey,ex.fixtureKey,ex.key].map(key=>env.text(key)))
      const sums=await Promise.all([a,b,fixture,source].map(digest))
      const records=[a,b].map((s,j)=>{
        check(sums[j]===ex.logDigests[j])
        check(normal(s).startsWith('SOURCE src/fixture.sv SHA256 '+sums[2]+'\n'))
        check(normal(s).includes('\nSOURCE '+ex.file+' SHA256 '+sums[3]+'\n'))
        return decode(s,ex,j)
      })
      if(host.isConnected)mount(host,ex,records,fixture,env)
    }catch{
      if(host.isConnected){
        host.dataset.state='error'
        host.innerHTML='<p role="alert">无法核对工厂记录与源码，请重新加载后再试。</p>'
      }
    }
  })
  return '<section id="factoryLab" data-fac-token="'+token+'" data-state="loading">正在核对工厂创建记录…</section>'
}
