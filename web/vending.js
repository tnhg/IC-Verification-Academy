// Replay the two real button traces and the independent 128-transaction run.
const source='https://github.com/VisVegetal/Vending-Machine @ 42d8df2d908f43f61eb25f438023372c5e2834cf'
const mutation='Temporary RTL: insufficient if balance <= price, sha256=c134638404eb5e9f23a6d7c08d0eae96c378d41356f91e6812bf7461e03ad4b2'
const compile='$ iverilog -g2012 -Wall -s timeline -o test.vvp src/bcd_converter.v src/change_calculator.v src/debouncer.v src/main_controller.v src/price_rom.v src/stock_ram.v src/vending_machine_top.v timeline.sv'
const reason='DISPENSE_MISSING tick=22 expected=1 actual=0 balance=50 price=50'
const endings=[
  ['TIMELINE PASS ticks=26 amount=50 price=50 change=0 stock=4','timeline.sv:42: $finish called at 266000 (1ps)',
    'EXIT 0','PASS vending | 56 upstream checks | 6 independent probes | 128 transactions'],
  ['FATAL: timeline.sv:33: '+reason,'       Time: 236000  Scope: timeline','EXIT 1','DETECTED vending | '+reason]
]
const prices=[50,100,150,200,250,300,75,125,45,180,220,310,90,65,135,500]
const split=text=>text.replace(/\r\n/g,'\n').replace(/\n$/,'').split('\n')
let serial=0
function check(ok){
  if(!ok)throw new Error('Unexpected vending observation')
}
function readSales(text){
  const lines=split(text)
  check(lines.length===128)
  let count,held
  return lines.map((raw,i)=>{
    const item=i>>3,n=i%8,price=prices[item]
    if(!n){count=item===3?0:5;held=0}
    const extra=[price-1,item===3?price:1,price+1,price+85,price,item===0?65550:price+4,price-1,price+1][n]
    const sum=Math.min(65535,held+extra)
    const status=!count?2:sum<price?1:0
    const refund=status===2?sum:status===0?sum-price:0
    const before=count
    held=status===1?sum:0
    if(!status)count--
    const coins=[Math.floor(refund/50),Math.floor(refund%50/10),Math.floor(refund%10/5),refund%5]
    check(raw===[item,n,price,before,extra,sum,status,count,held,+(status!==1),refund,...coins,
      String(refund).padStart(5,'0')].join(' '))
    const [id,index,cost,start,added,amount,code,after,balance,valid,change,c50,c10,c5,c1,bcd]=raw.split(' ')
    return {raw,id,index,cost,start,added,amount,code,after,balance,valid,change,c50,c10,c5,c1,bcd}
  })
}

function parse(text,bug){
  const lines=split(text),at=lines.indexOf(compile)
  check(lines[0]===source && Number.isFinite(Date.parse(lines[1])) && lines[1].endsWith('+00:00'))
  check(lines[2]==='Icarus Verilog version 12.0 (stable) ()' && lines[3]==='Icarus Verilog runtime version 12.0 (stable) ()')
  check(at>4 && at===lines.lastIndexOf(compile) && lines[at-1]==='' && lines[at+1]==='EXIT 0' &&
    lines[at+2]==='' && lines[at+3]==='$ vvp -N test.vvp')
  if(bug)check(at===6 && lines[4]===mutation)
  else{
    check(!lines.slice(0,at).some(l=>/^(?:FAIL|FATAL|Temporary RTL|EXIT [^0]|TRACE |AFTER )/.test(l)))
    const ids=lines.filter(l=>/^PASS \[\d+\]/.test(l))
    check(new Set(ids).size===56 && ids.length===56)
    for(const label of ['$ make sim','$ make lint','$ make clean','RESULT: 56 tests, 0 errors','ALL TESTS PASSED',
      'AMOUNTS PASS values=65536 bcd=65536 change=65536',
      'BUTTONS PASS width=1 masks=4096 clocks=69632 pulses=2454',
      'BUTTONS PASS width=2 masks=4096 clocks=77824 pulses=571',
      'BUTTONS PASS width=3 masks=4096 clocks=94208 pulses=20',
      'SALES PASS rows=128 sold=75 low=15 empty=38 coins=2184 clocks=34681',
      'VERIFIED sales.txt rows=128 sha256=7bcd357dc69e24ac66747748fa4889bbd7a589d62f94dc6969880a66f23c7ae3'])
      check(lines.filter(l=>l===label).length===1)
  }
  let cursor=at+4
  function record(type,want){
    const raw=lines[cursor++]
    check(raw===type+' '+Object.entries(want).map(([k,v])=>k+'='+v).join(' '))
    return {raw,line:cursor,...Object.fromEntries(raw.split(' ').slice(1).map(f=>f.split('=')))}
  }
  const frames=[]
  let p50=0,pc=0,balance=0,stock=5
  for(let tick=0;tick<(bug?23:26);tick++){
    const pre=record('TRACE',{tick,rst_n:+(tick>0),raw1:+(tick>=1 && tick<=4),raw50:+(tick>=5 && tick<=11),
      confirm:+(tick>=13 && tick<=19),p1:0,p50,pc,balance,stock})
    balance+=50*p50
    if(tick===23){balance=0;stock--}
    p50=+(tick===11)
    pc=+(tick===19)
    const sold=+(!bug && tick===22)
    const post=record('AFTER',{tick,p1:0,p50,pc,balance,price:50,stock,low:+(bug && tick===21),
      empty:0,dispense:sold,decr:sold,valid:+(tick===23),change:0})
    frames.push({pre,post})
  }
  check(lines.slice(cursor).join('\n')===endings[+bug].join('\n'))
  return frames
}

