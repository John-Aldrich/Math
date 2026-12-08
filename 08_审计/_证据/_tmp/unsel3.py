import csv,io,re
bank={r["题号"]:r for r in csv.DictReader(io.open(r"04_templates\题库_候选60题.csv",encoding="utf-8-sig"))}
rev={r["题号"]:r for r in csv.DictReader(io.open(r"07_rdag\D_B复核表_60题_已填.csv",encoding="utf-8-sig"))}
sel={r["题号"] for r in csv.DictReader(io.open(r"04_templates\A臂_选题表_30题.csv",encoding="utf-8-sig"))}
def comp(t):
    s=[x for x in re.split(r"[。！？；]",t) if x.strip()]
    return round(len(re.findall(r"\d+(?:\.\d+)?",t))/max(1,len(s)),2)
for q in sorted(rev):
    if q in sel or q=="P056": continue
    D=int(float(rev[q]["人工深度D"])); B=int(float(rev[q]["人工宽度B"]))
    print(q,"(D%d,B%d)"%(D,B),"comp",comp(bank[q]["题目文本"]),"|",bank[q]["题目文本"][:60])
