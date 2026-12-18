"""Loss-aware ingestion of the two original DLD transaction CSV parts."""
import argparse, csv, hashlib, json, re, zipfile, tempfile, shutil, os
from datetime import datetime, timezone
from pathlib import Path
import duckdb
from .config import WAREHOUSE, RAW

ALIASES = {
    "transaction_id": ("transaction_id", "transaction_number", "transaction_no", "transaction number"),
    "date": ("instance_date", "transaction_date", "transaction date", "registration_date"),
    "group_name": ("trans_group_en", "transaction_group_en", "transaction_type", "transaction type", "trans_group"),
    "procedure": ("procedure_name_en", "transaction_sub_type", "transaction sub type", "procedure_name"),
    "registration": ("reg_type_en", "registration_type", "registration type", "reg_type"),
    "area_id": ("area_id", "community_id", "area_code"),
    "area": ("area_name_en", "area_en", "area", "community_name_en"),
    "area_ar": ("area_name_ar", "area_ar"),
    "property_type": ("property_type_en", "property_type", "property type"),
    "subtype": ("property_sub_type_en", "property_sub_type", "property sub type"),
    "usage": ("property_usage_en", "usage", "property_usage"),
    "project": ("project_name_en", "project", "project_name"),
    "master_project": ("master_project_en", "master_project", "master project"),
    "rooms": ("rooms_en", "rooms", "room(s)", "number_of_rooms"),
    "amount": ("actual_worth", "amount", "transaction_amount", "transaction_value"),
    "size": ("procedure_area", "transaction_size", "transaction size (sq.m)", "transaction_size_sq_m", "property_size", "property size (sq.m)"),
    "size_property": ("actual_area", "property_size", "property size (sq.m)"),
    "metro": ("nearest_metro_en", "nearest_metro", "nearest metro"),
    "mall": ("nearest_mall_en", "nearest_mall", "nearest mall"),
    "parking": ("has_parking", "parking"),
}
def normalize(s): return re.sub(r"[^a-z0-9]+","_",s.strip().lower()).strip("_")
def q(s): return '"' + s.replace('"','""') + '"'
def lit(s): return "'" + str(s).replace("'","''") + "'"
def sha(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""): h.update(chunk)
    return h.hexdigest()
def header(path):
    with open(path,encoding="utf-8-sig",newline="") as f: return next(csv.reader(f))
def read_paths(paths, temp):
    output=[]
    for p in paths:
        p=Path(p)
        if p.suffix.lower()==".zip":
            with zipfile.ZipFile(p) as z:
                for i,member in enumerate(z.infolist()):
                    if member.is_dir() or not member.filename.lower().endswith(".csv"): continue
                    dest=Path(temp)/f"{len(output):03d}_{Path(member.filename).name}"
                    with z.open(member) as src,open(dest,"wb") as dst: shutil.copyfileobj(src,dst,1024*1024)
                    output.append(dest)
        elif p.suffix.lower()==".csv": output.append(p)
        else: raise ValueError(f"Unsupported input: {p}")
    if not output: raise ValueError("No CSV files found")
    return output

