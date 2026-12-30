// Input order from ttt_directed_seq, tb/ttt_pkg.sv 423–448. Each list
// starts with restart(). Outputs are read from the monitor, never synthesized.
const directed = [
  [0,3,1,4,2,5], [0,3,1,4,8,5,6], [0,1,4,2,8],
  [0,1,2,4,3,5,7,6,8,0], [4,4,9,15,0], [4], [4], [2,0,4,1,6]
].flatMap(moves => [null,...moves])
const fields = ['x','o','turn','winner','over','illegal']
const triplets = [[0,1,2],[3,4,5],[6,7,8],[0,3,6],[1,4,7],[2,5,8],[0,4,8],[2,4,6]]
const winners = ['未结束','X 胜','O 胜','和棋']
const labels = {clear:'清空并由 X 先行',reject:'拒绝，保持局面',move:'接收并换手',end:'接收并结束本局'}
const stops = [6,14,21,31,34,37,40,47,48]
const scenes = [[1,'同步清盘'],[2,'左上角'],[6,'X 连成首行'],[7,'终局后再请求'],[14,'O 连成中行'],
  [21,'主对角线'],[31,'和棋'],[34,'占用中心'],[35,'重复位置'],[36,'越界 9'],[37,'越界 15'],
  [38,'恢复合法请求'],[41,'中途清盘'],[47,'反对角线前'],[48,'最后一笔']]
let instance = 0

function requireTrace(ok) {
  if (!ok) throw new Error('Inconsistent directed monitor records')
}

function readTrace(log, fault) {
  const lines = log.replace(/\r\n/g,'\n').replace(/\n$/,'').split('\n')
  requireTrace(lines.length===directed.length)
  // Model expected outputs from inputs only. Never adopt an observed output
  // as the state for a later prediction.
  const cells = Array(9).fill('')
  let turn = 0, winner = 0, line = []
  return lines.map((raw,i)=>{
    const match = raw.match(/^UVM_INFO tb\/ttt_pkg\.sv\(112\) @ ([1-9]\d*): uvm_test_top\.env\.agt\.mon \[MON\] pos=([0-9]|1[0-5]) new_game=([01]) \| x=([01]{9}) o=([01]{9}) turn=([01]) over=([01]) illegal=([01]) winner=([0-3])$/)
    requireTrace(match)
    const [,ps,p,ng,x,o,t,over,illegal,w] = match
    const pos=+p, clear=ng==='1', n=i+1
    requireTrace(+ps===(n+1)*20000 && clear===(directed[i]===null) && pos===(directed[i]??0))
    const actor='XO'[turn]
    const reason = clear?'':winner?'over':pos>8?'range':cells[pos]?'occupied':''
    if(clear){
      cells.fill('')
      turn=winner=0
      line=[]
    } else if(!reason){
      cells[pos]=actor
      line=triplets.find(group=>group.every(k=>cells[k]===actor))||[]
      if(line.length)winner=turn+1
      else if(cells.every(Boolean))winner=3
      else turn=1-turn
    }
    const mask=owner=>cells.map(v=>v===owner?'1':'0').reverse().join('')
    const expected={x:mask('X'),o:mask('O'),turn,winner,over:+!!winner,illegal:+!!reason}
    const got={x,o,turn:+t,winner:+w,over:+over,illegal:+illegal}
    const diff=fields.filter(f=>got[f]!==expected[f])
    // The registered anti_diagonal_missed archive differs only at the last
    // transaction. It misses three status outputs but both bitmaps agree.
    if(fault && n===48){
      requireTrace(diff.join(',')==='turn,winner,over' && got.turn===1 && got.over===0 && got.winner===0)
    } else requireTrace(!diff.length)
    return {n,ns:+ps/1000,pos,clear,got,reason,actor,diff,line,raw,
      kind:clear?'clear':reason?'reject':winner?'end':'move'}
  })
}

function bits(board, pos) {
  if(pos<0 || pos>8)return board
  const k=8-pos
  return board.slice(0,k)+'<b>'+board[k]+'</b>'+board.slice(k+1)
}

