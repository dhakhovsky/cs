"""Hand-drawn telemetry figures in a 6 by 10 unit grid."""
import re

PATHS={
 '5':('6000044466684a1a09',),
 '7':('0060621a',),
 '.':('090a',), '-':('0565',), '/':('600a',),
 '0':('204062684a2a080220','1753'),
 '1':('03404a','1a6a'),
 '2':('02204062634525070a6a',),
 '3':('012040626345254566684a2a09',),
 '4':('400767','505a'),
 '6':('502002082a4a68674505',),
 '8':('204062634525030220','254566684a2a080625'),
 '9':('6545250302204062684a1a',),
 '+':('0565','3238')
}
ADV={'.':3,' ':4,'/':7}
def figures(canvas,x,y,value,color,size,scale,label):
    match=re.fullmatch(r'([+\-]?[0-9.]+(?: / [0-9]+)?)( UPS| ms|%)?',value)
    if not match:
        label(x,y,value,color,size)
        return
    number,unit=match.groups()
    step=size*.081
    span=sum(ADV.get(c,8.8) for c in number)
    left=x-(span-2)*step/2-(11 if unit else 0)
    for c in number:
        for path in PATHS.get(c,()):
            points=[]
            for px,py in zip(path[::2],path[1::2]):
                u,v=int(px,16),int(py,16)
                points.extend(((left+(u+(5-v)*.16)*step)*scale,(y+(v-5)*step)*scale))
            canvas.create_line(*points,fill=color,width=max(1,step*scale*1.68),
                               capstyle='round',joinstyle='round')
        left+=step*ADV.get(c,8.8)
    if unit:
        label(left+12,y+size*.18,unit.strip(),color,11)
