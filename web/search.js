// Case-insensitive course lookup. Keep operators (!, !=, !==, <=) distinct.
const lower=value=>String(value??'').normalize('NFKC').trim().toLowerCase()
const key=value=>lower(value).replace(/\s+/g,'')
const priorities=new Map()
function group(names,ids){
 for(const name of names.split('|'))priorities.set(key(name),ids.split(' '))
}
group('写检查器|写检查条件|写表达式|写一个判断条件|改代码|修改代码|写代码|编辑代码|编写代码|自己写代码|第一次写代码|写一行SV|写SV|SV编程|运行代码|跑代码|代码编辑器|编译|编译运行|上机',
 'fire write-hit strict')
group('信用|流控','credit credit-queue credit-return')
group('额度','credit-return credit')
group('apb4','apb-scoreboard apb-merge apbscore apbi2s apbi2s-irq')
group('合并覆盖','sv-hit-union apb-merge apbscore job-apbi2s-coverage apbi2s')
group('填充位','sv-frame-tail uvm-pack-align pck-align')
group('pack|打包','uvm-pack-order uvm-pack-align uvm-pack-swap job-pack-review')
group('解包','uvm-pack-swap uvm-pack-order uvm-pack-align job-pack-review')
group('分诊','job-triage job-runbook job-regression')
group('售货机|投币','vending-buttons vending-sale vending')
group('去抖','vending-buttons vending')
group('lock|序列锁','uvm-lock-pair uvm-lock-child uvm-lock-grab job-lock-review')
group('grab','uvm-lock-grab uvm-lock-pair')
group('cache|缓存','cache-lines sv-mask-expand cache-victim cachewb')
group('写回','cache-victim cachewb')
group('w1t','sv-toggle-write uvm-byte-repeat job-byte-review')
group('byte_en|字节使能','uvm-byte-mask uvm-byte-field uvm-byte-repeat job-byte-review')
group('曼彻斯特|manchester','manchester-pairs sv-enable-delay manchester-phase manchester')
group('奇偶校验','uart-bits sv-parity-fold uart-noise uartvote')
group('drain|排空','uvm-drain-path uvm-drain-overlap uvm-drain-rearm job-drain-review')
group('factory|工厂','uvm-fac-type uvm-fac-path uvm-fac-order job-fac-review')
group('ignore_bins','sv-iff sv-ignore bin-space')
group('iff','sv-iff sv-sample bin-gate')
group('at_least','sv-at-least bin-twice')
group('tlm','uvm-tlm uvm-tlm-peek uvm-tlm-snapshot uvm-tlm-full job-tlm-review')
group('覆盖|功能覆盖','coverage sv-sample bin-gate sv-ignore bin-space bin-twice bin-waits job-bins-review')
group('覆盖率','coverage sv-funnel sv-iff bin-gate bin-space bin-twice bin-waits job-bins-review')
group('断言|sva','sva-timing sva sva-hold keep-word no-entry flush-run idle-count job-sva-review')
group('缺陷单','job-ticket job-sva-review job-reproducer')
group('超时','power power-count power-fault job-event-review uvm-event-slice')
group('事件','uvm-event-slice uvm-event-data uvm-event-reset')
group('序列|激励序列','uvm-sequence uvm-item')
group('序列项','uvm-item uvm-item-done')
group('随机化失败','uvm-rnd-guard uvm-rnd-macro rnd-guard rnd-macro fifo-legal')
group('随机化','random addr-set uvm-rnd-guard uvm-rnd-macro uvm-rnd-hook')
group('约束','random addr-set byte-range timer-mask fifo-legal job-constraints')
group('工厂覆盖|类型覆盖|实例覆盖|工厂替换|uvm工厂覆盖|uvm_factory|factory override|type override|instance override',
 'uvm-factory uvm-fac-type uvm-fac-path uvm-fac-order job-fac-review fac-path fac-order')
group('uvm_field_int|字段自动化|字段宏|自动字段|域自动化|域宏',
 'uvm-field-compare uvm-field-print uvm-field-pack job-field-review fld-compare fld-print fld-pack')
group('uvm_nocompare|do_compare|comparer.result','uvm-field-compare fld-compare job-field-review job-field-migrate uvm-spi')
group('字段迁移|时间戳漏拷贝|旧版字段|uvm_legacy_field_macro_semantics|uvm_legacy_field_semantics|uvm_copy','job-field-migrate uvm-field-compare job-field-review')
group('句柄传递|类参数|传引用|传值|inout|返回拷回|改指向|形参','sv-handle-pass handle-input handle-inout sv-value-ref objects')
group('广播顺序|订阅顺序|回调顺序|订阅者|共享对象|入口快照','uvm-analysis-alias broadcast-alias uvm-analysis sv-handle-pass sv-value-ref')
group('uvm_noprint','uvm-field-print fld-print job-field-review')
group('uvm_nopack','uvm-field-pack fld-pack job-field-review')
group('时间精度|仿真时间精度|timeprecision|timeunit|timescale|$time|$realtime|时间取整',
 'sv-time-precision time-round job-field-review')
group('中断容差|中断时间|irq_item|时间容差|irq_monitor','job-field-review sv-time-precision time-round uvm-spi')
group('种子复现|探针|随机种子|同一种子|加法器调试','job-alu-probe uvm-alu uvm-seq-seed')
group('存储体|地址别名|bank conflict|bank_mapper|存储体冲突|异或映射|地址映射',
 'sv-bank-map bank-stride bank-width job-bank-study banks-contend banks-response banks')
