// The address picker reads hardware traces. Formula checks are only validation.
let token=0
const counts=[1,2,4,8,16]
const need=ok=>{if(!ok)throw Error('Invalid mapper archive')}
const bits=(n,w)=>n.toString(2).padStart(w,'0')
const hex=n=>'0x'+n.toString(16).toUpperCase().padStart(2,'0')
function decode(raw,fault){
 const sets=new Map()
 let total=0
 for(const [j,line] of raw.split('\n').entries()){
   if(!line.startsWith('MAP '))continue
   const m=line.match(/^MAP a=(\d+) n=(\d+) mode=(\d+) bank=(\d+) row=(\d+) first=(-?\d+)$/)
   need(m)
   const [a,n,mode,bank,row,first]=m.slice(1).map(Number)
   const k=mode*5+counts.indexOf(n)
   need(counts.includes(n)&&k>=0&&k<10&&total++===a*10+k)
   const hi=Math.floor(a/n), lo=a%n
   need(bank===(mode?lo^(hi%n):lo)&&row===(fault&&mode&&n>1?hi-(hi%2):hi))
   if(!sets.has(k))sets.set(k,{cells:new Map(),list:[]})
   const {cells,list}=sets.get(k),addr=row*n+bank
   const old=cells.get(addr)
   need(first===(old?.a??-1))
   const item={a,n,mode,bank,row,hi,lo,first,line,pos:j+1}
   if(old){old.mate=a;item.mate=old.a}
   else cells.set(addr,item)
   list.push(item)
 }
 need(total===2560)
 const unique=[...sets.values()].reduce((s,x)=>s+x.cells.size,0)
 need(unique===(fault?2048:2560)&&raw.includes('RESULT locations=2560 distinct='+unique+' aliases='+(2560-unique)))
 return [...sets.values()].map(e=>e.list)
}
export function bankMap(ex,{text,esc,ic,modal}){
 const serial=++token
 requestAnimationFrame(async()=>{
   const root=document.querySelector('#bankMap[data-serial="'+serial+'"]')
   if(!root)return
   try{
     const get=async(key,hash)=>{
       const raw=(await text(key)).replaceAll('\r\n','\n')
       const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(raw))
       need([...new Uint8Array(digest)].map(i=>i.toString(16).padStart(2,'0')).join('')===hash)
       return raw
     }
     const [ok,bug,sv,rtl]=await Promise.all([ex.normal,ex.fault,ex.sweep,ex.rtl].map(f=>get(f.key,f.sha)))
     if(root.isConnected)setup(root,[decode(ok,false),decode(bug,true)],sv,rtl)
   }catch{
     root.dataset.state='error'
     root.innerHTML='<p role="alert">存储体映射的实测文件未通过核对，已暂停显示。</p>'
   }
 })
 function setup(root,tables,sv,rtl){
   const $=s=>root.querySelector(s)
   const addr=[0,4,8,12]
   let page=0,target=0
   root.innerHTML=`<div class="bmTop"><h2>四个客户端能同时访问吗</h2><small>XSim 2023.2 · 256 个字</small></div>
    <p>每个存储体只有一个端口。假设四个客户端都能发出请求，先比较落在哪个存储体，再检查行号。这里显示同时可选的请求数，具体由谁赢还要看仲裁。</p>
    <div class="bmPreset"><button id="bmPresetConflict">同体争用</button><button id="bmPresetSpread">异或分散</button>
      <button id="bmPresetReverse">异或也会冲突</button><button id="bmPresetAlias">重现地址别名</button></div>
    <div class="bmOpts">
     <label>存储体数<select id="bmCount">${counts.map(n=>`<option value="${n}" ${n===4?'selected':''}>${n}</option>`).join('')}</select></label>
     <label>映射方式<select id="bmMode"><option value="0">线性</option><option value="1">异或</option></select></label>
     <label><input type="checkbox" id="bmFault">注入行号错误</label>
    </div>
    <div id="bmInput">${addr.map((a,i)=>`<label>C${i} 字地址<input type="number" min="0" max="255" id="bmAddr${i}" value="${a}" inputmode="numeric"></label>`).join('')}</div>
    <p id="bmError" role="alert" hidden>请输入 0 到 255 之间的整数字地址。</p>
    <div id="bmResult">
     <div id="bmSummary" aria-live="polite"></div>
     <div id="bmRows"></div><p id="bmExplain"></p>
     <div class="bmPick"><label>点击地址填入<select id="bmTarget">${addr.map((_,i)=>`<option value="${i}">C${i}</option>`).join('')}</select></label>
     <label>地址范围<select id="bmPage">${Array.from({length:8},(_,i)=>`<option value="${i}">${i*32} – ${i*32+31}</option>`).join('')}</select></label></div>
     <div id="bmTile"></div><small>上方是字地址。B 表示存储体，R 表示行。边框标出已选地址。</small>
     <div id="bmBits"></div>
     <details id="bmRaw"><summary>核对当前四个位置的实测行</summary><p id="bmFile"></p><pre tabindex="0" id="bmTrace"></pre>
      <p>first 为 −1 表示扫描时还没有更小的地址指向该位置。若为非负数，它就是最早占用此位置的字地址。归档逐一输入 256 个地址，四路请求的组合由页面从记录中取出。</p>
     </details>
    </div>
    <div class="bmPreset"><button id="bmRtl">查看映射 RTL</button><button id="bmTb">查看遍历测试台</button></div>`
   const box=i=>$('#bmAddr'+i)
   const count=$('#bmCount'),mode=$('#bmMode'),bug=$('#bmFault')
   function draw(){
     const n=+count.value,m=+mode.value,f=+bug.checked,b=Math.log2(n)
     const table=tables[f][5*m+b]
     const chosen=addr.map(a=>table[a])
     const banks=new Map(),clashes=[]
     chosen.forEach((v,i)=>{
       const all=banks.get(v.bank)||[]
       for(const j of all)if(addr[j]!==v.a&&chosen[j].row===v.row)clashes.push('C'+j+' 与 C'+i)
       all.push(i);banks.set(v.bank,all)
     })
     root.dataset.count=n;root.dataset.mode=m;root.dataset.fault=!!f
     root.dataset.accepts=banks.size;root.dataset.clashes=clashes.length
     const repeat=4-new Set(addr).size
     $('#bmSummary').innerHTML=`<strong>${banks.size} / 4</strong><div><b>本拍最多选中 ${banks.size} 个请求</b><br>访问 ${banks.size} 个存储体，${4-banks.size} 个请求需等待。</div>`
     $('#bmRows').innerHTML=chosen.map(({a,bank,row,first,mate},i)=>{
       const same=banks.get(bank).length>1
       const detail=mate!==undefined?(addr.includes(mate)?'本拍与地址 ':'另与未选地址 ')+mate+' 别名':same?'同体争用':'可独立访问'
       return `<div data-address="${a}" data-bank="${bank}" data-row="${row}" data-alias="${first}">
        <span>C${i}　<b>${a}</b></span><b class="bmBank">B${bank}</b><span>行 ${row}</span><small class="${mate!==undefined?'bad':same?'busy':''}">${detail}</small></div>`
     }).join('')
     $('#bmExplain').textContent=(clashes.length?clashes.join('，')+' 的字地址不同，存储体和行号却完全相同。分开两拍也会写到同一位置。':
       repeat?'同一地址被重复请求也要争用端口。相同字地址对应相同位置是预期行为。':
       banks.size<4?'同一存储体的不同位置要轮流访问，存储内容仍可以各自保存。':'这四个请求互不争用。')+
       (f?m&&n>1?' 当前映射丢掉了行号最低位，256 个字只对应 128 个位置。红字也标出未选中的别名地址，争用只统计当前四路。':' 这个故障只影响存储体数大于 1 的异或分支。':' 当前 256 个字对应 256 个不同位置。')
     $('#bmTile').innerHTML=table.slice(page*32,page*32+32).map(v=>
       `<button type="button" data-bm-word="${v.a}" aria-label="字地址 ${v.a}，存储体 ${v.bank}，行 ${v.row}" aria-pressed="${addr.includes(v.a)}"><b>${v.a}</b><small>B${v.bank} R${v.row}</small></button>`).join('')
     const v=chosen[target],a=v.a
     const exp=n===1?'单存储体分支直接输出 bank=0、row=addr。':m?
       '低 '+b+' 位 '+bits(v.lo,b)+' XOR 接下来的 '+b+' 位 '+bits(v.hi%n,b)+' = '+bits(v.bank,b)+'，选中 B'+v.bank+'。':
       '低 '+b+' 位 '+bits(v.lo,b)+' 选中 B'+v.bank+'。'
     $('#bmBits').innerHTML=`<b>C${target}　${hex(a)}　${bits(a,8)}</b><p>${exp}行号原值为 ${v.hi}，实测为 ${v.row}。</p>`
     $('#bmTrace').textContent=chosen.map((v,i)=>'C'+i+' L'+v.pos+'  '+v.line).join('\n')
     $('#bmFile').textContent=f?'logs/fault.log · BUG_MAP_ALIAS':'logs/normal.log'
   }
   function sync(focus){
     const valid=addr.every((a,i)=>Number.isInteger(box(i).valueAsNumber)&&box(i).validity.valid)
     $('#bmError').hidden=valid
     $('#bmResult').hidden=!valid
     root.dataset.valid=valid
     if(!valid){
       delete root.dataset.accepts
       delete root.dataset.clashes
       return
     }
     addr.forEach((_,i)=>addr[i]=box(i).valueAsNumber)
     if(focus!==undefined){
       target=focus;page=Math.floor(addr[focus]/32)
       $('#bmTarget').value=target
       $('#bmPage').value=page
     }
     draw()
   }
   root.addEventListener('input',e=>{
     if(e.target.id.startsWith('bmAddr'))sync(Number(e.target.id.at(-1)))
   })
   root.addEventListener('change',e=>{
     if(e.target===count||e.target===mode||e.target===bug)sync()
     if(e.target.id==='bmTarget')sync(Number(e.target.value))
     if(e.target.id==='bmPage'){page=Number(e.target.value);sync()}
   })
   const presets={
     bmPresetConflict:[[0,4,8,12],0,false],bmPresetSpread:[[0,4,8,12],1,false],
     bmPresetReverse:[[0,5,10,15],1,false],bmPresetAlias:[[1,4,2,3],1,true]
   }
   root.addEventListener('click',e=>{
     const btn=e.target.closest('button')
     if(!btn)return
     if(Object.hasOwn(presets,btn.id)){
       const [words,map,err]=presets[btn.id]
       count.value=4;mode.value=map;bug.checked=err
       words.forEach((v,i)=>box(i).value=v)
       sync(0)
     }
     if(btn.dataset.bmWord!==undefined){
       box(target).value=btn.dataset.bmWord;sync()
       $('#bmTile [data-bm-word="'+btn.dataset.bmWord+'"]').focus({preventScroll:true})
     }
     if(['bmRtl','bmTb'].includes(btn.id)){
       const code=btn.id==='bmRtl'?rtl:sv
       modal('<h2>'+(btn.id==='bmRtl'?'bank_mapper.sv':'sweep.sv')+'</h2><pre class="log">'+esc(code.trimEnd().split('\n').map((s,i)=>String(i+1).padStart(3)+'  '+s).join('\n'))+'</pre>',true)
     }
   })
   sync(0)
   root.dataset.state='ready'
 }
 return `<section id="bankMap" data-state="loading" data-serial="${serial}">正在核对地址映射与 5,120 行 XSim 测量…</section>`
}
