// Start the read-only catalog fetch while Chrome is resolving the view modules.
export const catalog=fetch('/api/library').then(r=>{
 if(!r.ok)throw Error('无法加载课程 '+r.status)
 return r.json()
})
