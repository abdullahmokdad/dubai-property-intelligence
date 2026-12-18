"""Time-ordered price regression and seasonal market forecasting."""
from datetime import date
import json
import numpy as np
import pandas as pd
import duckdb
from catboost import CatBoostRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error
from .config import DB, WAREHOUSE
from pathlib import Path

CATS=["area","property_type","registration","rooms"]
FEATS=CATS+["log_size","year","month"]
def features(df):
    x=df.copy()
    for c in CATS: x[c]=x[c].fillna("Unknown").astype(str)
    d=pd.to_datetime(x["transaction_date"])
    x["year"]=d.dt.year; x["month"]=d.dt.month
    x["log_size"]=np.log1p(x["size_sqm"].astype(float))
    return x[FEATS]

def metric(y,p):
    return {"mae":float(mean_absolute_error(y,p)),"rmse":float(np.sqrt(mean_squared_error(y,p))),"median_ape_pct":float(np.median(np.abs(y-p)/np.maximum(y,1))*100)}

def write(name,data,warehouse): (warehouse/name).write_text(json.dumps(data,indent=2),encoding="utf-8")

def train(db=DB,warehouse=WAREHOUSE,max_rows=350000):
    warehouse=Path(warehouse)
    with duckdb.connect(str(db),read_only=True) as c:
        # Eligible model subset: sales of all recorded property types, positive finite target & known area/size.
        # Deterministic sampling from all eligible observations, not based on target.
        query="""SELECT transaction_date,area,property_type,registration,rooms,size_sqm,amount_aed FROM sales
        WHERE transaction_date >= DATE '2007-01-01' AND area IS NOT NULL AND property_type IS NOT NULL AND size_sqm BETWEEN 10 AND 100000
        AND amount_aed>=1000 AND price_sqm IS NOT NULL
        ORDER BY hash(transaction_id),transaction_id LIMIT ?"""
        data=c.execute(query,[max_rows]).df()
        monthlies=c.execute("""SELECT date_trunc('month',transaction_date)::DATE AS month,count(*) AS transactions,
        sum(amount_aed) AS value_aed FROM sales GROUP BY 1 ORDER BY 1""").df()
    if len(data)<500: raise ValueError("Need at least 500 eligible sales to train.")
    data=data.sort_values("transaction_date").reset_index(drop=True)
    dates=pd.to_datetime(data.transaction_date)
    split1=dates.iloc[int(len(data)*.70)];split2=dates.iloc[int(len(data)*.85)]
    a=data[dates<split1].copy(); b=data[(dates>=split1)&(dates<split2)].copy(); test=data[dates>=split2].copy()
    if min(len(a),len(b),len(test))<50:raise ValueError("Insufficient distinct time periods.")
    X=features(a); xv=features(b); xt=features(test);y=a.amount_aed.to_numpy();yv=b.amount_aed.to_numpy();yt=test.amount_aed.to_numpy()
    mdl=CatBoostRegressor(iterations=450,depth=7,learning_rate=.08,loss_function="MAE",random_seed=42,verbose=False,thread_count=4,allow_writing_files=False)
    mdl.fit(X,np.log(y),cat_features=CATS,eval_set=(xv,np.log(yv)),early_stopping_rounds=30)
    pred=np.exp(mdl.predict(xt));vp=np.exp(mdl.predict(xv))
    # Baseline uses only training data; median AED/sqm per area/property type.
    a["unit"]=a.amount_aed/a.size_sqm
    bases=a.groupby(["area","property_type"]).unit.median().to_dict();fallback=float(a.unit.median())
    base=np.array([bases.get((r.area,r.property_type),fallback)*r.size_sqm for r in test.itertuples()])
    model_m=metric(yt,pred);baseline_m=metric(yt,base)
    # Calibration uses validation only. Multiplicative error band is empirical, not guaranteed.
    errors=np.abs(np.log(yv)-np.log(vp));band=float(np.quantile(errors,.90))
    coverage=float(np.mean(np.abs(np.log(yt)-np.log(pred))<=band))
    mdl.save_model(str(warehouse/"price.cbm"))
    data_out={"available":True,"algorithm":"CatBoost log-price regressor","baseline":"Train-only area/type median AED/m² × size",
              "train_rows":len(a),"validation_rows":len(b),"test_rows":len(test),"sample_rows":len(data),"sampling_limit":max_rows,
              "validation_start":str(split1.date()),"test_start":str(split2.date()),"test_end":str(dates.max().date()),
              "model":model_m,"baseline_metrics":baseline_m,"beats_baseline_mae":model_m["mae"]<baseline_m["mae"],
              "log_error_90":band,"test_band_coverage":coverage,
              "areas":sorted(a.area.unique().tolist()),"property_types":sorted(a.property_type.unique().tolist()),
              "size_p01":float(a.size_sqm.quantile(.01)),"size_p99":float(a.size_sqm.quantile(.99)),
              "feature_importance":[{"feature":f,"importance":float(v)} for f,v in sorted(zip(FEATS,mdl.feature_importances_),key=lambda z:-z[1])],
              "limitation":"Selected sales only. Prediction uses recorded area, property type, registration, room label, size and transaction date; does not account for condition or exact location. Empirical validation error band, not a guaranteed interval."}
    write("model_metrics.json",data_out,warehouse)
    forecast(monthlies,warehouse)
    return data_out

