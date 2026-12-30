// Three different environments. Never merge their samples into one run.
const records = {
  normal: ['firstuvm','logs/normal.log','cb3a8ac9985d51dcbd8008dc4a7b040c6e9593d5cd8a645ab67dc4615a0f30d4'],
  drop:   ['firstuvm','logs/drop.log','575e3e835a311b7de1a6675d1ed5e3908f87f4beb08de939360330fda0629993'],
  room:   ['firstuvm','src/classroom.sv','4692fc3b3c02718bbeb1072601f99b40d91d62eacf3d1db9affc1e879fe2f24c'],
  seed:   ['memuvm','logs/seed-1.log','4edb1c4bb2b8d6158f05243afcfd02826ba73c84ab9a4832a762ec08a7eab37f'],
  mem:    ['memuvm','vendor/memuvm/tb/mem_pkg.sv','2ae27f79d4792dab1d240bb2f1e363fd54c50031a495b0412b5bb1b35dcb02cd'],
  add:    ['uvm-alu','logs/alu.log','38700b65277f240fdfd4f0cd2c70ec56ba28c475d5b94c473867db8cf3ac6e2f'],
  pins:   ['uvm-alu','alu/tb/alu_if.sv','3e280572def41cd6245cb4615f2ac1cbfedf275facd7565118f10d2ce1de96be'],
  env:    ['uvm-alu','alu/tb/alu_classes/env.svh','3b5cc26b7c82b569b471ba7ed307349de17ec05d13a4d31f6590297061616eef'],
  sb:     ['uvm-alu','alu/tb/alu_classes/scoreboard.svh','3a4a2536878ad38a2a1be3b33e5af679ca099c1e819bb8d341726fb70ccdf962'],
  probe:  ['uvm-alu','checks/alu.sv','a887254d48e041977a63b6eb43d28b0d9a9cbe9b507f412984f40c50cdd261d6']
}
let serial=0
function need(ok){if(!ok) throw Error('Unexpected week 6 record')}
async function read(db,text){
  const ram=db.assembly
  const projects=Object.fromEntries(db.projects.map(p=>[p.id,p]))
  need(ram.project==='ram'&&ram.commit==='d5a1ee7f30d06dfbb910a0aea5444253d8471245')
  need(projects.memuvm.commit==='1136d6a60fa5af10bf1f68e56295c76fc62ff179')
  need(projects['uvm-alu'].commit==='b64fdf16bda2dfb3ab7eff975551c45f1d624c5c')
  const rows={}
  await Promise.all(Object.entries(records).map(async ([name,[id,path,digest]])=>{
    const p=projects[id]
    const key=id==='firstuvm'?(path===ram.source?ram.sourceKey:ram.cases.find(c=>c.log===path)?.key):
      name==='add'?p.logKey:p.files.find(f=>f.path===path)?.key
    need(key)
    const data=(await text(key)).replaceAll('\r\n','\n')
    const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(data))
    need([...new Uint8Array(bytes)].map(n=>n.toString(16).padStart(2,'0')).join('')===digest)
    rows[name]=['',...data.trimEnd().split('\n')] // one-based source lines
  }))
  return rows
}

