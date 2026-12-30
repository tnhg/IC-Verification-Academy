// Orthographic package illustration in board coordinates, projected to the screen.
export function chip(){
 const P=(x,y,z=0)=>[232+.96*x-.96*y,151+.48*x+.48*y-z].join(',')
 const face=(p,fill,attrs='')=>'<polygon points="'+p.map(a=>P(...a)).join(' ')+'" fill="'+fill+'" '+attrs+'/>'
 const slab=(w,z,h,top,l,r,edge='#ffffff55')=>{
   let xy=[[-w,-w],[w,-w],[w,w],[-w,w]],s=''
   for(let i=1;i<3;i++)s+=face([[...xy[i],z],[...xy[i+1],z],[...xy[i+1],z-h],[...xy[i],z-h]],i===1?r:l)
   return s+face(xy.map(p=>[...p,z]),top,'stroke="'+edge+'" stroke-width=".85"')
 }
 let traces='',pins='',dots='',blocks=''
 for(let x=-280;x<=280;x+=14)for(let y=-280;y<=280;y+=14){
  let [a,b]=P(x,y).split(',');if(a>0&&a<440&&b>0&&b<280)dots+='<circle cx="'+a+'" cy="'+b+'" r="1.05"/>'
 }
 for(let side=0;side<4;side++){
   const pos=(x,y,z=0)=>[[x,y,z],[-y,x,z],[-x,-y,z],[y,-x,z]][side]
   for(let i=-4;i<=4;i++){
     let y=i*16,t=105+(i*7+32)%36,L=150+((i+5)*43+side*63)%120
     let path=[[70,y],[t,y],[t+25,y+Math.sign(i)*25],[L,y+Math.sign(i)*25]].map(p=>P(...pos(...p)))
     let [cx,cy]=path[3].split(',')
     let c=(i+side)%3===0?'#687cff':'#9aaaff'
     traces+='<path d="M'+path.join(' L')+'" fill="none" stroke="'+c+'" stroke-width="1.35"/><circle cx="'+cx+'" cy="'+cy+'" r="3.1" fill="#edf0ff" stroke="'+c+'" stroke-width="1.65"/>'
   }
   for(let i=-7;i<=7;i++) {
     let y=i*9
     pins+=face([[70,y,14],[81,y,14],[86,y,5],[91,y,5],[91,y,1],[84,y,1],[79,y,10],[70,y,10]].map(a=>pos(...a)),'#5861ae')
     for(let [x,e,z,d,c] of [[71,81,14,14,'#e2e4ff'],[81,86,14,5,'#9ca7f2'],[86,91,5,5,'#f8fbff']])
       pins+=face([[x,y,z],[e,y,d],[e,y+4.5,d],[x,y+4.5,z]].map(a=>pos(...a)),c)
   }
 }
 for(let [x,y,s] of [[92,99,.74],[374,72,.47],[374,194,.94],[70,180,.38],[308,242,.39]]){
   blocks+='<g transform="translate('+x+','+y+') scale('+s+')"><ellipse rx="19" ry="8" cy="20" fill="#6572de" opacity=".19"/><path d="M0 12l-16-8V-14l16 8" fill="#6173f3"/><path d="M0 12l16-8v-18L0-6" fill="#344bd1"/><path d="M0-22l16 8L0-6l-16-8" fill="#9aaeff" stroke="#d7dfff"/></g>'
 }
 return '<svg class="chip" viewBox="0 0 455 280" aria-hidden="true"><defs>'+
 '<linearGradient id="package" x1="0" y1="0" x2=".95" y2=".65"><stop stop-color="#91a9ff"/><stop offset=".6" stop-color="#536dff"/><stop offset="1" stop-color="#4d44eb"/></linearGradient><linearGradient id="die"><stop stop-color="#889cff"/><stop offset=".5" stop-color="#5c74ff"/><stop offset="1" stop-color="#4856eb"/></linearGradient><filter id="shadow" x="-80%" y="-80%" width="260%" height="260%"><feGaussianBlur stdDeviation="11"/></filter></defs>'+
 '<g fill="#7586e8" opacity=".35">'+dots+'</g><g opacity=".7">'+traces+'</g>'+
 face([[-86,-86,-8],[86,-86,-8],[86,86,-8],[-86,86,-8]],'#5363d7','opacity=".42" filter="url(#shadow)"')+
 slab(93,1,4,'#c5d1ff','#98a6fa','#a5b0fc','#92a6fa')+pins+
 slab(75,23,19,'#6879ff','#313eaf','#292f9f')+slab(75,27,6,'url(#package)','#758fff','#485feb')+
 slab(68,28,1,'none','','','#b5c7ff')+
 slab(56,35,7,'url(#die)','#4051d9','#333bc1')+
 slab(51,36,1,'none','','','#9bacff')+
 '<g transform="matrix(.96 .48 -.96 .48 232 115)"><path d="M-34 7h14v-26H0v38h20V-8h14" fill="none" stroke="#fff" stroke-width="8.5" stroke-linecap="round" stroke-linejoin="round"/></g>'+
 '<ellipse cx="232" cy="176" rx="4.2" ry="2.1" fill="#d9e4ff"/>'+blocks+'</svg>'
}
export function art(kind,id){
 const schemes=[
 ['#e2f2ff','#c0dffd','#2877d0','#73c0ff'],['#ece8ff','#d7cef9','#6951d7','#ae92ff'],
 ['#d8f6f0','#bfeae4','#088d86','#4bd4bb'],['#ffeee4','#ffddc4','#e37736','#ffa978']]
 const [bg,grid,ink,light]=schemes[kind%4]
 let inner=''
 if(id==='vending'){
   inner+=`<path d="M105 94h110" stroke="${light}" stroke-width="4"/>
    <rect x="111" y="9" width="98" height="83" rx="8" stroke="${ink}" stroke-width="2.5" fill="${bg}"/>
    <rect x="119" y="16" width="55" height="52" rx="5" fill="${ink}"/>
    <path d="M119 42h55" stroke="${light}" stroke-width="2"/>
    <rect x="122" y="76" width="49" height="8" rx="3" fill="${ink}"/>
    <rect x="180" y="18" width="22" height="13" rx="3" fill="${ink}"/>
    <text x="191" y="28" text-anchor="middle" font-size="10" font-family="monospace" font-weight="700" fill="white">50</text>
    <path d="M185 38h12m-12 7h3m6 0h3m-12 7h3m6 0h3m-12 7h3m6 0h3" stroke="${ink}" stroke-width="3"/>
    <circle cx="191" cy="76" r="7" stroke="${ink}" stroke-width="2"/>
    <path d="M191 73v6" stroke="${ink}" stroke-width="2"/>`
   for(let j=0;j<6;j++){
      const x=124+j%3*17,y=21+24*Math.floor(j/3)
      inner+=`<rect x="${x}" y="${y+4}" width="11" height="14" rx="3" fill="${j%3===1?light:'white'}"/>
          <path d="M${x+4} ${y+2}h3" stroke="white" stroke-width="3"/>
          <path d="M${x+3} ${y+10}h5" stroke="${ink}" stroke-width="2"/>`
   }
   for(const x of [71,245])inner+=`<circle cx="${x}" cy="53" r="14" stroke="${ink}" stroke-width="2.4" fill="${bg}"/>
     <text x="${x}" y="57" text-anchor="middle" font-size="13" font-weight="700" fill="${ink}">${x<160?'49':'1'}</text>`
 } else if(id==='mesi'){
   inner+=`<path d="M57 81H258M57 88H258M82 58V81M157 58V81M232 58V81" fill="none" stroke="${ink}" stroke-width="2" stroke-linecap="round"/>`
   for(const [i,v] of ['I','S','S'].entries()){
     const x=58+i*75
     inner+=`<rect x="${x}" y="22" width="48" height="36" rx="7" stroke="${ink}" stroke-width="2" fill="${i?ink:bg}"/>
     <text x="${x+24}" y="46" fill="${i?bg:ink}" text-anchor="middle" font-size="18" font-weight="700">${v}</text>
     <circle cx="${x+24}" cy="81" r="4" fill="${ink}"/>`
   }
 } else if(id==='cdcbus'){
   inner+=`<g stroke="${ink}" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round" fill="none">
   <path d="M44 77V49H72V77H100V49H128V77H147M179 77V49H220V77H261V49H280"/>
   <path d="M78 33H234l-8-7m8 7-8 7M234 93H78l8-7m-8 7 8 7"/>
   <path d="M162 44v37" stroke-dasharray="2 5" opacity=".7"/>
   <circle cx="72" cy="77" r="3" fill="${ink}"/><circle cx="220" cy="77" r="3" fill="${ink}"/></g>`
 } else if(id==='credit'){
   for(const [i,v] of ['B1','B2','C1'].entries()){
     const x=84+52*i
     inner+=`<rect x="${x}" y="37" width="44" height="33" rx="6" stroke="${ink}" stroke-width="2" fill="${i?bg:ink}"/>
       <text x="${x+22}" y="59" fill="${i?ink:bg}" font-size="15" text-anchor="middle" font-weight="700">${v}</text>`
   }
   inner+=`<path d="M41 53h33l-7-7m7 7-7 7m166-7h37l-7-7m7 7-7 7M244 71v16H72V71" stroke="${ink}" stroke-width="2.4" fill="none"/>
   <circle cx="144" cy="87" r="7" fill="${ink}"/><circle cx="168" cy="87" r="7" fill="${bg}" stroke="${ink}" stroke-width="2"/>
   <path d="M72 71l-6 6m6-6 6 6" stroke="${ink}" stroke-width="2.4" fill="none"/>`
 } else if(id==='apbscore'){
   inner+=`<rect x="42" y="19" width="85" height="68" rx="7" fill="${bg}" stroke="${ink}" stroke-width="2.3"/>
     <path d="M139 43h46l-6-6m6 6-6 6m6 16h-46l6-6m-6 6 6 6" stroke="${ink}" stroke-width="2.3"/>`
   for(let y=28;y<81;y+=14)for(let x=53;x<119;x+=17)
     inner+=`<rect x="${x}" y="${y}" width="12" height="9" rx="2" fill="${[70,104].includes(x)&&y===42?ink:light}"/>`
   for(let j=0;j<3;j++){
     const y=23+23*j
     inner+=`<rect x="198" y="${y}" width="63" height="13" rx="3" fill="${j===1?light:ink}"/>
       <path d="M209 ${y+4}v5m8-5v5m8-5v5m8-5v5" stroke="white" stroke-width="2"/>`
     inner+=j===1?`<path d="M269 48l8 8m0-8-8 8" stroke="#d04742" stroke-width="2.5"/>`:
        `<path d="M268 ${y+6}l4 4 7-8" stroke="${ink}" stroke-width="2.5"/>`
   }
 } else if(id==='ttt'){
  // The observed board at the 48th directed transaction.
  inner=`<path d="M145 9v88m30-88v88M116 38h88m-88 30h88" stroke="${light}" stroke-width="2.2"/>`
  for(const x of [130,160])inner+=`<circle cx="${x}" cy="23" r="9" stroke="${ink}" stroke-width="3"/>`
  for(let i=0;i<3;i++){
    const x=190-i*30,y=23+i*30
    inner+=`<path d="M${x-8} ${y-8}l16 16m0-16l-16 16" stroke="${ink}" stroke-width="3.5"/>`
  }
  inner+=`<path d="M201 12l-82 82" stroke="${ink}" opacity=".2" stroke-width="10"/><path d="M71 45h30l-5-5m0 10 5-5m118 16h30l-5-5m0 10 5-5" stroke="${ink}" stroke-width="2"/>`
 } else if(id==='cachewb'){
   for(let j=0;j<3;j++){
     const y=20+j*24
     inner+=`<rect x="127" y="${y}" width="109" height="18" rx="4" fill="${j===1?ink:light}" fill-opacity="${j===1?1:0.4}" stroke="${ink}" stroke-width="1.5"/>
       <path d="M154 ${y}v18m27-18v18m27-18v18" stroke="${j===1?bg:ink}" stroke-width="1.5"/>
       <circle cx="116" cy="${y+9}" r="3" fill="${j===1?ink:bg}" stroke="${ink}" stroke-width="1.5"/>`
   }
   inner+=`<path d="M110 53H74l7-7m-7 7l7 7m22-33H93v10M93 69v10h10" stroke="${ink}" stroke-width="2.6"/>`
 } else if(id==='manchester'){
    for(let i=0;i<4;i++){
      const x=56+52*i,h=[0,1,1,0][i]
      inner+=`<rect x="${x}" y="19" width="48" height="68" rx="8" fill="${i%2?light:bg}" stroke="${ink}" opacity=".45" stroke-width="1.1"/><text x="${x+24}" y="36" text-anchor="middle" font-size="13" font-weight="bold" fill="${ink}">${h}</text><path d="M${x} ${h?47:72}h24v${h?25:-25}h24" stroke="${ink}" stroke-width="3"/>`
    }
 } else if(id==='uartvote'){
   inner+=`<path d="M43 37h40v30h68V37h14v30h71V37h41" stroke="${ink}" stroke-width="3" stroke-linejoin="round"/><path d="M123 17v72m35-72v72m35-72v72" stroke="${ink}" opacity=".5" stroke-width="1.5" stroke-dasharray="4 4"/>`
   for(const [x,y] of [[123,67],[158,37],[193,67]])inner+=`<circle cx="${x}" cy="${y}" r="6" fill="${y===37?bg:ink}" stroke="${ink}" stroke-width="2"/>`
 } else if(id==='syncfifo'){
   for(let n=0;n<4;n++){
     const x=71+n*46
     inner+=`<rect x="${x}" y="33" height="40" width="40" rx="7" fill="${n===0?bg:n===1?light:ink}" stroke="${ink}" stroke-width="1.8" ${n===0?'stroke-dasharray="4 4"':''}/>`
     if(n)inner+=`<text x="${x+20}" y="58" font-family="Consolas,monospace" font-size="15" text-anchor="middle" font-weight="bold" fill="${n===1?'#12334a':'white'}">${['','D4','E5','F6'][n]}</text>`
   }
   inner+=`<path d="M51 14h40v12l-5-5m10 0-5 5m46 54v11h132m-138-5 6-6 6 6" stroke="${ink}" stroke-width="2.5"/>`
 } else if(id==='power'){
   for(let n=0;n<3;n++){
     const x=105+n*50,y=32+n*23
     inner+=`<path d="M${x} 12V95" stroke="${light}" stroke-width="1.5" stroke-dasharray="3 4"/>
       <path d="M65 ${y}H${x}v-12H255" fill="none" stroke="${ink}" stroke-width="3" stroke-linejoin="round"/>
       <circle cx="${x}" cy="${y-12}" r="4.3" fill="${bg}" stroke="${ink}" stroke-width="2.5"/>`
   }
 } else if(id==='rle'){
   for(let n=0;n<10;n++)inner+=`<rect x="${65+19*n}" y="22" width="15" height="17" rx="3" fill="${n<6?ink:light}"/>`
   inner+=`<path d="M74 46v7h94v-7m19 0v7h56v-7M121 53v10m94-10v10" stroke="${ink}" stroke-width="1.7"/>
      <rect x="95" y="64" width="52" height="20" rx="5" fill="${ink}"/>
      <rect x="189" y="64" width="52" height="20" rx="5" fill="${light}"/>`
   for(const [x,n] of [[121,6],[215,4]])inner+=`<text x="${x}" y="79" fill="white" font-family="Consolas,monospace" text-anchor="middle" font-weight="bold" font-size="14">×${n}</text>`
 } else if(id==='router2'){
   inner=`<rect x="118" y="13" width="84" height="80" rx="13" stroke="${ink}" stroke-width="2.4" fill="${bg}"/>
     <path d="M68 34h59q14 0 32 19t32 19h56m-7-6 7 6-7 6" stroke="${ink}" stroke-width="3.5"/>
     <path d="M68 72h59q14 0 32-19t32-19h56m-7-6 7 6-7 6" stroke="${light}" stroke-width="3.5"/>`
   for(const [x,y,c] of [[76,34,ink],[95,72,light],[213,34,light],[218,72,ink]])
     inner+=`<rect x="${x}" y="${y-7}" width="16" height="14" rx="3" stroke="${bg}" stroke-width="2" fill="${c}"/>`
 } else if(id==='apbtimer'){
  inner=`<circle cx="114" cy="56" r="36" fill="${bg}" stroke="${ink}" stroke-width="3"/>
    <path d="M107 13h14m-7 0v7m25 10 6-6" stroke="${ink}" stroke-width="4"/>
    <path d="M114 29v27l19 10" stroke="${ink}" stroke-width="3"/><circle cx="114" cy="56" r="4" fill="${ink}"/>
    <path d="M166 34h51m-5-5 5 5-5 5M239 72h-57m5-5-5 5 5 5" stroke="${light}" stroke-width="2"/>`
  for(let i=0;i<5;i++)inner+=`<rect x="${164+i*15}" y="${46+i*2}" width="10" height="${19-i*2}" rx="2" fill="${i===4?light:ink}"/>`
 } else if(id==='traffic') {
  const lamps=['#f86255','#ffc64f','#38ce8d']
  for(const [i,lit] of [2,0].entries()){
   const x=82+122*i
   inner+=`<g transform="translate(${x} 14)"><rect width="34" height="78" rx="11" fill="#323b59"/>
    <path d="M8 7h18" stroke="#929eb9" stroke-width="2"/>`
   for(let j=0;j<3;j++)inner+=`<circle cx="17" cy="${18+21*j}" r="8" fill="${j===lit?lamps[j]:'#515f78'}"/>`
   inner+='</g>'
  }
  inner+=`<path d="M126 45h12V30h18v15h38 M126 75h38V60h18v15h12" stroke="${ink}" stroke-width="2.6"/>
    <path d="M160 16v74" stroke="${ink}" stroke-dasharray="4 4" opacity=".5"/>`
 } else if(id==='ram'){
  inner=`<rect x="93" y="16" width="134" height="74" rx="7" stroke="${ink}" fill="${bg}" stroke-width="2"/>
    <path d="M48 42h44l-6-6m6 6-6 6M228 66h44l-6-6m6 6-6 6" stroke="${ink}" stroke-width="2.5"/>
    <path d="M72 70h20m136-34h20" stroke="${ink}" stroke-width="2"/>`
  for(let r=0;r<4;r++)for(let c=0;c<8;c++){
   const fill=r===1?ink:r===2?light:grid
   inner+=`<rect x="${100+15.3*c}" y="${23+15.5*r}" width="12.6" height="12.6" rx="2" fill="${fill}"/>`
  }
 } else if(id==='pwm'){
  for(let i=0;i<3;i++){
   const y=35+25*i,high=16*(i+1)
   let d='M65 '+y
   for(let t=0;t<3;t++)d+=' v-14 h'+high+' v14 h'+(64-high)
   inner+=`<path d="${d}" stroke="${i===1?light:ink}" stroke-width="2.7"/>`
  }
  for(let x of [65,129,193,257])inner+=`<path d="M${x} 11v84" stroke="${ink}" opacity=".48" stroke-dasharray="3 4"/>`
 } else if(kind%4===1&&id!=='uvm-alu'){
  const name={lfsr:'CRC',axigpio:'GPIO',divider:'DIV',cordic:'CORDIC'}[id]||'RTL'
  for(let y=29;y<90;y+=16)inner+=`<path d="M65 ${y}h44m102 0h44" stroke="${ink}" stroke-width="2.6"/>`
  inner+=`<rect x="103" y="16" width="114" height="74" rx="9" fill="${ink}"/><rect x="111" y="24" width="98" height="58" rx="5" stroke="${light}" stroke-width="2"/>
    <text x="160" y="59" text-anchor="middle" fill="#fff" font-family="monospace" font-weight="700" font-size="18">${name}</text>`
 } else if(kind%4===0) {
  for(let i=0;i<3;i++){
   let y=33+i*24,d='M70 '+y
   for(let j=0;j<6;j++)d+=' h14 v'+(-12*(i===2&&j===2?0:1))+' h'+(j===1&&i===1?42:14)+' V'+y
   inner+='<path d="'+d+'" stroke="'+(i===1?light:ink)+'" stroke-width="2.6"/><circle cx="63" cy="'+y+'" r="3" fill="'+ink+'"/>'
  } inner+='<path d="M139 9v86m56-86v86" stroke="'+ink+'" opacity=".55" stroke-dasharray="4 3"/>'
 } else if(kind%4===1) {
  inner='<g transform="translate(158 53)"><path d="M-117 0h56m122 0h56M-90-27h44m92 54h44M-90 27h44M46-27h44" stroke="'+ink+'" stroke-width="2"/>'
  for(let n of [-1,1])for(let y of [-27,0,27])inner+='<circle cx="'+(n*(y===0?117:90))+'" cy="'+y+'" r="3.5" fill="'+ink+'"/>'
  inner+='<path d="M-53-35h28L0-12 25-35h28v70H-53Z" fill="'+light+'" stroke="'+ink+'" stroke-width="2"/><path d="M-45-27h17L0-2l28-25h17v54H-45Z" fill="'+ink+'"/><text text-anchor="middle" y="18" fill="white" font-family="monospace" font-weight="700" font-size="16">ALU</text></g>'
 } else if(kind%4===2) {
  for(let i=0;i<6;i++){
    let x=57+35*i
    inner+='<rect x="'+x+'" y="34" width="29" height="39" rx="4" fill="'+(i<4?ink:bg)+'" stroke="'+ink+'" stroke-width="2"/><path d="M'+(x+6)+' 47h17m-17 7h17m-17 7h10" stroke="'+(i<4?'#fff':light)+'" stroke-width="2"/>'
  } inner+='<path d="M29 53h20l-6-6m0 12 6-6m220 0h20l-6-6m0 12 6-6" stroke="'+ink+'" stroke-width="2"/>'
 } else {
  inner='<path d="M44 40h215l-8-7m8 7-8 7M270 67H55l8 7m-8-7 8-7" stroke="'+ink+'" stroke-width="3"/>'
  for(let x of [61,199])inner+='<rect x="'+x+'" y="25" width="58" height="55" rx="7" fill="'+ink+'"/><rect x="'+(x+9)+'" y="34" width="40" height="37" rx="4" stroke="white" stroke-width="2"/>'
 }
 return '<svg viewBox="0 0 320 106" width="100%" height="100%" style="background-color:'+bg+';background-image:linear-gradient('+grid+'80 1px,transparent 1px),linear-gradient(90deg,'+grid+'80 1px,transparent 1px);background-size:18px 18px" fill="none" stroke-linejoin="round" stroke-linecap="round">'+inner+'</svg>'
}
