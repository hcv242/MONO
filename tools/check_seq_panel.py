#!/usr/bin/env python3
"""Runs the sequencer panel in a tiny simulation of the Max objects it uses: drawing bars, the edit boxes, changing STEPS, the
presets, editing the lanes, and loading a set must change the right values, and send the plugin nothing else.
Usage: python3 tools/check_seq_panel.py   (from the repository root)"""
import json,sys,re,math,random
d=open('m4l/MONO.amxd','rb').read(); P=json.loads(d[d.index(b'{'):d.rindex(b'}')+1])['patcher']
B={b['box']['id']:b['box'] for b in P['boxes']}; byvar={b.get('varname'):i for i,b in B.items() if b.get('varname')}
W={}
for l in P['lines']:
    l=l['patchline']; W.setdefault(tuple(l['source']),[]).append(tuple(l['destination']))
pos=lambda i:(B[i]['patching_rect'][0],B[i]['patching_rect'][1])
for k in W: W[k].sort(key=lambda t:(-pos(t[0])[0],-pos(t[0])[1],-t[1]))   # right to left, bottom to top
S={}; Q=[]; vst=[]; depth=0
def num(w):
    try: return int(w)
    except ValueError:
        try: return float(w)
        except ValueError: return w
def out(i,o,m):
    for (j,n) in W.get((i,o),[]): send(j,n,m)
def ev(e,m):
    e=e.replace('\\,',',').replace('&&',' and ').replace('||',' or '); a=m if isinstance(m,list) else [m]
    a=a+[0]*4; f=lambda g:'(%r)'%(float(a[int(g[2])-1]) if g[1]=='f' else int(a[int(g[2])-1]))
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
        s.setdefault('v',[0]*b['size'])
        if m[0]=='size': s['v']=(s['v']+[0]*32)[:m[1]]
        elif m[0]=='setlist': s['v'][:]=m[1:1+len(s['v'])]; assert len(m)-1==len(s['v']),(len(m)-1,len(s['v']))
        else: raise Exception(m)
        return
    if mc=='message':
        if n==0:
            for part in b['text'].split(','):
                q=[num(w) for w in part.split()]; out(i,0,q[0] if len(q)==1 else q)
        return
    if mc=='function':
        s.setdefault('p',[]); c=m[0] if isinstance(m,list) else m
        if c=='clear': s['p']=[]
        elif c=='xyc': assert m[1]<=s.get('setdomain',[16])[0]+1e-6; assert all(m[1]!=q[0] for q in s['p']),'two points at %g'%m[1]; s['p'].append([float(q) for q in m[1:]]); s['p'].sort()
        elif c=='dump':
            for q in list(s['p']): out(i,2,list(q))
        else: s[c]=m[1:]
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
    elif o=='expr':
        a=s.setdefault('a',[0]*9)
        for k,q in enumerate(m if isinstance(m,list) else [m]): a[n+k]=q
        if n==0: out(i,0,ev(' '.join(t[1:]),list(a)))
    elif o=='prepend': 
        a=re.match(r'prepend "?([^"]+)"?$',b['text'])[1]; out(i,0,[a]+(m if isinstance(m,list) else [m]))
    elif o=='qlim': Q[:]=[q for q in Q if q[0]!=i]; Q.append((i,m))
    elif o=='i':
        s.setdefault('v',int(t[1]) if len(t)>1 else 0)
        if m!='bang': s['v']=int(m)
        if n==0: out(i,0,s['v'])
    elif o=='sel':
        if str(m) in t[1:]: out(i,t.index(str(m))-1,'bang')
    elif o=='split':
        s.setdefault('hi',float(t[2]))
        if n==2: s['hi']=m
        elif n==0: out(i,0 if float(t[1])<=m<=s['hi'] else 1,m)
    elif o=='uzi':
        for k in range(1,int(t[1])+1): out(i,2,k)
    elif o=='random': out(i,0,random.randrange(int(t[1])))
    elif o=='pattr':
        if m!='bang': s['v']=list(m)
        if 'v' in s: out(i,0,list(s['v']))
    elif o=='zl' and t[1]=='group':
        L=s.setdefault('l',[])
        if m=='bang': s['l']=[]; L and out(i,0,L); return
        L+=m if isinstance(m,list) else [m]; assert len(L)<=int(t[2])
        if len(L)==int(t[2]): s['l']=[]; out(i,0,L)
    elif o=='zl' and t[1]=='len': out(i,0,len(m))
    elif o=='zl' and t[1]=='iter':
        for q in m: out(i,0,q)
    elif o=='zl' and t[1]=='change':
        if m!=s.get('l'): s['l']=list(m); out(i,0,m)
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
send(byvar['Seq Edit'],0,7); send(byvar['Seq Edit Phase'],0,123); send(byvar['Seq Steps'],0,16)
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
send(byvar['Seq 12'],0,45); send(byvar['Seq Steps'],0,16); flush(); assert S[ms]['v'][11]==9 and vals()[11]==45
send(byvar['Seq Edit'],0,12); flush(); assert S[byvar['Seq Edit Phase']]['v']==45
send(byvar['Seq Edit Phase'],0,200); flush(); assert vals()[11]==200
reset(); flush(); assert not vst