def ingest(paths, warehouse=WAREHOUSE, *, source_label="Dubai Land Department / Data Dubai"):
    warehouse=Path(warehouse); warehouse.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        files=read_paths(paths,td)
        h0=header(files[0]); hdr={normalize(x):x for x in h0}
        if len(hdr)!=len(h0): raise ValueError("Ambiguous normalized column headers")
        for f in files[1:]:
            if header(f)!=h0: raise ValueError(f"Header/schema differs in {f.name}. Aborting instead of corrupting merge.")
        chosen={k:next((hdr[normalize(a)] for a in aliases if normalize(a) in hdr),None) for k,aliases in ALIASES.items()}
        required=["transaction_id","date","amount","area","property_type","size"]
        missing=[x for x in required if not chosen[x]]
        if missing or not(chosen["group_name"] or chosen["procedure"]): raise ValueError(f"Missing essential DLD fields: {missing}; sale classification must be available")
        def s(k): return f"NULLIF(TRIM({q(chosen[k])}),'')" if chosen[k] else "NULL::VARCHAR"
        def num(k): return f"TRY_CAST(REPLACE({s(k)},',','') AS DOUBLE)"
        date=f"COALESCE(TRY_STRPTIME({s('date')},['%d-%m-%Y','%d/%m/%Y','%Y-%m-%d','%Y-%m-%d %H:%M:%S','%Y-%m-%dT%H:%M:%S','%d/%m/%Y %H:%M:%S','%d-%m-%Y %H:%M:%S'])::DATE, TRY_CAST({s('date')} AS DATE))"
        tmp=warehouse/"market.build.duckdb"
        tmp.unlink(missing_ok=True)
        con=duckdb.connect(str(tmp))
        try:
            con.execute("SET memory_limit='3GB'")
            con.execute("SET threads=4")
            paths_sql="["+",".join(lit(str(p.resolve())) for p in files)+"]"
            raw=f"read_csv({paths_sql},header=true,all_varchar=true,union_by_name=false,filename=true,ignore_errors=false)"
            strings=[k for k in ALIASES if k not in ["date","amount","size","size_property"]]
            projection=", ".join(f"{s(k)} AS {q(k)}" for k in strings)
            con.execute(f"""CREATE TABLE stage AS SELECT {projection}, {date} AS transaction_date,
            {num('amount')} AS amount_aed, {num('size')} AS size_sqm,
            {num('size_property')} AS property_sqm, filename AS source_file FROM {raw}""")
            counts=con.execute("SELECT source_file,count(*) FROM stage GROUP BY 1 ORDER BY 1").fetchall()
            raw_count=con.execute("SELECT count(*) FROM stage").fetchone()[0]
            qual=con.execute("""SELECT count(*) FILTER (WHERE transaction_date IS NULL),
                count(*) FILTER (WHERE amount_aed IS NULL OR NOT isfinite(amount_aed) OR amount_aed<=0),
                count(*) FILTER (WHERE size_sqm IS NULL OR NOT isfinite(size_sqm) OR size_sqm<=0),
                count(*) FILTER (WHERE area IS NULL), count(*) FILTER (WHERE transaction_id IS NULL)
                FROM stage""").fetchone()
            # Keep only exact duplicate versions of an ID once; conflicting versions are quarantined.
            cols=[r[1] for r in con.execute("PRAGMA table_info('stage')").fetchall() if r[1]!="source_file"]
            colsql=','.join(q(c) for c in cols)
            con.execute(f"CREATE TABLE distinct_stage AS SELECT DISTINCT {colsql} FROM stage")
            distinct_count=con.execute("SELECT count(*) FROM distinct_stage").fetchone()[0]
            con.execute("""CREATE TABLE conflicts AS SELECT transaction_id,count(*) AS versions FROM distinct_stage
                WHERE transaction_id IS NOT NULL GROUP BY 1 HAVING count(*)>1""")
            conflicts=con.execute("SELECT count(*),coalesce(sum(versions),0) FROM conflicts").fetchone()
            con.execute("""CREATE TABLE fact_transactions AS SELECT d.*,
            CASE WHEN lower(trim(group_name)) IN ('sales','sale') THEN 'Sale'
                 WHEN lower(coalesce(group_name,'')) LIKE '%mortgage%' THEN 'Mortgage'
                 WHEN lower(coalesce(group_name,'')) IN ('gift','gifts','grant','grants') THEN 'Gift / Grant'
                 WHEN group_name IS NULL AND regexp_matches(lower(coalesce(procedure,'')),'^(sell|delayed sell|sale)(\\b| )') THEN 'Sale'
                 ELSE 'Other' END AS transaction_class,
            CASE WHEN amount_aed>0 AND size_sqm>0 AND isfinite(amount_aed) AND isfinite(size_sqm)
                 THEN amount_aed/size_sqm ELSE NULL END AS price_sqm
            FROM distinct_stage d WHERE transaction_id IS NOT NULL
            AND NOT EXISTS (SELECT 1 FROM conflicts c WHERE c.transaction_id=d.transaction_id)
            AND transaction_date IS NOT NULL AND amount_aed>0 AND isfinite(amount_aed)""")
            # Dimensions are views over stable natural keys, preserving source labels.
            con.execute("CREATE VIEW dim_area AS SELECT DISTINCT area_id,area,area_ar FROM fact_transactions WHERE area IS NOT NULL")
            con.execute("CREATE VIEW dim_property AS SELECT DISTINCT property_type,subtype,usage FROM fact_transactions")
            con.execute("CREATE VIEW dim_date AS SELECT DISTINCT transaction_date,year(transaction_date) AS year,month(transaction_date) AS month FROM fact_transactions")
            con.execute("CREATE VIEW sales AS SELECT * FROM fact_transactions WHERE transaction_class='Sale'")
            con.execute("""CREATE TABLE monthly_area_mart AS SELECT date_trunc('month',transaction_date)::DATE AS month,area,property_type,
            count(*) AS transactions,sum(amount_aed) AS value_aed,median(amount_aed) AS median_price,
            median(price_sqm) AS median_sqm FROM sales GROUP BY ALL""")
            n,sales,lo,hi=con.execute("SELECT count(*),count(*) FILTER(WHERE transaction_class='Sale'),min(transaction_date),max(transaction_date) FROM fact_transactions").fetchone()
            if not n or not sales: raise ValueError("No valid sales after classification; inspect transaction groups before publishing.")
            audit={"source":source_label,"built_utc":datetime.now(timezone.utc).isoformat(),"input_files":[{"name":p.name,"bytes":p.stat().st_size,"sha256":sha(p),"rows":dict(counts).get(str(p.resolve()),0)} for p in files],
                "source_columns":h0,"mapping":chosen,"raw_rows":raw_count,"exact_duplicates":raw_count-distinct_count,"conflicting_ids":conflicts[0],"conflicting_rows":conflicts[1],
                "invalid_date":qual[0],"invalid_amount":qual[1],"invalid_size":qual[2],"missing_area":qual[3],"missing_id":qual[4],"valid_transactions":n,"sales":sales,
                "excluded_after_dedup":distinct_count-n,"date_min":str(lo),"date_max":str(hi),"groups":[dict(zip(["source_group","class","rows"],r)) for r in con.execute("SELECT group_name,transaction_class,count(*) FROM fact_transactions GROUP BY ALL ORDER BY 3 DESC").fetchall()]}
            audit["date_anomalies_before_1960"]=con.execute("SELECT count(*) FROM fact_transactions WHERE transaction_date<DATE '1960-01-01'").fetchone()[0]
            audit["analysis_default_start"]="2022-01-01"
            audit["sale_size_lt_10_or_gt_100000"]=con.execute("SELECT count(*) FROM sales WHERE size_sqm<10 OR size_sqm>100000").fetchone()[0]
            audit["sale_amount_under_1000"]=con.execute("SELECT count(*) FROM sales WHERE amount_aed<1000").fetchone()[0]
            # Archive normalized fact and QA; original CSVs stay unmodified.
            con.execute(f"COPY fact_transactions TO {lit(warehouse/'transactions.parquet')} (FORMAT PARQUET, COMPRESSION ZSTD)")
            con.execute(f"COPY conflicts TO {lit(warehouse/'conflicts.parquet')} (FORMAT PARQUET, COMPRESSION ZSTD)")
            con.execute("DROP TABLE stage; DROP TABLE distinct_stage; CHECKPOINT")
        finally: con.close()
        os.replace(tmp,warehouse/"market.duckdb")
        (warehouse/"audit.json").write_text(json.dumps(audit,indent=2,ensure_ascii=False),encoding="utf-8")
        return audit

def main():
    p=argparse.ArgumentParser();p.add_argument("files",nargs="*");p.add_argument("--warehouse",type=Path,default=WAREHOUSE)
    args=p.parse_args(); files=args.files or sorted(RAW.glob("*.csv"))+sorted(RAW.glob("*.zip"))
    print(json.dumps(ingest(files,args.warehouse),indent=2,ensure_ascii=False))
if __name__=="__main__":main()
