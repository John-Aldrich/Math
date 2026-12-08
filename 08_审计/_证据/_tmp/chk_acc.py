import csv,io
r=list(csv.DictReader(io.open(r"06_results\raw_padded.csv",encoding="utf-8")))
print("rows",len(r),"correct",sum(1 for x in r if x.get("is_correct","").lower()=="true"))
print("finish",set(x["finish_reason"] for x in r))
