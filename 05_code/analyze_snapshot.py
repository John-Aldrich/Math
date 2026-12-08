import pandas as pd,numpy as np
from scipy import stats
from pathlib import Path
import argparse
parser=argparse.ArgumentParser()
parser.add_argument("--root", type=Path, default=Path.cwd())
args=parser.parse_args()
FILES={0:"06_results/raw_real60_clean.csv",1:"07_rdag/D_B复核表_60题_已填.csv",3:"07_rdag/rdag_60题.csv",4:"06_results/raw_real60_rdag.csv",5:"06_results/raw_controlled.csv",7:"06_results/raw_armA_60.csv",8:"04_templates/A臂_A0A1_30题.csv",9:"04_templates/A臂_选题表_30题.csv",10:"06_results/raw_real60.csv",15:"04_templates/受控实验题库_v2.csv",16:"06_results/raw_padded.csv"}
L=lambda i:pd.read_csv(args.root/FILES[i])
def groups(raw):
 return raw.groupby('题号').agg(T=('completion_tokens','mean'),L=('prompt_tokens','mean'),sd=('completion_tokens','std'),n=('rep','size'),med=('completion_tokens','median'))
raw=L(10); human=L(1).set_index('题号').rename(columns={'人工步数N':'N','人工深度D':'D','人工宽度B':'B'})
a=groups(raw).join(human[['N','D','B','题目文本']]); mismatch=raw.merge(human[['参考答案']],left_on='题号',right_index=True).query('expect_ans != 参考答案')['题号'].unique()
assert set(mismatch)=={'P052'}, f'Expected snapshot P052 mismatch; inspect new snapshot: {mismatch}'
print('Raw / label mismatch:',mismatch,'; primary excludes these IDs')
z=a.drop(mismatch)
assert len(z)==59 and z.n.eq(3).all()
assert raw.drop(columns=['D_depth','B_branch','n_steps']).equals(L(4).drop(columns=['D_depth','B_branch','n_steps']))
print('Structural flag rows:',human.query('N < D+B-1 or N>D*B')[['N','D','B']].to_dict('index'))
auto=L(3).set_index('题号'); zauto=z.drop(columns=['D','B','N']).join(auto[['depth','width','n_steps']].rename(columns={'depth':'D','width':'B','n_steps':'N'}))
control=groups(L(5)).join(L(15).set_index('题号').rename(columns={'D_depth':'D','B_branch':'B','n_steps':'N'})[['D','B','N','题目文本']]); control['dead']=control.题目文本.str.count('没有变化');control['N_design']=control.N;control.N-=control.dead;control['D_aligned']=control.D+(control.B>1); padded=groups(L(16)).join(control[['D','B','N','N_design','D_aligned','dead']])
mods={'M0':[],'M1':['N'],'M2':['D','B'],'M3':['L'],'M4':['N','L'],'M5':['D','B','L'],'M6':['N','D','B','L'],'M7':['D','N','L'],'M8':['D','L']}
def fit(d,vs,ycol='T'):
 y=np.log(d[ycol].values); X=np.column_stack([np.ones(len(d))]+[np.log(d[v].values) for v in vs]); n,k=X.shape
 inv=np.linalg.pinv(X.T@X); beta=np.linalg.lstsq(X,y,rcond=None)[0]; e=y-X@beta; h=np.einsum('ij,jk,ik->i',X,inv,X); sse=e@e; R=1-sse/((y-y.mean())@(y-y.mean())); se=np.sqrt(np.diag(inv)*sse/(n-k)); hc=np.sqrt(np.diag(inv@((X.T*(e/(1-h))**2)@X)@inv)); loo=e/(1-h); pred=y-loo
 # exact LOO predictions on log scale, fold-wise Duan smear for mean tokens
 smear=np.array([np.exp((np.delete(y,i)-np.delete(X,i,axis=0)@np.linalg.lstsq(np.delete(X,i,axis=0),np.delete(y,i),rcond=None)[0])).mean() for i in range(n)])
 predT=np.exp(pred)*smear
 return dict(n=n,k=k,R=R,adj=1-(1-R)*(n-1)/(n-k),beta=beta,se=se,hc=hc,p=2*stats.t.sf(abs(beta/se),n-k),ci=np.c_[beta-stats.t.ppf(.975,n-k)*se,beta+stats.t.ppf(.975,n-k)*se],sse=sse,e=e,h=h,loo=loo,predT=predT,pred=pred,rmse=np.sqrt(np.mean(loo**2)),mae=np.abs(loo).mean(),rt=np.sqrt(np.mean((d[ycol]-predT)**2)),mt=np.abs(d[ycol]-predT).mean(),vif=np.diag(inv)[1:]*np.sum((X[:,1:]-X[:,1:].mean(axis=0))**2,axis=0))
