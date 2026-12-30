// Two-state, one-bit subset only. Never send, compile or execute the draft here.
export function fireVectors(source){
  if(typeof source!=='string'||source.length>240)throw Error('表达式最多 240 个字符。')
  const tokens=/[ \t\r\n]+|1'[bB][01]|[01]|[A-Za-z_]\w*|&&|\|\||[!()]|[\s\S]/g
  const list=Array.from(source.matchAll(tokens)).filter(([token])=>!/^[ \t\r\n]+$/.test(token))
  if(list.length>96)throw Error('请减少到 96 个符号或信号以内。')
  let at=0
  const next=()=>list[at]?.[0]
  function reject(hint){
    const loc=list[at]?'第 '+(list[at].index+1)+' 个字符附近':'末尾'
    throw Error(loc+'，'+hint)
  }
  function unit(depth=0){
    const key=next()
    if(key==='('){
      if(depth>=12)reject('括号嵌套超过 12 层。')
      at++
      const inner=either(depth+1)
      if(next()!==')')reject('需要右括号或逻辑运算符。')
      at++
      return inner
    }
    if(key==='!'){
      at++
      if(next()==='!')reject('连续取反时请用括号，例如 !(!valid)。')
      return {key,right:unit(depth)}
    }
    if(!key||['&&','||',')'].includes(key))reject('这里需要信号、0、1 或括号内的表达式。')
    if(!['rst_n','valid','ready','0','1'].includes(key)&&!/^1'[bB][01]$/.test(key))reject('此项超出推演范围。')
    at++
    return {key}
  }
  function chain(key,child,depth){
    let left=child(depth)
    while(next()===key){
      at++
      left={key,left,right:child(depth)}
    }
    return left
  }
  const both=depth=>chain('&&',unit,depth)
  const either=depth=>chain('||',both,depth)
  const root=either(0)
  if(next())reject('两项之间请用 && 或 || 连接，并检查多余的括号。')
  return Array.from({length:8},(_,i)=>{
    const rst_n=i>>2,valid=(i>>1)&1,ready=i&1
    const inputs={rst_n,valid,ready},steps=[]
    function value({key,left,right}){
      if(!right)return inputs[key]??Number(key.slice(-1))
      const a=left?value(left):null,b=value(right)
      const result=key==='!'?1-b:key==='&&'?a*b:Math.max(a,b)
      steps.push((a===null?'':a+' ')+key+' '+b+' → '+result)
      return result
    }
    const actual=value(root),expected=Number(i===7)
    const reason=!rst_n?'rst_n 为 0，复位有效，这一组不能记数。':
      !valid&&!ready?'复位已解除。没有有效数据，接收端也没准备好。':
      !valid?'发送端还没有给出有效数据。':!ready?'接收端还没准备好。':'复位已解除，数据有效且接收端就绪，应记一次。'
    const verdict=actual===expected?'一致':actual?'误放行':'漏计'
    return {num:i+1,bits:''+rst_n+valid+ready,actual,expected,verdict,reason,steps}
  })
}

export const firePanel=`<div class="fireLab">
  <div class="row wrap"><button type="button" id="firePreview" class="sub" aria-controls="fireTable">推演 8 组输入</button><small>仅用浏览器 · 不计成绩</small></div>
  <div id="fireTable" data-state="empty" aria-live="polite"></div>
</div>`

export function attachPreview(root,input,esc){
  const table=root.querySelector('#fireTable')
  const button=root.querySelector('#firePreview')
  button.onclick=()=>{
    let rows
    try{rows=fireVectors(input.value)}catch(err){
      table.dataset.state='error'
      table.textContent='无法推演。'+err.message+' 这里只推演三个信号、0、1、!、&&、|| 和括号。其他 SV 写法请查看下方语法范围，使用「编译并验证」检查。'
      return
    }
    const issues=rows.filter(r=>r.actual!==r.expected)
    table.dataset.state='ready'
    table.innerHTML=`<strong>${issues.length?'有 '+issues.length+' 组与规格不同':'8 组都与规格一致'}</strong> · 逻辑推演，未运行仿真
      <p>每组独立代入一次。组号与原理课的时钟拍数无关。点一行看算法。</p>
      <div class="fireColumns"><span>组</span><span>复位脚</span><span>有效</span><span>就绪</span><span>应记</span><span>草稿</span><span>对照</span></div>
      ${rows.map(r=>`<button class="fireColumns" data-vector="${r.num}" data-actual="${r.actual}" data-expected="${r.expected}" aria-label="第 ${r.num} 组，rst_n、valid、ready 依次为 ${r.bits.split('').join('、')}，应记 ${r.expected}，草稿 ${r.actual}，${r.verdict}">
      <span>${r.num}</span>${r.bits.split('').map(b=>`<b>${b}</b>`).join('')}<span>${r.expected}</span><b>${r.actual}</b><span>${r.verdict}</span></button>`).join('')}
      <div id="fireExplain"></div>
      <div class="row wrap"><button class="more" data-fire-back>回到表达式</button><button class="more" data-fire-close>收起推演</button></div>`
    const buttons=[...table.querySelectorAll('[data-vector]')]
    function select(r){
      buttons.forEach(b=>b.setAttribute('aria-pressed',String(+b.dataset.vector===r.num)))
      table.querySelector('#fireExplain').innerHTML=`<strong>第 ${r.num} 组 · ${r.verdict}</strong>　应记 ${r.expected}，草稿得 ${r.actual}。
        <p>${r.reason}</p>
        <div class="row wrap"><code>rst_n = ${r.bits[0]}</code><code>valid = ${r.bits[1]}</code><code>ready = ${r.bits[2]}</code></div>
        <code>${esc(input.value)}</code>
        <div class="fireSteps">${r.steps.map(s=>`<code>${esc(s)}</code>`).join('')||`<code>直接取值 → ${r.actual}</code>`}</div>`
    }
    buttons.forEach((b,i)=>b.onclick=()=>select(rows[i]))
    select(issues[0]||rows[7])
    table.querySelector('[data-fire-back]').onclick=()=>{
      input.focus({preventScroll:true})
      input.scrollIntoView({block:'center'})
    }
    table.querySelector('[data-fire-close]').onclick=()=>{
      table.replaceChildren()
      table.dataset.state='empty'
      button.focus()
    }
  }
  return ()=>{
    if(table.dataset.state==='empty')return
    table.dataset.state='stale'
    table.textContent='草稿有变动，点「推演 8 组输入」重新对照。'
  }
}