group('步长|t12|hot_bank|负载比例|分区性能|映射评审','job-bank-study sv-bank-map bank-stride banks')
group('sram|pyuvm|多路仲裁|分区仲裁|存储仲裁','banks-contend banks-response banks sv-bank-map rr-rotate rr')
group('响应槽|响应背压','banks-response banks banks-contend credit-return')
group('$clog2|clog2','bank-width sv-bank-map')
group('双口ram|双端口ram','ram-ports ram firstuvm-route firstuvm-clock')
group('单端口ram|单口ram','memuvm-path memuvm-reset memuvm')
group('虚拟序列|virtual sequence|vseq|双序列','uvm-vseq-ready uvm-vseq-join uvm-vseq-stop job-vseq-review uvm-async')
group('join_any|等待分支','uvm-vseq-join vsq-join job-vseq-review')
group('uvm_stopped|kill|取消序列','uvm-vseq-stop vsq-stop job-vseq-review')
group('回写冲突|纠错回写|同址取消|盲写|scrub|维护写|修复失效','secded-scrub secded-flags secded')
group('i²s|i2s总线|串行字|字选择信号|位时钟|槽宽|左路右路','sv-word-start serial-window sv-cast-order apbi2s apbi2s-stream apbi2s-irq')
group('位检|逐位翻转|bit_bash|bit bash|寄存器位检|uvm_reg_bit_bash_seq','uvm-bash-flip uvm-bash-mask job-bash-review apbi2s')
group('uvm_no_check|no_reg_bit_bash_test|dc_mask','uvm-bash-mask job-bash-review uvm-bash-flip')
group('#0|非活动区|零延时','edge nba')
group('实例覆盖率|逐实例覆盖|分支覆盖|覆盖豁免|waiver|per-instance|环回|覆盖分母','job-apbi2s-coverage apbi2s job-coverage')
group('fir4|四抽头|FIR|冲激响应|Q1.15|卷积','fir4 fir4-window fir4-stall')
group('暂停时历史|输入被重复接收|滤波背压','fir4-stall fir4')
group('改一位|回环预测|发送文字|Sent out|SPI 回环','spi-echo spi-master')
group('pre_predict|预测前钩子|镜像保持|忙时写入','uvm-pred-hook uvm-pred-check job-pred-review')
group('set_check_on_read|静默错配|do_check|读前镜像','uvm-pred-check job-pred-review uvm-pred-hook')
group('apbsram|apb3与sram|复位中断|忙时复位|静态随机存取存储器|非破坏性读','apbsram apbsram-counts apbsram-mutations')
group('变异测试|首条错误|变异得分|读时误写','apbsram-mutations apbsram')
group('miso|总线争用|驱动使能|同值重叠|撤选后|双驱动|线路交接','sv-miso-release sv-miso-share spislave spi-edge')
group('spi从机|片选撤销|提前撤选|spi mode 0|spislave|少一位','spislave spi-edge spi-commit spi-master')
group('红外|遥控|载波|包络|地址反码|nec协议|ir_out|静默时长','nec nec-envelope nec-snapshot')
group('tx_under|tx_low|irq_pend|欠载|水位中断|串行帧中断','apbi2s apbi2s-irq apbi2s-stream w1c-priority')
group('时间后缀|%t|$timeformat|时间标签|时间单位错|时间缩放','sv-time-label time-label sv-time-precision apbi2s')
group('转换符号|算术右移|$signed|移位补符号|符号位','sv-cast-order shift-cast signed-load')
group('secded|ecc|汉明码|海明码|综合征|纠错存储器|单错|双错|总校验位|纠错码','secded secded-map secded-flags')
group('vga|rgb332|撕裂|图案切换|显示时序','vga-raster vga-tear vga sv-pulse-window job-first-pixel')
group('脉宽|行同步|场同步|脉冲宽度|消隐|像素使能|hsync','sv-pulse-window pulse-window pixel-enable vga-raster vga')
group('首个像素|第一格|首像素|启动未知值','job-first-pixel vga vga-raster')
group('item_done|取件握手','uvm-item-done uvm-item uvm-sequence seq-done')
group('记分板实训|计分板实训','score-contract score-fire score-all job-score-review')
group('记分板|计分板|scoreboard','score-contract score-fire score-all job-score-review banks-contend')

// Build once, on first use. Index actual filenames and visible prompts, never
// correct-answer fields, private note text, or serialized option keys.
export function makeSearch(items,labTitles){
 let rows
 return input=>{
   const q=lower(input)
   if(!q)return items.slice(0,12)
   if(!rows)rows=items.map(item=>{
     const {title,subtitle,id,body,steps,tags,code,lab,exercise,challenge,pitfall,file,files}=item
     const words=[id,code,exercise,challenge,pitfall,file,labTitles[lab],...(tags||[]),
       ...(files||[]).map(f=>f.path),...[...(body||[]),...(steps||[])].map(x=>typeof x==='string'?x:[x.title,x.text].join(' '))]
     return {item,title:lower(title),subtitle:lower(subtitle),body:lower(words.join('\n'))}
   })
   const order=priorities.get(key(q))||[]
   const parts=q.split(/\s+/)
   const score=({item,title,subtitle,body})=>{
     const n=order.indexOf(item.id)
     if(n>=0)return 100-n
     if(item.id===q||title===q)return 9
     if(title.includes(q))return 7
     if(subtitle.includes(q))return 5
     if(body.includes(q))return 3
     if(parts.length>1&&parts.every(p=>title.includes(p)||subtitle.includes(p)||body.includes(p)))return 1
     return 0
   }
   return rows.map(row=>({item:row.item,rank:score(row)})).filter(x=>x.rank)
     .sort((a,b)=>b.rank-a.rank).slice(0,12).map(x=>x.item)
 }
}
