import csv,io
p=r"04_templates\A臂_A0A1_30题.csv"
rows=list(csv.DictReader(io.open(p,encoding="utf-8-sig"))); hdr=list(rows[0].keys())
fix={
 "P008":"一个群体由骆驼和单峰驼组成。这个群体里有180个头。有304个驼峰。如果骆驼每只有两个驼峰，单峰驼每只有一个驼峰，那么有多少只单峰驼？",
 "P019":"Elvis每月的储蓄目标是1125美元。在四月份，他打算把上半月每天存的金额定为下半月的两倍。他在月份的后半部分每天需要储蓄多少钱？",
}
n=0
for r in rows:
    if r["版本"]=="A1" and r["题号"] in fix:
        r["prompt_text"]=fix[r["题号"]]; r["chars"]=len(fix[r["题号"]]); n+=1
with io.open(p,"w",encoding="utf-8-sig",newline="") as f:
    w=csv.DictWriter(f,hdr); w.writeheader(); w.writerows(rows)
print("fixed",n)
