"""Run an immutable list of reviewed labs. Persist a bounded local activity history."""
import copy
from datetime import datetime
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import threading
import time


class Busy(Exception):
    pass


def now():
    return datetime.now().astimezone().isoformat(timespec='seconds')


def parse_trace(transcript):
    """Require exactly one unambiguous BRIDGE_TRACE per accepted transfer."""
    rows = []
    for line in transcript.splitlines():
        if not line.startswith('BRIDGE_TRACE'):
            continue
        m = re.fullmatch(r'BRIDGE_TRACE n=(\d+) write=([01]) addr=([a-fA-F0-9]{8}) wait=([0-8]) err=([01])',line.strip())
        if not m or int(m[1]) != len(rows)+1:
            raise ValueError('桥接记录损坏或序号不连续')
        rows.append(dict(n=int(m[1]),write=int(m[2]),addr=m[3].lower(),wait=int(m[4]),err=int(m[5])))
    return rows


def prepare(data, request):
    """Build commands from the trusted server catalog, never from the browser."""
    if type(request) is not dict or set(request) != {'purpose','entries'}:
        raise ValueError('需要选择回归任务')
    purpose,entries=request['purpose'],request['entries']
    if purpose not in ('regression','closure') or type(entries) is not list or not 1<=len(entries)<=64:
        raise ValueError('回归选择无效')
    allowed = {p['id']:p for p in data['projects']}
    if purpose=='closure':
        bridge=allowed['uvm-bridge']
        allowed={'uvm-bridge':bridge}
        for case in data['closure']:
            allowed[case['id']]=dict(id=case['id'], title=case['title'], commit=bridge['commit'],
                tool='XSim · SV', command='python labs/closure/run.py '+case['id'], canInject=False)
    jobs=[]
    seen=set()
    for entry in entries:
        if type(entry) is not dict or set(entry)!={'id','fault'}:
            raise ValueError('请使用实验目录中的任务')
        name,fault=entry['id'],entry['fault']
        if type(name) is not str or type(fault) is not bool or name not in allowed:
            raise ValueError('未知的回归任务')
        row=allowed[name]
        if fault and (purpose=='closure' or not row['canInject']):
            raise ValueError('此任务不支持注错')
        if (name,fault) in seen:
            raise ValueError('同一任务在一个批次只能加入一次')
        seen.add((name,fault))
        command=row['command']
        if fault:
            command='python labs/rtl/mutation.py' if name=='uart' else command+' --fault'
        jobs.append(dict(id=name, fault=fault, command=command, commit=row['commit'], title=row['title'],
                         tool=row['tool'], status='queued', seconds=0, output=''))
    if purpose=='closure' and (jobs[0]['id']!='uvm-bridge' or len(jobs)<2):
        raise ValueError('补测必须先复跑桥接基线，并至少选择一个场景')
    return dict(id=secrets.token_hex(8),purpose=purpose,started=now(),status='running',jobs=jobs)


def summarize(record):
    jobs=record['jobs']
    result={k:v for k,v in record.items() if k!='jobs'}
    result['total']=len(jobs)
    for status in ('passed','detected','failed','skipped','interrupted'):
        result[status]=sum(j['status']==status for j in jobs)
    return result


class Batches:
    """Local one-user runner. Stop requests take effect between simulations."""
    def __init__(self, work, simulation_lock, run):
        self.path=Path(work)/'batches.json'
        self.guard=threading.RLock()
        self.run=run
        self.simulation_lock=simulation_lock
        self.records=[]
        if self.path.exists():
            self.records=json.loads(self.path.read_text('utf-8'))
            changed=False
            for batch in self.records:
                if batch['status'] in ('running','stopping'):
                    for job in batch['jobs']:
                        if job['status']=='running':
                            job.update(status='interrupted',output='上次服务中断，未收到完整结果。')
                        elif job['status']=='queued':
                            job.update(status='skipped')
                    batch.update(status='interrupted',ended=now())
                    changed=True
            if changed:
                self._save()

    def _save(self):
        self.path.parent.mkdir(exist_ok=True,parents=True)
        temp = self.path.with_suffix('.tmp')
        temp.write_text(json.dumps(self.records,ensure_ascii=False,indent=2),encoding='utf-8')
        os.replace(temp,self.path)

    def history(self):
        with self.guard:
            return [summarize(b) for b in self.records]

    def get(self,batch_id):
        with self.guard:
            return copy.deepcopy(next((b for b in self.records if b['id']==batch_id),None))

    def start(self,data,request):
        batch=prepare(data,request)
        if not self.simulation_lock.acquire(blocking=False):
            raise Busy('仿真器正在运行。可在回归记录里查看进度。')
        with self.guard:
            previous=self.records
            try:
                self.records=[batch]+self.records[:19]
                self._save()
                thread=threading.Thread(target=self._worker,args=(batch,),daemon=True)
                thread.start()
                return summarize(batch)
            except Exception:
                self.records=previous
                self.simulation_lock.release()
                raise

    def stop(self,batch_id):
        with self.guard:
            if not self.records or self.records[0]['id']!=batch_id:
                raise ValueError('没有这个活动批次')
            b=self.records[0]
            if b['status']=='running':
                b['status']='stopping'
                self._save()
            return summarize(b)

    def _worker(self,batch):
        try:
            for job in batch['jobs']:
                with self.guard:
                    if batch['status']=='stopping':
                        break
                    job.update(status='running',started=now())
                    self._save()
                begin=time.monotonic()
                try:
                    result=self.run(job['id'],job['fault'],expected_commit=job['commit'])
                    status='detected' if job['fault'] else 'passed'
                    receipt={'status':status,'output':result['output'][-4000:]}
                    if 'trace' in result:
                        receipt['trace']=result['trace']
                    if batch['purpose']=='closure' and not receipt.get('trace'):
                        raise RuntimeError('未取得本次实际采样，不能计入覆盖率。')
                except subprocess.TimeoutExpired:
                    receipt=dict(status='failed',output='仿真任务超时，未取得完整结果。')
                except Exception as exc:
                    receipt=dict(status='failed',output=(str(exc) or type(exc).__name__)[-4000:])
                with self.guard:
                    job.update(**receipt,seconds=round(time.monotonic()-begin,3),ended=now())
                    self._save()
            with self.guard:
                pending=[j for j in batch['jobs'] if j['status']=='queued']
                for job in pending:
                    job.update(status='skipped')
                failed=any(j['status']=='failed' for j in batch['jobs'])
                batch.update(status='stopped' if pending else 'failed' if failed else 'complete',ended=now())
                self._save()
        except Exception as exc:
            with self.guard:
                for job in batch['jobs']:
                    if job['status']=='running':
                        job.update(status='interrupted')
                    elif job['status']=='queued':
                        job.update(status='skipped')
                batch.update(status='interrupted',error=str(exc)[-500:],ended=now())
                try:
                    self._save()
                except OSError:
                    pass
        finally:
            self.simulation_lock.release()
