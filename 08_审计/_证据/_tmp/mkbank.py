import csv,io
rows=list(csv.DictReader(io.open(r"04_templates\A臂_A0A1_30题.csv",encoding="utf-8-sig")))
out=[]
for r in rows:
    out.append({"题号":r["题号"]+"_"+r["版本"],"版本":r["版本"],"题目文本":r["prompt_text"],
                "answer_only":r["答案"],"chars":r["chars"]})
with io.open(r"04_templates\题库_A臂_30题_AB.csv","w",encoding="utf-8-sig",newline="") as f:
    w=csv.DictWriter(f,list(out[0].keys())); w.writeheader(); w.writerows(out)
print("bank rows",len(out),"| lens A0-A1 均值差",round(sum(float(r["chars"]) for r in rows if r["版本"]=="A1")/30 - sum(float(r["chars"]) for r in rows if r["版本"]=="A0")/30,1))
