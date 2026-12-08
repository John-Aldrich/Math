import csv,io
bank={r["题号"]:r for r in csv.DictReader(io.open(r"04_templates\题库_候选60题.csv",encoding="utf-8-sig"))}
for q in ["P008","P019","P040","P022","P033","P046"]:
    r=bank[q]
    print("\n=="+q+" len=%d ans=%s n_steps=%s"%(len(r["题目文本"]),r["answer_only"],r["n_steps"]))
    print(r["题目文本"])
