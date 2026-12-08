import os,sys,importlib.util,csv,io
sys.path.insert(0,r"D:\Research\05_code")
import make_armA_rewrite as m
m.OUT=r"D:\Research\04_templates\A臂_A0A1_30题_v2.csv"
m.main()
import check_armA as c
c.IN=m.OUT; c.OUT=r"D:\Research\06_results\_armA_等价性审核_v2.csv"
c.main()
# diff
def load(p):
    return {(r["题号"],r["版本"]):r["prompt_text"] for r in csv.DictReader(io.open(p,encoding="utf-8-sig"))}
a=load(r"D:\Research\04_templates\A臂_A0A1_30题.csv"); b=load(m.OUT)
for k in sorted(b):
    if a.get(k)!=b[k]: print("CHANGED",k)
