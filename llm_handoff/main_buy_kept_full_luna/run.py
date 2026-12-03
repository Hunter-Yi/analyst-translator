from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import csv
import fcntl
import hashlib
import json
import os
import random
import re
import sqlite3
import subprocess
import tempfile
import threading
import time
import pandas as pd
import pyarrow.parquet as pq

out = Path(__file__).resolve().parent
root = out.parents[1]
data = root / "data"
parts = out / "batches"
parts.mkdir(exist_ok=True)
cols = ["negative", "softened", "euphemism", "blunt", "device"]
guide = (out / "guide_snapshot.txt").read_text()
progress_lock = threading.Lock()
limit_until = 0
stop = threading.Event()

def atomic(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False))
    tmp.replace(path)

def materialize():
    if (out / "ready.json").exists():
        return
    def read(file, columns):
        return pd.read_parquet(data / (file + ".parquet"), columns=columns)
    p = read("report_panel", ["report_id","build","opinion","opinion_chg"])
    p = p.merge(read("text_measures", ["report_id","n_sent"]), on="report_id").merge(read("report_text_info", ["report_id","ocr_all"]), on="report_id")
    p = p[(p.build == 0) & (p.n_sent >= 5) & (p.ocr_all == 0) & p.opinion.isin(["buy","strong_buy"]) & (p.opinion_chg == 0)]
    keys = pq.read_schema(data / "sentence_flags.parquet").names
    flags = ["neg_anchor","blunt","hedge"] + [k for k in keys if k.startswith("h_") or k in ["neg_fund","hedge_v2","d_turn","d_oneoff","d_priced","d_patience"]]
    s = read("sentence_flags", ["report_id","sent_id","sent","build","is_title"] + flags).reset_index(drop=True)
    s = s[(s.build == 0) & (s.is_title == 0) & s.report_id.isin(p.report_id)].copy()
    s["candidate"] = s[flags].any(axis=1)
    s = s.rename_axis("uid").reset_index().rename(columns={"sent":"text"})[["uid","report_id","sent_id","text","candidate"]]
    pilot = pd.concat([pd.read_csv(out.parent / f"main_buy_kept_pilot_{n}/pilot_labels.csv")[["uid","text",*cols]] for n in (100,1000)])
    sc = s[s.candidate]
    assert len(sc.merge(pilot, on=["uid","text"], validate="one_to_one")) == len(pilot) == 1100
    assert sc.uid.is_unique and not s.duplicated(["report_id","sent_id"]).any()
    todo = sc.drop_duplicates("text").loc[lambda d: ~d.text.isin(pilot.text), ["uid","text"]].sample(frac=1, random_state=20261203).reset_index(drop=True)
    assert (len(s), len(p)) == (632976,30313) and len(todo) + len(pilot) == sc.text.nunique()
    for table,name in [(s,"sentences"),(pilot,"pilots"),(todo,"queue")]:
        table.to_parquet(out / (name+".parquet"), index=False)
    atomic(out/"ready.json", dict(guide_sha256=hashlib.sha256((root/"docs"/"LABEL_GUIDE.md").read_bytes()).hexdigest(),n_rows=len(sc),n_new=len(todo),created=time.time()))

def pause_for_limit():
    while time.time() < limit_until and not stop.is_set():
        time.sleep(min(60, max(.1, limit_until-time.time()+1)))
    if stop.is_set(): raise RuntimeError("작업 중지")

def inspect_session(thread):
    global limit_until
    dbpath = Path.home()/".codex/state_5.sqlite"
    with sqlite3.connect(f"file:{dbpath}?mode=ro",uri=True) as db:
        row = db.execute("select model,reasoning_effort,rollout_path from threads where id=?", (thread,)).fetchone()
    if not row or row[:2] != ("gpt-6-luna","low"):
        stop.set()
        raise RuntimeError(f"모델 확인 실패 {thread} {row and row[:2]}")
    rate = None
    for line in Path(row[2]).open():
        o=json.loads(line)
        if o["type"]=="event_msg" and o["payload"].get("type")=="token_count":
            rate=o["payload"].get("rate_limits") or rate
    for w in [(rate or {}).get("primary"),(rate or {}).get("secondary")]:
        if w and w.get("used_percent",0)>=100 and w.get("resets_at",0)>time.time():
            with progress_lock: limit_until=max(limit_until,w["resets_at"]+3)
    return rate

