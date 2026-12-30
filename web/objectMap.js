// Only use pinned classroom code and XSim transcripts. The drawings are source-level models.
const refs=[
 ['handle-copy','key','8672cdd0ca388ee5409cff9171d55d152d7ac1bd704d2eddc150885ae4ebe440'],
 ['handle-copy','logKey','e0df5751a0595ad258a7fc7609a3fa3bcc112bbbe5db2ad24e96a59adcdefbbe'],
 ['object-snapshot','key','4b94afcd7753ba0cc8d980232c5e48e09329e219f8674c0da2ed6e3ed095c446'],
 ['object-snapshot','logKey','3a5c9c170234a7581be1a3a7a07305fb7769af2ab5cd6ed03ba0e87d7109e67d'],
 ['object-snapshot','faultLogKey','7212e2b9c2b280675a909b9db3ab24279e74848a0b635d6d96a8c2299e808dcd'],
 ['fld-compare','fixtureKey','1a7f8f5391542184e246359d90bdf3e69ff6acdc47a9270779901d94674bdc32'],
 ['fld-compare','key','b4439d7190fc18dfda086700b188a72002a55f640912eeb02424d66cf33f8b98'],
 ['fld-compare','logKey','cf710b8b0df7f886028b3016bf49081c15a0568fdac7b8b52b4ea993b0974598'],
 ['fld-compare','faultLogKey','7093fdf00417fdfc67f8cfb18bf59206780aff6db3e8465df0e52c777cda2110']
]
const names=['句柄','子对象','比较']
let serial=0
function need(ok){if(!ok)throw Error('Object reference evidence mismatch')}
async function evidence(db,text){
 const docs=await Promise.all(refs.map(async ([id,field,hash])=>{
   const ex=db.exercises.find(x=>x.id===id)
   need(ex?.[field])
   const body=(await text(ex[field])).replaceAll('\r\n','\n')
   const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(body))
   need(Array.from(new Uint8Array(digest),v=>v.toString(16).padStart(2,'0')).join('')===hash)
   const path=({key:ex.file,fixtureKey:'src/fixture.sv',logKey:ex.log,faultLogKey:ex.faultLog})[field]
   return {path,lines:body.split('\n')}
 }))
 const [plain,one,snapshot,deep,shallow,fixture,policy,normal,skipped]=docs
 function record(doc,prefix){
   const ids=doc.lines.flatMap((line,i)=>line.startsWith(prefix)?[i+1]:[])
   need(ids.length===1)
   const row=doc.lines[ids[0]-1]
   return {line:ids[0],...Object.fromEntries([...row.matchAll(/ (\w+)=(\S+)/g)].map(x=>[x[1],x[2]]))}
 }
 const result=record(one,'RESULT ')
 need(result.a==='9'&&result.alias==='9'&&result.saved==='6')
 const copies=[deep,shallow].map((log,fault)=>{
   const copy=record(log,'COPY '),create=record(log,'CREATE '),write=record(log,'WRITE ns=0 '),edit=record(log,'EDIT '),history=record(log,'HISTORY ')
   need(copy.data==='11'&&copy.equal==='1'&&edit.archived===(fault?'22':'11')&&+edit.equal===fault)
   need(create.same_outer==='0'&&+create.same_child===fault&&create.factory==='replacement'&&create.clone==='frame')
   need(write.data==='11'&&edit.current==='22'&&history.raw==='22/22'&&history.snapshots===(fault?'22/22':'11/22'))
   return {copy,create,write,edit,history,log}
 })
 const fields=[normal,skipped].map((log,fault)=>{
   const base=record(log,'FLD_BASE '),input=record(log,'FLD_INPUT ns=3 '),view=record(log,'FLD_VIEW ns=3 '),check=record(log,'FLD_CHECK ns=3 ')
   need(base.addr==='2'&&input.addr==='5'&&input.edit==='address'&&view.equal===check.got&&check.want==='0'&&+check.got===fault)
   return {base,input,view,check,log}
 })
 return {plain,one,snapshot,fixture,policy,result,copies,fields}
}

