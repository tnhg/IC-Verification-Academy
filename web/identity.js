// The project log contains three separate UVM launches, followed by a non-UVM test.
const commit='00e88d7953ab3ec5e8b3f91d53b68b8742597903'
const receipts=[
 ['logs/async.log','e24b77361505d0196bc862eae06faf803cf61662d0355ff6c4f15d5d892cf51c'],
 ['async/tb/uvm/tb_top.sv','321973586d6fa7919ff1d1c17253fd64b365e991674608d9be7604fe7c28665b'],
 ['async/tb/uvm/fifo_tests.svh','f0fdf17c2387637b51dcf085bd068c253fba8bd74addfcfdf8d00b89485f9fd4'],
 ['async/tb/uvm/fifo_env.svh','014b69265695920f53beada7c6895acf728718ab1b6279572bb6fcbea4ea04aa']
]
const labels={fifo_random_test:'随机',fifo_full_test:'偏满',fifo_empty_test:'偏空'}
let serial=0
function check(ok){if(!ok)throw Error('Unexpected FIFO evidence')}
async function verified(project,text){
 check(project.id==='uvm-async'&&project.commit===commit)
 return Promise.all(receipts.map(async([path,hash],i)=>{
   const key=i===0?project.logKey:project.files.find(f=>f.path===path)?.key
   check(key)
   const raw=(await text(key)).replaceAll('\r\n','\n')
   const bytes=new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(raw)))
   check(Array.from(bytes,x=>x.toString(16).padStart(2,'0')).join('')===hash)
   return raw.trimEnd().split('\n').map((s,j)=>({file:i,n:j+1,s}))
 }))
}