function cards(r){
  const [,end,sent,seen]=r.normal[83].match(/^LAB_SEQ_END ns=(\d+) sent=(\d+) samples=(\d+)$/)
  const [,time,last]=r.normal[87].match(/^LAB_DROP ns=(\d+) samples=(\d+)$/)
  const [,w,rd,rst,total]=r.seed[18].match(/PASS: writes=(\d+) reads=(\d+) resets=(\d+) checked_ops=(\d+)$/)
  const [,a,b,y]=r.add[94].match(/^ALU_TRACE sample=1 a=(\d+) b=(\d+) result=(\d+)$/)
  need(+last===+sent&&+seen+1===+sent&&+time>+end&&r.drop[86].includes('compared='+seen+' errors=0'))
  need(+w + +rd===+total&&r.seed[17].includes('Running test mem_test'))
  need(r.add[92].includes('Running test add_test')&&+a + +b===+y&&r.add[121].includes('n=10000 add=10000'))
  return [
    {
      title:'双口 RAM',label:'第 5 周 · ram_test 正常组',
      facts:'写地址和读地址分开。最后一笔只读地址 6。序列在 '+end+' ns 发完，驱动器已送 '+sent+' 笔，监视器只发布了 '+seen+' 笔。',
      ask:'可以在 '+end+' ns 结束吗？',
      choices:['可以，最后一次驱动已完成','还要等最后一次发布并核对比较数','只要当前数据错误数为 0 就可以'],
      answer:1,
      help:['驱动器负责送请求。检查返回值的是谁？',null,'若第 4 笔根本没有参加比较，数据错误数会增加吗？'],
      why:'正常组在上升沿收地址，等 2 ns 再读数据。第 '+last+' 笔到 '+time+' ns 才发布并比较。另一次提前结束的实验只比较了 '+seen+' 笔，虽然 errors=0，仍报 MISSING_SAMPLE。',
      proof:[['normal','正常组 · 最后一次读取',82,83,85,86,87,89],['drop','提前结束组 · 独立运行',84,86,87],['room','监视器与结束检查',84,85,87,89,90,93,94,165,167,172,173,174,175]],
      more:['lesson/memuvm-path/week-6','比较两种 RAM 的端口']
    },
    {
      title:'单口 RAM',label:'第 6 周 · mem_test · seed 1',
      facts:'读写共用地址，每次请求选读或写。这次 UVM 归档有 '+w+' 次写、'+rd+' 次读，另采到 '+rst+' 个复位周期。',
      ask:'计分板的 checked_ops 算几笔有效请求？',
      choices:[rd+'，只统计读',(+total + +rst)+'，读写和复位都统计',total+'，统计有效读和写'],
      answer:2,
      help:['写入也要更新参考存储器。沿着 checked_ops++ 往下读。','复位期间会检查输出。沿着 reset 分支找一找 return。',null],
      why:'上升沿收请求，1 ps 后读响应。复位和空闲都在计数前返回。写也计入，所以 '+w+' + '+rd+' = '+total+'。最后要等 checked_ops 达到计划的操作数，再核对错误。这里用的是完整 UVM 运行，和项目页的短探针分别计时。',
      proof:[['seed','完整 UVM 运行 · seed 1',17,18],['mem','监视器、计分板与等待条件',68,70,71,72,73,75,76,77,116,117,122,129,131,132,133,135,255,256]],
      more:['lesson/memuvm-reset/week-6','追踪复位期间的写入']
    },
    {
      title:'ALU',label:'第 6 周 · add_test · seed 1',
      facts:'第一笔加法的独立探针记录是 '+a+' + '+b+' = '+y+'。UVM 另设两条同名的 cmd_f 队列。驱动器拿走计划命令后，命令监视器还会观察引脚。',
      ask:'结果到达时，计分板应从哪儿取命令配对？',
      choices:['从 scoreboard_h.cmd_f 取已观察到的命令','从环境的 cmd_f 再取一次计划命令','从 ALU_CHECK 的 pending 取命令'],
      answer:0,
      help:[null,'环境的队列负责把命令交给驱动器。谁记录了真正上总线的命令？','pending 是独立探针的忙标志。它能保存一串命令吗？'],
      why:'start 开始时，命令监视器把所见命令送入计分板的队列。done 到来时，结果触发 write，取最早的命令重算。另看独立探针，n=10000 表示一万次结果通过检查，pending=0 表示探针没有待完成操作。要判断队列是否清空，还需单独检查队列。',
      proof:[['env','两条队列的接线',29,30,31,32],['pins','监视器触发点',26,27,28,30,31,32,37,38,39,41,42,43],['sb','计分板取命令，再比较',18,22,23,26,27,28],['add','独立探针 · 仅看 add_test',92,94,121,126],['probe','探针计数与忙标志',31,32,33,34,36,40]],
      more:['lesson/uvm-fifo/week-6','读两条 cmd_f 的源码']
    }
  ]
}

