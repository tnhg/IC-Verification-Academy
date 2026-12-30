// Compare exact archived configurations. Arbitrary path edits never become simulation records.
const lessons=['fac-type','fac-path','fac-order']
const titles=['改创建','补路径','调顺序','查 ALU']
const hashes={
  fixture:'ceafb60624281f5270eda3b9ff9d2299a61d26c45fa2b342e81e3e2e314cace6',
  'fac-type':'61ab0dfc191dfe5967d138b741e004c9d5dc9ccb01a94978b5d34bc94227b9d0',
  'fac-path':'d39aabb3beb1af81b5e22c3a5cea12830166ea21994e8820157c511bd41d6953',
  'fac-order':'d493f05a4b5c0ffbd9a57b2b5a83d18c4d5ecf4b7a4595720719bcd0bb4d8775'
}
const aluFiles={
  'add_test.svh':'751ba35384e80b19b722e363c7beaad050dc1aea542fdc3d4b698b2ae587568c',
  'random_test.svh':'258e46445690f58590a187600bd4e6736c9a4a6612eedb9ce8dc8a5c348193d4',
  'env.svh':'3b5cc26b7c82b569b471ba7ed307349de17ec05d13a4d31f6590297061616eef',
  'add_tester.svh':'3065bbe328b66cf993c19dbc1ab3c324b3718140e4c7a41fc7462223ab264672',
  'alu.log':'38700b65277f240fdfd4f0cd2c70ec56ba28c475d5b94c473867db8cf3ac6e2f'
}
let serial=0
// Local to this loaded page. The reader may leave for a full experiment and return.
const drafts=new WeakMap()
const initial=()=>({via:'new',path:'env.left',exact:false,alu:''})
function need(ok){if(!ok)throw Error('Factory reference mismatch')}
function one(list,pattern){
  const found=list.filter(v=>pattern.test(v.raw))
  need(found.length===1)
  return found[0]
}
function parse(rows,ex,fault){
  const begin=one(rows,/^FAC_BEGIN /)
  need(begin.raw.includes('case='+ex.id+' fault='+Number(fault)+' ')&&begin.raw.endsWith('requested=and_tester'))
  const rules=rows.filter(v=>v.raw.startsWith('FAC_RULE '))
  const row=one(rows,/^RESULT /)
  need(row.raw===(fault?ex.faultResult:ex.result))
  const sites=['ctrl','left','right'].map(site=>{
    const create=one(rows,new RegExp('^FAC_CREATE .*\\.'+site+' actual='))
    const call=one(rows,new RegExp('^FAC_CALL .* site='+site+' '))
    const type=create.raw.split('actual=')[1],value=call.raw.split(' y=')[1]
    need(create.n<call.n&&row.raw.includes(' '+site+'='+value+' '))
    need(({and_tester:2,add_tester:9,mul_tester:18,xor_tester:5})[type]===+value)
    return {site,create,call,type,value}
  })
  return {rules,sites,row}
}
async function read(db,text){
  const cases=lessons.map(id=>db.exercises.find(x=>x.id===id&&x.runner==='factorylab'))
  const project=db.projects.find(x=>x.id==='uvm-alu')
  need(project.commit==='b64fdf16bda2dfb3ab7eff975551c45f1d624c5c')
  const files={},tasks=[]
  function add(name,key,path,expected){
    need(key&&expected)
    tasks.push(async()=>{
      const raw=(await text(key)).replaceAll('\r\n','\n')
      const sum=new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(raw)))
      need([...sum].map(b=>b.toString(16).padStart(2,'0')).join('')===expected)
      files[name]=raw.trimEnd().split('\n').map((s,i)=>({n:i+1,raw:s,path}))
    })
  }
  add('fixture',cases[0].fixtureKey,'src/fixture.sv',hashes.fixture)
  for(const ex of cases){
    need(ex.fixtureKey===cases[0].fixtureKey)
    add(ex.id,ex.key,ex.file,hashes[ex.id])
    add(ex.id+'-ok',ex.logKey,ex.log,ex.logDigests[0])
    add(ex.id+'-bad',ex.faultLogKey,ex.faultLog,ex.logDigests[1])
  }
  for(const [name,hash] of Object.entries(aluFiles)){
    const log=name==='alu.log'
    const path=log?'logs/alu.log':'alu/tb/alu_classes/'+name
    add(name,log?project.logKey:project.files.find(f=>f.path===path)?.key,path,hash)
  }
  for(let i=0;i<tasks.length;i+=4)await Promise.all(tasks.slice(i,i+4).map(f=>f()))
  const runs=cases.map(ex=>['ok','bad'].map((suffix,i)=>{
    const rows=files[ex.id+'-'+suffix]
    need(rows[0].raw==='SOURCE src/fixture.sv SHA256 '+hashes.fixture)
    need(rows.some(v=>v.raw==='SOURCE '+ex.file+' SHA256 '+hashes[ex.id]))
    return parse(rows,ex,!!i)
  }))
  need(runs[1][0].rules[1].raw.includes('rel=env_h.left '))
  need(runs[1][1].rules[1].raw.includes('rel=env.left '))
  need(files['alu.log'][165].raw.includes('Running test random_test'))
  need(files['alu.log'][174].raw.includes('uvm_test_top.env.scoreboard_h'))
  return {files,runs}
}

