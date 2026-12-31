"""Validate all cases, compute same-platform metrics and publish a markdown summary."""
import csv,json,math,statistics as st,sys,shutil
from pathlib import Path
P=Path(__file__).resolve().parent
from run24 import cases,root,sig
out=P/'实验结果';out.mkdir(exist_ok=True)
R={}
for bw,w,v in cases():
 folder=root/(bw+'_'+w+'_'+v)
 r=json.loads((folder/'ok.json').read_text())
 assert (r['bw'],r['load'],r['v'],r['sig'])==(bw,w,v,sig)
 R[bw,w,v]=r
 r['ws']=r['slow']=0
 if '+' in w:
  rel=[r['ipc'+str(i)]/R[bw,a,'C']['ipc0'] for i,a in enumerate(w.split('+'))]
  r['ws']=sum(rel);r['slow']=1/min(rel)
  r['wait_ns']=sum(r['lat'+str(i)]*r['miss'+str(i)] for i in range(2))/(r['miss0']+r['miss1'])/1000
  assert math.isfinite(r['wait_ns'])
 else:r['wait_ns']=r['lat0']/1000
 r['MB']=r['read']/1e6
 r['issued']=r['issued0']+r['issued1']
 r['stop']=r['budgetStop0']+r['budgetStop1']
 r['mstop']=r['localStop0']+r['localStop1']
 if v=='A':assert not r['marked'] and not r['issued']
 if v in 'CDFEBG' and '+' in w:assert r['marked']>0
 for name in ['stats.txt','config.ini','ok.json','run.log']:
  x=out/folder.name;x.mkdir(exist_ok=True)
  shutil.copyfile(folder/name,x/name)
with (P/'results24.csv').open('w',newline='',encoding='utf-8-sig') as fp:
 wr=csv.DictWriter(fp,fieldnames=list(r));wr.writeheader();wr.writerows(R.values())
def compare(v,b,bw=None):
 return [(r,R[t,w,b]) for (t,w,a),r in R.items() if a==v and '+' in w and (not bw or t==bw)]
def change(ab,k):
 return 100*(st.geometric_mean([a[k]/b[k] for a,b in ab])-1)
def avg(v,k):
 return st.mean(r[k] for (_,w,a),r in R.items() if a==v and '+' in w)
def table(v,b='C'):
 s='| 带宽 | 混跑 | 吞吐变化 | 最大减速变化 | 需求缺失延迟变化 | 读量变化 |\n|---|---|---:|---:|---:|---:|\n'
 for a,c in compare(v,b):
  s+='|'+a['bw']+'|'+a['load']+'|'+''.join(f'{100*(a[k]/c[k]-1):+.2f}%|' for k in ['ws','slow','wait_ns','MB'])+'\n'
 return s
def aggregate():
 s='| 实验对照 | 运行组数 | 吞吐变化 | 最大减速变化 | 平均缺失延迟变化 | 读取量变化 | 吞吐提高组数 |\n|---|---:|---:|---:|---:|---:|---:|\n'
 for v,b in ['BA','CB','GC','DC','DG','EC','FC','FD','FE','HF','IF','JF']:
  ab=compare(v,b)
  s+=f'|{v}对{b}|{len(ab)}|'+''.join(f'{change(ab,k):+.2f}%|' for k in ['ws','slow','wait_ns','MB'])+str(sum(a['ws']>c['ws'] for a,c in ab))+'|\n'
 return s
def report(name,s):
 (P/(name+'.md')).write_text(s,encoding='utf8')
def effect(v,b):
 ab=compare(v,b)
 return '，'.join(f'{k}{change(ab,m):+.2f}%' for k,m in [('加权吞吐','ws'),('最大减速比','slow'),('L2需求缺失平均延迟','wait_ns'),('DRAM读量','MB')])
def summary(v,b):
 ab=compare(v,b)
 best=max(ab,key=lambda z:z[0]['ws']/z[1]['ws'])
 worst=min(ab,key=lambda z:z[0]['ws']/z[1]['ws'])
 return effect(v,b)+'。按加权吞吐看，'+ '，'.join(f"{t}为{a['bw']}下的{a['load']}（{100*(a['ws']/c['ws']-1):+.2f}%）" for t,(a,c) in [('最高',best),('最低',worst)])+'。'
def pair(v,k):
 return f"{avg('C',k):.1f}→{avg(v,k):.1f}"
