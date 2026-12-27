"""TRACE Lite: transparent demo-only transaction risk scoring. Python standard library."""
from __future__ import annotations
import csv, io, json, math, statistics
from collections import defaultdict, Counter
from datetime import datetime, timedelta
from pathlib import Path

REQUIRED = ("transaction_id","timestamp","sender_account","receiver_account","amount","channel","city","sender_account_age_days")
def load_csv(content: str):
    if not isinstance(content,str) or not content.strip():
        raise ValueError("CSV пуст: нет заголовка и транзакций")
    reader=csv.DictReader(io.StringIO(content.lstrip("\ufeff")),strict=True)
    try:
        fields=reader.fieldnames or []
        if len(set(fields))!=len(fields):
            raise ValueError("CSV содержит повторяющиеся названия колонок")
        missing=set(REQUIRED)-set(fields)
        if missing: raise ValueError("Отсутствуют колонки: "+", ".join(sorted(missing)))
        rows=[]; ids=set()
        for row in reader:
            number=reader.line_num
            try:
                if None in row:
                    raise ValueError("Лишние ячейки в строке")
                if any(row[k] is None or not row[k].strip() for k in REQUIRED):
                    raise ValueError("Обязательное поле пустое")
                tid=row["transaction_id"].strip()
                a=row["sender_account"].strip(); b=row["receiver_account"].strip()
                if tid in ids: raise ValueError(f"Повторяющийся ID транзакции: {tid}")
                try: amount=float(row["amount"].strip())
                except ValueError: raise ValueError("Сумма должна быть числом") from None
                if not math.isfinite(amount) or amount<=0 or amount>1e15:
                    raise ValueError("Сумма должна быть конечным положительным числом не больше 10^15")
                age=int(row["sender_account_age_days"].strip())
                if age<0: raise ValueError("Возраст счёта не может быть отрицательным")
                raw_dt=row["timestamp"].strip()
                if len(raw_dt)<19 or raw_dt[10] not in (" ","T"):
                    raise ValueError("Ожидается дата и время YYYY-MM-DD HH:MM:SS")
                try: dt=datetime.fromisoformat(raw_dt)
                except ValueError: raise ValueError("Некорректная дата или время: ожидается YYYY-MM-DD HH:MM:SS") from None
                if dt.tzinfo is not None: raise ValueError("Укажите время без часового пояса")
                ids.add(tid)
                rows.append(dict(transaction_id=tid,timestamp=dt.isoformat(sep=" "),sender_account=a,receiver_account=b,amount=amount,channel=row["channel"].strip(),city=row["city"].strip(),sender_account_age_days=age,dt=dt))
            except (ValueError,TypeError,AttributeError,KeyError,OverflowError) as e:
                raise ValueError(f"Строка {number}: {e}") from e
    except csv.Error as e:
        raise ValueError(f"Некорректный CSV около строки {reader.line_num}: {e}") from e
    if not rows: raise ValueError("CSV пуст: нет транзакций")
    return sorted(rows,key=lambda x:(x["dt"],x["transaction_id"]))

def level(score):
    return "Высокий" if score>=70 else "Средний" if score>=40 else "Низкий"

