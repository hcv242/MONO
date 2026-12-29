#!/usr/bin/env python3
"""Runs the PHASE SEQ panel in a tiny simulation of the Max objects it uses: drawing bars, the edit boxes, changing STEPS and
loading a set must change the right steps, and send the plugin nothing else.
Usage: python3 tools/check_seq_panel.py   (from the repository root)"""
import json,sys,re,math
d=open('m4l/MONO.amxd','rb').read(); P=json.loads(d[d.index(b'{'):d.rindex(b'}')+1])['patcher']
B={b['box']['id']:b['box'] for b in P['boxes']}; byvar={b.get('varname'):i for i,b in B.items() if b.get('varname')}
W={}
for l in P['lines']:
    l=l['patchline']; W.setdefault(tuple(l['source']),[]).append(tuple(l['destination']))
pos=lambda i:(B[i]['patching_rect'][0],B[i]['patching_rect'][1])
for k in W: W[k].sort(key=lambda t:(-pos(t[0])[0],-pos(t[0])[1],-t[1]))   # right to left, bottom to top
S={}; Q=[]; vst=[]; depth=0
def out(i,o,m):
    for (j,n) in W.get((i,o),[]): send(j,n,m)
def ev(e,m):
    e=e.replace('\\,',',').replace('&&',' and '); a=m if isinstance(m,list) else [m]
    f=lambda g:'(%r)'%(float(a[int(g[2])-1]) if g[1]=='f' else int(a[int(g[2])-1]))
    e=re.sub(r'\$([fi])(\d)',f,e); return eval(e,{'int':int,'max':max,'min':min,'pow':pow,'log':math.log,'log10':math.log10,'exp':math.exp,'abs':abs})
def send(i,n,m):
    global depth; depth+=1
    if depth>400: raise SystemExit('LOOP at '+str(B[i]))
    try: _s(i,n,m)
    finally: depth-=1
def _s(i,n,m):
    b=B[i]; mc=b['maxclass']; t=b.get('text','').split() if mc in('newobj','message') else []; s=S.setdefault(i,{})
    isset=isinstance(m,list) and m[0]=='set'
    if mc in('live.numbox','live.menu','live.dial','live.text'):
        v=b['saved_attribute_attributes']['valueof'] if 'saved_attribute_attributes' in b else None
        if v is None: return
        s.setdefault('v',v['parameter_initial'][0])
        x=m[1] if isset else (s['v'] if m=='bang' else m)
        x=max(v.get('parameter_mmin',0),min(v.get('parameter_mmax',127),x)); s['v']=int(x) if v['parameter_type'] else x
        if not isset: out(i,0,s['v'])
        return
    if mc=='multislider':
        s.setdefault('v',[0]*32)
        if m[0]=='size': s['v']=(s['v']+[0]*32)[:m[1]]
        elif m[0]=='setlist': s['v'][:]=m[1:1+len(s['v'])]; assert len(m)-1==len(s['v']),(len(m)-1,len(s['v']))
        else: raise Exception(m)
        return
    if mc=='message':
        if n==0: out(i,0,int(t[0]) if len(t)==1 and t[0].isdigit() else t)
        return
    if mc!='newobj': return
    o=t[0]
    if o=='vst~': vst.append(m)
    elif o=='gate':
        s.setdefault('g',int(t[2]) if len(t)>2 else 0)
        if n==0: s['g']=m
        elif s['g']: out(i,s['g']-1,m)
    elif o=='unpack':
        l=m if isinstance(m,list) else [m]
        for k in range(len(l)-1,-1,-1): out(i,k,l[k])
    elif o=='pack':
        L=s.setdefault('l',[float(q) if '.' in q else int(q) for q in t[1:]])
        if m!='bang': L[n]=m
        if n==0: out(i,0,list(L))
    elif o=='change':
        s.setdefault('v',float(t[1]) if len(t)>1 else 0)
        if isset: s['v']=m[1]
        elif m!=s['v']: s['v']=m; out(i,0,m)
    elif o=='t':
        for k in range(len(t)-2,-1,-1): out(i,k,{'b':'bang'}.get(t[1+k],m) if t[1+k] in 'bfil' else int(t[1+k]))
    elif o=='*': out(i,0,m*int(t[1]))
    elif o=='expr': out(i,0,ev(' '.join(t[1:]),m))
    elif o=='prepend': 
        a=re.match(r'prepend "?([^"]+)"?$',b['text'])[1]; out(i,0,[a]+(m if isinstance(m,list) else [m]))
    elif o=='qlim': Q[:]=[q for q in Q if q[0]!=i]; Q.append((i,m))
    elif o=='zl' and t[1] in('slice','nth'):
        s.setdefault('n',int(t[2]))
        if n==1: s['n']=m; return
        if t[1]=='slice':
            if m[s['n']:]: out(i,1,m[s['n']:])
            out(i,0,m[:s['n']])
        else: out(i,0,m[s['n']-1])
def flush():
    while Q: i,m=Q.pop(0); out(i,0,m)
seq=[byvar['Seq %02d'%k] for k in range(1,33)]
ms=[i for i,b in B.items() if b['maxclass']=='multislider'][0]
vals=lambda:[S[i]['v'] for i in seq]
def drag(k,u): S[ms]['v'][k-1]=u; out(ms,0,list(S[ms]['v']))
def reset(): vst.clear()
# load: stored values come out; an edit box holds a stale value
send(byvar['Seq Edit'],0,7); send(byvar['Seq Edit Phase'],0,123); send(byvar['Seq Steps'],0,32)
for i in seq: send(i,0,'bang')
flush(); assert vals()==[0]*32
ld=[i for i,b in B.items() if b.get('text')=='delay 1000' and W.get((i,0)) and any(B[j].get('text')=='t b b' for j,_ in W[(i,0)])]
for i in ld:
    try: out(i,0,'bang')
    except Exception as e: print('skip',e)
flush(); assert vals()==[0]*32 and S[byvar['Seq Edit Phase']]['v']==0
reset(); drag(3,18); assert vals()[2]==90; assert len(vst)==1 and abs(vst[0][1]-.25)<1e-9 and vst[0][0]=='Seq 03',vst
flush(); assert S[byvar['Seq Edit']]['v']==3 and S[byvar['Seq Edit Phase']]['v']==90
reset(); send(byvar['Seq Edit Phase'],0,92); flush(); assert vals()[2]==92 and S[ms]['v'][2]==18 and len(vst)==1
reset(); drag(4,36); flush(); assert vals()[2:4]==[92,180] and len(vst)==1      # exact 92 survives a drag of another bar
send(byvar['Seq Steps'],0,8); flush(); assert len(S[ms]['v'])==8 and vals()[2:4]==[92,180]
reset(); drag(8,72); flush(); assert vals()[7]==360 and len(vst)==1
send(byvar['Seq 20'],0,45); send(byvar['Seq Steps'],0,32); flush(); assert S[ms]['v'][19]==9 and vals()[19]==45
send(byvar['Seq Edit'],0,20); flush(); assert S[byvar['Seq Edit Phase']]['v']==45
send(byvar['Seq Edit Phase'],0,200); flush(); assert vals()[19]==200
reset(); flush(); assert not vst
print('sequencer panel: all checks passed')
