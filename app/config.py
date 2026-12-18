from pathlib import Path
import os
ROOT = Path(__file__).resolve().parents[1]
WAREHOUSE = Path(os.environ.get("WAREHOUSE_DIR", ROOT / "data" / "warehouse"))
DB = WAREHOUSE / "market.duckdb"
RAW = ROOT / "data" / "raw"
STATIC = ROOT / "static"
