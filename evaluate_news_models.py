from __future__ import annotations
import hashlib, json, time
from pathlib import Path
import pandas as pd
from PIL import Image, ImageDraw, ImageFont
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import SGDClassifier, LogisticRegression
from sklearn.naive_bayes import MultinomialNB
from sklearn.svm import LinearSVC
from sklearn.metrics import (accuracy_score, precision_score, recall_score, f1_score,
    confusion_matrix, roc_auc_score, roc_curve, classification_report)
from sklearn.model_selection import train_test_split

ROOT=Path(__file__).resolve().parent
DATA=ROOT/'news_data'/'RealFakeNews.csv'
OUT=ROOT/'news_artifacts'/'model_comparison'
OUT.mkdir(parents=True, exist_ok=True)
SEED=42

def normalized_hash(text):
    return hashlib.sha256(' '.join(str(text).lower().split()).encode('utf-8', errors='ignore')).hexdigest()
def font(size=18, bold=False):
    choices = [r'C:\Windows\Fonts\arialbd.ttf' if bold else r'C:\Windows\Fonts\arial.ttf', r'C:\Windows\Fonts\calibrib.ttf' if bold else r'C:\Windows\Fonts\calibri.ttf']
    for p in choices:
        try: return ImageFont.truetype(p, size)
        except OSError: pass
    return ImageFont.load_default()
def save_bars(path, title, rows, keys, labels, colors, note):
    W,H=1400,850; im=Image.new('RGB',(W,H),'white'); d=ImageDraw.Draw(im)
    d.text((70,35),title,font=font(32,True),fill='#17324D')
    left,right,top,bottom=110,1320,145,690
    d.line((left,top,left,bottom),fill='#8493A1',width=2); d.line((left,bottom,right,bottom),fill='#8493A1',width=2)
    for pct in range(0,101,10):
        y=bottom-(bottom-top)*pct/100; d.line((left,y,right,y),fill='#E6EBEF',width=1); d.text((42,y-11),str(pct),font=font(16),fill='#526273')
    group=(right-left)/len(rows); bw=min(74,group/(len(keys)+1))
    for i,row in enumerate(rows):
        cx=left+group*(i+.5)
        for j,key in enumerate(keys):
            v=row[key]*100; x=cx-(len(keys)*bw)/2+j*bw; y=bottom-(bottom-top)*v/100
            d.rounded_rectangle((x,y,x+bw-8,bottom),radius=5,fill=colors[j])
            d.text((x-4,y-27),f'{v:.1f}',font=font(15,True),fill='#263746')
        label=row['model']; box=d.textbbox((0,0),label,font=font(17)); d.text((cx-(box[2]-box[0])/2,bottom+14),label,font=font(17),fill='#263746')
    for j,label in enumerate(labels):
        x=left+j*230; d.rectangle((x,105,x+22,127),fill=colors[j]); d.text((x+32,103),label,font=font(17),fill='#263746')
    d.text((70,790),note,font=font(15),fill='#536575'); im.save(path)
def save_roc(path, curves, aucs, note):
    W,H=1100,850; im=Image.new('RGB',(W,H),'white'); d=ImageDraw.Draw(im)
    d.text((70,35),'ROC curves on the shared holdout',font=font(32,True),fill='#17324D')
    l,t,r,b=115,130,800,790
    for p in range(0,101,10):
        x=l+(r-l)*p/100; y=b-(b-t)*p/100; d.line((l,y,r,y),fill='#E6EBEF'); d.line((x,t,x,b),fill='#E6EBEF')
        d.text((x-10,b+7),str(p),font=font(15),fill='#526273'); d.text((65,y-10),str(p),font=font(15),fill='#526273')
    d.line((l,b,r,t),fill='#AAB4BD',width=2)
    palette=['#147A70','#E28A2B','#5776B7','#B64E75']
    for i,(name,(fpr,tpr)) in enumerate(curves.items()):
        points=[(l+float(x)*(r-l),b-float(y)*(b-t)) for x,y in zip(fpr,tpr)]
        d.line(points,fill=palette[i],width=4)
        y=155+i*45; d.rectangle((850,y,880,y+18),fill=palette[i]); d.text((895,y-4),f'{name}  AUC {aucs[name]:.3f}',font=font(17),fill='#263746')
    d.text((385,805),'False positive rate (%)',font=font(18),fill='#263746')
    d.text((70,790),note,font=font(15),fill='#536575'); im.save(path)
def save_cm(path,name,cm):
    W,H=850,700; im=Image.new('RGB',(W,H),'white'); d=ImageDraw.Draw(im)
    d.text((55,35),f'Confusion matrix — {name}',font=font(28,True),fill='#17324D')
    d.text((250,120),'Predicted label',font=font(19,True),fill='#263746')
    labels=['FAKE','REAL']; colors=['#E9F4F2','#B4DDD5','#69B8A8','#278E7D']
    maxv=max(max(row) for row in cm); x0,y0=270,205; size=210
    for i in range(2):
        d.text((105,y0+i*size+80),f'Actual {labels[i]}',font=font(18,True),fill='#263746')
        for j in range(2):
            v=cm[i][j]; tier=min(3,int((v/maxv)*4)); x=x0+j*size; y=y0+i*size
            d.rectangle((x,y,x+size-8,y+size-8),fill=colors[tier],outline='white',width=4)
            d.text((x+55,y+55),f'{v:,}',font=font(30,True),fill='#17324D')
            d.text((x+38,y+112),f'{labels[i]} → {labels[j]}',font=font(15),fill='#263746')
    for j,label in enumerate(labels): d.text((x0+j*size+53,y0-38),label,font=font(17,True),fill='#263746')
    d.text((55,650),'Rows = actual class; columns = predicted class. Dataset labels are proxies, not fact checks.',font=font(15),fill='#536575'); im.save(path)