function panel(title,row,current) {
  const g=row?.got, mark=current.clear ? -1 : current.pos
  const squares=Array.from({length:9},(_,p)=>{
    const v=!g?'':g.x[8-p]==='1'?'X':g.o[8-p]==='1'?'O':''
    const onLine=row?.line.includes(p)
    const cls=(onLine?' tbLine':'')+(p===mark?' tbTarget':'')
    return `<span class="tbCell${cls}" data-pos="${p}" data-owner="${v}">
      <small>${p}</small>${v?'<strong>'+v+'</strong>':''}</span>`
  }).join('')
  const heading=`<h4>${title}</h4><div class="tbGrid" aria-hidden="true">${squares}</div>`
  if(!row)return `<div class="tbPanel">${heading}<p>第 1 笔之前没有监视记录。这里仅示意位置编号。</p></div>`
  const field=name=>`<span data-field="${name}" class="${row.diff.includes(name)?'tbWrong':''}">${name}=${g[name]}</span>`
  const caption=g.over?winners[g.winner]:'轮到 '+'XO'[g.turn]
  return `<div class="tbPanel" data-mismatch="${!!row.diff.length}">${heading}
    <div class="tbState">${caption}${g.illegal?' · 拒绝':''}</div>
    <div class="tbMasks">x=${bits(g.x,mark)}<br>o=${bits(g.o,mark)}</div>
    <div class="tbFields">${['turn','over','illegal','winner'].map(field).join('')}</div>
  </div>`
}

function note(r, mismatch) {
  if(mismatch)return '两组 X 都占了 2、4、6。注错组漏判反对角线。turn 应为 0 却是 1，winner 应为 1 却是 0，over 应为 1 却是 0。三处字段不符，记分板只给这笔记一次失配。'
  if(r.clear)return r.n===1?'new_game=1 在上升沿清盘，pos=0 不会落子。此前的低有效异步复位 rst_n 没有单独的 MON 记录。点「下一笔」看 X 落在哪里。':
    'new_game=1 同步清盘，两张位图都回到 0，X 先行。即使上一局还没有结束，也要重新开始。'
  if(r.reason==='over')return '上一笔已经结束本局。即使位置编号有效，也必须拒绝。illegal=1 符合预期，棋盘、turn、over 和 winner 保持。'
  if(r.reason==='range')return '4 位输入可以表示 '+r.pos+'，但只有 0 到 8 对应棋格。越界请求被拒绝，O 仍等待落子。相邻记录之间还有空闲拍，不能据此判断 illegal 一直为高。'
  if(r.reason==='occupied')return '中心格 4 已经有 X。O 的重复请求被拒绝，illegal=1，轮次保持为 O。正确拒绝也要检查，不能把这笔当作设计错误。'
  if(r.got.winner===3)return '九格已满，两方都没有连成一线。winner=3 表示和棋，over=1。turn 保留最后落子方的值。'
  if(r.got.over)return r.actor+' 在 '+r.line.join('、')+' 连成一线。over=1 后 turn 保持本次落子方的值，不能再用它预测下一位玩家。'
  if(r.n===38)return '连续三次拒绝后，O 在位置 0 落子。o 最右一位变为 1，illegal 已清零，turn 回到 0。'
  if(r.n===47)return 'X 已占位置 2 和 4。先根据下一笔输入预测 winner、turn 和 over，再对照两组实测。'
  return r.actor+' 占用位置 '+r.pos+'，'+r.actor.toLowerCase()+' 位图从右数第 '+(r.pos+1)+' 位变为 1。turn 变为 '+r.got.turn+'，下一笔轮到 '+'XO'[r.got.turn]+'。'
}