function build(root,docs,start,{esc,ic,link}){
 const {plain,one,snapshot,fixture,policy,result,copies,fields}=docs
 let stage=start,fault=0,pick=-1,after=false
 const q=id=>root.querySelector('#om'+id)
 const snippet=(doc,ids)=>'<small>'+esc(doc.path)+'</small><pre>'+
    ids.map(n=>'L'+n+'  '+esc(doc.lines[n-1].trim())).join('\n')+'</pre>'
 const to=(route,label)=>route===location.hash.split('/').slice(1,3).join('/')?'':link(route,label+' '+ic('ArrowRight',14),'inline')
 const btn=(name,key,title,selected)=>'<button type="button" data-om-'+name+'="'+key+'" aria-pressed="'+selected+'">'+title+'</button>'
 const titles=['改一处，谁会跟着变？','两个外层对象，还会共用数据吗？','地址没跟着变，为什么还判相等？']
 function lesson(){
   const steps=[
     {prompt:'把 alias_handle.data 改为 9。还有谁会读到 9？',options:['只有 a','只有 saved','两者都读到'],correct:0,
      body:'句柄指向要读写的对象。这里有三个名字，只有两次 new。a 和 alias_handle 指向同一个对象，saved 指向另一个。',
      source:snippet(plain,[9,10,11,12,13,14])},
     {prompt:'只把 src.payload.data 改成 22。第一份快照 first 会读到什么？',options:['仍是 11','变为 22'],correct:fault,
      body:'数字按十六进制读。src 是原件，first 是第一次 clone 得到的副本。两个外层对象各有一个 payload 句柄。顺着它找保存字节的子对象。',
      source:snippet(snapshot,fault?[58,145]:[60,61,62,145])},
     {prompt:'只把 candidate 的地址改为 5。compare 会怎样判？',options:['相等','不同'],correct:1-fault,
      body:'另一次课堂实验。两笔写命令是独立对象，数据都是 A5。规则要求地址也相同。'+(fault?'故障组用 UVM_NOCOMPARE 让自动比较跳过地址。':'正常组把地址纳入比较。'),
      source:snippet(fixture,[95,96,116,122])+snippet(fault?policy:fixture,[fault?7:22])}
   ]
   const w=copies[fault],f=fields[fault]
   const answers=[
     'alias_handle = a 复制了句柄。saved.data = a.data 只抄下当时的整数 6。改完以后，从 a 读到 '+result.a+'，从 saved 读到 '+result.saved+'。',
     (fault?'这条分支用了浅复制。只给副本换了外层对象，里面的 payload 仍指向原来的子对象。':'新建子对象再复制其中的 data，改原件时第一份快照保持独立。')+
      '第二次发布后，直接存句柄的队列读到 '+w.history.raw+'，两份快照读到 '+w.history.snapshots+'。',
     '基准地址仍是 2，另一笔为 5。按规格应判不同，want='+f.check.want+'。实测 equal='+f.view.equal+'，'+(fault?'漏掉了地址差异。两个对象的数据没有串改，要查比较规则。':'自动比较也判不同。这里比较的是字段值。')
   ]
   const rows=[
     snippet(one,[result.line]),
     snippet(w.log,[w.copy.line,w.write.line,w.create.line,w.edit.line,w.history.line]),
     snippet(f.log,[f.base.line,f.input.line,f.view.line,f.check.line])
   ]
   const source=[
     snippet(plain,[6,9,10,11,12,13,14,15,16]),
     snippet(snapshot,[57,58,59,60,61,62,63,93,94,96,121,122,123,124,133,134,135,136,139,145,146,150,151]),
     snippet(fixture,[95,96,104,112,116,120,121,122])+snippet(fault?policy:fixture,[fault?7:22])
   ]
   const label=(name,t)=>'<div class="omRef"><b>'+name+'</b><small>'+t+'</small></div>'
   const node=(name,val,changed,shared=false)=>'<div class="omNode'+(shared?' omTogether':'')+(changed?' omChanged':'')+'"><span>'+name+'</span><b>'+val+'</b></div>'
   const arrow='<span class="omArrow" aria-hidden="true">→</span>'
   function picture(){
     if(stage===0)return label('a','alias_handle')+arrow+node('对象甲 · data',after?result.a:'6',after)+
       label('saved','另一次 new')+arrow+node('对象乙 · data',result.saved,false)
     if(stage===1)return label('src','外层甲')+arrow+node(fault?'共用子对象':'子对象甲',after?w.edit.current:w.write.data,after,!!fault)+
       label('first','外层乙')+arrow+(fault?'':node('子对象乙',after?w.history.snapshots.split('/')[0]:w.write.data,false))
     return label('base','原命令')+arrow+node('地址',f.base.addr,false)+
       label('candidate','对照命令')+arrow+node('地址',after?f.input.addr:f.base.addr,after)
   }
   const factory='<details id="omFactory"><summary>工厂和 clone 创建了谁？</summary>'+
     '<p>src 先用 new 建好，类型是 frame。随后登记替换，type_id::create 向工厂请求，得到 '+esc(w.create.factory)+'。订阅器对已有实例调用 clone，本例创建的仍是 '+esc(w.create.clone)+'。</p>'+
     '<p>名字同为 monitor，same_outer='+w.create.same_outer+' 表示外层不同。same_child='+w.create.same_child+' 表示两者'+(fault?'共用':'没有共用')+'子对象。把“创建哪种类型”和“复制到哪一层”分开核对。</p>'+
     snippet(w.log,[w.create.line])+snippet(snapshot,[94,121,133,134,135,136,139])+
     to('lesson/uvm-object-create','拆开看两种 create')+to('practice/fac-type','去工厂课堂试一次类型替换')+'</details>'
   const routes=[
     [to('practice/handle-copy','预测三个名字的读数'),to('lesson/uvm-clone','看队列里为什么只有最后一个值')],
     [to('practice/object-snapshot','看两组完整快照实验'),to('lesson/uvm-object-copy','逐行读 do_copy')],
     [to('practice/fld-compare','逐次核对字段策略'),to('lesson/job-field-review','写一份字段评审')]
   ]
   return {steps,answers,rows,source,picture,factory,routes,w}
 }
 const controls=()=>'<div class="omButtons" id="omModes">'+['正常组','故障组'].map((t,k)=>btn('mode',k,t,k===fault)).join('')+'</div>'
 const area=q('Body')
 area.innerHTML='<div class="omButtons" id="omTabs">'+names.map((t,k)=>btn('tab',k,t,k===stage)).join('')+
    '</div><h3 id="omTitle"></h3><p id="omLead"></p><div id="omMode"></div><div id="omSnippet"></div>'+
    '<div id="omPanel"><small id="omStamp"></small><div id="omGraph"></div></div>'+
    '<fieldset id="omAsk"><legend></legend><div class="omButtons"></div></fieldset>'+
    '<div id="omFeedback" role="status"></div><div id="omMore"></div><div id="omRoutes"></div>'
 function draw(){
   const {steps,answers,rows,source,picture,factory,routes,w}=lesson(),st=steps[stage]
   root.dataset.step=stage+1
   root.dataset.mode=fault?'fault':'normal'
   root.dataset.at=after?'after':'before'
   q('Tabs').querySelectorAll('button').forEach((b,i)=>b.setAttribute('aria-pressed',String(i===stage)))
   q('Title').textContent=titles[stage]
   q('Lead').textContent=st.body
   q('Mode').innerHTML=stage?controls():''
   q('Snippet').innerHTML=st.source
   q('Stamp').textContent=(after?'改动后':'改动前')+' · 按源码推演指向关系'
   q('Graph').innerHTML=picture()
   q('Ask').querySelector('legend').textContent=st.prompt
   q('Ask').querySelector('div').innerHTML=st.options.map((t,k)=>btn('answer',k,t,k===pick)).join('')
   const read=pick!==-1
   q('Feedback').innerHTML=read?'<p><b>'+(pick===st.correct?'判断正确。':'再沿箭头看一次。')+'</b>'+answers[stage]+'</p>':''
   q('More').innerHTML=(read?'<div class="omButtons">'+btn('time',0,'改动前',!after)+btn('time',1,'改动后',after)+'</div>'+
     '<details id="omEvidence"><summary>核对这组实测与源码行号</summary>'+rows[stage]+
     (stage===1?'<p>first 看 HISTORY 中 snapshots 斜线前的值。第二次发布后，才从这条记录读到它。</p>'+
       '<p>COPY、EDIT 查的是另一份归档 saved。先 new，后 saved.copy(src)。刚复制时两组都相等。改完 src 后，这组的归档读到 '+w.edit.archived+'，equal='+w.edit.equal+'。'+
       (fault?'这次相等，因为归档也跟着变了。':'归档保留了旧值，比较能发现变化。')+'</p>':'')+
     source[stage]+'</details>':'')+(stage===1?factory:'')
   q('Routes').innerHTML=(stage<2?'<button type="button" id="omNext">接着看'+names[stage+1]+' '+ic('ArrowRight',14)+'</button>':'')+
     routes[stage].join('')
 }
 area.onclick=e=>{
   const b=e.target.closest('button')
   if(!b)return
   const key=b.dataset
   let focus
   if(key.omTab!==undefined||b.id==='omNext'){
     stage=b.id==='omNext'?stage+1:+key.omTab
     fault=0
     pick=-1;after=false
     focus=q('Tabs').children[stage]
     q('Tabs').scrollIntoView({block:'start'})
   }else if(key.omMode!==undefined){
     fault=+key.omMode
     pick=-1;after=false
   }else if(key.omAnswer!==undefined){
     pick=+key.omAnswer;after=true
   }else if(key.omTime!==undefined)after=!!+key.omTime
   else return
   draw()
   if(key.omMode!==undefined)focus=q('Modes').querySelector('[aria-pressed=true]')
   if(key.omAnswer!==undefined)focus=q('Ask').querySelector('[aria-pressed=true]')
   if(key.omTime!==undefined)focus=q('More').querySelector('[aria-pressed=true]')
   focus?.focus({preventScroll:true})
 }
 draw()
}

export function objectMap(db,env,startId=location.hash.split('/')[2]){
 const index=++serial
 const start=['uvm-field-compare','job-field-review'].includes(startId)?2:startId==='objects'?0:1
 requestAnimationFrame(()=>{
   const host=document.querySelector('#objectMap[data-instance="'+index+'"]')
   if(!host)return
   host.ontoggle=async()=>{
     if(!host.open||host.dataset.state!=='idle')return
     host.dataset.state='loading'
     try{
       const docs=await evidence(db,env.text)
       if(!host.isConnected)return
       build(host,docs,start,env)
       host.dataset.state='ready'
     }catch{
       host.dataset.state='error'
       host.querySelector('#omBody').innerHTML='<p role="alert">无法核对课堂源文件或实测日志。请检查本地资料后刷新。</p>'
     }
   }
   if(host.open)host.ontoggle()
 })
 return '<details id="objectMap" data-instance="'+index+'" data-state="idle"><summary>改一处，谁会跟着变？<small>沿箭头找数据 · 三个独立实验 · 不计分</small></summary>'+
   '<div id="omBody">正在核对 XSim 课堂记录…</div></details>'
}
