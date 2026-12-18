"""Read-only analytics API. All user input is bound, not interpolated into SQL."""
from datetime import date, timedelta
from pathlib import Path
import csv, io, json, re, math, os, ipaddress
from contextlib import contextmanager
import duckdb
from fastapi import FastAPI, HTTPException, Depends, Query, Request
from fastapi.responses import FileResponse, StreamingResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from .config import DB, WAREHOUSE, STATIC, ROOT

app=FastAPI(title="Dubai Property Intelligence",version="1.0")
app.mount("/static",StaticFiles(directory=STATIC),name="static")

@app.get("/")
def index(): return FileResponse(STATIC/"index.html")

def jsonfile(name,default=None):
    f=WAREHOUSE/name
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else default

@contextmanager
def connection():
    if not DB.exists(): raise HTTPException(503,"Warehouse not built. Run the ingestion pipeline.")
    with duckdb.connect(str(DB),read_only=True) as con:
        con.execute("SET threads=4")
        yield con

def rows(con,sql,args=()):
    result=con.execute(sql,args)
    cols=[x[0] for x in result.description]
    return [dict(zip(cols,r)) for r in result.fetchall()]

def conditions(start:date|None=None,end:date|None=None,area:str="",property_type:str="",registration:str="",kind:str="Sale",search:str=""):
    if start and end and start>end: raise HTTPException(422,"Start date must not exceed end date")
    clauses=["transaction_date >= DATE '1960-01-01'"]; vals=[]
    for col,op,val in [("transaction_date",">=",start),("transaction_date","<=",end),("area","=",area),("property_type","=",property_type),("registration","=",registration),("transaction_class","=",kind if kind!="All" else "")]:
        if val: clauses.append(f"{col} {op} ?"); vals.append(val)
    if search:
        clauses.append("(contains(lower(coalesce(area,'')),lower(?)) OR contains(lower(coalesce(project,'')),lower(?)) OR contains(transaction_id,?))");vals.extend([search]*3)
    return (" WHERE "+" AND ".join(clauses) if clauses else ""), vals

METRICS="count(*) AS transactions,coalesce(sum(amount_aed),0) AS value_aed,median(amount_aed) AS median_price,median(price_sqm) AS median_sqm,count(price_sqm) AS priced_records"
TABLE="fact_transactions"

@app.get("/api/status")
def status():
    audit=jsonfile("audit.json")
    return {"ready":DB.exists() and bool(audit),"audit":audit,"model":bool(jsonfile("model_metrics.json")),"forecast":bool(jsonfile("forecast.json"))}

@app.get("/api/filters")
def filters():
    with connection() as c:
        out={}
        for col in ("area","property_type","registration","rooms","subtype","transaction_class"):
            out[col]=[r[0] for r in c.execute(f"SELECT DISTINCT {col} FROM {TABLE} WHERE {col} IS NOT NULL ORDER BY 1").fetchall()]
        lo,hi=c.execute(f"SELECT min(transaction_date),max(transaction_date) FROM {TABLE} WHERE transaction_date>=DATE '1960-01-01'").fetchone()
    return {**out,"min_date":lo,"max_date":hi}

@app.get("/api/overview")
def overview(f=Depends(conditions)):
    w,p=f
    with connection() as c:
        metrics=rows(c,f"SELECT {METRICS},count(DISTINCT area) AS areas FROM {TABLE}{w}",p)[0]
        monthly=rows(c,f"SELECT date_trunc('month',transaction_date)::DATE AS month,{METRICS} FROM {TABLE}{w} GROUP BY 1 ORDER BY 1",p)
        breakdown={}
        for col in ("area","property_type","registration","transaction_class","rooms"):
            breakdown[col]=rows(c,f"SELECT coalesce({col},'Unknown') AS name,{METRICS} FROM {TABLE}{w} GROUP BY 1 ORDER BY value_aed DESC LIMIT 20",p)
    return {"metrics":metrics,"monthly":monthly,"breakdown":breakdown}