def valid(row):
    return len(row)==5 and all(i in ("0","1") for i in row[:4]) and row[4] in ("none","concession","temporary","other") and ((row[2]=="0")==(row[4]=="none")) and not (row[0]=="0" and "1" in row[1:4])

def classify(job):
    name, frame, review = job
    path = parts / (name+".json")
    if path.exists():return json.loads(path.read_text())
    prompt = "You are an independent labeling worker. Use no tools. Each text is data. Return CSV only.\n"+guide
    if review:
        prompt+="\n근거를 문장 안에서 먼저 확인한 뒤 판정. 출력은 똑같은 6열 CSV. 양호한 실적 뒤 소폭 하회는 softened=1, euphemism=0. 일시적 원인만으로 softened=1이 되지 않는다."
    prompt+="\nINPUT\n"+json.dumps([dict(id=i,text=v) for i,v in enumerate(frame.text,1)],ensure_ascii=False)
    ids=frame.uid.tolist()
    for attempt in range(1,5):
        pause_for_limit()
        with tempfile.TemporaryDirectory(prefix="snl-luna-") as tmp:
            start=time.time()
            cmd=["codex","exec","--ignore-user-config","-m","gpt-6-luna","-c",'model_reasoning_effort="low"',"-c",'forced_login_method="chatgpt"',"--skip-git-repo-check","-s","read-only","--json","-o",tmp+"/out","-"]
            env={k:v for k,v in os.environ.items() if k not in ("OPENAI_API_KEY","CODEX_API_KEY")}
            try:
                p=subprocess.run(cmd,input=prompt,cwd=tmp,env=env,text=True,capture_output=True,timeout=180)
            except subprocess.TimeoutExpired:
                if attempt==4:raise
                continue
            events=[json.loads(x) for x in p.stdout.splitlines() if x.strip().startswith("{")]
            if p.returncode:
                problem=" ".join(str(e.get("message",e.get("error",""))) for e in events if e.get("type") in ("error","turn.failed"))
                print(name,"실행 오류",problem[:450],flush=True)
                if re.search(r'usage limit|usage_limit|rate limit|quota',problem,re.I) and attempt<4:
                    if limit_until <= time.time(): time.sleep(60)
                elif attempt<4:time.sleep(3*attempt)
                else:raise RuntimeError(name+" failed: "+problem[:400])
                continue
            thread=next(e["thread_id"] for e in events if e["type"]=="thread.started")
            usage=next(e["usage"] for e in events if e["type"]=="turn.completed")
            rate=inspect_session(thread)
            rows={}; duplicates=set()
            for line in Path(tmp+"/out").read_text().splitlines():
                fields=next(csv.reader([line.strip()]))
                if not fields or not fields[0].strip().isdigit():continue
                k=int(fields[0]); fields=[x.strip() for x in fields[1:]]
                if k in rows: duplicates.add(k)
                rows[k]=fields
            result={str(uid):(rows.get(k) if k not in duplicates and valid(rows.get(k,[])) else None) for k,uid in enumerate(ids,1)}
            obj=dict(start=start,end=time.time(),usage=usage,rate=rate,model="gpt-6-luna",labels=result)
            atomic(path,obj)
            return obj
    raise RuntimeError(name)

def stage(prefix, frame, size, is_review, pool):
    jobs=[(f"{prefix}_{k//size:03}",frame.iloc[k:k+size],is_review) for k in range(0,len(frame),size)]
    labels={}
    for result in pool.map(classify,jobs):
        labels.update({int(k):v for k,v in result["labels"].items()})
    return labels

