from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import json
import os
import subprocess
import sys
import time
import fcntl

out=Path(__file__).resolve().parent
tz=ZoneInfo("Asia/Seoul")
def read(p):
    return json.loads(p.read_text())
def put(p,text):
    tmp=p.with_suffix(".tmp");tmp.write_text(text);os.replace(tmp,p)
def fmt(t):
    return datetime.fromtimestamp(t,tz).strftime("%m/%d %H:%M")
def duration(secs):
    return f"{int(secs)//3600}시간 {int(secs)%3600//60}분"
def running():
    with (out/"run.lock").open("a") as f:
        try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return True
        return False
def status():
    ready=read(out/"ready.json"); begin=ready["created"]
    progress=read(out/"progress.json") if (out/"progress.json").exists() else {}
    n=progress.get("finalized",0); now=time.time(); updated=progress.get("updated",begin)
    rate=n/max(1,updated-begin); left=ready["n_new"]-n
    complete=(out/"complete.json").exists()
    if complete:now=read(out/"complete.json")["finished"]
    state="완료" if complete else "실행 중" if running() else "재개 대기"
    txt=f"# 전체 문장 분류\n\n{fmt(now)} KST 기준 · {state}\n\n"
    txt+=f"- 후보 {ready['n_rows']:,}행, 신규 고유 문장 {ready['n_new']:,}개, 파일럿 재사용 1,100개\n"
    txt+=f"- 신규 문장 중 검수·저장 완료 {n:,}개, 잔여 {left:,}개\n"
    txt+=f"- {fmt(begin)} 시작, 경과 {duration(now-begin)}\n"
    if rate and not complete:
        txt+=f"- 완료된 묶음 기준 시간당 {rate*3600:,.0f}문장, 예상 완료 {fmt(updated+left/rate)} KST (향후 한도 대기 제외)\n"
    if complete:
        txt+="\n최종 결과는 candidate_labels.parquet, sentence_labels.parquet, report_measures.parquet에 저장했다.\n"
    put(out/"STATUS.md",txt)
def rates():
    for f in sorted((out/"batches").glob("*.json"), key=lambda p:p.stat().st_mtime, reverse=True)[:3]:
        r=read(f).get("rate") or {}
        for k in ["primary","secondary"]:
            w=r.get(k) or {}
            if w.get("used_percent",0)>=95 and w.get("resets_at",0)>time.time():return w["resets_at"]+5
    return 0
def verify():
    import pandas as pd
    cand=pd.read_parquet(out/"candidate_labels.parquet")
    sent=pd.read_parquet(out/"sentence_labels.parquet")
    rep=pd.read_parquet(out/"report_measures.parquet")
    expected=read(out/"ready.json")
    assert len(cand)==expected["n_rows"] and cand.uid.is_unique and not cand.duplicated(["report_id","sent_id"]).any()
    assert len(sent)==632976 and sent.uid.is_unique and set(sent.loc[sent.candidate,"uid"])==set(cand.uid)
    assert rep.report_id.nunique()==len(rep)==30313 and rep.n_body.sum()==len(sent) and rep.n_candidate.sum()==len(cand)
    assert sent[["negative","softened","euphemism","blunt"]].isin([0,1]).all().all()
    stats={};path=out/"batch_usage.csv"
    import csv
    with (out/"batch_usage.csv.tmp").open("w") as f:
        writer=csv.writer(f);writer.writerow(["batch","n","start_kst","end_kst","input","cached_input","output"])
        for p in sorted((out/"batches").glob("*.json")):
            x=read(p);stage=p.stem.split("_")[0][4:]; u=x["usage"]
            writer.writerow([p.stem,len(x["labels"]),datetime.fromtimestamp(x["start"],tz).isoformat(),datetime.fromtimestamp(x["end"],tz).isoformat(),u["input_tokens"],u["cached_input_tokens"],u["output_tokens"]])
            a=stats.setdefault(stage,{"calls":0,"rows":0,"input":0,"cached_input":0,"output":0})
            a["calls"]+=1;a["rows"]+=len(x["labels"]);a["input"]+=u["input_tokens"];a["cached_input"]+=u["cached_input_tokens"];a["output"]+=u["output_tokens"]
    (out/"batch_usage.csv.tmp").replace(path)
    put(out/"verified.json",json.dumps(dict(reports=len(rep),body=len(sent),candidates=len(cand),distribution={str(k):int(v) for k,v in cand.groupby(["softened","euphemism"]).size().items()},usage=stats),ensure_ascii=False,indent=2))
def monitor():
    backoff=0
    while not (out/"complete.json").exists() and not (out/"STOP").exists():
        status()
        if running():time.sleep(40);continue
        last=(out/"run.log").read_text()[-2500:]
        if "모델 확인 실패" in last or (backoff>=3 and not rates()):
            print("실행기 확인 필요",flush=True);break
        reset=rates()
        if reset:
            print("구독 한도 갱신 대기",fmt(reset),flush=True)
            while time.time()<reset and not (out/"STOP").exists():time.sleep(min(45,reset-time.time()))
        if (out/"STOP").exists():break
        backoff+=1
        with (out/"run.log").open("a") as f:
            p=subprocess.Popen(["caffeinate","-i",sys.executable,"-u",str(out/"run.py")],cwd=out,stdout=f,stderr=f)
            while p.poll() is None:status();time.sleep(30)
    if (out/"complete.json").exists():verify()
    status()
if __name__=="__main__":
    with (out/"status.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        monitor()