@app.get("/api/story")
def story(start:date|None=None,end:date|None=None,area:str="",property_type:str="",registration:str="",kind:str="Sale"):
    """Aggregations for comparable, filter-aware narrative dashboards.

    The prior window has exactly the same number of calendar days as the selected
    effective window, with the same non-date filters. Actual medians are computed
    over transactions, not averages of monthly medians.
    """
    conditions(start,end,area,property_type,registration,kind)
    with connection() as c:
        lo,hi=c.execute(f"SELECT min(transaction_date),max(transaction_date) FROM {TABLE} WHERE transaction_date>=DATE '1960-01-01'").fetchone()
        a,b=max(start or lo,lo),min(end or hi,hi)
        if a>b:
            return {"metrics":{"transactions":0},"scope":{"start":a,"end":b,"source_min":lo,"source_max":hi}}
        w,p=conditions(a,b,area,property_type,registration,kind)
        metrics=rows(c,f"SELECT {METRICS},count(DISTINCT area) AS areas FROM {TABLE}{w}",p)[0]
        pa,pb=a-(b-a+timedelta(days=1)),a-timedelta(days=1)
        prior=None
        if pa>=lo:
            pw,pp=conditions(pa,pb,area,property_type,registration,kind)
            prior=rows(c,f"SELECT {METRICS} FROM {TABLE}{pw}",pp)[0]
        # Same calendar cutoff year on year, so the partial latest year is never
        # compared to a full prior year. Only offer when both windows lie inside selection.
        ytd=None
        if b.year>lo.year:
            ys=date(b.year,1,1);ps=date(b.year-1,1,1)
            try: pe=b.replace(year=b.year-1)
            except ValueError: pe=b.replace(year=b.year-1,day=28)
            if ps>=a and ps>=lo:
                cw,cp=conditions(ys,b,area,property_type,registration,kind)
                rw,rp=conditions(ps,pe,area,property_type,registration,kind)
                ytd={"current":rows(c,f"SELECT {METRICS} FROM {TABLE}{cw}",cp)[0],
                     "previous":rows(c,f"SELECT {METRICS} FROM {TABLE}{rw}",rp)[0],
                     "start":ys,"end":b,"previous_start":ps,"previous_end":pe}
        monthly=rows(c,f"SELECT date_trunc('month',transaction_date)::DATE AS month,{METRICS} FROM {TABLE}{w} GROUP BY 1 ORDER BY 1",p)
        yearly=rows(c,f"SELECT year(transaction_date) AS year,{METRICS} FROM {TABLE}{w} GROUP BY 1 ORDER BY 1",p)
        breakdown={}
        for col in ("area","property_type","registration","subtype","transaction_class"):
            breakdown[col]=rows(c,f"SELECT coalesce({col},'Unknown') AS name,{METRICS} FROM {TABLE}{w} GROUP BY 1 ORDER BY transactions DESC,name",p)
        registration_yearly=rows(c,f"SELECT year(transaction_date) AS year,coalesce(registration,'Unknown') AS name,count(*) AS transactions FROM {TABLE}{w} GROUP BY 1,2 ORDER BY 1,2",p)
        spec="""CASE WHEN amount_aed IS NULL OR amount_aed<=0 THEN 0
            WHEN amount_aed<250000 THEN 1 WHEN amount_aed<500000 THEN 2
            WHEN amount_aed<1000000 THEN 3 WHEN amount_aed<2000000 THEN 4
            WHEN amount_aed<5000000 THEN 5 WHEN amount_aed<10000000 THEN 6
            ELSE 7 END"""
        binned=rows(c,f"SELECT {spec} AS bin,count(*) AS transactions FROM {TABLE}{w} GROUP BY 1 ORDER BY 1",p)
        labels=["Unavailable / nonpositive","Under 250K","250K–<500K","500K–<1M","1M–<2M","2M–<5M","5M–<10M","10M+"]
        bins=[{"name":n,"transactions":next((r["transactions"] for r in binned if r["bin"]==i),0)} for i,n in enumerate(labels)]
    return {"metrics":metrics,"previous":prior,"scope":{"start":a,"end":b,"source_min":lo,"source_max":hi,"previous_start":pa if prior is not None else None,"previous_end":pb if prior is not None else None,"days":(b-a).days+1,"kind":kind},
            "monthly":monthly,"yearly":yearly,"breakdown":breakdown,"registration_yearly":registration_yearly,"price_bins":bins,"year_to_date":ytd}