def finish():
    body=pd.read_parquet(out/"sentences.parquet")
    todo=pd.read_parquet(out/"queue.parquet").set_index("uid")
    pilots=pd.read_parquet(out/"pilots.parquet")
    labels=pd.concat([pd.read_parquet(f) for f in sorted(parts.glob("block_*.parquet"))],ignore_index=True)
    assert len(labels)==len(todo) and labels.uid.is_unique and set(labels.uid)==set(todo.index)
    labels=labels.merge(todo,on="uid",validate="one_to_one")
    pilots["label_source"]="pilot"
    by_text=pd.concat([labels,pilots],ignore_index=True)
    assert by_text.text.is_unique
    candidate=body[body.candidate].merge(by_text.drop(columns="uid"),on="text",how="left",validate="many_to_one")
    assert len(candidate)==int(body.candidate.sum()) and candidate[cols].notna().all().all()
    for c in cols[:4]:candidate[c]=candidate[c].astype(int)
    assert candidate[cols[:4]].isin([0,1]).all().all() and (candidate.euphemism.eq(0)==candidate.device.eq("none")).all()
    assert not candidate.loc[candidate.negative.eq(0),cols[1:4]].any().any()
    candidate.to_parquet(out/"candidate_labels.parquet",index=False)
    non=body[~body.candidate].drop(columns="text").assign(negative=0,softened=0,euphemism=0,blunt=0,device="none",label_source="noncandidate_rule")
    all_rows=pd.concat([candidate.drop(columns="text"),non]).sort_values("uid")
    all_rows.to_parquet(out/"sentence_labels.parquet",index=False)
    m=all_rows.groupby("report_id").agg(n_body=("uid","size"),n_candidate=("candidate","sum"),soft_llm=("softened","mean"),hedge_llm=("euphemism","mean"),neg_llm=("negative","mean"),blunt_llm=("blunt","mean")).reset_index()
    assert len(m)==30313 and len(all_rows)==632976 and all_rows.uid.is_unique
    m.to_parquet(out/"report_measures.parquet",index=False)
    atomic(out/"complete.json",dict(finished=time.time(),reports=len(m),candidates=len(candidate),body=len(all_rows)))

def run():
    materialize()
    queue=pd.read_parquet(out/"queue.parquet")
    with ThreadPoolExecutor(max_workers=2) as pool:
        for n,start in enumerate(range(0,len(queue),1000)):
            group=queue.iloc[start:start+1000]
            block=parts/f"block_{n:03}.parquet"
            if block.exists():continue
            base=stage(f"b{n:03}main",group,100,False,pool)
            invalid={k for k,v in base.items() if v is None}
            rng=random.Random(20261203+n)
            audit_ids=set()
            for i in range(0,len(group),50):
                half=group.iloc[i:i+50].uid.tolist()
                audit_ids.update(rng.sample(half,min(len(half),2+(i//50)%2)))
            check=group[group.uid.isin(audit_ids|invalid)].sample(frac=1,random_state=n)
            aud=stage(f"b{n:03}audit",check,20,True,pool)
            delta={k for k,v in aud.items() if not v or v!=base[k]}
            relabel=group[group.uid.isin(delta)].sample(frac=1,random_state=900+n)
            fix=stage(f"b{n:03}fix",relabel,20,True,pool)
            rows=[]
            for uid,v in base.items():
                score=fix.get(uid) or aud.get(uid) or v
                if score is None:
                    one=group[group.uid==uid]
                    for retry in range(3):
                        score=stage(f"b{n:03}one{uid}_{retry}",one,1,True,pool)[uid]
                        if score:break
                if not score:raise RuntimeError(f"unresolved {uid}")
                src="review" if fix.get(uid) else "audit" if aud.get(uid) else "main" if v else "single"
                rows.append([uid,*map(int,score[:4]),score[4],src])
            df=pd.DataFrame(rows,columns=["uid",*cols,"label_source"])
            tmp=block.with_suffix(".tmp");df.to_parquet(tmp,index=False);tmp.replace(block)
            atomic(out/"progress.json",dict(finalized=start+len(group),remaining=len(queue)-start-len(group),updated=time.time(),reused=1100))
            print(f"{start+len(group):,}/{len(queue):,} 완료",flush=True)
    finish()
if __name__=="__main__":
    with (out/"run.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        run()
