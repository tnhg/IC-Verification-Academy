// Restore appearance before loading the catalog and the view modules.
try {
  const saved=JSON.parse(localStorage.getItem('ic-academy.v1')||'{}')
  document.documentElement.classList.toggle('dark',saved?.dark===true)
} catch {
  // Leave storage untouched. Normal startup handles inaccessible course data.
}
try {
  const {catalog}=await import('./catalog.js')
  await Promise.all([catalog,import('./app.js')])
} catch (error) {
  console.error('课程载入失败', error)
  const main = document.querySelector('#main')
  main.innerHTML = '<h1>课程未能载入</h1><p>请确认本机课程服务仍在运行，重新加载后再试。浏览器内的学习记录会保留。</p><button id="reloadCourse" class="primary">重新加载</button>'
  document.querySelector('#reloadCourse').onclick = () => location.reload()
}
