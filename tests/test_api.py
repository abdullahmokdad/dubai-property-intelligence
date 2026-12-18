"""Integration tests against the actual built DLD warehouse."""
import unittest
from fastapi.testclient import TestClient
from app.api import app
class TestBI(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.c=TestClient(app)
    def get(self,path,params=None):
        r=self.c.get(path,params=params);self.assertEqual(r.status_code,200,r.text[:500]);return r.json()
    def test_source(self):
        a=self.get('/api/status')['audit'];self.assertEqual(sum(x['rows'] for x in a['input_files']),a['raw_rows']);self.assertEqual(sum(x['rows'] for x in a['groups']),a['valid_transactions']);self.assertEqual(a['raw_rows'],1833751)
    def test_filters(self):
        a=self.get('/api/overview',{'start':'2022-01-01','end':'2026-12-15'})
        self.assertGreater(a['metrics']['transactions'],0);self.assertEqual(sum(x['transactions'] for x in a['monthly']),a['metrics']['transactions'])
        b=self.get('/api/overview',{'area':'Business Bay','start':'2022-01-01'});self.assertLess(b['metrics']['transactions'],a['metrics']['transactions']);self.assertEqual(b['metrics']['areas'],1)
    def test_story_reconciliation(self):
        from datetime import date
        args={'start':'2022-01-01','end':'2026-12-15'}
        d=self.get('/api/story',args);old=self.get('/api/overview',args);m=d['metrics']
        self.assertEqual(m,old['metrics'])
        for k in ['monthly','yearly','registration_yearly','price_bins']:
            self.assertEqual(sum(r['transactions'] for r in d[k]),m['transactions'],k)
        for k,v in d['breakdown'].items():
            self.assertEqual(sum(r['transactions'] for r in v),m['transactions'],k)
            self.assertAlmostEqual(sum(r['value_aed'] for r in v),m['value_aed'],delta=2)
        sc=d['scope'];day=date.fromisoformat
        self.assertEqual((day(sc['end'])-day(sc['start'])).days,(day(sc['previous_end'])-day(sc['previous_start'])).days)
        self.assertEqual((day(sc['start'])-day(sc['previous_end'])).days,1)
        self.assertEqual(d['previous']['transactions'],self.get('/api/overview',{'start':sc['previous_start'],'end':sc['previous_end']})['metrics']['transactions'])
        y=d['year_to_date'];self.assertEqual(y['current']['transactions'],self.get('/api/overview',{'start':y['start'],'end':y['end']})['metrics']['transactions'])
        self.assertEqual(y['previous']['transactions'],self.get('/api/overview',{'start':y['previous_start'],'end':y['previous_end']})['metrics']['transactions'])
    def test_story_filters(self):
        args={'start':'2024-05-15','end':'2024-06-15','area':'Business Bay','property_type':'Unit','kind':'Sale'}
        d=self.get('/api/story',args);self.assertEqual(d['metrics'],self.get('/api/overview',args)['metrics'])
        self.assertEqual(d['scope']['days'],32)
        self.assertEqual(len(d['breakdown']['area']),1)
        self.assertEqual(self.get('/api/story',{'area':"x' OR 1=1 --"})['metrics']['transactions'],0)
        self.assertEqual(self.c.get('/api/story?start=2025-01-01&end=2024-01-01').status_code,422)
    def test_all_classes(self):
        a=self.get('/api/overview',{'kind':'All'})['metrics']['transactions']
        b=sum(self.get('/api/overview',{'kind':k})['metrics']['transactions'] for k in ['Sale','Mortgage','Gift / Grant']);self.assertEqual(a,b)
    def test_invalid_filter(self):
        self.assertEqual(self.c.get('/api/overview?start=2025-01-01&end=2024-01-01').status_code,422)
        self.assertEqual(self.get('/api/overview',{'area':"x' OR 1=1 --"})['metrics']['transactions'],0)
    def test_areas_map(self):
        a=self.get('/api/areas');m=self.get('/api/map');self.assertEqual(sum(x['transactions'] for x in a),m['total_transactions']);self.assertEqual(sum(x['transactions'] for x in m['unmatched'])+m['matched_transactions'],m['total_transactions']);self.assertGreater(m['coverage'],.95)
    def test_city_building_links(self):
        a=self.get('/api/city/audit');self.assertGreater(a['footprints'],100000)
        f={'start':'2022-01-01','end':'2026-12-15'}
        m=self.get('/api/city/metrics',f);o=self.get('/api/overview',f)
        self.assertEqual(m['total_transactions'],o['metrics']['transactions'])
        self.assertEqual(sum(x['transactions'] for x in m['buildings']),m['matched_transactions'])
        self.assertLessEqual(m['matched_transactions'],m['named_transactions'])
        self.assertLessEqual(m['named_transactions'],m['total_transactions'])
        self.assertGreater(len(m['buildings']),100)
        b=m['buildings'][0];detail=self.get('/api/city/building/'+b['osm_id'],f)
        self.assertGreater(len(detail['transactions']),0)
        area=self.get('/api/city/metrics',dict(f,area='Marsa Dubai'))
        self.assertLessEqual(area['total_transactions'],m['total_transactions'])
    def test_photo_config_local_only(self):
        from app.api import cesium_token
        local=TestClient(app,base_url="http://127.0.0.1:8000",client=("127.0.0.1",50000))
        r=local.get("/api/city/photo-config")
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()["configured"],bool(cesium_token()))
        self.assertNotIn("token",r.json())
        self.assertEqual(local.post("/api/city/photo-token").status_code,403)
        self.assertEqual(local.post("/api/city/photo-token",headers={"Origin":"https://example.com","X-DPI-Local-Map":"1"}).status_code,403)
        cross=TestClient(app,base_url="http://evil.example",client=("127.0.0.1",50000))
        self.assertEqual(cross.get("/api/city/photo-config").status_code,403)
        r=local.post("/api/city/photo-token",headers={"Origin":"http://127.0.0.1:8000","X-DPI-Local-Map":"1","Sec-Fetch-Site":"same-origin"})
        self.assertEqual(r.status_code,200 if cesium_token() else 503)
        if r.status_code==200:
            self.assertEqual(r.json()["token"],cesium_token())
            self.assertIn("no-store",r.headers["cache-control"])
        self.assertEqual(local.get("/static/.env").status_code,404)
        self.assertEqual(local.get("/.env").status_code,404)
        self.assertEqual(local.get("/cesium.local.env").status_code,404)
        self.assertEqual(local.get("/static/cesium.local.env").status_code,404)
    def test_osm_model_tiles(self):
        import math
        n=2**14;lon,lat=55.274,25.197
        x=int((lon+180)/360*n);y=int((1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*n)
        r=self.c.get(f'/api/city/models/{x}/{y}.json')
        self.assertEqual(r.status_code,200)
        rows=r.json();self.assertGreater(len(rows),0)
        burj=[v for v in rows if v[0].startswith('w446646206:')]
        self.assertTrue(any(v[1]==828 and v[1]>v[2] for v in burj))
        self.assertTrue(all(v[1]>v[2] for v in rows))
        self.assertEqual(self.c.get('/api/city/models/0/0.json').json(),[])
        self.assertEqual(self.c.get('/api/city/models/-1/0.json').status_code,404)
    def test_city_tile(self):
        import math
        z=14;lon,lat=55.14,25.08;n=2**z
        x=int((lon+180)/360*n);y=int((1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*n)
        r=self.c.get(f'/api/city/tiles/buildings/{z}/{x}/{y}.pbf')
        self.assertEqual(r.status_code,200);self.assertGreater(len(r.content),0)
        self.assertEqual(self.c.get('/api/city/tiles/notvalid/14/1/1.pbf').status_code,404)
    def test_transactions(self):
        a=self.get('/api/transactions',{'limit':20,'page':1});b=self.get('/api/transactions',{'limit':20,'page':2});self.assertEqual(len(a['rows']),20);self.assertFalse(set(x['transaction_id'] for x in a['rows'])&set(x['transaction_id'] for x in b['rows']))
        r=self.c.get('/api/export',params={'area':'Business Bay','start':'2026-12-15'});self.assertEqual(r.status_code,200);self.assertIn('transaction_id',r.text);self.assertIn('Business Bay',r.text)
    def test_model(self):
        m=self.get('/api/model');self.assertTrue(m['available']);self.assertGreater(m['test_rows'],0)
        r=self.c.post('/api/predict',json={'area':'Marsa Dubai','property_type':'Unit','registration':'Existing Properties','rooms':'1 B/R','size_sqm':100,'transaction_date':'2026-12-15'})
        self.assertEqual(r.status_code,200,r.text);v=r.json();self.assertLess(v['low_aed'],v['estimate_aed']);self.assertGreater(v['high_aed'],v['estimate_aed'])
    def test_forecast(self):
        f=self.get('/api/forecast');self.assertTrue(f['available']);self.assertEqual(len(f['future']),12);self.assertLess(f['history'][-1]['month'],f['future'][0]['month'])
    def test_analyst(self):
        q=self.c.post('/api/ask',json={'question':'Top areas by transaction count','start':'2025-01-01'});self.assertEqual(q.status_code,200);self.assertGreater(len(q.json()['rows']),0);self.assertEqual(q.json()['intent'],'community ranking')
    def test_html(self):
        self.assertIn('DUBAI',self.c.get('/').text);self.assertEqual(self.c.get('/static/app.js').status_code,200);self.assertEqual(self.c.get('/static/story.js').status_code,200);self.assertIn('Project home',self.c.get('/').text)
if __name__=='__main__':unittest.main()
