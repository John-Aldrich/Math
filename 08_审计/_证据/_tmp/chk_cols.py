import io,csv
for p in [r"04_templates\题库_候选60题.csv", r"07_rdag\D_B复核表_60题_已填.csv"]:
    raw=io.open(p,'rb').read()
    for enc in ('utf-8-sig','gbk'):
        try:
            txt=raw.decode(enc); break
        except: txt=None
    rows=list(csv.DictReader(io.StringIO(txt)))
    print(p, enc, len(rows), list(rows[0].keys())[:12])