function explain(t,bug){
  if(t===0)return '复位，0 号商品有 5 件。先找面额 1 的原始按键，再看它有没有变成计币脉冲。'
  if(t<=4)return '面额 1 的按键只高了四拍。这一配置需要五个连续相同的高样本才能确认，不会计入余额。'
  if(t<11)return '面额 50 的按键保持七拍。经过两级同步，计数器在第一个变化样本清零，随后还要四个稳定样本。'
  if(t===11)return '沿后 p50 才变成 1。控制器在这一拍读到的是旧脉冲，余额仍为 0。'
  if(t===12)return '控制器读到上一拍的 p50，余额增加到 50。长按只出现一次上升脉冲。'
  if(t<19)return '确认按键也要先同步和去抖。余额保持 50，尚未进入购买判断。'
  if(t===19)return '确认脉冲 pc 沿后拉高。下一拍控制器才会采样。'
  if(t===20)return '采样确认，选定 0 号商品。下一拍检查库存和余额。'
  if(t===21)return bug?'余额和价格同为 50，库存有 5 件。注错版却报 low=1，把恰好够钱也当成不足。':'库存有货，余额等于价格，low=0。下一拍应当出货。'
  if(t===22)return bug?'已经付够却没有出货，检查器报告脉冲缺失。故障记录在此结束。':'出货与扣库存请求同时有效。库存 RAM 在下一拍才会读到 decr。'
  if(t===23)return '库存变成 4，余额清零。有效标志 valid=1 表示结果已经到达，这一笔恰好不用找零。'
  return '本次交易已经完成。脉冲都已清零，库存仍是 4。'
}

const button=(id,text)=>'<button type="button" id="vending'+id+'">'+text+'</button>'
const select=(id,label,n,offset)=>'<label>'+label+'<select id="vending'+id+'">'+
  Array.from({length:n},(_,i)=>'<option value="'+i+'">'+(i+offset)+'</option>').join('')+'</select></label>'

function setupMatrix(root,rows){
  const $=s=>root.querySelector(s)
  let index=0
  const item=$('#vendingItem'),step=$('#vendingSale')
  function draw(){
    const r=rows[index]
    item.value=r.id
    step.value=r.index
    $('#vendingMatrix').dataset.row=String(index+1)
    $('#vendingPrevSale').disabled=r.index==='0'
    $('#vendingNextSale').disabled=r.index==='7'
    const carry=+r.index?rows[index-1].balance:'0'
    $('#vendingFormula').textContent='上次留存 '+carry+' ＋ 新投 '+r.added+' → 余额 '+r.amount+' · 售价 '+r.cost
    const result=['已出货','金额不足','已售罄'][r.code]
    const money=['找零 '+r.change,'留存 '+r.balance,'退款 '+r.change][r.code]
    $('#vendingLookup').innerHTML='<b>'+result+' · '+money+'</b><span>库存 '+r.start+' → '+r.after+'</span><span>valid='+r.valid+'</span>'
    $('#vendingCoins').textContent=r.valid==='1'?'退币枚数　50 × '+r.c50+'　10 × '+r.c10+'　5 × '+r.c5+'　1 × '+r.c1:'本次不结算，余额保留到下一次确认。'
    $('#vendingClamp').hidden=+r.added<65536
    $('#vendingRow').textContent='sales.txt · 第 '+(index+1)+' 行　'+r.raw
  }
  for(const sel of [item,step])sel.addEventListener('change',()=>{index=+item.value*8+Number(step.value);draw()})
  $('#vendingPrevSale').addEventListener('click',()=>{index--;draw()})
  $('#vendingNextSale').addEventListener('click',()=>{index++;draw()})
  $('#vendingReset').addEventListener('click',()=>{index=0;draw()})
  draw()
}

