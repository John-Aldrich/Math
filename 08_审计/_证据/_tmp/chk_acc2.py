import csv,io,collections
r=list(csv.DictReader(io.open(r"06_results\raw_padded.csv",encoding="utf-8")))
c=collections.Counter(x.get("is_correct") for x in r)
print(c)