function mount(host,{files,runs},{esc,ic,link},draft){
  let i=draft.step
  const {model,grades}=draft
  const $=s=>host.querySelector(s)
  const src=(file,...ns)=>ns.map(n=>files[file][n-1])
  const code=(...rows)=>'<div class="fdSource"><small>'+esc(rows[0].path)+'</small>'+
    rows.map(v=>'<div><i>L'+v.n+'</i><code>'+esc(v.raw.trimStart())+'</code></div>').join('')+'</div>'
  const numbered=(a,b)=>a.n-b.n
  const edit=(id,value,label)=>'<label for="'+id+'">'+label+'</label><input type="text" id="'+id+'" value="'+esc(value)+
    '" maxlength="100" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false">'
  const field=(id,via,name,k)=>'<button type="button" data-fd-via="'+id+'" aria-pressed="'+(via===id)+
    '"><b>'+name+'</b><code>'+esc(files['fac-type'][k-1].raw.trim())+'</code></button>'
  const order=()=>model.exact?[8,9]:[5,6]
  const intro=[
    ['先让左路用上类型覆盖','三路都请求 and_tester，输入都是 6 和 3。它按位与得到 2。ctrl 先创建，随后登记 add_tester 做加法。让 left 和 right 都得到 9，ctrl 保持 2。'],
    ['只给左路换成乘法','三路都通过工厂创建。类型规则默认做加法，现在只让 left 得到 18，right 仍得 9。this 是测试实例 uvm_test_top。读两条 create 里的引号，再补全相对路径。'],
    ['两条实例规则谁先匹配','目标是 left 用乘法得到 18，right 用异或得到 5。两条实例规则都在创建前登记，* 可以匹配任意名字。调换次序，保留两条规则。'],
    ['换到真实 ALU，名字从哪来','这次看 random_test。测试实例仍叫 uvm_test_top。按两次 create 的名字推导 tester 的完整实例路径，别把变量名当成实例名。']
  ]
  function task(){
    if(i===0)return code(...src('fac-type',3,5,13))+
      '<fieldset><legend>在登记和创建 right 之间，选一句创建 left</legend>'+
      field('new',model.via,'直接构造',7)+field('factory',model.via,'向工厂请求',10)+'</fieldset>'
    if(i===1)return code(...src('fixture',97,83,85,75))+
      edit('fdPath',model.path,'相对路径 rel，不含引号')+
      '<small>登记后的完整路径</small><code id="fdPreview"></code>'
    if(i===2)return '<div id="fdOrder">'+order().map((n,j)=>'<div><small>第 '+(j+1)+' 条</small><code>'+
      esc(files['fac-order'][n-1].raw.trim())+'</code></div>').join('')+
      '</div><button type="button" class="sub" id="fdSwap">交换登记顺序</button>'
    return code(...src('random_test.svh',4,12))+code(...src('env.svh',8,20))+
      edit('fdAlu',model.alu,'完整实例路径，含 uvm_test_top')
  }
  function grade(){
    if(i===0)return model.via==='factory'?'ok':'bad'
    if(i===1){
      if(model.path==='env_h.left')return 'ok'
      if(model.path==='env.left')return 'bad'
      return 'unknown'
    }
    if(i===2)return model.exact?'ok':'bad'
    return model.alu==='uvm_test_top.env.tester_h'?'ok':'unknown'
  }
  function hint(){
    if(i===3)return model.alu.includes('env_h')?'env_h 是接收句柄。看 random_test.svh 第 12 行，传给 create 的字符串是什么？':
      '从 uvm_test_top 开始，依次接上环境名和 tester 名，用英文句点分隔。'
    if(model.path.startsWith('uvm_test_top'))return 'this 已经提供父路径。看看上方拼出的路径，是否重复写了测试名？'
    if(model.path.includes('*'))return '通配符可能让右路也命中。目标只改左路，试着写出准确的实例名。'
    if(/["'“”\s]/.test(model.path))return '这里填的是字符串内容，请去掉引号和多余空格。'
    if(model.path==='left')return '先从测试实例走到环境实例，再走到 left。两次 create 给了什么名字？'
    return '从 this 对应的测试实例出发，把两层 create 的名字用英文句点连接起来。'
  }
  function alu(){
    return '<strong>路径推导正确</strong><p>random_test 创建的环境叫 env，add_test 才叫 env_h。两者用的局部句柄都叫 env_h。下列运行分别记录了两个计分板的路径和操作数量。</p>'+
      code(...src('alu.log',92,101,121,166,175,195))+
      '<p>计分板和 tester 在同一个环境中。日志能佐证父路径。tester 的完整路径来自创建语句，归档没有直接打印它的实际类型。</p>'+
      '<details><summary>为什么另一组只做加法？</summary>'+code(...src('add_test.svh',12,13))+code(...src('add_tester.svh',8,9,10))+
      '<p>add_test 先登记替换再建立环境。根据这份源码，工厂收到 random_tester 请求时会选 add_tester。操作码固定为加法，操作数仍能变化。</p></details>'
  }
  function trial(ok){
    const {rules,sites,row}=runs[i][ok?0:1],v=sites[1]
    const notes=[
      ['ctrl 在规则登记前已创建，仍是按位与。left 现在也向工厂请求，所以和 right 一起执行加法。','left 直接 new，绕过了登记过的替换。保留相同的句柄声明，改一处创建方式。'],
      ['父路径加 env_h.left 正好命中左路。右路不匹配这条实例规则，继续使用类型覆盖。','你填的 env.left 和实际的 env_h.left 相差 _h。没有匹配的实例规则，工厂会回到类型覆盖。'],
      ['左路先匹配乘法。右路跳过它，再匹配通配规则，仍然执行异或。','通配规则先匹配了左路。此处按登记顺序查找，路径写得更具体也不会自动排在前面。']
    ]
    const details=[...rules,...sites.map(s=>s.create),...sites.map(s=>s.call),row].sort(numbered)
    return '<strong>'+(ok?'满足目标 · 正常组':'还差一步 · 故障组')+'</strong><p>'+notes[i][ok?0:1]+'</p>'+
      '<div class="fdResults">'+sites.map(s=>'<div><b>'+s.site+'</b><span>'+s.type+'</span><b>'+s.value+'</b></div>').join('')+'</div>'+
      '<small>左路实测 · 0 ns 创建，10 ns 调用</small>'+code(v.create,v.call)+
      '<details id="fdProof"><summary>展开规则和三路原始记录</summary>'+code(...details)+'</details>'
  }
  const done=()=>grades.filter(g=>g==='ok').length
  function mark(){
    draft.step=i
    host.dataset.step=i+1
    host.dataset.done=done()
    $('#fdCount').textContent='已核对 '+done()+' / 4 · 刷新清空'
    host.querySelectorAll('[data-fd-step]').forEach((b,j)=>{
      b.setAttribute('aria-pressed',String(i===j))
      b.textContent=titles[j]+(grades[j]==='ok'?' ✓':'')
    })
  }
  function feedback(){
    const result=grades[i],ok=result==='ok'
    const panel=$('#fdFeedback')
    panel.dataset.result=result||'new'
    panel.innerHTML=!result?'':result==='unknown'?'<strong>'+(i===3?'再查创建语句':'这条输入没有实测归档')+'</strong><p>'+hint()+'</p>':
      i===3?alu():trial(ok)
    const next=grades.findIndex(x=>x!=='ok')
    $('#fdContinue').innerHTML=!ok?'':next<0?
      '<p>试着用自己的话解释一次覆盖。先说请求类型和实例名，再指出哪条规则在创建前生效，最后区分源码推导和运行记录。</p>'+
        link('lesson/job-fac-review','继续做工厂评审 '+ic('ArrowRight',15),'inline'):
      '<button type="button" id="fdNext" class="primary">下一项 · '+titles[next]+' '+ic('ArrowRight',15)+'</button>'
    mark()
  }
  function draw(move=false){
    const text=intro[i]
    $('#fdStage').innerHTML='<h3 tabindex="-1" id="fdTitle">'+text[0]+'</h3><p>'+text[1]+'</p>'+
      '<form id="fdForm">'+task()+'<button id="fdCheck" type="submit" class="primary">'+(i===3?'核对路径推导':'查对应的实测记录')+'</button></form>'+
      '<div id="fdFeedback" role="status"></div><div id="fdContinue"></div><div class="fdEnd">'+
      (i===3?link('project/uvm-alu','读 ALU 项目源码','inline'):link('practice/'+lessons[i],'逐步回放这组实验','inline'))+
      '<small id="fdCount"></small><button type="button" class="more" id="fdReset">重置这 4 步</button></div>'
    if(i===1)$('#fdPreview').textContent='uvm_test_top.'+model.path
    feedback()
    if(move){
      $('#fdTitle').focus({preventScroll:true})
      $('#fdTabs').scrollIntoView({block:'start'})
    }
  }
  host.innerHTML='<details id="fdGuide"><summary><strong>给左路换一种运算</strong><small>工厂覆盖练习 · 4 步 · 约 6 分钟</small></summary>'+
    '<p>前三步对照课堂中实际运行过的两种写法。最后一步换到 ALU 项目。这里只读归档，不编译输入的文字。</p>'+
    '<div id="fdTabs" role="group" aria-label="选择练习">'+titles.map((t,j)=>'<button data-fd-step="'+(j+1)+'" type="button">'+t+'</button>').join('')+
    '</div><div id="fdStage"></div></details>'
  $('#fdGuide').open=draft.open
  $('#fdGuide').addEventListener('toggle',e=>{if(host.isConnected)draft.open=e.target.open})
  host.addEventListener('input',event=>{
    const el=event.target
    if(el.id==='fdPath'){
      model.path=el.value
      $('#fdPreview').textContent='uvm_test_top.'+model.path
    }else if(el.id==='fdAlu')model.alu=el.value
    else return
    grades[i]='';feedback()
  })
  host.addEventListener('click',event=>{
    const b=event.target.closest('button')
    if(!b)return
    if(b.id==='fdReset'){
      i=0
      Object.assign(model,initial())
      grades.fill('')
      draw(true)
    }else if(b.dataset.fdStep||b.id==='fdNext'){
      i=b.id==='fdNext'?grades.findIndex(x=>x!=='ok'):Number(b.dataset.fdStep)-1
      draw(true)
    }else if(b.dataset.fdVia){
      model.via=b.dataset.fdVia
      host.querySelectorAll('[data-fd-via]').forEach(e=>e.setAttribute('aria-pressed',String(e===b)))
      grades[i]='';feedback()
    }else if(b.id==='fdSwap'){
      model.exact=!model.exact
      grades[i]='';draw()
      $('#fdSwap').focus({preventScroll:true})
    }
  })
  host.addEventListener('submit',event=>{
    event.preventDefault()
    grades[i]=grade()
    feedback()
    const fb=$('#fdFeedback')
    if(fb.getBoundingClientRect().top>innerHeight*0.55)fb.scrollIntoView({block:'start'})
  })
  draw()
  host.dataset.state='ready'
}

export function factoryDesk(db,{text,esc,ic,link}){
  const id=++serial
  requestAnimationFrame(async()=>{
    const host=document.querySelector('#factoryDesk[data-view="'+id+'"]')
    if(!host)return
    try{
      const records=await read(db,text)
      if(!host.isConnected)return
      if(!drafts.has(db))drafts.set(db,{step:0,open:false,model:initial(),grades:['','','','']})
      mount(host,records,{esc,ic,link},drafts.get(db))
    }catch{
      if(!host.isConnected)return
      host.dataset.state='error'
      host.innerHTML='<p role="alert">无法核对课堂或 ALU 的源码与实测归档，请刷新后再试。</p>'
    }
  })
  return '<section id="factoryDesk" data-view="'+id+'" data-state="loading">正在核对工厂实验与 ALU 归档…</section>'
}
