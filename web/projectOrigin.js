// Keep a project's file and assignment paired while visiting a diagnosis or retrying a quiz.
// Always check membership in the current catalog. Never turn a stored URL into HTML.
export function projectOrigin(db,scheduled){
  const validFile=(p,i)=>Number.isInteger(i)&&i>=0&&i<p.files.length
  function task(p,key){
    if(!p?.repo||typeof key!=='string'||!/^[a-z0-9.-]+$/.test(key))return ''
    let m=/^core-([1-9]|1[0-2])-([1-5])$/.exec(key)
    if(m&&db.core[m[1]-1]?.days[m[2]-1]?.ids.includes(p.id))return key
    m=/^week-([1-9]|1[0-2])$/.exec(key)
    if(m&&db.weeks[m[1]-1]?.projects.includes(p.id))return key
    if(db.plans.some(plan=>plan.project===p.id&&plan.points.concat(null).some((_,i)=>key==='plan-'+plan.id+'-'+(i+1))))return key
    return scheduled('project/'+p.id,key)?key:''
  }
  function current(p,hash=location.hash){
    const [,kind,id,tag='',extra,tail]=hash.split('/')
    if(!['project','debug'].includes(kind)||id!==p.id)return {tag:'',index:0}
    const origin=task(p,tag)
    const file=tail===undefined&&(!extra||origin)?/^file-(0|[1-9]\d*)$/.exec(extra||tag):null
    const n=Number(file?.[1])
    return {tag:origin,index:validFile(p,n)?n:0}
  }
  function path(p,section,tag,index,explicit=false){
    const pinned=task(p,tag)
    const file=validFile(p,index)&&(index||explicit)?'/file-'+index:''
    return section+'/'+p.id+(pinned?'/'+pinned:'')+file
  }
  function remember(p,index){
    return {commit:p.commit,tag:current(p).tag,file:p.files[index]?.path}
  }
  function restore(p,memo){
    if(memo?.commit!==p.commit)return null
    const index=p.files.findIndex(f=>f.path===memo.file)
    return validFile(p,index)?{commit:p.commit,tag:task(p,memo.tag),file:memo.file,index}:null
  }
  function retry(p,memo){
    const item=restore(p,memo)
    return path(p,'project',item?.tag,item?.index)
  }
  function search(p,term){
    const name=term.trim().toLowerCase()
    const exact=p.files.flatMap((f,i)=>[f.path,f.path.split('/').pop()].some(s=>s.toLowerCase()===name)?[i]:[])
    if(exact.length!==1)return null
    const index=exact[0]
    return {path:path(p,'project',current(p).tag,index,true),label:p.files[index].path}
  }
  return {task,current,path,remember,restore,retry,search}
}
