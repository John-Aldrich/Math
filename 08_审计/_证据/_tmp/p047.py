import csv,io
for p in [r"06_results\raw_real60.csv"]:
    for r in csv.DictReader(io.open(p,encoding="utf-8-sig")):
        if r["题号"]=="P047": print(r["rep"], r["completion_tokens"], r["is_correct"], r["extracted_answer"], "|", r["expect_ans"])
