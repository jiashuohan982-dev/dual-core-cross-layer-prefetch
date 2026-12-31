from pathlib import Path
import csv,statistics as st,configparser
rs=list(csv.DictReader(open('results24.csv',encoding='utf-8-sig')))
def a(v,k):return st.mean(float(r[k]) for r in rs if r['v']==v and '+' in r['load'])
def add(pre,s):
 p=next(Path().glob(pre+'_*.md'))
 t=p.read_text(encoding='utf8').split('## 实测核验')[0]
 p.write_text(t.rstrip()+'\n\n## 实测核验\n\n'+s+'\n',encoding='utf8')
for r in rs:
 d=Path('实验结果')/(r['bw']+'_'+r['load']+'_'+r['v'])
 c=configparser.ConfigParser(strict=False,interpolation=None);c.read(d/'config.ini')
 rp=c['system.l3.replacement_policy']
 assert int(c['system.mem_ctrl.dram']['tBURST'])==(7500 if r['bw']=='low' else 5000),d
 assert (rp['type']=='LRURP' if r['v'] in 'AB' else rp.get('btp')=='100' and rp['num_bits']=='2'),d
 assert float(r['low'])<=float(r['marked']) and 'WINDOW ROI 150000000 650000000' in (d/'run.log').read_text(),d
 assert (d/'stats.txt').stat().st_size>10000,d
print('verified',len(rs))
add('01','134组的预热和测量边界、DDR突发间隔、L3策略均按组核对。配置文件里SRRIP对应BRRIPRP、btp=100和2位RRPV。')
add('02',f"16组平均，C到D的MSHR不足阻塞周期（两核相加）从{a('C','stall0')+a('C','stall1'):.1f}变为{a('D','stall0')+a('D','stall1'):.1f}。D平均触发本地保护{a('D','mstop'):.0f}次。")
add('03',f"D和G平均总名额分别为{a('D','granted0')+a('D','granted1'):.0f}和{a('G','granted0')+a('G','granted1'):.0f}。D相对G加权吞吐仅提高0.01%，最大减速比增加4.57%，当前分配方式没有显示出稳定优势。")
add('04',f"E组平均每窗口有{a('E','marked'):.0f}次带预取身份的L3填充，低置信度占{a('E','low')/a('E','marked'):.1%}。合并事件平均{a('E','merged'):.0f}次，包含多层缓存。独跑只用IPC归一化。")
add('05',f"C到E，平均跨核替换事件由{a('C','cross'):.1f}变为{a('E','cross'):.1f}，影子表再访问由{a('C','revisit'):.1f}变为{a('E','revisit'):.1f}，L3数据需求缺失由{a('C','l3dm'):.1f}变为{a('E','l3dm'):.1f}。同一时长内指令数可能不同。")
add('00','''本轮优先保留单独调整插入的E组。16个对照中10个吞吐提高，低带宽双STREAM提高11.27%，低带宽双阶段切换却下降8.59%。F没有一组吞吐超过C，读量下降伴随程序执行变慢，不能直接认定带宽效率提高。

G和D相对C分别损失7.41%与7.40%的吞吐。下一轮优先分别扫描两者共用的总预算和本地保留门槛。需求等待时间本轮只用于评价，没有直接进入控制公式。

首轮10ns双STREAM等额预算组出现零IPC，保留失败日志并排除整批，根因尚未定位。报告仅使用5ns与7.5ns全量重跑数据。正式测量为固定窗口的持续运行内核，非全程序结束时间。''')
