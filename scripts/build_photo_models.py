"""Generate a compact OSM-only extrusion layer from the existing z14 vector atlas.
No Google/Cesium imagery or geometry is downloaded, processed or stored.
Run during data builds, not on end-user machines. Requires mapbox-vector-tile.
"""
import gzip, json, math, sqlite3
from pathlib import Path
import mapbox_vector_tile as mvt

WAREHOUSE = Path(__file__).resolve().parents[1] / "data" / "warehouse"

def coords(p, x, y, z, extent):
    xx=(x+p[0]/extent)/2**z
    yy=(y+(extent-p[1])/extent)/2**z
    return [round(xx*360-180,7),round(math.degrees(math.atan(math.sinh(math.pi*(1-2*yy)))),7)]

def main():
    src=sqlite3.connect(WAREHOUSE/"city_tiles.sqlite")
    target=WAREHOUSE/"photo_models.sqlite"
    if target.exists():target.unlink()
    dst=sqlite3.connect(target)
    dst.execute("create table tiles(x int,y int,data blob, count int, primary key(x,y)) without rowid")
    ntiles=nmodels=0
    for x,y,blob in src.execute("select x,y,data from tiles where kind='buildings' and z=14"):
        layer=mvt.decode(gzip.decompress(blob)).get('building',{})
        e=layer.get('extent',4096)
        models=[]
        for f in layer.get('features',[]):
            p=f['properties']
            h=float(p.get('height',0) or 0);base=float(p.get('base',0) or 0)
            if h<=base or h<=0:continue
            geom=f['geometry'];poly=geom['coordinates']
            if geom['type']=='Polygon':poly=[poly]
            elif geom['type']!='MultiPolygon':continue
            for i,rings in enumerate(poly):
                if not rings or len(rings[0])<4:continue
                if sum(len(r) for r in rings)>4000:continue
                # Only real footprints with supplied or floor-derived height.
                rr=[[coords(q,x,y,14,e) for q in ring[:-1]] for ring in rings if len(ring)>=4]
                if not rr:continue
                models.append([p['osm_id']+':'+str(i),round(h,2),round(base,2),rr])
        if models:
            raw=json.dumps(models,separators=(',',':')).encode()
            dst.execute("insert into tiles values(?,?,?,?)",(x,y,gzip.compress(raw,compresslevel=5),len(models)))
            ntiles+=1;nmodels+=len(models)
    dst.commit();dst.close();src.close()
    print(f"OSM models: {nmodels:,} fragments in {ntiles} tiles; {target.stat().st_size:,} bytes")
if __name__=='__main__':main()
