// Only retrieve the 9 verified variant logs after the learner opens the section.
const experiments=[["occupied_check_removed","移除占用检查",4,329],
  ["square_8_rejected","错误拒绝位置 8",6,213],
  ["moves_after_game_over","终局后仍能落子",2,114],
  ["draw_winner_wrong","把平局判为 O 胜",2,0],
  ["draw_never_detected","无法识别平局",2,0],
  ["turn_flips_after_x_win","X 胜后错误换手",4,42],
  ["new_game_keeps_turn","清盘后沿用原轮次",31,266],
  ["anti_diagonal_missed","漏判反对角线",1,0],
  ["illegal_not_flagged_after_game_over","终局后落子未报非法",3,163]]
function extract(text,project,[mode,name,...expected]){
  const lines=text.split(/\r?\n/)
  if(lines[0]!=='COMMIT '+project.commit || lines[1]!=='MODE '+mode)throw Error('version')
  const pair=['directed','random'].map((test,i)=>{
    const label='ttt_'+test+'_test', total=i?500:48
    const start=lines.indexOf('### CASE '+label),end=lines.indexOf('### END '+label)
    if(start<2||end<=start||end!==lines.lastIndexOf('### END '+label)||start!==lines.lastIndexOf('### CASE '+label))throw Error('test')
    const log=lines.slice(start+1,end)
    const one=log.filter(line=>line.includes('[SCB] '+total+' checks, '))
    const first=log.findIndex(line=>line.startsWith('UVM_ERROR ')&&line.includes('[SCB] mismatch on '))
    const count=expected[i]
    if(one.length!==1||!one[0].endsWith(' checks, '+count+' mismatches')||
       log.filter(s=>s.includes('[MON] pos=')).length!==total||
       log.filter(s=>/^UVM_ERROR .* \[SCB\] mismatch on /.test(s)).length!==count||
       log.filter(s=>/^UVM_ERROR\s*:/.test(s)).length!==1||
       !log.some(s=>/^UVM_ERROR\s*:\s*\d+$/.test(s)&&Number(s.split(':').pop())===count)||
       !log.some(s=>/^UVM_FATAL\s*:\s*0$/.test(s))||!log.includes('EXIT xsim 0'))throw Error('checks')
    return {count,first:first<0?'':'第 '+(start+2+first)+' 行  '+log[first],summary:'第 '+(lines.indexOf(one[0])+1)+' 行  '+one[0]}
  })
  return {name,pair}
}
function mount(node,data,esc){
  let index=7, revealed=false
  const list=(title,g)=>`<div><strong>${title}</strong><pre>${esc([g.first,g.summary].filter(Boolean).join('\n'))}</pre></div>`
  function select(n){
    index=n
    const {name,pair}=data[n]
    node.querySelectorAll('[data-mut]').forEach(b=>b.setAttribute('aria-pressed',String(+b.dataset.mut===n)))
    node.querySelector('.muDetail').innerHTML=`<h4>${name}</h4>${list('定向 · 48 笔',pair[0])}${list('随机 · 500 笔',pair[1])}`
  }
  node.innerHTML=`<p>每次在临时副本中只改一条规则。所有变体都跑过同一套定向输入和同一套随机输入。预测本次随机序列能检出几种故障，再查看计分板。</p>
    <div class="muChoice" aria-label="选择检出的故障数">${[3,6,9].map(n=>`<button class="sub" data-mut-guess="${n}">${n} 种</button>`).join('')}</div>
    <div id="muFeedback" role="status"></div><div class="muResults" hidden>
      <p>表格里每个数表示失配的交易笔数。只要有一笔失配，就算检出了该变体。点一行核对首条错误和计分板汇总。</p>
      <div class="muHead"><span>修改的规则</span><span>定向</span><span>随机</span></div>
      ${data.map(({name,pair},n)=>`<button data-mut="${n}"><span>${name}</span>${pair.map(s=>`<b class="${s.count?'':'muZero'}">${s.count}</b>`).join('')}</button>`).join('')}
      <section class="muDetail"></section>
      <p>随机漏掉两种平局错误和反对角线错误。早期的一次错误还可能影响整局，329 条失配不能算作 329 个独立缺陷。</p></div>`
  node.addEventListener('click',e=>{
    const b=e.target.closest('button')
    if(!b||!node.contains(b))return
    if(b.dataset.mutGuess){
      const ok=Number(b.dataset.mutGuess)===data.filter(d=>d.pair[1].count>0).length
      node.querySelectorAll('[data-mut-guess]').forEach(o=>o.setAttribute('aria-pressed',String(o===b)))
      node.querySelector('#muFeedback').textContent=(ok?'正确。':'看随机列中有几个 0。')+'定向检出 9/9，随机检出 6/9。结论限定在这九个变体和本轮输入。'
      if(!revealed){revealed=true;node.querySelector('.muResults').hidden=false;select(index)}
    }else if(b.dataset.mut)select(+b.dataset.mut)
  })
  node.dataset.state='ready'
}
export function mutationPanel(project,{esc,text}){
  if(project?.id!=='ttt')return ''
  requestAnimationFrame(()=>{
    const el=document.querySelector('#mutationPanel')
    if(!el||el.dataset.bound)return
    el.dataset.bound='yes'
    const target=el.querySelector('.muContent')
    el.addEventListener('toggle',async()=>{
      if(!el.open||['loading','ready'].includes(target.dataset.state))return
      target.dataset.state='loading'
      target.textContent='读取九份注错记录…'
      try{
        const data=await Promise.all(experiments.map(async spec=>{
          const name=spec[0]==='anti_diagonal_missed'?'logs/ttt.fault.log':'logs/mutations/'+spec[0]+'.log'
          const file=project.files.find(row=>row.path===name)
          return extract(await text(file.key),project,spec)
        }))
        if(target.isConnected)mount(target,data,esc)
      }catch{
        target.dataset.state='error'
        target.textContent='记录不完整，已暂停对比。折叠后可重新打开。'
      }
    })
  })
  return '<details id="mutationPanel"><summary>9 个故障，哪几个躲过了随机测试？</summary><div class="muContent"></div></details>'
}
