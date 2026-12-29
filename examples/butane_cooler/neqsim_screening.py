"""Hand-built NeqSim screening model of E-234-009 / E-234-010A/B. Needs: pip install neqsim numpy, and Java."""
import json,time,numpy as np
from neqsim import jneqsim
Ops=jneqsim.thermodynamicoperations.ThermodynamicOperations
MM=293.0711  # kW per MMBtu/h
Q9,Q10=17.9*MM,12.46*MM          # printed duties (note 11: governing cases)
F=lambda c:c*9/5+32
def fluid(T,P):
    s=jneqsim.thermo.system.SystemSrkEos(273.15+T,P); s.addComponent('n-butane',1.0); s.setMixingRule('classic'); return s
class Tab:
    """h-T curve at P: single-phase flashes plus the saturation plateau"""
    def __init__(s,P):
        x=fluid(100,P);Ops(x).bubblePointTemperatureFlash();s.Ts=x.getTemperature()-273.15;s.P=P
        def h(T):
            y=fluid(T,P);Ops(y).TPflash();y.initProperties();return float(y.getEnthalpy('kJ/kg')),float(y.getDensity('kg/m3'))
        TL=np.linspace(15,s.Ts-.3,14);TV=np.linspace(s.Ts+.3,330,24)
        s.hl=np.array([h(t)[0] for t in TL]);s.hv=np.array([h(t)[0] for t in TV]);s.TL,s.TV=TL,TV;s.h=h
        s.hf,s.hg=s.hl[-1],s.hv[0]
    def T(s,h):
        if h<=s.hf:return float(np.interp(h,s.hl,s.TL))
        if h>=s.hg:return float(np.interp(h,s.hv,s.TV))
        return s.Ts
    def H(s,T): return float(np.interp(T,s.TL,s.hl)) if T<s.Ts else float(np.interp(T,s.TV,s.hv))
    def x(s,h): return float(np.clip((h-s.hf)/(s.hg-s.hf),0,1))
cw=4.0
def UAreq(tb,m,hin,Q,mw,Tw,n=160):
    q=np.linspace(0,Q,n+1);Th=np.array([tb.T(hin-x/m) for x in q]);Tc=Tw+(Q-q)/(mw*cw);d=Th-Tc
    if d.min()<=0.05:return np.inf
    return float(np.sum(np.diff(q)*0.5*(1/d[1:]+1/d[:-1])))
def rate(tb,m,hin,UA,mw,Tw):
    lo,hi=0.,m*(hin-tb.hl[0])
    for _ in range(45):
        mid=(lo+hi)/2
        if UAreq(tb,m,hin,mid,mw,Tw)>UA:hi=mid
        else:lo=mid
    return lo
def study(P=25.,Tin=290.,Tout=43.,Tw=32.,dTw=10.,verbose=False):
    tb=Tab(P);hi=tb.H(Tin);ho=tb.H(Tout);m=(Q9+Q10)/(hi-ho);h1=hi-Q9/m;mw=Q10/(cw*dTw);UA=UAreq(tb,m,h1,Q10,mw,Tw)
    R=dict(P=P,Tin=Tin,m_tph=m*3.6,mw_m3h=mw*3.6/1.02,UA=UA,Tsat=tb.Ts,U=UA*1000/(2*3335*.092903))
    def case(n,f9,sw):
        ha=hi-f9*Q9/m;Q=rate(tb,m,ha,UA,mw,Tw) if sw else 0.;hb=ha-Q/m
        R[n]=dict(T_after_air=tb.T(ha),vap_after_air=tb.x(ha),Q_water=Q,T_out=tb.T(hb),vap_out=tb.x(hb),Tw_out=Tw+Q/(mw*cw) if sw else None,bal=m*(hi-hb)-(f9*Q9+Q))
    case('base',1,1);case('one_fan',.5,1);case('air_lost',0,1);case('water_lost',1,0);case('both_lost',0,0)
    R['rho_in']=tb.h(Tin)[1];return R
if __name__=='__main__':
    t=time.time();b=study();print(json.dumps(b,indent=1,default=lambda v:round(v,2)))
    # checks
    assert abs(b['base']['T_out']-43)<.5 and all(abs(b[c]['bal'])<1 for c in('base','one_fan','air_lost','water_lost','both_lost'))
    print('v butane 8in m/s',b['m_tph']/3.6/b['rho_in']/.0323,' v seawater 10in m/s',b['mw_m3h']/3600/.0509)
    G=[(P,Ti,To,Tw,d) for P in(15,20,25,30) for Ti in(250,270,290) for To,Tw in((43,32),(40,28)) for d in(7,10)]
    out=[]
    for i,g in enumerate(G,1):
        out.append((g,study(*g)))
        if i%12==0:e=time.time()-t;print(f'  {i}/{len(G)} cases {100*i//len(G)}%  elapsed {e:.0f}s  left {e/i*(len(G)-i):.0f}s',flush=True)
    for c in('base','one_fan','air_lost','water_lost','both_lost'):
        for k in('T_after_air','T_out','vap_out','Tw_out'):
            v=[r[c][k] for _,r in out if r[c][k] is not None]
            if v:print(c,k,round(min(v),2),round(max(v),2), f'({F(min(v)):.0f}-{F(max(v)):.0f}F)' if k[0]=='T' else '')
    print('m t/h',round(min(r['m_tph'] for _,r in out),1),round(max(r['m_tph'] for _,r in out),1),'U',round(min(r['U'] for _,r in out)),round(max(r['U'] for _,r in out)))
    a=fluid(-1,1.01325);Ops(a).bubblePointTemperatureFlash();print('atm boiling T C',a.getTemperature()-273.15,F(a.getTemperature()-273.15),'F vs min design 27.1F')
    json.dump(dict(base=b,grid=[dict(inp=g,res=r) for g,r in out]),open('sim.json','w'),default=float)