function mount(host,good,bad,{ic,esc}) {
  const $=s=>host.querySelector(s)
  const end=good.length, first=bad.findIndex(r=>r.diff.length)+1
  requireTrace(first===48)
  let step=1, compare=false, timer=null
  const btn=(id,label)=>`<button class="sub" type="button" id="${id}">${label}</button>`
  const jump=scenes.map(([n,name])=>`<option value="${n}">${n} · ${name}</option>`).join('')
  host.innerHTML=`<div class="tbHead"><h3>${ic('SquareActivity',18)}井字棋 · 监视器回放</h3>
    <div class="tbTabs" role="group" aria-label="对照方式">
      <button type="button" data-ttt-mode="history">相邻两笔</button>
      <button type="button" data-ttt-mode="fault">原版与注错</button>
    </div></div>
    <p>格号从左上角 0 按行排到 8。x 和 o 从右向左读，1 表示该方占用，0 表示未占用。终局前 turn 为 0 轮到 X，为 1 轮到 O。</p>
    <div class="tbJump"><select id="tttScene" aria-label="跳到指定场景"><option value="">跳到场景</option>${jump}</select>
      ${btn('tttDiff',ic('Crosshair',15)+'定位首错')}</div>
    <div class="tbSlider"><output id="tttStamp"></output>
      <input type="range" min="1" max="${end}" step="1" value="1" id="tttRange" aria-label="监视器交易序号"></div>
    <div class="tbNav">${btn('tttPrev',ic('ChevronLeft',15)+'上一笔')}${btn('tttPlay','播放')}${btn('tttNext','下一笔'+ic('ChevronRight',15))}</div>
    <output id="tttInput" aria-live="polite"></output>
    <div class="tbPair"></div>
    <div class="tbReport"><strong id="tttVerdict"></strong><p id="tttNote"></p></div>
    <details id="tttQuiz"><summary>预测下一笔 · 先读输入</summary><div class="tbQuestion"></div></details>
    <details id="tttLog"><summary>核对 MON 原文与采样时间</summary><div class="tbRaw"></div>
      <p>一笔对应一条事务。监视器在上升沿保存输入，再在随后的下降沿读取输出。这里的 @ 时间戳以 ps 计，1 000 ps 等于 1 ns。相邻两笔间隔 20 ns，跨两个时钟周期。</p>
      <p>竖线左边是 pos 和 new_game，右边是输出。over 对应 game_over。winner 为 0 表示未结束，1 是 X 胜，2 是 O 胜，3 是和棋。终局保留 turn。蓝框标出本笔请求的位置，绿色底纹标出位图中连成一线的三格，是否报胜要看输出。</p>
    </details>`
  function stop(){
    if(timer!==null)clearInterval(timer)
    timer=null
  }
  function controls(){
    host.dataset.playing=String(timer!==null)
    $('#tttPlay').innerHTML=timer!==null?ic('Pause',15)+'暂停':step===end?ic('RotateCcw',15)+'重播':ic('Play',15)+(step===1?'播放':'继续')
  }
  function question(){
    $('#tttQuiz summary').textContent=step===end?'回到前面练习预测':'预测下一笔 · 先读输入'
    if(step===end){
      $('.tbQuestion').innerHTML='<p>已到最后一笔。回到第 34 笔，推演重复位置，或回到第 47 笔预测最后一次比较。</p><div class="tbOptions">'+btn('tttRetry','从第 34 笔练习')+btn('tttLast','回到第 47 笔')+'</div>'
      return
    }
    const r=good[step]
    $('.tbQuestion').innerHTML=`<p>第 ${r.n} 笔输入为 pos=${r.pos}、new_game=${+r.clear}。按原版规则，计分板该期待什么？</p>
      <div class="tbOptions">${Object.entries(labels).map(([kind,label])=>`<button type="button" class="sub" data-ttt-guess="${kind}">${label}</button>`).join('')}</div>
      <p id="tttFeedback" role="status"></p><button id="tttCheck" type="button" hidden>查看第 ${r.n} 笔实测 ${ic('ChevronRight',14)}</button>`
  }
  function guess(button){
    const r=good[step], ok=button.dataset.tttGuess===r.kind
    for(const choice of host.querySelectorAll('[data-ttt-guess]'))choice.setAttribute('aria-pressed',String(choice===button))
    const feedback=$('#tttFeedback')
    feedback.dataset.result=ok?'correct':'retry'
    $('#tttCheck').hidden=!ok
    feedback.textContent=ok?`正确。原版应有 turn=${r.got.turn}、over=${r.got.over}、illegal=${r.got.illegal}、winner=${r.got.winner}。`:
      '再试一次。'+(r.clear?'先看 new_game 有没有优先清空棋盘。':r.reason?'先看上一笔是否已终局，再检查位置范围与占用。':'在原棋盘标出新位置，检查三格连线和棋盘是否已满。')
  }
  function render(){
    const row=good[step-1], right=compare?bad[step-1]:row, left=compare?row:good[step-2]
    const mismatch=!!right.diff.length
    host.dataset.step=String(step)
    host.dataset.mode=compare?'fault':'history'
    host.dataset.mismatch=String(mismatch)
    host.dataset.kind=row.kind
    for(const b of host.querySelectorAll('[data-ttt-mode]'))b.setAttribute('aria-pressed',String(b.dataset.tttMode===host.dataset.mode))
    $('#tttScene').value=scenes.some(([n])=>step===n)?String(step):''
    $('#tttPrev').disabled=step===1
    $('#tttNext').disabled=step===end
    $('#tttStamp').textContent='第 '+step+' / '+end+' 笔'
    $('#tttRange').value=String(step)
    $('#tttRange').setAttribute('aria-valuetext','第 '+step+' 笔，'+row.ns+' ns')
    $('#tttInput').textContent=row.ns+' ns · pos='+row.pos+' · new_game='+Number(row.clear)
    const a=compare?'原版':left?'第 '+left.n+' 笔后':'格号示意'
    const b=compare?'注错组':'第 '+step+' 笔后'
    $('.tbPair').innerHTML=panel(a,left,row)+panel(b,right,row)
    $('#tttVerdict').textContent=mismatch?'首错 · 1 笔失配，3 个字段不同':
      (row.clear?'同步清盘':row.reason?'按规则拒绝':row.got.over?winners[row.got.winner]:'接收请求')+' · '+(compare?'两组都符合预期':'符合预期')
    $('#tttNote').textContent=note(row,mismatch)
    const raw=(label,r)=>`<div><b>${label} · directed${r===bad[step-1]?'.fault':''}.mon 第 ${r.n} 行</b><code>${esc(r.raw)}</code></div>`
    $('.tbRaw').innerHTML=(left?raw(a,left):'')+raw(b,right)
    question()
    controls()
  }
  function seek(n){
    stop()
    step=Math.min(end,Math.max(1,n))
    render()
  }
  function play(){
    if(timer!==null){stop();controls();return}
    $('#tttQuiz').open=$('#tttLog').open=false
    if(step===end)step=1
    timer=setInterval(()=>{
      if(!host.isConnected){stop();return}
      if(document.hidden){stop();controls();return}
      step++
      if(stops.includes(step))stop()
      render()
    },1400)
    render()
  }
  $('#tttRange').addEventListener('input',event=>seek(+event.target.value))
  $('#tttScene').addEventListener('change',event=>{if(event.target.value)seek(+event.target.value)})
  host.addEventListener('click',event=>{
    const b=event.target.closest('button')
    if(!b || b.disabled || !host.contains(b))return
    if(b.dataset.tttMode){compare=b.dataset.tttMode==='fault';seek(step)}
    else if(b.id==='tttDiff'){compare=true;seek(first)}
    else if(b.id==='tttPrev')seek(step-1)
    else if(b.id==='tttNext')seek(step+1)
    else if(b.id==='tttCheck'){
      seek(step+1)
      $('#tttRange').focus({preventScroll:true})
      $('#tttRange').scrollIntoView({block:'nearest'})
    }
    else if(b.id==='tttPlay')play()
    else if(b.id==='tttRetry')seek(34)
    else if(b.id==='tttLast')seek(47)
    else if(b.dataset.tttGuess)guess(b)
  })
  for(const fold of host.querySelectorAll('details')){
    fold.addEventListener('toggle',()=>{if(fold.open){stop();controls()}})
  }
  render()
  host.dataset.state='ready'
}

export function tttWidget(project,{ic,text,esc}){
  if(project?.id!=='ttt')return ''
  const token=++instance
  requestAnimationFrame(async()=>{
    const host=document.querySelector(`#tttLab[data-instance="${token}"]`)
    if(!host)return
    try{
      const keys=['logs/directed.mon','logs/directed.fault.mon'].map(path=>{
        const list=project.files?.filter(f=>f.path===path)
        requireTrace(list?.length===1 && list[0].key)
        return list[0].key
      })
      const [normal,fault]=await Promise.all(keys.map(key=>text(key)))
      if(host.isConnected)mount(host,readTrace(normal,false),readTrace(fault,true),{ic,esc})
    }catch{
      if(!host.isConnected)return
      host.dataset.state='error'
      host.innerHTML='<p role="alert">无法核对 48 笔监视器记录，已停止回放。请检查两份 directed 日志的顺序、时间与输出。</p>'
    }
  })
  return `<section id="tttLab" data-instance="${token}" data-state="loading" aria-label="井字棋监视器与计分板回放">正在核对两组监视器记录…</section>`
}
