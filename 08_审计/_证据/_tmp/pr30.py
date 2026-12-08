import csv,io
sel=[r["题号"] for r in csv.DictReader(io.open(r"04_templates\A臂_选题表_30题.csv",encoding="utf-8-sig"))]
bank={r["题号"]:r for r in csv.DictReader(io.open(r"04_templates\题库_候选60题.csv",encoding="utf-8-sig"))}
for q in sel:
    r=bank[q]; print("###",q,"ans=",r["answer_only"],"|",r["题目文本"])
