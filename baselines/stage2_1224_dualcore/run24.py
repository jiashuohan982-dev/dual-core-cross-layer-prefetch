"""Run inside ~/gem5-prefetch-1224. Each case writes its own stats + verified result."""
import csv,os,re,sys,time,json,subprocess,hashlib,fcntl
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
P=Path(__file__).resolve().parent
root=Path('runs24b').resolve()
root.mkdir(exist_ok=True)
lock=open(root/'lock','w')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
binary=Path('build/RISCV/gem5.opt').resolve()
loads='stream bfs jacobi phase interleave'.split()
pairs='stream+stream stream+bfs stream+jacobi bfs+bfs jacobi+jacobi stream+phase interleave+stream phase+phase'.split()
# RRIP,budget,aware,period,reserve
variants=dict(A=(0,0,0,256,4),B=(0,0,0,256,4),C=(1,0,0,256,4),D=(1,2,0,256,4),E=(1,0,1,256,4),F=(1,2,1,256,4),G=(1,1,0,256,4),H=(1,2,1,128,4),I=(1,2,1,512,4),J=(1,2,1,256,6))
def cases():
 for bw in ['low','normal']:
  for w in loads:yield bw,w,'C'
  for pair in pairs:
   for v in 'GCDEF AB'.replace(' ',''):yield bw,pair,v
  for pair in pairs[:2]:
   for v in 'HIJ':yield bw,pair,v
warm=int(os.getenv('WARM','150000'));roi=int(os.getenv('ROI','500000'))
sig=hashlib.sha256((str(binary.stat().st_mtime_ns)+str(warm)+str(roi)).encode()+(P/'system24.py').read_bytes()+Path(__file__).read_bytes()+b''.join(Path('bench24',k).read_bytes() for k in loads)).hexdigest()
def run(case):
 bw,w,v=case;key=bw+'_'+w+'_'+v
 out=root/key;out.mkdir(exist_ok=True)
 done=out/'ok.json'
 if done.exists() and json.loads(done.read_text())['sig']==sig:return json.loads(done.read_text())
 rr,bu,aw,period,res=variants[v]
 env=os.environ.copy()
 env.update({k:str(u) for k,u in dict(WARM=warm,ROI=roi,BW=bw,RRIP=rr,BUDGET=bu,AWARE=aw,PERIOD=period,RESERVE=res,C24=1).items()})
 cmd=[binary,'-d',out,P/'system24.py','--policy','none' if v=='A' else 'static']+[Path('bench24',x) for x in w.split('+')]
 t=time.monotonic()
 with open(out/'run.log','w') as log:
  rc=subprocess.run(cmd,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=420).returncode
 log=(out/'run.log').read_text()
 assert rc==0 and 'WINDOW ROI' in log and 'STAT24 ' in log,(key,rc,log[-500:])
 st={m[1]:float(m[2]) for m in re.finditer(r'^(\S+)\s+([-+.0-9eE]+|nan)\s+#', (out/'stats.txt').read_text(),re.M)}
 assert st['simTicks']==roi*1000
 row=dict(sig=sig,bw=bw,load=w,v=v,warm=warm,roi=roi,wall=round(time.monotonic()-t,2))
 for i in range(2):
  pre='system.cpu'+(str(i) if '+' in w else '')+'.'
  for label,suf in [('ipc','ipc'),('miss','l2cache.demandMisses::total'),('lat','l2cache.demandAvgMissLatency::total'),('stall','l2cache.blockedCycles::no_mshrs'),('full','l2cache.blockedCauses::no_mshrs'),('pf','l2cache.prefetcher.pfIssued'),('useful','l2cache.prefetcher.pfUseful')]:
   row[label+str(i)]=st.get(pre+suf,0) if i==0 or '+' in w else 0
  if i==0 or '+' in w:assert row['ipc'+str(i)]>0,(key,pre)
  vals=re.search('CORE24 '+str(i)+' (.*)',log)[1].split()
  row.update({k+str(i):int(n) for k,n in zip('issued budgetStop localStop used granted'.split(),vals)})
 for k,suf in [('read','mem_ctrl.dram.bytesRead::total'),('bus','mem_ctrl.dram.busUtil'),('qlen','mem_ctrl.avgRdQLen'),('qlat','mem_ctrl.dram.avgQLat'),('repl','l3.replacements')]:row[k]=st.get('system.'+suf,0)
 row['l3dm']=sum(u for k,u in st.items() if k.startswith('system.l3.demandMisses::') and k.endswith('.data'))
 row.update(zip('epochs busy pressure marked low merged unused evict revisit cross reserved'.split(),map(int,re.search('STAT24 (.*)',log)[1].split())))
 assert row['epochs']>0 and row['pressure']>=0
 done.write_text(json.dumps(row,indent=2))
 return row
if __name__=='__main__':
 jobs=list(cases())
 if 'pilot' in sys.argv:jobs=[('low','stream+bfs','F'),('normal','stream','C'),('low','stream+stream','E'),('normal','bfs+bfs','A')]
 print('start',len(jobs),sig,flush=True)
 with ThreadPoolExecutor(max_workers=int(os.getenv('JOBS',8))) as pool:
  fs={pool.submit(run,c):c for c in jobs}
  for n,f in enumerate(as_completed(fs),1):
   try:
    r=f.result()
    print(n,fs[f],*[r[k] for k in ('ipc0','ipc1','epochs','busy','marked','low','repl','budgetStop0','localStop0','wall')],flush=True)
   except Exception as exc:
    print('FAIL',fs[f],repr(exc),flush=True)
    for fut in fs:fut.cancel()
    raise


