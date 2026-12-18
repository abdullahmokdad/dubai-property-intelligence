"""Extract real OSM buildings, named points, streets, coastlines/water in urban Dubai.
Run with Geofabrik public GCC extract and osmium + shapely installed."""
import argparse, json, re, math, os
import osmium
from shapely.geometry import shape, mapping, box, LineString
from shapely.ops import transform
from pathlib import Path
BBOX=(54.90,24.73,55.72,25.46)
bounds=box(*BBOX)
KEYS=['name','name:en','name:ar','official_name','alt_name','short_name','loc_name']
factory=osmium.geom.GeoJSONFactory()
def names(tags):
    return list(dict.fromkeys(n.strip() for k in KEYS for n in tags.get(k,'').split(';') if n.strip()))
def numeric(s):
    if not s:return None
    s=s.strip().replace(',','.')
    m=re.fullmatch(r'(\d+(?:\.\d+)?)\s*(m|metres?|meters?|ft|feet|\x27)?',s.lower())
    return float(m[1])*(.3048 if m[2] in ('ft','feet',"'") else 1) if m else None
def height(tags):
    h=numeric(tags.get('height'));l=numeric(tags.get('building:levels'))
    if h is not None and 0<h<1500:return h,'OSM recorded height'
    if l is not None and 0<l<350:return l*3.1,'Estimated from OSM levels'
    return 0,'Height unavailable; flat footprint'
def inside(x,y):return BBOX[0]<=x<=BBOX[2] and BBOX[1]<=y<=BBOX[3]
def geom_in(geom):
    b=geom.bounds
    return len(b)==4 and max(b[0],BBOX[0])<=min(b[2],BBOX[2]) and max(b[1],BBOX[1])<=min(b[3],BBOX[3])
def clean_geom(g):
    if not g.is_valid: g=g.buffer(0)
    return g
class Handler(osmium.SimpleHandler):
    def __init__(self,out):
        super().__init__()
        self.out=out; self.files={k:open(out/(k+'.jsonl'),'w',encoding='utf-8') for k in ['building','road','water','coast','point','green']}; self.n={k:0 for k in self.files}
    def emit(self,k,data):
        self.files[k].write(json.dumps(data,separators=(',',':'),ensure_ascii=False)+'\n');self.n[k]+=1
    def node(self,n):
        ns=names(n.tags)
        if not ns or not n.location.valid():return
        lon,lat=n.location.lon,n.location.lat
        if not inside(lon,lat):return
        self.emit('point',{'id':'n'+str(n.id),'names':ns,'x':lon,'y':lat})
    def way(self,w):
        t=w.tags; highway=t.get('highway'); coast=t.get('natural')=='coastline'
        if not coast and not highway:return
        if highway in ('footway','path','cycleway','steps','service','track','pedestrian','construction','proposed','corridor'):return
        try:
            if not any(n.location.valid() and inside(n.location.lon,n.location.lat) for n in w.nodes):return
            g=shape(json.loads(factory.create_linestring(w)))
            if not geom_in(g):return
            g=clean_geom(g)
            if g.is_empty:return
            self.emit('coast' if coast else 'road',{'id':'w'+str(w.id),'geometry':mapping(g),'class':highway or 'coastline','name':t.get('name:en',t.get('name',''))})
        except (RuntimeError,ValueError,osmium.InvalidLocationError):return
    def area(self,a):
        t=a.tags;k=None
        building=t.get('building','')
        if building and building not in ('no','demolished','razed','proposed'):k='building'
        elif t.get('natural') in ('water','bay') or t.get('waterway')=='riverbank' or t.get('landuse')=='reservoir':k='water'
        elif t.get('leisure') in ('park','golf_course','garden','recreation_ground') or t.get('landuse') in ('grass','recreation_ground') or t.get('natural')=='wood':k='green'
        if not k:return
        if k=='building':
            try:
                if not any(n.location.valid() and inside(n.location.lon,n.location.lat) for ring in a.outer_rings() for n in ring):return
            except (RuntimeError,osmium.InvalidLocationError):return
        try:
            g=clean_geom(shape(json.loads(factory.create_multipolygon(a))))
            if g.is_empty or not geom_in(g):return
            if g.geom_type not in ('Polygon','MultiPolygon'):return
            g=g.intersection(bounds)
            if g.is_empty or g.geom_type not in ('Polygon','MultiPolygon'):return
            data={'id':('w' if a.from_way() else 'r')+str(a.orig_id()),'geometry':mapping(g),'names':names(t)}
            if k=='building':
                h,hs=height(t);data.update(height=h,height_source=hs,building=building,levels=t.get('building:levels',''),construction=(building=='construction'))
            self.emit(k,data)
        except (RuntimeError,ValueError,osmium.InvalidLocationError):return
    def close(self):
        for f in self.files.values():f.close()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('pbf');p.add_argument('output');a=p.parse_args();out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    h=Handler(out); h.apply_file(a.pbf,locations=True,idx='flex_mem');h.close()
    try:
        reader=osmium.io.Reader(a.pbf);header=reader.header();timestamp=header.get('osmosis_replication_timestamp');reader.close()
    except Exception:timestamp=''
    (out/'extract.json').write_text(json.dumps({'bbox':BBOX,'counts':h.n,'timestamp':timestamp,'source':'OpenStreetMap contributors, via Geofabrik GCC States public extract'},indent=2))
    print(h.n,flush=True)
