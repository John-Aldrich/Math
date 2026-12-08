import csv,io
for p in [r"04_templates\A臂_选题表_30题.csv", r"04_templates\A臂_A0A1_30题.csv"]:
    r=list(csv.reader(io.open(p,encoding="utf-8-sig")))
    print(p,"\n",r[0])
