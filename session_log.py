"""Local append-only practice logs. No API keys, screen or microphone data."""
from datetime import datetime
import json
import os
from pathlib import Path
import threading
import time
from uuid import uuid4

def sessions():
    return Path(os.getenv('LOCALAPPDATA',Path.home()))/'GameCopilot'/'Sessions'

class Recorder:
    def __init__(self,root=None):
        self.root=root or sessions()
        self.lock=threading.RLock()
        self.folder=None
        self.events=None
        self.active=False
        self.demo=None
        self.turns={}
        self.started=time.monotonic()
        self.wall=time.time()
        self.segment=0

    def ms(self):
        return round((time.monotonic()-self.started)*1000)

    def ensure_folder(self):
        with self.lock:
            if not self.folder:
                self.folder=self.root/(datetime.now().strftime('%Y%m%d-%H%M%S-')+uuid4().hex[:6])
                self.folder.mkdir(parents=True)
            return self.folder

    def start(self,jump):
        with self.lock:
            if self.events:
                return
            self.ensure_folder()
            self.text=(self.folder/'transcript.txt').open('x',encoding='utf8',buffering=1)
            self.events=(self.folder/'timeline.jsonl').open('x',encoding='utf8')
            self.write('session',start_epoch=self.wall,jump=jump)
            print('Saving session:',self.folder,flush=True)

    def write(self,kind,**fields):
        with self.lock:
            if self.events:
                row=dict(ms=self.ms(),segment=self.segment,kind=kind,**fields)
                self.events.write(json.dumps(row,ensure_ascii=False,separators=(',',':'))+'\n')
                if kind not in ('input','position'):
                    self.events.flush()

    def toggle(self,active):
        with self.lock:
            self.active=active
            self.segment+=int(active)
            self.write('resume' if active else 'pause')

    def mark(self,item):
        with self.lock:
            if self.events and self.active and isinstance(item,str) and item:
                self.turns[item[:100]]=(self.ms(),self.segment)
                if len(self.turns)>256:
                    self.turns.pop(next(iter(self.turns)))
                self.write('speech_start',item=item[:100])

    def speech(self,role,text,item=''):
        with self.lock:
            if not self.events or role not in ('You','Copilot','System') or not isinstance(text,str):
                return False
            text=' '.join(text.split())[:16000]
            if not text:
                return False
            item=str(item)[:100]
            began,segment=self.turns.pop(item,(self.ms(),self.segment))
            self.write('transcript',speaker=role,text=text,item=item,turn_ms=began,turn_segment=segment)
            self.text.write(f'[{began/1000:9.3f}s] {role}: {text}\n')
            return True

    def position(self,path,s):
        if not self.events or not self.active:
            return
        if self.demo!=path:
            self.demo=path
            self.write('demo',name=path.name)
        self.write('position',demo=path.name,demo_ms=round(s.t*1000),xyz=s.xyz,
                   velocity=[s.vx,s.vy,s.vz],yaw=s.yaw,ground=s.ground,buttons=s.buttons)

    def close(self):
        with self.lock:
            if self.events:
                self.write('end')
                self.events.close()
                self.text.close()
                self.events=None

def link(folder,demo):
    """Join a finalized demo to the local clock. Keep the original time axes."""
    import goldsrc
    from bisect import bisect_left
    from struct import unpack_from
    folder=Path(folder)
    demo=Path(demo)
    with demo.open('rb') as f:
        header=f.read(544)
        if len(header)!=544 or not unpack_from('<I',header,540)[0]:
            raise ValueError('Run stop in CS before linking the demo.')
        parser=goldsrc.Demo()
        states=[]
        hits=[]
        previous=None
        while True:
            before=parser.pos
            for state in parser.read(f):
                if state is not None:
                    if previous is not None:
                        hit=goldsrc.penalty_check(previous,state)
                        if hit:
                            hits.append(dict(hit,xyz=state.xyz))
                    states.append(state)
                previous=state
            if before==parser.pos:
                break
    if not states:
        raise ValueError('No usable POV frames')
    def records():
        with (folder/'timeline.jsonl').open(encoding='utf8') as f:
            for line in f:
                yield json.loads(line)
    session=next(records())
    ticks=[round(s.t*1000) for s in states]
    if any(b<a for a,b in zip(ticks,ticks[1:])):
        raise ValueError('Multiple demo time ranges. Use one map per file.')
    anchors=[e['ms']-e['demo_ms'] for e in records()
             if e['kind']=='position' and e['demo']==demo.name]
    birth=getattr(demo.stat(),'st_birthtime',None)
    creation_offset=round((birth-session['start_epoch'])*1000)-ticks[0] if birth else None
    # Prefer live observations unless an original Windows demo appeared well
    # before first delivery (buffered or locked until stop).
    if (birth and birth>=session['start_epoch']-1 and
            (not anchors or min(anchors)-creation_offset>250)):
        offset=creation_offset
        source='original file creation time'
    elif anchors:
        offset=min(anchors)
        source='earliest observed delivery offset'
    else:
        raise ValueError('No clock anchor for this demo')
    out=folder/(demo.stem+'.linked.jsonl')
    with out.open('w',encoding='utf8') as f:
        def save(row):
            f.write(json.dumps(row,ensure_ascii=False,separators=(',',':'))+'\n')
        save(dict(kind='alignment',demo=demo.name,approximate=True,method=source,
                  offset_ms=offset,map=header[16:276].split(b'\0')[0].decode('ascii','replace')))
        for hit in hits:
            save(dict(kind='possible_jump_cap',ms=hit['demo_ms']+offset,**hit))
        for e in records():
            if e['kind']=='position':
                continue
            t=e.get('turn_ms',e['ms'])-offset
            e['estimated_demo_ms']=t
            if ticks[0]<=t<=ticks[-1]:
                i=bisect_left(ticks,t)
                if i and t-ticks[i-1]<ticks[i]-t:
                    i-=1
                if abs(ticks[i]-t)<=100:
                    s=states[i]
                    e.update(frame_ms=ticks[i],xyz=s.xyz,velocity=[s.vx,s.vy,s.vz],
                             yaw=s.yaw,ground=s.ground,buttons=s.buttons)
            save(e)
    review=folder/(demo.stem+'.review.txt')
    lines=[(h['demo_ms'],f"Possible cap: {h['before']} -> {h['after']} UPS, loss {h['loss']} UPS (assumed limit {h['assumed_limit']})") for h in hits]
    for e in records():
        if e['kind']=='transcript':
            t=e.get('turn_ms',e['ms'])-offset
            if ticks[0]<=t<=ticks[-1]:
                lines.append((t,e['speaker']+': '+e['text']))
    with review.open('w',encoding='utf8') as f:
        print(demo.name,'| approximate demo seconds |',len(hits),'possible speed caps',file=f)
        print('Sampled speed changes cannot prove a server penalty.',file=f)
        for t,line in sorted(lines):
            print(f'[{t/1000:.3f}] {line}',file=f)
    print('Linked review:',out)
    return out

if __name__=='__main__':
    import argparse
    cli=argparse.ArgumentParser()
    cli.add_argument('demo',type=Path)
    cli.add_argument('--folder',type=Path)
    args=cli.parse_args()
    link(args.folder or max(p.parent for p in sessions().glob('*/timeline.jsonl')),args.demo)
