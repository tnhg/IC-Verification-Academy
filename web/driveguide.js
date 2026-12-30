// These checkpoints use the unedited starter plans, before any cycle reduction.
const guides = {
  'drive-pattern': {
    title:'从哪一拍开始数 1？',
    read:'每拍送一位 i_data。第 1 拍是 0，从第 2 拍起才连续送 1。上升沿后 1 ns 看 o_detect，上方短线代表 1，下方短线代表 0。',
    watch:'第 4 拍 · 46 ns',
    compare:'此时刚收到第三个连续的 1。原版仍为 0，A 已变为 1。再点第 5 拍，看看原版何时命中。',
    change:'把第 6 拍的 i_data 点成 1，再运行。最后两组连续的四个 1 共享了哪三位？第 6 拍原版和 B 还相同吗？'
  },
  'drive-ram': {
    title:'写入后能马上读到吗？',
    read:'第 1 拍 we 为 1，允许写入。写地址 wa 和读地址 ra 都是 0，写数据 wd 是 16。表中用十进制，上升沿后 1 ns 看读数 rd。',
    watch:'第 1 拍 · 86 ns',
    compare:'前面有 8 拍用于清零。点第 1 拍，四路都读到 16。示例跑完是 0 / 3，说明这组输入还没让故障显现。',
    change:'只把第 1 拍的 wd 从 16 改成 17，再运行。哪一路还读到 16？把两个数写成二进制，比较最右边的一位。'
  },
  'drive-rr': {
    title:'谁会拿到第二次授权？',
    read:'req 的三位从右往左代表 0、1、2 号。111 表示全员请求。上升沿前 1 ns 读 grant。第 1 拍授权 001，上升沿采到 accept 为 1，0 号成交。',
    watch:'第 2 拍 · 24 ns',
    compare:'原版轮到 1 号，显示 010。A 仍选 0 号，显示 001。每一位的 1 表示对应设备获准。',
    change:'把第 1 拍的 accept 点成 0，再运行。第 1 拍仍有授权，这次成交了吗？对照第 2 拍原版和 B 的选择。'
  },
  'drive-pwm': {
    title:'复位那一拍算进周期吗？',
    read:'第 1 拍 reset 为 1，装入 duty = 2。第 2 至 5 拍才是完整一轮。上升沿后 1 ns 看 pwm_out，上方短线为高电平 1，下方为低电平 0。',
    watch:'第 4 拍 · 46 ns',
    compare:'第 2、3 拍已输出两拍高电平。第 4 拍原版已降到 0，A 仍为 1。点这一列核对两个读数。',
    change:'只把第 2 拍的 duty 改成 0，再运行。第 2 拍原版和 B 谁还输出 1？它用的是复位时保存的值，还是刚输入的值？'
  }
}

export function driveGuide(c,{ic,esc,link}) {
  if (!Object.hasOwn(guides,c?.id)) return ''
  const g=guides[c.id]
  const steps=[['读示例',g.read],[g.watch,g.compare],['只改一格',g.change]]
  return `<details id="driveGuide" class="driveGuide">
    <summary>${ic('Lightbulb',18)}<span>新手引导 · ${esc(g.title)}</span>${ic('ChevronDown',16)}</summary>
    <div class="dgBody">
      <p>已有自编输入时，先点「保存输入 JSON」备份。然后点「恢复示例」，再点「运行四路仿真」。</p>
      <ol>${steps.map(([label,body],i)=>`<li><b><span aria-hidden="true">${i+1}</span>${esc(label)}</b><p>${esc(body)}</p></li>`).join('')}</ol>
      <div class="dgFoot"><p>同一列是同一拍。红底格表示输出与原版不同。A、B、C 各代表一种故障，每种最多计 1 次检出。</p>
        <div>${link('lesson/stim-vectors','怎样安排输入')}${link('lesson/mutation','怎样判断检出')}</div>
      </div>
    </div>
  </details>`
}