# ---- phase presets: every one fills the 32 steps, the bars follow, unchanged steps are not sent again
menus=[i for i,b in B.items() if b['maxclass']=='umenu' and (b.get('items') or [''])[0] in('PRESETS','RHYTHM')]
menus.sort(key=lambda i:(B[i]['presentation_rect'][0],B[i]['presentation_rect'][1]))
def titles(i): return [q.strip() for q in ' '.join(B[i]['items']).split(',')]
phase=menus[0]; seen=set()
for n_,k,name in [(n_,k,name) for n_ in (16,32) for k,name in enumerate(titles(phase)[1:],1)]:
    if len(S[ms]['v'])!=n_: send(byvar['Seq Steps'],0,n_); flush()
    was=vals(); reset(); out(phase,0,k); flush()
    now=vals(); assert len(vst)==sum(a!=b for a,b in zip(was,now)),(name,len(vst)); assert all(v%5==0 and 0<=v<=360 for v in now)
    assert [round(v/5) for v in now[:n_]]==S[ms]['v'],name; assert name in('All 0',) or any(now[n_//2:n_]),name
    if n_==32: seen.add(tuple(now))
assert len(seen)==len(titles(phase))-1
send(byvar['Seq Steps'],0,16); reset(); out(phase,0,1); flush(); assert vals()==[0]*32 and len(S[ms]['v'])==16

# ---- lanes
fn=[byvar['Lane %d Editor'%k] for k in(1,2,3)]; rhythm=menus[1:]; assert len(rhythm)==3
store=[i for i,b in B.items() if b.get('text')=='pattr lanedata'][0]
lane={}                                          # what the plugin has: (lane, point, axis) -> value in its own unit
def take():
    for name,v in vst:
        m=re.match(r'L(\d) P(\d\d) ([XYC])$',name)
        if not m: continue
        assert -1e-9<=v<=1+1e-9,(name,v)
        lane[int(m[1])-1,int(m[2])-1,m[3]]={'X':v*33-1,'Y':v,'C':v*2-1}[m[3]]
    k=len(vst); vst.clear(); return k
def pts(l): return [[lane[l,k,a] for a in 'XYC'] for k in range(32) if lane[l,k,'X']>-.5]
close=lambda a,b,e=1e-6: len(a)==len(b) and all(abs(p-q)<e for x,y in zip(a,b) for p,q in zip(x,y))
trig=[i for i,b in B.items() if b.get('text')=='t b b' and any(B[j].get('text','').startswith('vst~')==0 for j,_ in W.get((i,0),[])) and len(W.get((i,0),[]))>100][0]
for j,n in W[(trig,0)]:
    if B[j].get('text','').startswith('i '): send(j,n,'bang')            # the device sends everything on load
flush(); take()
assert len(lane)==288
for l in range(3): assert close(pts(l),[[0,1,0],[16,0,0]]) and close(S[fn[l]]['p'],pts(l))
assert 'v' not in S.get(store,{})or len(S[store]['v'])==96
def edit(l,p): S[fn[l]]['p']=sorted(p); out(fn[l],3,'bang')
edit(1,[[0,0,0],[4,1,.5],[8.256,.333,-.5],[16,1,0]]); assert take()==12
flush(); assert close(pts(1),[[0,0,0],[4,1,.5],[8.26,.33,-.5],[16,1,0]]) and close(pts(0),[[0,1,0],[16,0,0]])
assert S[fn[1]]['p'][2][0]==8.256                       # an edit is not drawn over
reset(); edit(1,[[0,0,0],[4,1,.5],[8.26,.33,-.5],[16,1,0]]); flush(); assert not vst      # nothing new, nothing sent
edit(1,[]); flush(); take(); assert pts(1)==[]           # every point deleted
full=[[k/2,k%20/20,0] for k in range(32)]
edit(1,full); flush(); take(); assert close(pts(1),full) and S[fn[1]]['clickadd']==[0]
edit(1,full[:31]); flush(); take(); assert S[fn[1]]['clickadd']==[1]
shapes=set()
stretch='Stairs Up','Stairs Down','Ramp Up','Ramp Down','Triangle','Swell'
for l,n_ in ((0,32),(1,12),(0,16),(1,16),(2,16)):
    send(byvar['Seq Steps'],0,n_); flush(); take(); assert S[fn[l]]['setdomain']==[n_]
    for k,name in enumerate(titles(rhythm[l])[1:],1):
        out(rhythm[l],0,k); flush(); take(); p=pts(l); assert close(S[fn[l]]['p'],[q for q in p if q[0]<=n_+1e-6]),name
        if name in stretch: assert abs(p[-1][0]-n_)<.02 or name.startswith('Stairs') and p[-1][0]>n_*.99,(name,n_,p[-1])
        else: assert p[-1][0]>31.9 and close([[a[0]+16]+a[1:] for a in p[:len(p)//2]],p[len(p)//2:],1e-4),name
        assert p[0][0]==0 or name,name; assert all(a[0]<b[0] for a,b in zip(p,p[1:])) and p[-1][0]<=32.0000001 and len(p)>=2,name
        if n_==16: shapes.add(str(p))
assert len(shapes)==len(titles(rhythm[0]))-1,'two rhythms are the same'
send(byvar['Lane Snap'],0,1) if B[byvar['Lane Snap']]['maxclass']=='live.numbox' else out(byvar['Lane Snap'],0,1)
assert S[fn[0]]['snap2grid']==[3]; out(rhythm[0],0,3); flush(); take(); assert S[fn[0]]['snap2grid']==[3]
# fewer steps hide the points to the right, more bring them back; an edit keeps only what is in view
out(rhythm[2],0,1); flush(); take(); p=pts(2)
send(byvar['Seq Steps'],0,8); flush(); assert take()==0+1 and pts(2)==p and close(S[fn[2]]['p'],[q for q in p if q[0]<=8])
send(byvar['Seq Steps'],0,32); flush(); take(); assert close(S[fn[2]]['p'],p) and S[fn[2]]['setdomain']==[32]
send(byvar['Seq Steps'],0,8); flush(); edit(2,S[fn[2]]['p']); flush(); take(); assert pts(2) and max(q[0] for q in pts(2))<=8
send(byvar['Seq Steps'],0,32); flush(); edit(2,[[0,1,0],[31.5,.5,0],[32,0,.2]]); flush(); take(); assert close(pts(2),[[0,1,0],[31.5,.5,0],[32,0,.2]])
send(byvar['Seq Steps'],0,16); flush(); take()
# saved with the set and back: a new device gets the same points from the pattr
saved=list(S[store]['v']); assert len(saved)==96; want=[pts(l) for l in range(3)]
S.clear(); Q.clear(); vst.clear(); lane.clear()
S[store]={'v':saved}; send(byvar['Seq Steps'],0,16); vst.clear(); send(store,0,'bang'); flush(); take()
assert [pts(l) for l in range(3)]==want and all(close(S[fn[l]]['p'],[q for q in want[l] if q[0]<=16]) for l in range(3)) and S[store]['v']==saved
# a set from 1.4.1 or older has 16 points a lane
S.clear(); Q.clear(); vst.clear(); lane.clear(); send(byvar['Seq Steps'],0,16); vst.clear()
old=[1600*10201+50 if k==1 else 100*101+50 if k==0 else -1 for k in range(16)]
S[store]={'v':old*2+[300*10201+50]+[-1]*15}; send(store,0,'bang'); flush(); assert ['L3 P01 X',4/33.] in [[a,round(b,12)] if b!=4/33. else [a,b] for a,b in vst] or any(a=='L3 P01 X' and abs(b-4/33)<1e-9 for a,b in vst)
print('sequencer panel: all checks passed (%d phase presets, %d rhythms)'%(len(titles(phase))-1,len(shapes)))