// Each match has an unambiguous original line. Parse within one launch at a time.
function one(lines,pattern){
 const hits=lines.filter(x=>pattern.test(x.s))
 check(hits.length===1)
 const row=hits[0]
 return {...row,values:row.s.match(pattern).slice(1)}
}
function records([log,top,tests,env]){
 const launch=one(top,/^\s*run_test\("(\w+)"\);$/)
 const base=one(tests,/^class (\w+) extends uvm_test;$/)
 const tree=one(tests,/^\s*uvm_top\.print_topology\(\);$/)
 const wrLink=one(env,/^\s*wagt\.mon\.ap\.connect\(sb\.wr_imp\);$/)
 const rdLink=one(env,/^\s*ragt\.mon\.ap\.connect\(sb\.rd_imp\);$/)
 const starts=log.filter(x=>x.s.startsWith('$ xsim uvm_lab '))
 check(starts.length===3&&log.at(-1).s==='PASS ALL')
 return starts.map(({n},i)=>{
   const name=Object.keys(labels)[i]
   const type=one(tests,new RegExp('^class '+name+' extends (\\w+);$'))
   check(type.values[0]===base.values[0])
   const end=one(log,new RegExp('^PASS '+name+' \\| (\\d+) matched, (\\d+) blocked writes, (\\d+) ignored reads$'))
   check(n<end.n&&end.n<(starts[i+1]?.n??log.length))
   const part=log.slice(n-1,end.n)
   const row=re=>one(part,re)
   const tool=row(/^\*+ xsim v([\d.]+) /)
   const lib=row(/^UVM-([\d.]+)$/)
   const cmd=row(/^# xsim \{uvm_lab\} -testplusarg UVM_TESTNAME=(\w+) -testplusarg WCLK_PERIOD=(\d+) -testplusarg RCLK_PERIOD=(\d+) .* -sv_seed (\d+)$/)
   const clocks=row(/^tb_top: wclk=(\d+)ns rclk=(\d+)ns$/)
   const test=row(/\[RNTST\] Running test (\w+)\.\.\.$/)
   const topo=row(/\[UVMTOP\] UVM testbench topology:$/)
   const header=row(/^Name\s+Type\s+Size\s+Value$/)
   const instance=row(/^(uvm_test_top)\s+(\w+)\s+-\s+@\d+/)
   const envRow=row(/^  env\s+fifo_env\s/)
   const rAgent=row(/^    ragt\s+rd_agent\s/)
   const rMon=row(/^      mon\s+rd_monitor\s/)
   const sb=row(/^    sb\s+fifo_scoreboard\s/)
   const wAgent=row(/^    wagt\s+wr_agent\s/)
   const wMon=row(/^      mon\s+wr_monitor\s/)
   const settings=row(/\[TEST\] (\w+): (\d+) writes, wr_delay=(\[\d+:\d+\]) rd_delay=(\[\d+:\d+\])$/)
   const wr=row(/uvm_test_top\.env\.wagt\.mon \[WRMON\] writes accepted=(\d+) dropped\(full\)=(\d+)/)
   const rd=row(/uvm_test_top\.env\.ragt\.mon \[RDMON\] reads accepted=(\d+) ignored\(empty\)=(\d+)/)
   const compare=row(/uvm_test_top\.env\.sb \[SB\] matches=(\d+) mismatches=(\d+)/)
   const error=row(/^UVM_ERROR\s+:\s+0$/),fatal=row(/^UVM_FATAL\s+:\s+0$/)
   const probe=row(/^FIFO_CHECK fill=\d+ blocked=(\d+) drain=\d+ ignored=(\d+)$/)
   const [actual,w,r,seed]=cmd.values
   const [matched,blocked,ignored]=end.values
   check([actual,test.values[0],instance.values[1],settings.values[0]].every(t=>t===name))
   check(w===clocks.values[0]&&r===clocks.values[1])
   check([wr.values[0],rd.values[0],compare.values[0]].every(x=>x===matched)&&compare.values[1]==='0')
   check(+matched + +blocked===+settings.values[1]&&blocked===wr.values[1]&&ignored===rd.values[1])
   check(blocked===probe.values[0]&&ignored===probe.values[1])
   const raw=[tool,cmd,lib,clocks,test,topo,header,instance,envRow,rAgent,rMon,sb,wAgent,wMon,settings,rd,compare,wr,error,fatal,probe,end]
   check(raw.every((x,j)=>!j||raw[j-1].n<x.n))
   return {name,seed,w,r,matched,blocked,ignored,cmd,settings,tool,lib,clocks,test,topo,instance,wr,rd,compare,end,
     raw,source:[launch,base,tree,type,wrLink,rdLink],launch,base,type,tree,wrLink,rdLink,rMon,wMon}
 })
}

function mount(root,runs,{esc,ic,link}){
 const $=s=>root.querySelector(s)
 const opt=r=>'<option value="'+r.name+'">'+labels[r.name]+' · '+r.name+'</option>'
 root.innerHTML='<div class="idHead">'+ic('ListChecks',19)+'<b>这次运行的是哪一个测试？</b></div>'+
   '<p>先选一次归档运行，核对它的启动、组件和结果。第 5 周完整作品先看偏满，入门小作品从随机开始。</p>'+
   '<label for="idPick">双时钟 FIFO · XSim 实测归档</label><select id="idPick">'+runs.map(opt).join('')+'</select>'+
   '<div id="idRun"></div>'
 const pick=$('#idPick')
 const nameOf=file=>receipts[file][0].split('/').at(-1)
 const raw=rows=>rows.map(x=>'<div data-id-line="'+x.n+'"><b>L'+x.n+'</b><code>'+esc(x.s)+'</code></div>').join('')
 const cite=(x,label='')=>'<button class="idRef" type="button" data-id-show="'+x.file+'-'+x.n+'" aria-expanded="false" aria-label="查看 '+nameOf(x.file)+' 第 '+x.n+' 行">'+(label?label+' ':'')+'L'+x.n+'</button>'
 function show(){
   const r=runs.find(x=>x.name===pick.value)
   root.dataset.test=r.name
   const [inst]=r.instance.values
   const [base]=r.base.values
   const [start]=r.launch.values
   const [,attempts,wd,rd]=r.settings.values
   const field=(label,value,where)=>'<div><span>'+label+'</span><code>'+value+'</code>'+cite(where)+'</div>'
   const choose=[inst,r.name,base].map(x=>'<button type="button" data-id-answer="'+x+'">'+x+'</button>').join('')
   $('#idRun').innerHTML=
    '<p class="idCaption">点行号看原文。日志与源码分开标注，切换测试会更新整张记录。</p>'+
    '<section id="idWho"><div class="idFields">'+
      field('实际测试类',r.name,r.test)+field('顶层实例名',inst,r.instance)+
      field('源码默认类',start,r.launch)+field('继承的基类',base,r.type)+'</div>'+
      '<p>命令行 '+cite(r.cmd)+' 指定测试类。日志 <b>RNTST</b> 报告实际启动的测试，'+(r.name===start?'这次与默认值同名。':'这次覆盖了默认值。')+'基类提供共用流程，实例名是组件路径的起点。</p></section>'+
    '<section id="idResult"><h4>这次收下了几笔写入？</h4>'+
      '<div class="idCount"><div>请求<b>'+attempts+'</b></div><div>收下<b>'+r.matched+'</b></div><div>满时拒写<b>'+r.blocked+'</b></div></div>'+
      '<p>写监视器 '+cite(r.wr)+' 记录 '+r.matched+' + '+r.blocked+' = '+attempts+'。读出 '+r.matched+' 笔，另有 '+r.ignored+' 次空读请求被忽略 '+cite(r.rd)+'。计分板匹配 '+r.matched+' 笔，失配 0 笔 '+cite(r.compare)+'。</p>'+
      '<p>写延迟 '+wd+'，读延迟 '+rd+' '+cite(r.settings)+'。写时钟周期 '+r.w+' ns，读时钟周期 '+r.r+' ns '+cite(r.clocks)+'。</p>'+
      '<p>XSim '+r.tool.values[0]+' '+cite(r.tool)+' · UVM '+r.lib.values[0]+' '+cite(r.lib)+' · 种子 '+r.seed+' '+cite(r.cmd)+' · PASS '+cite(r.end)+'</p></section>'+
    '<details id="idTree"><summary>两个 mon 如何接到计分板？</summary>'+
     '<p>基类调用 print_topology() '+cite(r.tree)+' 打印组件树。日志中的 <b>UVMTOP</b> '+cite(r.topo)+' 标出起点。沿 Name 逐级拼接实例路径，Type 表示类型。</p>'+
     '<div class="idBranch">写监视器 · wr_monitor '+cite(r.wMon)+'<code>uvm_test_top.env.wagt.mon</code><span>ap → sb.wr_imp</span> '+cite(r.wrLink)+'</div>'+
     '<div class="idBranch">读监视器 · rd_monitor '+cite(r.rMon)+'<code>uvm_test_top.env.ragt.mon</code><span>ap → sb.rd_imp</span> '+cite(r.rdLink)+'</div>'+
     '<p>wagt 是写代理，ragt 是读代理。两个同名 mon 的父组件不同。组件树列出实例，连接语句指定去向，是否比对过还要核对计分板记录。</p>'+
     link('map','跟踪一次 FIFO 读写 '+ic('ArrowRight',15),'more')+'</details>'+
    '<details id="idRaw"><summary>只看本次日志 · '+r.name+'</summary><p>logs/async.log · 选摘，行号沿用完整日志。按原顺序列出，省略部分组件和工具输出。</p><div class="idEvidence">'+raw(r.raw)+'</div></details>'+
    '<details id="idSource"><summary>对照默认值、继承和连接源码</summary><p>上游提交 <code>'+commit+'</code></p>'+
     [1,2,3].map(f=>'<p>'+receipts[f][0]+'</p><div class="idEvidence">'+raw(r.source.filter(x=>x.file===f))+'</div>').join('')+'</details>'+
    '<details id="idReadback"><summary>试一试 · 哪个名字填进命令行？</summary><p>若要重复本次测试，UVM_TESTNAME 应填哪一个？</p>'+
      '<div class="idAnswers">'+choose+'</div><p id="idFeedback" role="status"></p></details>'
   let active=null
   $('#idRun').onclick=e=>{
     const b=e.target.closest('button')
     if(!b)return
     const {idShow,idAnswer}=b.dataset
     if(idShow){
       $('#idPeek')?.remove()
       active?.setAttribute('aria-expanded','false')
       if(b===active){active=null;return}
       const row=r.raw.concat(r.source).find(x=>x.file+'-'+x.n===idShow)
       const place=b.closest('.idFields > div,p,.idBranch')
       place.insertAdjacentHTML('afterend','<div id="idPeek" class="idEvidence" role="status"><small>'+receipts[row.file][0]+'</small>'+raw([row])+'</div>')
       b.setAttribute('aria-expanded','true')
       active=b
     }
     if(idAnswer){
       $('#idFeedback').textContent=idAnswer===r.name?'正确。请用 RNTST 再核对一次，确认这次真正启动的类。':
        idAnswer===inst?'这是实例名。不同的测试类也能有这个名字。':'这是共用基类。查找启动命令中的派生类名。'
     }
   }
 }
 pick.value='fifo_full_test'
 pick.onchange=show
 show()
 root.dataset.state='ready'
}

export function identityWidget(project,{text,esc,ic,link}){
 const view=++serial
 requestAnimationFrame(async()=>{
   const root=document.querySelector('#identityLab[data-view="'+view+'"]')
   if(!root)return
   try{
     const runs=records(await verified(project,text))
     if(root.isConnected)mount(root,runs,{esc,ic,link})
   }catch{
     if(!root.isConnected)return
     root.innerHTML='<p role="alert">未能核对这版 FIFO 的三次运行与源码。请重新打开课程，检查日志和项目版本。</p>'
     root.dataset.state='error'
   }
 })
 return '<section id="identityLab" data-state="loading" data-view="'+view+'">正在核对双时钟 FIFO 的三次实测运行…</section>'
}
