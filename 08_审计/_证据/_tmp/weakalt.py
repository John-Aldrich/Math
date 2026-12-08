import csv,io
sel=list(csv.DictReader(io.open(r"04_templates\A臂_选题表_30题.csv",encoding="utf-8-sig")))
bank={r["题号"]:r for r in csv.DictReader(io.open(r"04_templates\题库_候选60题.csv",encoding="utf-8-sig"))}
a1={r["题号"]:r for r in csv.DictReader(io.open(r"04_templates\A臂_A0A1_30题.csv",encoding="utf-8-sig")) if r["版本"]=="A1"}
for r in sel:
    if a1[r["题号"]]["改写强度"]=="弱":
        alt=r["备选"]; acc=bank[alt]["q_chars"] if alt else ""
        print(r["题号"],"D%s B%s"%(r["人工D"],r["人工B"]),"comp",r["压缩指数"],"| alt",alt,"comp?", (round(len(__import__('re').findall(r'\d+',bank[alt]['题目文本']))/max(1,len([s for s in bank[alt]['题目文本'].replace('！','。').replace('？','。').split('。') if s.strip()])),2) if alt else ""), "|", alt and bank[alt]["题目文本"][:40])
