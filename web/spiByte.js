let serial=0
const stamps={
 'all.log':'c93117ef3043f9991e88c5ec2fa820724ac7261f6b3625b98f5b9bfd1b0c50b0',
 'label.log':'53931ef6ee65dce3953abfc34f2e87cbb8878618e22aa53ab9e0f82c297e8367',
 'original.log':'a2393c31a79e31dca3411ea2c7c18f0ab96795eb6509a1db768096a16b64fc28',
 'ports.log':'f08a567200f57c78d4e8e4624abd7da2a14d9aaa04cd10205f90197727c20ebf',
 'probe.sv':'5077a3c748f3df0f32e0e5b46c3be945f32d64aa882737feff008291b4d35461'
}
const hex=n=>n.toString(16).toUpperCase().padStart(2,'0')
const binary=n=>n.toString(2).padStart(8,'0')
const need=ok=>{if(!ok)throw Error('SPI byte proof')}
async function decode(meta,text){
 const keys=new Set()
 const entries=await Promise.all(Object.entries(stamps).map(async([name,stamp])=>{
   const f=meta[name]
   need(f?.key&&!keys.has(f.key)&&f.sha===stamp)
   keys.add(f.key)
   const contents=(await text(f.key)).replaceAll('\r\n','\n')
   const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(contents))
   need([...new Uint8Array(hash)].map(k=>hex(k)).join('').toLowerCase()===stamp)
   return [name,contents.split('\n')]
 }))
 const data=Object.fromEntries(entries)
 const rows=new Map()
 data['all.log'].forEach((line,i)=>{
   if(!line.startsWith('BYTE '))return
   const row=Object.fromEntries(line.split(' ').slice(1).map(s=>s.split('=')))
   const m=Number(row.mode),n=parseInt(row.tx,16),id=m*256+n
   need(Number.isInteger(m)&&m>=0&&m<4&&n>=0&&n<256&&!rows.has(id))
   const samples=[...row.pins].filter((_,j)=>j%2===m%2).join('')
   need(samples===row.bits&&samples===binary(n)&&row.rx===row.tx&&+row.last===+row.dv)
   need(+row.sample1===+row.edge1+40*(m%2)&&+row.last===+row.sample1+7*80)
   rows.set(id,{...row,raw:`all.log · L${i+1}\n${line}`})
 })
 need(rows.size===1024)
 const labels=['original','label'].map((id,i)=>{
   const name=id+'.log',log=data[name]
   const pos=log.findIndex(line=>line.startsWith('Sent out '))
   const wave=data['ports.log'],idx=wave.indexOf(id+'.vcd')+1
   need(pos>0&&idx>0&&wave[idx].includes('tx='+(i?'41':'c1')))
   return `${name} · L${pos+1}\n${log[pos]}\n${id}.vcd → ports.log · L${idx+1}\n${wave[idx]}`
 })
 return {rows,labels,probe:data['probe.sv'].join('\n')}
}