def table(d,label,models=mods):
 print('\n'+label, len(d))
 for k,vs in models.items():
  f=fit(d,vs); print(k,' '.join(f'{f[t]:.3f}' for t in ['R','adj','rmse','mae','rt','mt']), 'beta',np.round(f['beta'],3),'p',np.round(f['p'],4),'VIF',np.round(f['vif'],2))
 return {k:fit(d,v) for k,v in models.items()}
F=table(z,'real valid59 primary'); table(a,'real60 legacy mixed (replication)');table(z.drop(['P020','P034','P050','P056']),'real55 ambiguous omitted sensitivity');table(zauto,'auto59',{'M2':mods['M2'],'M5':mods['M5']})
table(control,'controlled75 actual N',{'M1':mods['M1'],'M2':mods['M2'],'M3':mods['M3'],'M4':mods['M4'],'M5':mods['M5'],'M6':mods['M6'],'aligned design':['D_aligned','B'],'N_design':['N_design']})
table(control[control.dead==0],'controlled66 no silent nodes',{'M1':mods['M1'],'M2':mods['M2'],'M6':mods['M6'],'aligned':['D_aligned','B']})
table(padded,'padded75',{'M1':mods['M1'],'M2':mods['M2'],'M3':mods['M3'],'M4':mods['M4'],'M5':mods['M5'],'M6':mods['M6'],'aligned':['D_aligned','B']})
for k in ('M1','M2','M4','M5','M6','M8'):
 f=F[k]; print('CI',k,np.round(f['ci'],3),'HC3',np.round(f['hc'],3),'pHC3',np.round(2*stats.t.sf(abs(f['beta']/f['hc']),f['n']-f['k']),4))
for small,big in [('M4','M6'),('M5','M6'),('M8','M5'),('M2','M5'),('M1','M4')]:
 f,g=F[small],F[big]; df=g['k']-f['k']; v=((f['sse']-g['sse'])/df)/(g['sse']/(g['n']-g['k']));print('nested',small,big,'F,p',v,stats.f.sf(v,df,g['n']-g['k']))
print('corr',np.log(z[['D','B','N','L','T']]).corr().round(3))
print('residuals M4',z.assign(pred=F['M4']['predT'],res=F['M4']['loo'],cv_ratio=np.exp(F['M4']['loo'])).sort_values('res')[['D','B','N','L','T','pred','res','cv_ratio']].iloc[np.r_[0:5,-5:0]].to_string())
print('residuals M5',z.assign(pred=F['M5']['predT'],res=F['M5']['loo'],cv_ratio=np.exp(F['M5']['loo'])).sort_values('res')[['D','B','N','L','T','pred','res','cv_ratio']].iloc[np.r_[0:5,-5:0]].to_string())
print('repetition CV med/mean', (z.sd/z.T if False else z.sd/z['T']).median(),(z.sd/z['T']).mean())
print('token mean',z['T'].mean())
# external transfer with actual D alignment (no data refit)
for dcol in ['D','D_aligned']:
 f=fit(control,[dcol,'B']); p=f['beta'][0]+np.log(z.D)*f['beta'][1]+np.log(z.B)*f['beta'][2]; e=np.log(z['T'])-p; print('transfer',dcol,'rmse',np.sqrt(np.mean(e**2)),'mae',np.mean(abs(e)),'bias',np.mean(e),'R2',1-np.sum(e**2)/np.sum((np.log(z['T'])-np.log(z['T']).mean())**2))
# repeated fixed 5-fold (same splits all models)
rng=np.random.default_rng(20261208)
cv={k:[] for k in mods}
for r in range(50):
 for k,vs in mods.items(): cv[k].append([])
 for te in np.array_split(rng.permutation(len(z)),5):
  tr=np.setdiff1d(np.arange(len(z)),te)
  for k,vs in mods.items():
   x=np.column_stack([np.ones(len(z))]+[np.log(z[v]) for v in vs]); y=np.log(z['T'].values); b=np.linalg.lstsq(x[tr],y[tr],rcond=None)[0];cv[k][-1].extend((y[te]-x[te]@b)**2)