def analyze(rows):
    outgoing=defaultdict(list); incoming=defaultdict(list); pair=defaultdict(list)
    tx={r["transaction_id"]:r for r in rows}
    for r in rows:
        outgoing[r["sender_account"]].append(r)
        incoming[r["receiver_account"]].append(r)
        pair[(r["sender_account"],r["receiver_account"])].append(r)
    accounts=sorted(set(outgoing)|set(incoming))
    global_median=statistics.median(r["amount"] for r in rows)
    signals=defaultdict(dict)
    def flag(r,key,points,reason):
        old=signals[r["transaction_id"]].get(key)
        if not old or old[0]<points: signals[r["transaction_id"]][key]=(points,reason)
    # Atypical transfers relative to the other outgoing transactions.
    for r in rows:
        others=[x["amount"] for x in outgoing[r["sender_account"]] if x is not r]
        personal=len(others)>=3
        baseline=statistics.median(others) if personal else global_median
        ratio=r["amount"]/max(1,baseline)
        if ratio>=4 and r["amount"]>=max(40000,global_median*4):
            # A population median is weaker evidence than a personal baseline.
            cap=36 if personal else 22
            qualifier="типичной суммы счёта" if personal else "медианы набора (личной истории мало)"
            flag(r,"unusual_amount",min(cap,20+int(math.log2(ratio)*3)),f"Сумма в {ratio:.1f} раза выше {qualifier}")
        if 0<=r["dt"].hour<5:
            flag(r,"night",10,"Перевод ночью")
        if r["sender_account_age_days"]<=14 and r["amount"]>=100000:
            flag(r,"new_account",26,"Недавно созданный счёт отправляет крупную сумму")
        # Repeated near-threshold amounts, not a single small transfer.
        for threshold in (50000,100000,200000,500000):
            if threshold*.97<=r["amount"]<threshold:
                peers=[x for x in pair[(r["sender_account"],r["receiver_account"])] if threshold*.97<=x["amount"]<threshold and abs((x["dt"]-r["dt"]).total_seconds())<=86400]
                if len(peers)>=3:
                    flag(r,"repeated_threshold",55,f"{len(peers)} близких переводов одному получателю чуть ниже {threshold:,} ₸".replace(","," "))
        near=[x for x in outgoing[r["sender_account"]] if abs((x["dt"]-r["dt"]).total_seconds())<=1200]
        if len(near)>=4:
            flag(r,"burst",23,f"{len(near)} исходящих переводов рядом по времени")
    # Receiving concentrated payments from distinct parties within 2h.
    for r in rows:
        window=[x for x in incoming[r["receiver_account"]] if abs((x["dt"]-r["dt"]).total_seconds())<=7200]
        sources={x["sender_account"] for x in window}
        if len(sources)>=4 and sum(x["amount"] for x in window)>=100000:
            flag(r,"fan_in",35,f"Получатель получил переводы от {len(sources)} разных счетов за короткий период")
    # Follow flows with near-preserved money, across multiple accounts.
    # The same generic detector works on new synthetic input; no IDs hard-coded.
    successors=defaultdict(list)
    cycle_successors=defaultdict(list)
    for r in rows:
        for nxt in outgoing[r["receiver_account"]]:
            minutes=(nxt["dt"]-r["dt"]).total_seconds()/60
            ratio=nxt["amount"]/r["amount"]
            # Cycle search allows a slower relay, but requires much closer amounts.
            if 0<minutes<=360 and r["amount"]>=50000 and .85<=ratio<=1.02:
                cycle_successors[r["transaction_id"]].append(nxt["transaction_id"])
            if 0<minutes<=120 and r["amount"]>=50000 and .70<=ratio<=1.05:
                successors[r["transaction_id"]].append(nxt["transaction_id"])
                if minutes<=60:
                    flag(r,"transit",28,"Средства почти полностью пересланы дальше в течение часа")
                    flag(nxt,"transit",28,"Средства почти полностью пересланы дальше в течение часа")
    chains={}
    rings={}
    def search(path, nodes):
        first=tx[path[0]]
        for nxt in successors[path[-1]]:
            if nxt in path: continue
            r=tx[nxt]; dest=r["receiver_account"]
            new=path+[nxt]; newnodes=nodes+[dest]
            if dest==nodes[0]:
                continue
            if dest in nodes: continue
            if len(new)>=3:
                chains[tuple(new)] = dict(transactions=new,accounts=newnodes,kind="chain",start_amount=first["amount"],end_amount=r["amount"])
            if len(new)<5: search(new,newnodes)
    def search_cycle(path,nodes):
        first=tx[path[0]]
        for nxt in cycle_successors[path[-1]]:
            if nxt in path: continue
            r=tx[nxt]; dest=r["receiver_account"]
            new=path+[nxt]; newnodes=nodes+[dest]
            if dest==nodes[0]:
                # Require at least three distinct accounts, chronological return,
                # and retained amount across the whole loop, not only each leg.
                if len(new)>=3 and (r["dt"]-first["dt"])<=timedelta(hours=24) and min(tx[t]["amount"] for t in new)/max(tx[t]["amount"] for t in new)>=.85:
                    rings[tuple(new)]=dict(transactions=new,accounts=newnodes,kind="circle",start_amount=first["amount"],end_amount=r["amount"])
                continue
            if dest in nodes: continue
            if len(new)<5: search_cycle(new,newnodes)
    for r in rows:
        if r["amount"]>=50000:
            initial=[r["sender_account"],r["receiver_account"]]
            if initial[0]!=initial[1]:
                search([r["transaction_id"]],initial)
                search_cycle([r["transaction_id"]],initial)
    # Keep maximal paths so shorter subpaths do not duplicate evidence.
    # Place circles first so their incomplete chain prefixes do not duplicate evidence.
    all_paths=sorted([*rings.values(),*chains.values()],key=lambda x:(x["kind"]!="circle",-len(x["transactions"]),tuple(x["transactions"])))
    paths=[]
    for p in all_paths:
        if p["kind"]=="chain" and any(set(p["transactions"])<=set(q["transactions"]) for q in paths): continue
        paths.append(p)
        for tid in p["transactions"]:
            if p["kind"]=="circle": flag(tx[tid],"circular_flow",72,"Круговой перевод: деньги вернулись к исходному счёту через посредников")
            else: flag(tx[tid],"long_chain",52,"Связь с цепочкой из нескольких последовательных переводов")
    result=[]
    for r in rows:
        d=signals[r["transaction_id"]]
        # Do not count the same underlying path or burst several times.
        families=(("transit","long_chain","circular_flow"),("burst","repeated_threshold"))
        grouped={k for family in families for k in family}
        effective={k:v for k,v in d.items() if k not in grouped}
        for family in families:
            present=[k for k in family if k in d]
            if present:
                key=max(present,key=lambda k:d[k][0])
                effective[key]=d[key]
        # An isolated two-link relay may be an ordinary intermediary payment.
        # In the absence of another independent signal, cap below high priority.
        pts=sum(v[0] for v in effective.values())
        if set(effective)=={"transit","unusual_amount"}:
            pts=min(69,pts)
        score=min(100,pts)
        ordered=sorted(effective.items(),key=lambda kv:(-kv[1][0],kv[0]))
        record={k:v for k,v in r.items() if k!="dt"}
        record.update(risk_score=score,risk_level=level(score),reasons=[v[1] for _,v in ordered[:3]] or ["Выраженных признаков риска не обнаружено"],features=list(d),score_components={k:v[0] for k,v in ordered})
        result.append(record)
    by_ac=defaultdict(list)
    for r in result:
        for a in {r["sender_account"],r["receiver_account"]}: by_ac[a].append(r)
    scores=[]
    for a in accounts:
        records=sorted(by_ac[a],key=lambda r:-r["risk_score"])
        score=records[0]["risk_score"]
        reasons=list(dict.fromkeys(reason for r in records[:3] for reason in r["reasons"]))[:3]
        scores.append(dict(account=a,risk_score=score,risk_level=level(score),reasons=reasons,transactions=len(records)))
    result.sort(key=lambda r:(-r["risk_score"],r["transaction_id"]))
    scores.sort(key=lambda a:(-a["risk_score"],a["account"]))
    return dict(summary=dict(transactions=len(rows),accounts=len(accounts),total_amount=sum(r["amount"] for r in rows),high=sum(r["risk_score"]>=70 for r in result),medium=sum(40<=r["risk_score"]<70 for r in result)),transactions=result,accounts=scores,paths=paths)

def export_results(report):
    out=io.StringIO()
    w=csv.writer(out,lineterminator="\n")
    w.writerow(["transaction_id","risk_score"])
    for r in sorted(report["transactions"],key=lambda x:x["transaction_id"]): w.writerow([r["transaction_id"],r["risk_score"]])
    return out.getvalue()

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description="Analyze synthetic TRACE Lite CSV")
    parser.add_argument("input",nargs="?",default="transactions.csv")
    parser.add_argument("--output",default="results.csv")
    args=parser.parse_args()
    report=analyze(load_csv(Path(args.input).read_text(encoding="utf-8-sig")))
    Path(args.output).write_text(export_results(report),encoding="utf-8")
    print(json.dumps(report["summary"],ensure_ascii=False))
    for p in report["paths"][:10]: print(p["kind"]," -> ".join(p["accounts"])," ".join(p["transactions"]))