@app.get("/api/areas")
def areas(f=Depends(conditions)):
    w,p=f
    with connection() as c:
        return rows(c,f"SELECT area AS name,{METRICS} FROM {TABLE}{w}"+(" AND" if w else " WHERE")+" area IS NOT NULL GROUP BY 1 ORDER BY value_aed DESC",p)

@app.get("/api/transactions")
def transactions(f=Depends(conditions),page:int=Query(1,ge=1),limit:int=Query(30,ge=1,le=100),sort:str="recent"):
    w,p=f
    order={"recent":"transaction_date DESC,transaction_id DESC","oldest":"transaction_date,transaction_id","highest":"amount_aed DESC,transaction_id","lowest":"amount_aed,transaction_id"}.get(sort)
    if not order: raise HTTPException(422,"Invalid sort")
    with connection() as c:
        total=c.execute(f"SELECT count(*) FROM {TABLE}{w}",p).fetchone()[0]
        data=rows(c,f"SELECT transaction_id,transaction_date,area,property_type,subtype,registration,rooms,amount_aed,size_sqm,price_sqm,transaction_class FROM {TABLE}{w} ORDER BY {order} LIMIT ? OFFSET ?",[*p,limit,(page-1)*limit])
    return {"total":total,"page":page,"limit":limit,"rows":data}