function mount(root,{rows,labels,probe}){
 const q=id=>root.querySelector('#sb'+id)
 const opts=[0,1,2,3].map(m=>`<option value="${m}" ${m===3?'selected':''}>模式 ${m} · CPOL ${m>>1} · CPHA ${m%2}</option>`).join('')
 root.innerHTML=`<div class="sbBar"><h3>改一位，预测收到的字节</h3><span>XSim 实测 · 1,024 帧</span></div>
 <p>从 C1 开始。点最左边的第 7 位，把 1 改成 0。主机的输出 MOSI 接回输入 MISO，先写下你预计收到的两位十六进制数。</p>
 <div class="sbBar"><label for="sbMode">时钟模式</label><select id="sbMode">${opts}</select></div>
 <div id="sbTx" class="sbEight" role="group" aria-label="点按翻转发送位"></div>
 <div class="sbBar"><strong id="sbValue"></strong><div class="sbTools"><button id="sbBase">还原 C1</button><button id="sbClear">全 0</button><button id="sbMirror">试试 81</button></div></div>
 <form id="sbForm"><label for="sbGuess">预计收到</label><input id="sbGuess" autocomplete="off" spellcheck="false" placeholder="如 0A" aria-describedby="sbHint"><button id="sbCheck">查实测</button></form>
 <p id="sbHint">点查实测会读取已经跑过的对应帧。这里不会修改项目或启动新的仿真。</p>
 <div id="sbResult" role="status"></div>
 <section id="sbFrame" hidden>
  <p id="sbRule"></p>
  <div id="sbEdges" class="sbEight" role="group" aria-label="每列是一位的两个时钟沿"></div>
  <div id="sbSample" aria-live="polite"></div>
  <div id="sbWire" class="sbBar"></div>
  <details id="sbLog"><summary>核对该帧原始记录</summary><pre id="sbLine"></pre>
  <p>时间单位为 ns。accept 是主机接受输入的时刻。pins 是每次 SCLK 跳变时的输出，bits 只保留八个采样沿。dv 是接收有效脉冲上升的时刻，探针等 1 ns 再读 rx。中间各沿的时刻按实测首沿与已核对的 40 ns 间隔计算。</p></details>
  <details><summary>查看这 1,024 帧的探针源码</summary><pre id="sbCode"></pre></details>
 </section>
 <details id="sbStale"><summary>再找一处错误 · 第 75 行改了，第 76 行呢</summary>
  <p>这里换到原项目的模式 3 测试台。第二次只在副本中把发送参数从 C1 改成 41，打印语句原样保留。下面的时刻属于这两次单独的仿真。</p>
  <pre>75  SendSingleByte(8'h41);\n76  $display("Sent out 0xC1, Received 0x%X", r_Master_RX_Byte);</pre>
  <p>第二次日志显示 Sent out 0xC1, Received 0x41。哪条证据可以独立确认线路上送了什么？</p>
  <div class="sbTools"><button data-proof="print">发送文字</button><button data-proof="pins">MOSI 八次采样</button><button data-proof="end">$finish</button></div>
  <p id="sbWhy" role="status"></p><div id="sbWitness" hidden><pre id="sbOld"></pre><pre id="sbNew"></pre>
  <p>两次都在 86 ns 接受输入，在 122 至 346 ns 的八个上升沿采样。第二次发出的最高位为 0，回环收发一致。修正打印时要读取这次锁存的发送值，保留独立的引脚比较。</p></div>
 </details>`
 let mode=3,tx=0xc1,active=null
 const bits=Array.from({length:8},(_,i)=>7-i)
 q('Tx').innerHTML=bits.map(b=>`<button type="button" data-tx="${b}"><small>位 ${b}</small><b></b></button>`).join('')
 q('Code').textContent=probe
 q('Old').textContent=labels[0]
 q('New').textContent=labels[1]
 function hide(){
   active=null
   q('Result').textContent=''
   q('Result').removeAttribute('data-ok')
   q('Frame').hidden=true
   q('Line').textContent=''
   q('Sample').textContent=''
   q('Wire').replaceChildren()
   q('Edges').replaceChildren()
   q('Log').open=false
   delete root.dataset.sample
   delete root.dataset.checked
 }
 function paint(n){
   tx=n
   hide()
   q('Guess').value=''
   q('Value').textContent='发送 0x'+hex(tx)
   Object.assign(root.dataset,{tx:hex(tx),mode})
   for(const button of q('Tx').children){
     const bit=+button.dataset.tx,v=(tx>>bit)&1
     button.lastElementChild.textContent=v
     button.setAttribute('aria-label',`第 ${bit} 位，当前为 ${v}，点击翻转`)
     button.setAttribute('aria-pressed',String(!!v))
   }
 }
 function inspect(i){
   const r=active
   if(!r)return
   const edge=2*i+mode%2+1
   const time=Number(r.sample1)+80*i
   const direction=[0,3].includes(mode)?'上升沿':'下降沿'
   root.dataset.sample=i+1
   for(const cell of q('Edges').children)cell.setAttribute('aria-pressed',String(+cell.dataset.pos===i))
   q('Sample').textContent=`第 ${i+1} 次采样 · SCLK 第 ${edge} 次跳变，${time} ns，${direction}。读到 ${r.bits[i]}，放入第 ${7-i} 位。`
 }
 function show(guess){
   const r=rows.get(mode*256+tx)
   active=r
   const correct=guess===parseInt(r.rx,16)
   const mirror=parseInt(binary(tx).split('').reverse().join(''),2)
   const swapped=(tx%16)*16+(tx>>4)
   let note='从第 7 位开始，按采样顺序拼回八位。'
   if(correct)note=mirror===tx?'这个字节倒过来也是它自己。想检验位序，换成 41 再试。':'再改一位，找出第一次不同的采样。'
   else if(tx===0x41&&guess===0xc1)note='这是改动前的值。找找最高位现在是几。'
   else if(guess===mirror)note='你把八位倒过来了。第一次采到的位要放在最左边。'
   else if(guess===swapped)note='你把高低两个半字节交换了。先把前四次采样并成左边的一位十六进制数。'
   else{
     const first=[...r.bits].findIndex((b,i)=>b!==binary(guess)[i])
     note=`先看第 ${first+1} 次采样。你写的是 ${binary(guess)[first]}，引脚是 ${r.bits[first]}。`
   }
   root.dataset.checked=correct?'right':'retry'
   q('Result').dataset.ok=String(correct)
   q('Result').textContent=`${correct?'预测与实测相同':'再核对一次'} · 预测 ${hex(guess)}，回环收到 ${r.rx.toUpperCase()}。${note}`
   q('Rule').textContent=`模式 ${mode} 的 SCLK 空闲为 ${mode>>1}，每列两次跳变，取第 ${1+mode%2} 次。点一列，确认它在字节里的位置。`
   q('Edges').innerHTML=bits.map((b,i)=>{
     const pair=r.pins.slice(i*2,i*2+2)
     return `<button type="button" data-pos="${i}" aria-label="采样 ${i+1}，第 ${b} 位，读到 ${r.bits[i]}">
      <small>第 ${i+1} 次</small><span>${[...pair].map((v,j)=>`<i data-take="${j===mode%2}">${v}</i>`).join('')}</span>
      <b>${r.bits[i]}</b></button>`
   }).join('')
   q('Wire').innerHTML=`<span>输入 ${r.accept} ns</span><span>采样 ${r.bits.slice(0,4)} ${r.bits.slice(4)}</span><span>接收有效 ${r.dv} ns</span>`
   q('Line').textContent=r.raw
   q('Frame').hidden=false
   inspect(correct?0:[...r.bits].findIndex((b,i)=>b!==binary(guess)[i]))
 }
 q('Mode').onchange=e=>{mode=+e.target.value;paint(tx)}
 q('Tx').onclick=e=>{
   const b=e.target.closest('[data-tx]')
   if(b)paint(tx^(1<<Number(b.dataset.tx)))
 }
 q('Edges').onclick=e=>{
   const b=e.target.closest('[data-pos]')
   if(b)inspect(+b.dataset.pos)
 }
 for(const [key,value] of [['Base',0xc1],['Clear',0],['Mirror',0x81]])q(key).onclick=()=>paint(value)
 q('Guess').oninput=hide
 q('Form').onsubmit=e=>{
   e.preventDefault()
   const input=q('Guess').value.trim()
   if(!/^(?:0x)?[a-f0-9]{2}$/i.test(input)){
     hide()
     q('Result').textContent='请填两位十六进制数，例如 0A。可加 0x 前缀。'
     q('Guess').focus()
     return
   }
   show(parseInt(input,16))
 }
 q('Stale').onclick=e=>{
   const choice=e.target.closest('[data-proof]')
   if(!choice)return
   for(const b of root.querySelectorAll('[data-proof]'))b.setAttribute('aria-pressed',String(b===choice))
   const key=choice.dataset.proof
   q('Witness').hidden=key!=='pins'
   q('Why').textContent={
     print:'发送文字在引号里写死了。只修改第 75 行不会让文字跟着变。',
     end:'仿真走到结束不能证明每一位都传对了。要找传输过程中的记录。',
     pins:'对。接收值来自变量，发送文字却固定写着 C1。对照独立提取的原测试台波形和改动后的波形。'
   }[key]
 }
 paint(tx)
 root.dataset.state='ready'
}
export function spiByte(meta,{text}){
 const id=++serial
 requestAnimationFrame(async()=>{
   const root=document.querySelector(`#spiByte[data-instance="${id}"]`)
   if(!root)return
   try{
     const data=await decode(meta,text)
     if(root.isConnected)mount(root,data)
   }catch{
     root.dataset.state='error'
     root.innerHTML='<p role="alert">SPI 归档不完整或与源码记录不符，当前无法判读。请核对实测数据后再试。</p>'
   }
 })
 return `<section id="spiByte" data-instance="${id}" data-state="loading" aria-label="SPI 发送与回环预测">正在核对四种模式的 1,024 帧记录…</section>`
}
