function readInit(log){
 const entries=[...log.matchAll(/^INIT wa=(\d+) wd=([0-9a-f]{2}) ra=0 expected=([0-9a-f]{2}) got=([0-9a-f]{2})\r?$/gmi)]
 return entries.map(([,a,d,e,q])=>({address:Number(a),data:d,expected:e,read:q}))
}
function ramWidget(project,{text,ic,esc}){
 if(!project)return ''
 requestAnimationFrame(async()=>{
   const host=document.querySelector('#ramView')
   if(!host)return
   try{
     const [ok,bad]=await Promise.all([project.logKey,project.files.find(f=>f.path.endsWith('ram.fault.log')).key].map(text))
     const good=readInit(ok),fault=readInit(bad)
     const first=fault.findIndex(x=>x.expected!==x.read)
     if(good.length!==8||first<1||fault.length!==first+1||good.some((x,i)=>x.address!==i||x.read!==x.expected)
       ||fault.some((x,i)=>x.address!==i||x.data!==good[i].data||x.expected!==good[i].expected))throw Error()
     let current=first-1,guess
     const bin=n=>n.toString(2).padStart(3,'0')
     function draw(){
       const a=good[current],b=fault[current],wrong=a.read!==b.read
       const keys=fault.map((x,i)=>`<button data-addr="${i}" aria-pressed="${i===current}"><b>${bin(x.address)}</b><span>写 ${x.data.toUpperCase()}</span></button>`)
       host.innerHTML=`<div class="titleline"><h3>写另一个地址，盯住地址 0</h3><small>8 字 × 8 位 · 实测回放</small></div>
        <p class="fileHint">选择一次写入。上行是三位二进制地址，下行是十六进制写入值。读地址始终是 000。</p>
        <div class="ramSelect">${keys.join('')}</div>
        <div class="ramRead"><div><small>正常组读到</small><b>0x${a.read.toUpperCase()}</b></div>
         ${ic('ArrowUpDown',18)}<div class="${wrong?'corrupt':''}"><small>注错组读到</small><b>0x${b.read.toUpperCase()}</b></div></div>
        <div class="ramFooter"><button class="sub" data-dir="-1" ${current===0?'disabled':''}>${ic('ChevronLeft',14)} 上一笔</button>
         <span>写地址 ${current}，读地址 0</span><button class="sub" data-dir="1" ${current===first?'disabled':''}>下一笔 ${ic('ChevronRight',14)}</button></div>
        <pre class="ramSample">${esc('INIT wa='+current+' wd='+b.data+' ra=0 expected='+b.expected+' got='+b.read)}</pre>
        <small>显示两组日志中共同存在的写入。故障组在首处不符时终止。</small>
        <h3>假设只丢失一个地址位，最可疑的是哪一位？</h3>
        <div class="row wrap">${[2,1,0].map(n=>`<button class="sub${guess===n?(2**n===first?' right':' bad'):''}" data-bit="${n}">A[${n}]</button>`).join('')}</div>
        <div aria-live="polite">${guess===undefined?'':2**guess===first?
          '<div class="feedback right"><b>预测正确</b><p>100 和 000 只有最高位不同。用 101 与 001 再做一组写后读，可以检验这个猜想。单次观测还不能排除其他数据通路错误。</p></div>':
          '<div class="feedback bad">比较第一次出错的写地址和固定的读地址。最右边是 A[0]，它们究竟哪一位不同？</div>'}</div>`
     }
     draw()
     host.addEventListener('click',e=>{
       const t=e.target.closest('button')
       if(!t||t.disabled)return
       const [field,value]=Object.entries(t.dataset)[0]
       if(field==='addr')current=Number(value)
       if(field==='dir')current=Math.min(first,Math.max(0,current+Number(value)))
       if(field==='bit')guess=Number(value)
       draw()
       host.querySelector(`[data-${field}="${value}"]`)?.focus({preventScroll:true})
     })
   }catch{host.textContent='未读到完整的 RAM 日志。请核对实测文件。'}
 })
 return '<div id="ramView" class="numeric">正在读取 RAM 实测记录…</div>'
}

export { ramWidget, readInit }