@app.get("/api/export")
def export(f=Depends(conditions)):
    w,p=f
    def generate():
        with connection() as c:
            res=c.execute(f"SELECT transaction_id,transaction_date,area,property_type,registration,amount_aed,size_sqm,price_sqm,transaction_class FROM {TABLE}{w} ORDER BY transaction_date DESC LIMIT 100000",p)
            buf=io.StringIO(); writer=csv.writer(buf); writer.writerow([x[0] for x in res.description]);yield buf.getvalue()
            while batch:=res.fetchmany(2500):
                buf.seek(0);buf.truncate(0)
                # Neutralize spreadsheet formula injection from source text.
                writer.writerows([[("'"+v if isinstance(v,str) and v[:1] in "=+-@\t\r" else v) for v in row] for row in batch]);yield buf.getvalue()
    return StreamingResponse(generate(),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=dubai_transactions_max100k.csv"})

def norm(s): return re.sub(r"[^a-z0-9]","",str(s).lower().replace("’",""))
def norm_ar(s):
    s=str(s or "").translate(str.maketrans("أإآىةـ","ااايه "))
    return re.sub(r"[^\u0621-\u064a0-9]","",s)
# Only explicit spelling variants; no fuzzy or centroid guesses.
ALIAS={"dubaimarina":"marsadubai","palmjumeirah":"nakhlatjumeira","jumeirahvillagecircle":"albarshasouthfourth","jvc":"albarshasouthfourth"}
@app.get("/api/map")
def map_data(f=Depends(conditions)):
    geo=json.loads((STATIC/"dubai_communities.geojson").read_text())
    keys={}; arkeys={}
    for feature in geo["features"]:
        props=feature["properties"]
        for k in ("shapeName","CNAME_E"):
            keys[norm(props.get(k,""))]=str(props["COMM_NUM"])
        arkeys[norm_ar(props.get("CNAME_A",""))]=str(props["COMM_NUM"])
    data=areas(f)
    with connection() as c:
        arabic={r[0]:r[1] for r in c.execute("SELECT area,mode(area_ar) FROM fact_transactions WHERE area IS NOT NULL GROUP BY 1").fetchall()}
    matched={};unmatched=[];used=set()
    for r in data:
        n=norm(r["name"]);id=keys.get(n) or keys.get(ALIAS.get(n,"")) or arkeys.get(norm_ar(arabic.get(r["name"])))
        if id and id not in used:
            matched[id]=r;used.add(id)
        else:unmatched.append(r)
    total=sum(r["transactions"] for r in data);m=sum(r["transactions"] for r in matched.values())
    return {"matched":matched,"unmatched":unmatched,"coverage":m/total if total else None,"matched_transactions":m,"total_transactions":total}

@app.get("/api/audit")
def audit():
    return jsonfile("audit.json",{})

@app.get("/api/forecast")
def forecast():
    return jsonfile("forecast.json",{"available":False,"reason":"Run model training with sufficient complete months."})

@app.get("/api/model")
def model():
    return jsonfile("model_metrics.json",{"available":False,"reason":"No trained model yet."})

class PriceRequest(BaseModel):
    area:str=Field(min_length=1,max_length=200)
    property_type:str=Field(min_length=1,max_length=100)
    registration:str=Field(default="Unknown",max_length=100)
    rooms:str=Field(default="Unknown",max_length=100)
    size_sqm:float=Field(gt=0,le=100000)
    transaction_date:date

@app.post("/api/predict")
def predict(req:PriceRequest):
    from .modeling import predict_price
    try: return predict_price(req.model_dump())
    except ValueError as e: raise HTTPException(422,str(e))
    except FileNotFoundError: raise HTTPException(503,"No trained and evaluated model available.")

class AskRequest(BaseModel):
    question:str=Field(min_length=2,max_length=500)
    start:date|None=None
    end:date|None=None
    area:str=""
    property_type:str=""
    registration:str=""
    kind:str="Sale"

@app.post("/api/ask")
def ask(req:AskRequest):
    """Constrained natural-language intent routing. No arbitrary SQL or LLM claims."""
    q=req.question.lower()
    # Recognize explicit years and community names, while never passing arbitrary SQL.
    years=list(dict.fromkeys(int(y) for y in re.findall(r"\b(?:19[6-9]\d|20[0-3]\d)\b",q)))
    start,end=req.start,req.end
    area=req.area
    if not area:
        with connection() as c:
            names=[r[0] for r in c.execute("SELECT DISTINCT area FROM fact_transactions WHERE area IS NOT NULL").fetchall()]
        hits=[x for x in names if len(x)>4 and x.lower() in q]
        if hits: area=max(hits,key=len)
    if len(years)==2 and any(x in q for x in ("compare"," vs ","versus","مقارنة","مقابل")):
        output=[]
        for year in years:
            f=conditions(date(year,1,1),date(year,12,31),area,req.property_type,req.registration,req.kind)
            m=overview(f)["metrics"];output.append({"year":year,**m})
        return {"answer":"Calendar-year comparison for the selected class and area. Latest year may be incomplete; compare periods with similar coverage.","rows":output,"intent":"year comparison","engine":"rule-based SQL analyst"}
    if len(years)==1: start,end=date(years[0],1,1),date(years[0],12,31)
    f=conditions(start,end,area,req.property_type,req.registration,req.kind)
    scope=f"Scope: {start or 'all eligible dates'} to {end or 'latest available'}, {area or 'all communities'}, {req.kind}. "
    # Only answer known intents; use explicit filters and recognized question scope.
    if any(x in q for x in ("top","rank","highest","best","أعلى","اكثر","أكثر")) and any(x in q for x in ("area","community","region","منطقة","مناطق")):
        result=areas(f)
        metric="median_sqm" if any(x in q for x in ("sqm","square","meter","متر")) else ("transactions" if any(x in q for x in ("volume","count","transactions","عدد")) else "value_aed")
        result=[x for x in result if x[metric] is not None and x["transactions"]>=10]
        result=sorted(result,key=lambda x:x[metric],reverse=True)[:10]
        unit="transactions" if metric=="transactions" else ("AED/m²" if metric=="median_sqm" else "AED")
        msg=f"Top communities ranked by {metric.replace('_',' ')} ({unit}), minimum 10 records each. Not a recommendation. " 
        return {"answer":scope+msg,"rows":result,"intent":"community ranking","engine":"rule-based SQL analyst"}
    if any(x in q for x in ("trend","monthly","over time","growth","اتجاه","شهري")):
        d=overview(f)["monthly"]
        return {"answer":scope+f"Monthly series for selected filters: {len(d)} observed months. First and last months may be partial.","rows":d[-36:],"intent":"monthly trend","engine":"rule-based SQL analyst"}
    if any(x in q for x in ("summar","total","median","average","count","sales","price","ملخص","سعر","عدد","إجمالي")):
        d=overview(f)["metrics"]
        med=f'{d["median_price"]:,.0f} AED' if d["median_price"] is not None else "unavailable"
        return {"answer":scope+f'{d["transactions"]:,} records; total recorded value AED {d["value_aed"]:,.0f}; median transaction value {med}. Median is not mean and transaction mix can affect it.',"rows":[d],"intent":"market summary","engine":"rule-based SQL analyst"}
    return {"answer":"I could not map this question to a supported analysis. Try market summary, top areas by transaction count, top areas by AED/m², or monthly trend. Set the date and area in the filters.","rows":[],"intent":"unsupported","engine":"rule-based SQL analyst"}

# Offline city atlas: independent OSM geometry and DLD building crosswalk.
import sqlite3
from fastapi.responses import Response
CITY_DB=WAREHOUSE/"building_links.duckdb"
CITY_TILES=WAREHOUSE/"city_tiles.sqlite"
PHOTO_MODELS=WAREHOUSE/"photo_models.sqlite"

@contextmanager
def city_connection():
    if not CITY_DB.exists():raise HTTPException(503,"Building crosswalk is not installed.")
    with connection() as c:
        path=str(CITY_DB.resolve()).replace("'","''")
        c.execute(f"ATTACH '{path}' AS city (READ_ONLY)")
        yield c

def cesium_token():
    """Read a local-only credential. It is intentionally never served as a static file."""
    t=os.environ.get("CESIUM_ION_TOKEN","").strip()
    if t:return t
    for env in (ROOT/".env",ROOT/"cesium.local.env"):
        if not env.is_file():continue
        try:
            for line in env.read_text(encoding="utf-8-sig").splitlines():
                key,sep,value=line.partition("=")
                if sep and key.strip()=="CESIUM_ION_TOKEN":return value.strip().strip("\"'")
        except OSError:continue
    return ""

def require_local_map_request(request:Request,token_request=False):
    # The app is served on loopback. Host and Origin validation also block DNS
    # rebinding and cross-origin browser requests for the local read-only token.
    try: client_local=ipaddress.ip_address(request.client.host).is_loopback
    except (ValueError,AttributeError):client_local=False
    if not client_local or request.url.hostname not in {"localhost","127.0.0.1","::1"}:
        raise HTTPException(403,"Photorealistic map configuration is local-only.")
    if token_request:
        expected=f"{request.url.scheme}://{request.url.netloc}"
        if request.headers.get("origin")!=expected or request.headers.get("x-dpi-local-map")!="1" or request.headers.get("sec-fetch-site","same-origin")!="same-origin":
            raise HTTPException(403,"The map token is available only to the local app.")

@app.get("/api/city/photo-config")
def photo_config(request:Request):
    require_local_map_request(request)
    return JSONResponse({"configured":bool(cesium_token()),"provider":"Google Photorealistic 3D Tiles via Cesium ion"},
                        headers={"Cache-Control":"no-store"})

@app.post("/api/city/photo-token")
def photo_token(request:Request):
    require_local_map_request(request,True)
    t=cesium_token()
    if not t:raise HTTPException(503,"Local Cesium token is not configured.")
    return JSONResponse({"token":t},headers={"Cache-Control":"no-store, private","Pragma":"no-cache","Referrer-Policy":"no-referrer"})

@app.get("/api/city/audit")
def city_audit():
    a=jsonfile("building_map_audit.json")
    if not a:raise HTTPException(503,"Building atlas not installed.")
    return a

@app.get("/api/city/tiles/{kind}/{z}/{x}/{y}.pbf")
def city_tile(kind:str,z:int,x:int,y:int):
    if kind not in ("context","buildings") or not 0<=z<=22 or not 0<=x<2**z or not 0<=y<2**z:
        raise HTTPException(404,"Invalid tile")
    if not CITY_TILES.exists():raise HTTPException(503,"City geometry is not installed.")
    with sqlite3.connect(CITY_TILES.resolve().as_uri()+"?mode=ro",uri=True) as c:
        r=c.execute("select data from tiles where kind=? and z=? and x=? and y=?",(kind,z,x,y)).fetchone()
    if not r:
        # An empty vector tile is a valid empty protobuf message; no HTTP errors for outside coverage.
        return Response(b"",media_type="application/vnd.mapbox-vector-tile",headers={"Cache-Control":"public, max-age=86400"})
    return Response(r[0],media_type="application/vnd.mapbox-vector-tile",headers={"Content-Encoding":"gzip","Cache-Control":"public, max-age=86400"})

@app.get("/api/city/models/{x}/{y}.json")
def city_models(x:int,y:int):
    """Prebuilt OSM-only geometry; independent of live imagery and token."""
    if not 0<=x<2**14 or not 0<=y<2**14:raise HTTPException(404,"Invalid model tile")
    if not PHOTO_MODELS.exists():raise HTTPException(503,"OSM model overlay is not installed.")
    with sqlite3.connect(PHOTO_MODELS.resolve().as_uri()+"?mode=ro",uri=True) as c:
        r=c.execute("select data from tiles where x=? and y=?",(x,y)).fetchone()
    if not r:return JSONResponse([],headers={"Cache-Control":"public, max-age=86400"})
    return Response(r[0],media_type="application/json",headers={"Content-Encoding":"gzip","Cache-Control":"public, max-age=86400"})

@app.get("/api/city/metrics")
def city_metrics(f=Depends(conditions)):
    w,p=f
    with city_connection() as c:
        total=c.execute(f"SELECT count(*) FROM {TABLE}{w}",p).fetchone()[0]
        named=c.execute(f"""WITH filtered AS (SELECT transaction_id FROM {TABLE}{w})
        SELECT count(*) FROM filtered JOIN city.transaction_locations USING(transaction_id)""",p).fetchone()[0]
        matched=rows(c,f"""WITH filtered AS (SELECT * FROM {TABLE}{w})
        SELECT m.osm_id,mode(b.building_name) AS name,mode(b.area) AS area,
            mode(m.lon) AS lon,mode(m.lat) AS lat,mode(m.height) AS height,
            mode(m.height_source) AS height_source,mode(m.method) AS method,
            {METRICS}
        FROM filtered f JOIN city.transaction_locations t USING(transaction_id)
        JOIN city.building_keys b USING(building_key)
        JOIN city.building_matches m USING(building_key)
        GROUP BY m.osm_id ORDER BY transactions DESC""",p)
    n=sum(r["transactions"] for r in matched)
    return {"buildings":matched,"total_transactions":total,"named_transactions":named,"matched_transactions":n,"coverage":n/total if total else 0,"named_coverage":n/named if named else 0}

@app.get("/api/city/building/{osm_id}")
def city_building(osm_id:str,f=Depends(conditions)):
    if not re.fullmatch(r"[wr]\d+",osm_id):raise HTTPException(422,"Invalid OpenStreetMap ID")
    w,p=f
    with city_connection() as c:
        result=rows(c,f"""WITH filtered AS (SELECT * FROM {TABLE}{w})
        SELECT f.transaction_id,f.transaction_date,f.amount_aed,f.size_sqm,f.price_sqm,f.property_type,f.registration,f.rooms,
            b.building_name,b.project,b.project_number
        FROM filtered f JOIN city.transaction_locations t USING(transaction_id)
        JOIN city.building_keys b USING(building_key)
        JOIN city.building_matches m USING(building_key)
        WHERE m.osm_id=? ORDER BY transaction_date DESC LIMIT 30""",[*p,osm_id])
    return {"osm_id":osm_id,"transactions":result}