print('5fold repeat',[(k,round(np.sqrt(np.mean(v)),3)) for k,v in cv.items()])
import re
def actual_d(row):
 parts=re.split(r'[甲乙丙]仓库开始时有',row.题目文本)[1:]
 assert len(parts)==row.B,(row.name,len(parts),row.B)
 return max(p.count('随后')-p.count('没有变化') for p in parts)+int(row.B>1)
control['D_actual']=control.apply(actual_d,axis=1)
print('actual depths changed',control[control.D_actual!=control.D_aligned][['D','B','N','D_aligned','D_actual']].to_string())
print('actual d,b', {k:v for k,v in fit(control,['D_actual','B']).items() if k in ('R','beta','se','rmse','rt','mt','ci')})
f=fit(control,['D_actual','B']); e=np.log(z['T'])-f['beta'][0]-np.log(z.D)*f['beta'][1]-np.log(z.B)*f['beta'][2];print('actual transfer',np.sqrt(np.mean(e*e)),np.mean(abs(e)),1-np.sum(e*e)/np.sum((np.log(z['T'])-np.log(z['T']).mean())**2))
print('same actual N contrasts')
for n,g in control.groupby('N'):
 if g.B.nunique()>1: print(n,g.groupby('B')['T'].agg(['size','mean']).round(1).to_dict('index'))
# actual N & D in groups, high leverage & Cook
f=F['M8']; cook=f['e']**2/(f['k']*(f['sse']/(f['n']-f['k'])))*f['h']/(1-f['h'])**2
print('M8 Cook',pd.Series(cook,index=z.index).nlargest(6).round(3).to_dict())
print('M8 drop P056',fit(z.drop('P056'),mods['M8'])['beta'],fit(z.drop('P056'),mods['M8'])['R'])
# independent newly sampled A0, matching original prompt text to current review
ar=L(7); af=L(8); aq=ar[ar.题号.str.endswith('_A0')].assign(题号=lambda d:d.题号.str[:-3]).set_index('题号'); at=af[af.版本=='A0'].set_index('题号'); common=z.join(aq[['completion_tokens','prompt_tokens']]).dropna(); print('A0 exact prompt match',sum(at.prompt_text==human.loc[at.index,'题目文本']),len(at)); print('A0 matching prompt token',sum(common.L==common.prompt_tokens),len(common))
print('A0 external replicate',len(common),'mean diff log',np.log(common.completion_tokens/common['T']).mean(),'median absolute pct',np.median(np.abs(common.completion_tokens/common['T']-1))*100,'max', (common.completion_tokens/common['T']-1).abs().nlargest(5).to_dict())
print('M8 simple k',np.exp(F['M8']['beta'][0]))
def contrast(d,vs):
 x=np.column_stack([np.ones(len(d))]+[np.log(d[v]) for v in vs]);y=np.log(d['T']);b=np.linalg.lstsq(x,y,rcond=None)[0];e=y-x@b;cov=np.linalg.inv(x.T@x)*(e@e)/(len(d)-len(b));k=np.array([0,1,-1]);se=np.sqrt(k@cov@k);diff=k@b;print('contrast',vs, 'diff',diff,'SE',se,'p',2*stats.t.sf(abs(diff/se),len(d)-len(b)))
contrast(control,['D','B']);contrast(control,['D_aligned','B']);contrast(control,['D_actual','B']);contrast(control[control.dead==0],['D_aligned','B'])
for n in [3,4,5,7]:
 g=control[control.N==n]; b=sorted(g.B.unique()); t=g[g.B==b[0]].T if False else g[g.B==b[0]]['T'];u=g[g.B==b[1]]['T'];print('same N',n,len(t),len(u),'pct',100*(u.mean()/t.mean()-1),'p Welch',stats.ttest_ind(u,t,equal_var=False).pvalue)
# use A0 for unmatched P052 as sensitivity, not primary (different run date and one rep)
new=a.loc[['P052']].copy();new['T']=aq.loc['P052','completion_tokens'];new['L']=aq.loc['P052','prompt_tokens']; new['n']=1
table(pd.concat([z,new]),'real59 + P052 A0 only (exploratory)',{k:mods[k] for k in ('M1','M2','M4','M5','M8')})
