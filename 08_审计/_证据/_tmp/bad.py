import csv,io
rows=[r for r in csv.DictReader(io.open(r"06_results\raw_armA_60.csv",encoding="utf-8-sig")) if str(r["is_correct"]) not in ("1","True","true")]
for r in rows: print(r["题号"],"| expect",r["expect_ans"],"| got",r["extracted_answer"],"| out_tokens",r["completion_tokens"])
