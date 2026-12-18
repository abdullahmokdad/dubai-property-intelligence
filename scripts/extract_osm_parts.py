"""Optional real OSM 3D building parts, with independently mapped outlines and elevations."""
import argparse, json, osmium
from shapely.geometry import shape,mapping
from scripts.extract_osm_city import BBOX,bounds,inside,factory,clean_geom,height,numeric,names
class Parts(osmium.SimpleHandler):
 def __init__(self,path):
  super().__init__();self.f=open(path,'w',encoding='utf-8');self.n=0
 def area(self,a):
  t=a.tags
  if t.get('building:part') in (None,'no',''):return
  try:
   if not any(n.location.valid() and inside(n.location.lon,n.location.lat) for ring in a.outer_rings() for n in ring):return
   g=clean_geom(shape(json.loads(factory.create_multipolygon(a))))
   if g.is_empty or g.geom_type not in ('Polygon','MultiPolygon') or not g.intersects(bounds):return
   h,hs=height(t)
   base=numeric(t.get('min_height'));level=numeric(t.get('building:min_level'))
   if base is None:base=level*3.1 if level is not None else 0
   if h<=base:return
   row={'id':('w' if a.from_way() else 'r')+str(a.orig_id()),'geometry':mapping(g),'names':names(t),'height':h,'height_source':hs,'base':base,'building':t.get('building:part')}
   self.f.write(json.dumps(row,separators=(',',':'),ensure_ascii=False)+'\n');self.n+=1
  except (RuntimeError,ValueError,osmium.InvalidLocationError):return
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('pbf');p.add_argument('output');a=p.parse_args()
 h=Parts(a.output);h.apply_file(a.pbf,locations=True,idx='flex_mem');h.f.close();print('parts',h.n,flush=True)