def main():
    df=pd.read_csv(DATA,usecols=['text','label'])
    df['text']=df['text'].fillna('').astype(str).str.strip().str.slice(0,6000)
    df['label']=df['label'].astype(str).str.upper().str.strip()
    df=df[df['label'].isin(['FAKE','REAL'])&(df['text'].str.len()>=40)].copy()
    df['hash']=df['text'].map(normalized_hash); df=df.drop_duplicates('hash').reset_index(drop=True)
    xtr,xte,ytr,yte=train_test_split(df.text,df.label,test_size=.2,random_state=SEED,stratify=df.label)
    print(f'Data ready: {len(df):,} unique rows; fitting TF-IDF...',flush=True)
    vect=TfidfVectorizer(ngram_range=(1,2),min_df=2,max_features=20000,strip_accents='unicode',sublinear_tf=True,stop_words='english')
    Xtr=vect.fit_transform(xtr); Xte=vect.transform(xte)
    models={
      'SGD (project)':SGDClassifier(loss='log_loss',max_iter=3,tol=1e-3,class_weight='balanced',alpha=1e-5,random_state=SEED,n_jobs=-1),
      'Multinomial NB':MultinomialNB(alpha=1.0),
      'Logistic Regression':LogisticRegression(C=1.0,solver='liblinear',max_iter=300,class_weight='balanced',random_state=SEED),
      'Linear SVM':LinearSVC(C=1.0,class_weight='balanced',random_state=SEED,max_iter=3000),
    }
    results=[]; curves={}; aucs={}; cms={}
    for name,clf in models.items():
        print(f'Training {name}...',flush=True); start=time.time(); clf.fit(Xtr,ytr); pred=clf.predict(Xte)
        score=clf.predict_proba(Xte)[:,list(clf.classes_).index('FAKE')] if hasattr(clf,'predict_proba') else clf.decision_function(Xte)
        if 'FAKE' in clf.classes_ and not hasattr(clf,'predict_proba') and list(clf.classes_).index('FAKE')==0: score=-score
        auc=roc_auc_score((yte=='FAKE').astype(int),score); fpr,tpr,_=roc_curve((yte=='FAKE').astype(int),score)
        row={'model':name,'accuracy':float(accuracy_score(yte,pred)),'macro_precision':float(precision_score(yte,pred,average='macro')),'macro_recall':float(recall_score(yte,pred,average='macro')),'macro_f1':float(f1_score(yte,pred,average='macro')),'roc_auc':float(auc),'fit_seconds':round(time.time()-start,2)}
        results.append(row); curves[name]=(fpr,tpr); aucs[name]=auc; cms[name]=confusion_matrix(yte,pred,labels=['FAKE','REAL']).tolist()
        print(f"  accuracy={row['accuracy']:.4f} macro_f1={row['macro_f1']:.4f} AUC={auc:.4f}",flush=True)
    results.sort(key=lambda r:r['macro_f1'],reverse=True)
    note='Identical stratified random 80/20 split after exact normalized-text deduplication (seed 42).'
    save_bars(OUT/'accuracy_macro_f1.png','Model comparison: accuracy and macro F1',results,['accuracy','macro_f1'],['Accuracy','Macro F1'],['#147A70','#E28A2B'],note)
    save_bars(OUT/'precision_recall_f1.png','Macro precision, recall, and F1',results,['macro_precision','macro_recall','macro_f1'],['Macro precision','Macro recall','Macro F1'],['#147A70','#5776B7','#E28A2B'],note)
    save_roc(OUT/'roc_curves.png',curves,aucs,note+' Random article split; source-held-out evaluation unavailable.')
    best=results[0]['model']; save_cm(OUT/'best_confusion_matrix.png',best,cms[best])
    payload={'dataset':'RealFakeNews','usable_unique_rows':len(df),'train_rows':len(xtr),'test_rows':len(xte),'seed':SEED,'split':'stratified random 80/20 after normalized exact-text deduplication','positive_class':'FAKE','models':results,'confusion_matrices_labels':['FAKE','REAL'],'confusion_matrices':cms,'best_by_macro_f1':best,'caveat':'Dataset-provided labels are proxies, not independent fact checks. Dataset has no source IDs; scores are not real-world accuracy and random-split results may overstate generalization. The NewsLens dataset contains dated articles, so temporal drift is also untested.'}
    (OUT/'metrics.json').write_text(json.dumps(payload,indent=2),encoding='utf-8')
    pd.DataFrame(results).to_csv(OUT/'metrics.csv',index=False)
    print(f'Charts and metrics saved to {OUT}',flush=True)
if __name__=='__main__': main()
