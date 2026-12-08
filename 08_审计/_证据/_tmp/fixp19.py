import csv,io
p=r"04_templates\A臂_A0A1_30题.csv"
rows=list(csv.DictReader(io.open(p,encoding="utf-8-sig"))); hdr=list(rows[0].keys())
new="Elvis每月的储蓄目标是1125美元。在四月份，他打算每天存钱，但下半月的日存款额是上半月的两倍。他在月份的后半部分每天需要储蓄多少钱？"
for r in rows:
    if r["题号"]=="P019" and r["版本"]=="A1":
        r["prompt_text"]=new; r["chars"]=len(new)
with io.open(p,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.DictWriter(f,hdr); w.writeheader(); w.writerows(rows)
# rebuild bank + drop bad row from raw
rows=list(csv.DictReader(io.open(p,encoding="utf-8-sig")))
out=[{"题号":r["题号"]+"_"+r["版本"],"版本":r["版本"],"题目文本":r["prompt_text"],"answer_only":r["答案"],"chars":r["chars"]} for r in rows]
with io.open(r"04_templates\题库_A臂_30题_AB.csv","w",encoding="utf-8-sig",newline="") as f:
    w=csv.DictWriter(f,list(out[0].keys())); w.writeheader(); w.writerows(out)
raw=r"06_results\raw_armA_60.csv"
keep=[r for r in csv.DictReader(io.open(raw,encoding="utf-8-sig")) if r["题号"]!="P019_A1"]
with io.open(raw,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.DictWriter(f,list(keep[0].keys())); w.writeheader(); w.writerows(keep)
print("bank rebuilt; raw now",len(keep),"rows")