function waves(list,tick){
  const width=260
  const paths=[['面额 1','pre','raw1'],['面额 50','pre','raw50'],['脉冲 p50','post','p50'],
    ['确认按键','pre','confirm'],['脉冲 pc','post','pc']]
  const cell=width/list.length
  return paths.map(([label,edge,key])=>{
    const y=r=>r[edge][key]==='1'?4:20
    const path='M0 '+y(list[0])+list.map((r,i)=>'V'+y(r)+'H'+cell*(i+1)).join('')
    return '<span>'+label+'</span><svg viewBox="0 0 260 24" preserveAspectRatio="none" aria-hidden="true">'+
      '<rect x="'+cell*tick+'" y="0" width="'+cell+'" height="24" fill="currentColor" opacity=".2"/>'+
      '<path d="'+path+'" fill="none" stroke="currentColor" stroke-width="1.6" vector-effect="non-scaling-stroke"/></svg>'+
      '<b>'+list[tick][edge][key]+'</b>'
  }).join('')
}

function mount(root,normal,fault,rows,{ic,esc}){
  const $=s=>root.querySelector(s)
  const first=fault.findIndex((r,i)=>r.post.raw!==normal[i].post.raw)
  check(first===21)
  let tick=0,bug=false
  root.innerHTML=`
    <div class="vmHeader"><h3>${ic('Activity',20)} 投币与出货</h3><span>实测 · 0 号商品 · 售价 50</span></div>
    <p>一次短抖动，再投一枚 50。余额刚好够，库存应该在哪一拍减少？</p>
    <div class="vmModes">${button('Normal','原版 · 26 拍')}${button('Fault','注错 · 23 拍')}
      ${button('Diff','首次偏差')}${button('Fail','首次报错')}</div>
    <div class="vmNav">${button('Prev',ic('ChevronLeft',16)+'上一拍')}
      <strong id="vendingTick" role="status"></strong>${button('Next','下一拍'+ic('ChevronRight',16))}</div>
    <input type="range" min="0" step="1" max="25" value="0" id="vendingRange" aria-label="选择上升沿拍号">
    <div class="vmStops"></div>
    <div id="vendingWaves"></div>
    <small>色带标出当前拍。按键读沿上原值，脉冲读沿后新值。</small>
    <div class="vmMemory">
      <div><span>余额</span><b id="vendingBalance"></b></div>
      <div><span>库存</span><b id="vendingStock"></b></div>
      <div><span>找零结果</span><b id="vendingChange"></b></div>
    </div>
    <div id="vendingStatus"></div>
    <div id="vendingCompare"></div>
    <p id="vendingExplain" aria-live="polite"></p>
    <div id="vendingHalt" hidden></div>
    <details id="vendingLog"><summary>核对这一拍的日志与行号</summary>
      <p>TRACE 在上升沿采样，AFTER 在沿后 1 ns 取值。p1 和 p50 分别代表面额 1 和 50 的脉冲，pc 表示确认脉冲。decr 是库存扣减请求。</p>
      <div class="vmRaw"></div></details>
    <div id="vendingMatrix">
      <div class="vmHeader"><h4>交易明细 · 128 次确认</h4>${button('Reset','恢复初始')}</div>
      <p>另一次实测。每件商品连续确认 8 次，余额不足可以补投，缺货则优先退款。</p>
      <div class="vmPick">${select('Item','商品编号',16,0)}${select('Sale','确认次序',8,1)}
        ${button('PrevSale','上一次')}${button('NextSale','下一次')}</div>
      <p id="vendingFormula"></p>
      <p id="vendingClamp" hidden>余额上限 65,535。多投的 15 没有计入，硬件模型不另行退款。</p>
      <div id="vendingLookup" aria-live="polite"></div>
      <p id="vendingCoins"></p>
      <details><summary>查看对应实测行</summary>
        <p>依次为商品、从 0 起的确认序号、价格、原库存、新投金额、余额、结果码、余货、留存、有效位、退回金额、四种退币枚数和 BCD 显示。结果码 0 售出，1 不足，2 缺货。</p>
        <code id="vendingRow"></code></details>
    </div>`
  setupMatrix(root,rows)
  function draw(){
    const stream=bug?fault:normal
    const max=stream.length-1
    tick=Math.min(max,Math.max(0,tick))
    const {post:q}=stream[tick]
    const stopped=bug && tick===max
    root.dataset.mode=bug?'fault':'normal'
    root.dataset.tick=String(tick)
    $('#vendingNormal').setAttribute('aria-pressed',String(!bug))
    $('#vendingFault').setAttribute('aria-pressed',String(bug))
    $('#vendingPrev').disabled=tick===0
    $('#vendingNext').disabled=tick===max
    $('#vendingRange').max=String(max)
    $('#vendingRange').value=String(tick)
    $('#vendingTick').textContent='第 '+tick+' 拍'
    const stops=$('.vmStops')
    if(stops.dataset.mode!==root.dataset.mode){
      const links=[[4,'短按'],[11,'脉冲'],[12,'计币'],[19,'确认'],[20,'采样'],[21,'判断'],[22,bug?'缺失':'出货']]
      if(!bug)links.push([23,'结算'])
      stops.innerHTML=links.map(([k,title])=>'<button type="button" data-vm-tick="'+k+'">'+k+' '+title+'</button>').join('')
      stops.dataset.mode=root.dataset.mode
    }
    stops.querySelectorAll('button').forEach(b=>b.setAttribute('aria-current',+b.dataset.vmTick===tick?'step':'false'))
    $('#vendingWaves').innerHTML=waves(stream,tick)
    $('#vendingBalance').textContent=q.balance
    $('#vendingStock').textContent=q.stock
    $('#vendingChange').textContent=+q.valid?q.change:'—'
    $('#vendingStatus').innerHTML='<b data-error="'+q.low+'">不足 '+q.low+'</b><span>出货 '+q.dispense+
      '</span><span>扣减 '+q.decr+'</span><span>valid='+q.valid+'</span>'
    const compare=(r,title)=>'<div><b>'+title+'</b><span>low='+r.post.low+'</span><span>出货 '+r.post.dispense+'</span></div>'
    $('#vendingCompare').innerHTML=tick>=first && tick<fault.length?
      compare(normal[tick],'原版')+compare(fault[tick],'注错'):''
    $('#vendingExplain').textContent=explain(tick,bug)
    $('#vendingHalt').hidden=!stopped
    $('#vendingHalt').textContent=stopped?reason:''
    $('.vmRaw').innerHTML=[normal,fault].map((r,i)=>{
      const a=r[tick]
      if(!a)return '<p>注错日志到第 22 拍为止。</p>'
      return '<b>vending'+(i?'.fault':'')+'.log</b>'+[a.pre,a.post].map(
        l=>'<code>'+l.line+'　'+esc(l.raw)+'</code>').join('')
    }).join('')
  }
  root.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b || b.disabled || b.closest('#vendingMatrix'))return
    if(b.dataset.vmTick!=null)tick=+b.dataset.vmTick
    else if(b.id==='vendingPrev')tick--
    else if(b.id==='vendingNext')tick++
    else if(b.id==='vendingDiff'){bug=true;tick=first}
    else if(b.id==='vendingFail'){bug=true;tick=fault.length-1}
    else if(b.id==='vendingFault' || b.id==='vendingNormal')bug=b.id==='vendingFault'
    draw()
  })
  $('#vendingRange').addEventListener('input',e=>{tick=+e.target.value;draw()})
  draw()
  root.dataset.state='ready'
}

export function vendingWidget(project,{text,ic,esc}){
  if(project?.id!=='vending')return ''
  const id=++serial
  requestAnimationFrame(async()=>{
    const root=document.querySelector('#vendingLab[data-instance="'+id+'"]')
    if(!root)return
    try{
      const key=path=>{
        const list=project.files?.filter(v=>v.path===path)
        check(list?.length===1 && list[0].key)
        return list[0].key
      }
      check(project.logKey)
      const paths=[project.logKey,key('logs/vending.fault.log'),key('logs/sales.txt')]
      const [a,b,c]=await Promise.all(paths.map(k=>text(k)))
      if(root.isConnected)mount(root,parse(a,false),parse(b,true),readSales(c),{ic,esc})
    }catch{
      if(!root.isConnected)return
      root.dataset.state='error'
      root.innerHTML='<p role="alert">售货机证据核对失败，已停止回放。请检查两份日志和 128 条交易明细。</p>'
    }
  })
  return '<section id="vendingLab" data-state="loading" data-instance="'+id+'" aria-label="售货机按键与出货回放">正在核对两份日志和交易记录…</section>'
}