report('06_消融实验与性能分析',f"""# 06　双核消融实验与参数扫描

## 比较方法

每档带宽各运行8组负载×7个主配置，另有5个独跑和2组负载×3个参数变体。共{len(R)}组。H/I/J只跑stream+stream及stream+bfs。全部指标都是固定周期窗口内的观测值，不是完成整个程序所花的时间。

A关闭预取，B三路全开，两者用LRU。C至J统一用SRRIP和三路全开。C无新增控制，D仅反馈预算，E仅低优先级插入，F两项开启，G仅等额预算。H、I把F的256周期窗口改为128、512周期，J把F的4项保留改为6项。

对每个程序先计算相对IPC＝混跑IPC/同带宽C配置独跑IPC。加权吞吐是两项之和，最大减速比是两项中较小值的倒数。所有策略共享固定参照，因此减速包含策略自身影响。L2需求缺失延迟按两核缺失次数加权，含读写及下层服务时间，和DRAM纯排队时间不同。表内百分比为方案/对照减1，跨组合取比值的几何平均，吞吐越高越好，其他三项通常越低越好。

{aggregate()}
## 两项一起开相对C

{table('F')}
## 只开预算相对C

{table('D')}
## 只改插入相对C

{table('E')}
## 参数与交互

H相对F，{effect('H','F')}。I相对F，{effect('I','F')}。J相对F，{effect('J','F')}。参数扫描仅覆盖两类组合，不将局部最优推广到全部负载。

在动态预算上再打开插入控制，{effect('F','D')}。在插入控制上再打开预算，{effect('F','E')}。两种机制会改变彼此观察到的请求序列，不能直接把独立百分比相加。

## 原始数据

[总表](results24.csv)每行对应[实验结果](实验结果/)下同名目录。lat0/1与qlat为tick，1000tick约为1ns，read为字节，wall为宿主秒。l3dm只累加CPU数据请求者的缺失。一次确定性模拟不能给出跨输入的统计置信度，接近零的差异按该窗口描述。
""")
report('00_项目总体技术报告',f"""# 双核共享存储系统中的L2预取控制

## 实测结论

在8种双核组合和两档带宽下，联合机制F相对基线C，{summary('F','C')}

- 单独启用动态预算。{summary('D','C')}
- 单独调整L3插入。{summary('E','C')}
- 在相同的预算规则下，按反馈分配D与等额G比较，{effect('D','G')}。两次运行的队列压力可能不同，因此实际配额总数不一定相同。

## 设计动机和结构

[上一轮单核实验](../12.17进度/实测结果.md)中，按PC选择相对三路全开使阶段切换用时缩短6.66%，却使STREAM用时增加1.59%。这次固定每核三路全开、地址合并和固定排序，把实验变量集中在发出阶段及共享L3。三路仍共享32项队列，每次最多提交4个地址。

两颗1GHz RISC-V乱序核各有256KiB私有L2，共享2MiB、16路L3及DDR3。预算控制在L2分配新预取MSHR前生效，低置信度标记通过请求扩展传到L3，影响填充行的初始替换顺序。带宽档位由DDR突发间隔控制，低带宽只做这一参数的敏感性实验。

## 分带宽比较

"""+'\n'.join(f"- {bw}，F相对C的吞吐变化{change(compare('F','C',bw),'ws'):+.2f}%，最大减速变化{change(compare('F','C',bw),'slow'):+.2f}%。" for bw in ['normal','low'])+f"""

## 机制是否实际触发

以下为主实验每组双核窗口的算术平均。

- C到D，成功分配的预取缺失数{pair('D','issued')}。D中预算拦截检查{avg('D','stop'):.0f}次，MSHR余量拦截检查{avg('D','mstop'):.0f}次。重复尝试可多次计数。
- E平均有{avg('E','marked'):.0f}条预取填充进入L3，其中低置信度{avg('E','low'):.0f}条。C到E的跟踪再访问数{pair('E','revisit')}，未观察到L3需求命中即被替换的预取行数{pair('E','unused')}。私有L2命中可能不会被L3看到。
- 通过测量窗口和原始计数验证仿真路径，硬件面积、功耗和实际时序尚未测量。负载为持续运行的访存内核，固定时长下不同方案完成的工作量可能不同，读量降低需结合吞吐判断。

## 复现与分阶段说明

[01 测量](01_双核平台与稳态测量.md) · [02 压力](02_内存压力监测与MSHR控制.md) · [03 预算](03_动态预取预算分配.md) · [04 元数据](04_预取元数据跨层传播.md) · [05 插入](05_预取感知RRIP替换机制.md) · [06 消融](06_消融实验与性能分析.md)

[数据总表](results24.csv) · [交接本](交接本.md)
""")
print(aggregate())

