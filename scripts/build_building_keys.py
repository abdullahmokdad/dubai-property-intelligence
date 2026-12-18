"""Recreate the DLD building-name crosswalk from the original CSV exports.

Run from the project root: python -m scripts.build_building_keys path/to/first.csv path/to/second.csv
This replaces the *derived* location DB; the original market warehouse remains read-only.
"""
import argparse
from pathlib import Path
import duckdb
from app.config import DB, WAREHOUSE

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('csv',nargs='+')
    parser.add_argument('--output',default=str(WAREHOUSE/'building_links.duckdb'))
    args=parser.parse_args()
    paths=[str(Path(p).resolve()) for p in args.csv]
    out=Path(args.output)
    tmp=out.with_suffix('.rebuild.duckdb')
    if tmp.exists(): raise RuntimeError('Remove the previous incomplete rebuild before retrying')
    with duckdb.connect(str(tmp)) as c:
        p=str(DB.resolve()).replace("'","''")
        c.execute(f"ATTACH '{p}' AS market (READ_ONLY)")
        c.execute("""CREATE TEMP TABLE raw_locations AS SELECT DISTINCT
          trim(r.transaction_id) AS transaction_id, trim(r.area_id) AS area_id,
          nullif(trim(r.area_name_en),'') AS area, nullif(trim(r.area_name_ar),'') AS area_ar,
          nullif(trim(r.building_name_en),'') AS building_name,
          nullif(trim(r.building_name_ar),'') AS building_name_ar,
          nullif(trim(r.project_name_en),'') AS project,
          nullif(trim(r.project_number),'') AS project_number
          FROM read_csv(?,header=true,all_varchar=true,ignore_errors=false) r
          JOIN market.fact_transactions f ON trim(r.transaction_id)=f.transaction_id
          WHERE nullif(trim(r.building_name_en),'') IS NOT NULL""",[paths])
        c.execute("""CREATE TEMP TABLE loc AS SELECT * FROM raw_locations
          QUALIFY count(*) OVER (PARTITION BY transaction_id)=1""")
        c.execute("""CREATE TABLE building_keys AS SELECT row_number() OVER (ORDER BY area_id,lower(building_name)) AS building_key,
          area_id, mode(area) AS area, mode(area_ar) AS area_ar,
          mode(building_name) AS building_name, mode(building_name_ar) AS building_name_ar,
          mode(project) AS project, mode(project_number) AS project_number, count(*) AS records
          FROM loc GROUP BY area_id,lower(building_name)""")
        c.execute("""CREATE TABLE transaction_locations AS SELECT l.transaction_id,k.building_key
          FROM loc l JOIN building_keys k ON l.area_id IS NOT DISTINCT FROM k.area_id
          AND lower(l.building_name)=lower(k.building_name)""")
        c.execute('CREATE UNIQUE INDEX loc_id ON transaction_locations(transaction_id)')
        print(c.execute('SELECT count(*),sum(records) FROM building_keys').fetchone())
    tmp.replace(out)
if __name__=='__main__':main()
