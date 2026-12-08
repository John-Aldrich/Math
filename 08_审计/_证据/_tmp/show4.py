import csv,io
bank={r["题号"]:r for r in csv.DictReader(io.open(r"04_templates\题库_候选60题.csv",encoding="utf-8-sig"))}
for q in ["P034","P044","P053","P035"]:
    r=bank[q]; print("\n=="+q,"ans",r["answer_only"],"n_steps",r["n_steps"]); print(r["题目文本"])
