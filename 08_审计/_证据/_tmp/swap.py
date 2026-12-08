import csv,io,re
bank={r["题号"]:r for r in csv.DictReader(io.open(r"04_templates\题库_候选60题.csv",encoding="utf-8-sig"))}
rev={r["题号"]:r for r in csv.DictReader(io.open(r"07_rdag\D_B复核表_60题_已填.csv",encoding="utf-8-sig"))}
selp=r"04_templates\A臂_选题表_30题.csv"; aap=r"04_templates\A臂_A0A1_30题.csv"
def comp(t):
    s=[x for x in re.split(r"[。！？；]",t) if x.strip()]
    return round(len(re.findall(r"\d+(?:\.\d+)?",t))/max(1,len(s)),2)
NEW={
 "P008":("换入：骆驼/单峰驼，两个总量分别给出，可把「头数」与「驼峰数」拆成两句","强"),
 "P019":("换入：Elvis 前后半程，可把「每月/前半/后半」拆成三句","强"),
 "P040":("换入：鸡的两种产蛋量，可把红/白两句拆开","强"),
 "P022":("换入：三人卡片，可把「总共/多12/3倍」拆成三句","中"),
}
rows=list(csv.DictReader(io.open(selp,encoding="utf-8-sig"))); hdr=list(rows[0].keys())
drop={"P007","P015","P018","P044"}
out=[]
for r in rows:
    if r["题号"] in drop: continue
    out.append(r)
for q in NEW:
    t=bank[q]["题目文本"]; rv=rev[q]
    out.append({"题号":q,"类型":"数量","人工D":int(float(rv["人工深度D"])),"人工B":int(float(rv["人工宽度B"])),
        "N":bank[q]["n_steps"],"字符数":len(t),"句数":len([x for x in re.split(r"[。！？；]",t) if x.strip()]),
        "数字个数":len(re.findall(r"\d+(?:\.\d+)?",t)),"压缩指数":comp(t),"长句多关系":"是","入选":"是",
        "理由":NEW[q][0],"备选":"","备注":"2026-12-07 弱题替换"})
out.sort(key=lambda r:r["题号"])
with io.open(selp,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.DictWriter(f,hdr); w.writeheader(); w.writerows(out)
print("选题表 30 ->", len(out), [r["题号"] for r in out if r["题号"] in NEW])

# A1 for new
A1={
"P008":"一个群体由骆驼和单峰驼组成。这个群体里一共有180个头。一共有304个驼峰。如果骆驼每只有两个驼峰，单峰驼每只有一个驼峰，那么有多少只单峰驼？",
"P019":"Elvis每月的储蓄目标是1125美元。在四月份，他想这样安排储蓄：月份的前半部分，他每天存一个固定的金额；月份的后半部分，他每天存的金额是前半部分的两倍。他在月份的后半部分每天需要储蓄多少钱？",
"P040":"Jerry有一群鸡。红色的鸡每天产3个蛋。白色的鸡每天产5个蛋。Jerry每天收集42个蛋。如果他的白色鸡比红色鸡多两只，那么他有多少只红色鸡？",
"P022":"贝卡、斯门德里克和PJ收集了魔法卡片。这些魔法卡片总共有341张。贝卡比斯门德里克多12张。斯门德里克的卡片数量是PJ的3倍。贝卡有多少张卡片？",
}
aa=list(csv.DictReader(io.open(aap,encoding="utf-8-sig"))); hdr2=list(aa[0].keys())
aa=[r for r in aa if r["题号"] not in drop]
for q in NEW:
    t=bank[q]["题目文本"]; a1=A1[q]
    aa.append({"题号":q,"版本":"A0","prompt_text":t,"chars":len(t),"改写强度":"-","规则":"原题逐字","答案":bank[q]["answer_only"]})
    aa.append({"题号":q,"版本":"A1","prompt_text":a1,"chars":len(a1),"改写强度":NEW[q][1],"规则":"R1一句一关系/R2显式连接/R3指代消解/R4数字归一","答案":bank[q]["answer_only"]})
aa.sort(key=lambda r:(r["题号"],r["版本"]))
with io.open(aap,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.DictWriter(f,hdr2); w.writeheader(); w.writerows(aa)
print("A0A1 行数", len(aa))
