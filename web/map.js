// Each line represents a transaction path or an observed interface signal.
const layout={
 test:[86,138,'测试用例'], env:[86,253,'环境连接'],
 sequence:[255,65,'写序列'], sequencer:[424,65,'写仲裁器'],driver:[593,65,'写驱动器'],
 reader:[424,212,'读侧激励'],dut:[593,212,'异步 FIFO'],
 wrmon:[762,65,'写监视器'],rdmon:[762,212,'读监视器'],scoreboard:[933,138,'计分板']
}
const paths={
 'test-sequence':'M86 106 V65 H184',
 'test-reader':'M157 138 H255 V212 H353',
 'sequence-sequencer':'M326 65 H353',
 'sequencer-driver':'M495 65 H522',
 'driver-dut':'M593 97 V180',
 'driver-wrmon':'M664 65 H691',
 'dut-wrmon':'M621 180 V138 H762 V97',
 'reader-dut':'M495 212 H522',
 'reader-rdmon':'M424 244 V275 H762 V244',
 'dut-rdmon':'M664 212 H691',
 'wrmon-scoreboard':'M833 65 H933 V106',
 'rdmon-scoreboard':'M833 212 H933 V170'
}
export function graph(data,index,id,esc){
 const selected=data.nodes.find(n=>n.id===id)
 const active=data.edges.filter(e=>e.from===id||e.to===id)
 const labels=Object.fromEntries(data.nodes.map(n=>[n.id,esc(n.title)]))
 const routes=data.edges.map(e=>{
   const hit=active.includes(e)
   return '<path d="'+paths[e.from+'-'+e.to]+'" marker-end="url(#'+(hit?'on':'off')+')" stroke="'+(hit?'#526aff':'#99a9c7')+'" stroke-width="'+(hit?2.8:1.6)+'"><title>'+esc(e.label)+'</title></path>'
 }).join('')
 const nodes=data.nodes.map(n=>{
    const [x,y,cn]=layout[n.id]
    const isNear=active.some(e=>e.from===n.id||e.to===n.id)
    return '<button class="node '+(id===n.id?'chosen':isNear?'near':'')+'" style="left:'+x+'px;top:'+y+'px" data-action="node:'+n.id+'" aria-pressed="'+(id===n.id)+'"><b>'+cn+'</b><small>'+esc(n.title)+'</small></button>'
 }).join('')
 const notes=active.map(e=>'<div class="signal"><b>'+layout[e.from][2]+' → '+layout[e.to][2]+'</b><span>'+esc(e.label)+'</span></div>').join('')
 return '<div class="mapwrap"><div class="mapboard"><svg viewBox="0 0 1020 305" fill="none" aria-hidden="true"><defs>'+
 [['on','#526aff'],['off','#99a9c7']].map(([t,c])=>'<marker id="'+t+'" viewBox="0 0 8 8" refX="7.5" refY="4" markerWidth="5" markerHeight="5" orient="auto"><path d="M0 0 L8 4 L0 8 Z" fill="'+c+'"/></marker>').join('')+
 '</defs>'+routes+'</svg>'+nodes+'</div></div>'+
 '<div class="walk"><div><small>'+(index>=0?'事务追踪 · '+(index+1)+' / '+data.trace.length:'自由查看 · '+esc(selected.role))+'</small><p>'+esc(index>=0?data.trace[index].text:selected.role)+'</p></div><div class="row">'+
 '<button class="sub" data-action="mapBack" '+(index<=0?'disabled':'')+'>上一步</button><button class="primary" data-action="mapNext">'+(index<0?'开始追踪':index===data.trace.length-1?'从头开始':'下一步')+'</button></div></div>'+
 '<div class="mapdetails"><div><h2>'+labels[id]+'</h2><p>'+esc(selected.detail)+'</p>'+notes+'<a class="inline" href="#/lesson/'+selected.lesson+'">查看关联课程 →</a></div>'+
 '<div class="sourceCode" id="sourceCode">正在定位源码…</div></div>'
}
