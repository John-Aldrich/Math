import csv,io
bank={r["题号"]:r for r in csv.DictReader(io.open(r"04_templates\题库_候选60题.csv",encoding="utf-8-sig"))}
for q in ["P019","P021","P033","P024","P040"]:
    print("###",q,"ans",bank[q]["answer_only"],"|",bank[q]["题目文本"])