function mount(root,rows,{esc,ic,link}){
  const items=cards(rows)
  const picked=[-1,-1,-1],passed=i=>picked[i]===items[i].answer
  let index=0
  const details=(part,caption,...lines)=>'<div class="wbPiece"><b>'+esc(caption)+'</b><small>'+esc(records[part][1])+'</small>'+
    lines.map(n=>'<div><i>L'+n+'</i><code>'+esc(rows[part][n])+'</code></div>').join('')+'</div>'
  root.innerHTML='<details id="wbGuide"><summary><strong>从 RAM 到 ALU，哪一笔算完成？</strong><small>3 个判断 · 约 4 分钟 · 看归档即可</small></summary>'+
    '<div class="wbTabs" role="group" aria-label="查看三个独立环境"></div><div id="wbCard"></div></details>'
  const tabs=root.querySelector('.wbTabs')
  const card=root.querySelector('#wbCard')
  const paint=(move=false)=>{
    const item=items[index],choice=picked[index],ok=passed(index)
    const remaining=items.findIndex((_,i)=>!passed(i))
    root.dataset.step=index+1
    root.dataset.done=items.filter((_,i)=>passed(i)).length
    tabs.innerHTML=items.map((x,i)=>'<button type="button" data-wb-step="'+(i+1)+'" aria-pressed="'+(index===i)+'">'+x.title+
      (passed(i)?'<span aria-label="已答对"> ✓</span>':'')+'</button>').join('')
    card.innerHTML='<small tabindex="-1" id="wbCaption">'+esc(item.label)+'</small><p>'+esc(item.facts)+'</p>'+
      '<div role="group" aria-labelledby="wbQuestion"><strong id="wbQuestion">'+esc(item.ask)+'</strong>'+
      item.choices.map((s,i)=>'<button type="button" class="wbOption" data-wb-answer="'+i+'" aria-pressed="'+(i===choice)+'">'+
        '<b>'+('ABC'[i])+'</b><span>'+esc(s)+'</span></button>').join('')+'</div>'+
      '<div id="wbFeedback" role="status" data-result="'+(choice<0?'new':ok?'right':'retry')+'">'+
        (choice<0?'':ok?'<strong>判断正确</strong> '+esc(item.why):'<strong>再想想</strong> '+esc(item.help[choice]))+'</div>'+
      (choice<0?'':'<details id="wbEvidence"><summary>展开核对日志和源码</summary>'+item.proof.map(args=>details(...args)).join('')+'</details>')+
      (remaining<0?'<p class="wbRecap">三处都已核对。挑两处，用自己的话写出何时采样、还欠几笔、凭哪行记录判断。这里不会改动作品。</p><button type="button" class="primary" id="wbWrite">去写第 6 周作品 '+ic('ArrowDown',15)+'</button>':
        ok?'<button type="button" class="primary" id="wbNext">继续看'+items[remaining].title+' '+ic('ArrowRight',15)+'</button>':'')+
      '<div class="wbFoot">'+link(...item.more,'inline')+'<small>已核对 '+root.dataset.done+' / 3 · 仅本页</small></div>'
    if(move){
      const current=root.querySelector('#wbCaption')
      current.focus({preventScroll:true})
      tabs.scrollIntoView({block:'start'})
    }
  }
  root.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b)return
    if(b.id==='wbWrite'){
      const work=document.querySelector('#work[data-week="5"]')
      if(work){work.focus({preventScroll:true});work.scrollIntoView({block:'center'})}
      return
    }
    if(b.dataset.wbAnswer!=null){
      const chosen=Number(b.dataset.wbAnswer)
      picked[index]=chosen
      paint()
      card.querySelector('[data-wb-answer="'+chosen+'"]').focus({preventScroll:true})
      const fb=root.querySelector('#wbFeedback')
      if(fb.getBoundingClientRect().bottom>innerHeight-42)fb.scrollIntoView({block:'center'})
      return
    }
    if(b.id==='wbNext'||b.dataset.wbStep){
      index=b.id==='wbNext'?items.findIndex((_,i)=>!passed(i)):Number(b.dataset.wbStep)-1
      paint(true)
    }
  })
  paint()
  root.dataset.state='ready'
}

export function bridgeWidget(db,{text,esc,ic,link}){
  const view=++serial
  queueMicrotask(async()=>{
    const host=document.querySelector('#weekBridge[data-view="'+view+'"]')
    if(!host)return
    try{
      const rows=await read(db,text)
      if(host.isConnected)mount(host,rows,{esc,ic,link})
    }catch{
      if(!host.isConnected)return
      host.dataset.state='error'
      host.innerHTML='<p role="alert">三组源码或记录未通过核对，暂时无法练习。刷新后重试，仍可查看本周课程。</p>'
    }
  })
  return '<section id="weekBridge" data-view="'+view+'" data-state="loading">正在核对 RAM 和 ALU 的归档…</section>'
}