def forecast(monthlies,warehouse):
    from sklearn.linear_model import LinearRegression
    from datetime import datetime
    d=monthlies.copy();d["month"]=pd.to_datetime(d.month)
    # Exclude the two edge months because source coverage might be partial.
    if len(d)<38:
        write("forecast.json",{"available":False,"reason":"At least 38 observed months required."},warehouse);return
    d=d.tail(122).set_index("month").asfreq("MS").iloc[1:-1]
    if d.transactions.isna().any():
        write("forecast.json",{"available":False,"reason":"Missing months in observed series; no unverified zero fill."},warehouse);return
    d=d.tail(120); y=d.transactions.to_numpy(float); n=len(y); hold=12
    def seasonal(t,h): return np.resize(t[-12:],h)
    def trend(t,h):
        x=np.arange(len(t))
        def design(x): return np.column_stack([x,np.sin(2*np.pi*x/12),np.cos(2*np.pi*x/12)])
        return np.maximum(0,LinearRegression().fit(design(x),t).predict(design(np.arange(len(t),len(t)+h))))
    # Select with earlier validation, compare on untouched last 12 months.
    dev=y[:-hold]; tr=dev[:-12]; va=dev[-12:]
    models={"seasonal naive":seasonal,"linear trend + annual seasonality":trend}
    val={k:float(mean_absolute_error(va,fn(tr,12))) for k,fn in models.items()}
    name=min(val,key=val.get);scores={k:float(mean_absolute_error(y[-hold:],fn(dev,hold))) for k,fn in models.items()}
    pred=models[name](y,12); residual=np.abs(va-models[name](tr,12));band=float(np.quantile(residual,.90))
    future=pd.date_range(d.index[-1]+pd.offsets.MonthBegin(),periods=12,freq="MS")
    write("forecast.json",{"available":True,"metric":"Monthly sale transaction count","algorithm":name,
        "validation_mae":val,"holdout_mae":scores,"holdout_start":str(d.index[-hold].date()),
        "history":[{"month":str(i.date()),"transactions":int(v)} for i,v in zip(d.index,y)],
        "future":[{"month":str(i.date()),"transactions":float(v),"low":float(max(0,v-band)),"high":float(v+band)} for i,v in zip(future,pred)],
        "limitation":"Complete interior months only. Uncertainty band uses earlier validation errors. Forecasts are scenarios, not guaranteed."},warehouse)

def predict_price(payload):
    meta=json.loads((WAREHOUSE/"model_metrics.json").read_text())
    if payload["area"] not in meta["areas"] or payload["property_type"] not in meta["property_types"]:
        raise ValueError("Area or property type unseen during training.")
    if not meta["size_p01"]<=payload["size_sqm"]<=meta["size_p99"]:
        raise ValueError("Size outside model's central training range.")
    dt=payload["transaction_date"]
    if not (date.fromisoformat(meta["validation_start"]) <= dt <= date.fromisoformat(meta["test_end"])+pd.Timedelta(days=365)):
        raise ValueError("Date outside evaluated or near-term range.")
    mdl=CatBoostRegressor();mdl.load_model(str(WAREHOUSE/"price.cbm"))
    p=float(np.exp(mdl.predict(features(pd.DataFrame([payload])))[0]));b=meta["log_error_90"]
    return {"estimate_aed":p,"low_aed":p*np.exp(-b),"high_aed":p*np.exp(b),"test_band_coverage":meta["test_band_coverage"],"limitation":meta["limitation"]}

if __name__=="__main__":
    print(json.dumps(train(),indent=2))
