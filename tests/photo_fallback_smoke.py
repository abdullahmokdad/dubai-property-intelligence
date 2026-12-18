"""Browser fallback test, no Cesium service or real token is requested."""
import subprocess, time, sys, os
from playwright.sync_api import sync_playwright
p=subprocess.Popen([sys.executable,'-m','uvicorn','app.api:app','--host','127.0.0.1','--port','8769'],stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
try:
    time.sleep(1.2)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM','/tmp/chromium'),headless=True,args=['--no-sandbox','--disable-dev-shm-usage','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-gpu-sandbox'])
        page=browser.new_page(viewport={'width':1440,'height':1000})
        called=[]
        page.route('**/api/city/photo-config',lambda r:r.fulfill(status=200,content_type='application/json',body='{"configured":true}'))
        def deny(r):
            called.append(True)
            r.fulfill(status=403,content_type='application/json',body='{"detail":"test denial"}')
        page.route('**/api/city/photo-token',deny)
        page.goto('http://127.0.0.1:8769/#map',wait_until='domcontentloaded')
        page.wait_for_selector('.maplibregl-canvas',timeout=30000)
        page.wait_for_function("document.querySelector('#citystatus')?.textContent.includes('Offline geometry')",timeout=45000)
        assert called and page.locator('#offline-mode').get_attribute('aria-pressed')=='true'
        assert 'Switched to analytical 3D' in page.locator('#citynotice').inner_text()
        page.locator('#citysearch').fill('Burj Khalifa')
        page.locator('#citysuggest [data-result]').first.click()
        page.locator('#citytransactions table').wait_for(timeout=15000)
        assert page.locator('#cityselected h3').inner_text()=='Burj Khalifa'
        print('Denied local token -> offline map -> linked transaction history: PASS')
        browser.close()
finally:
    p.terminate();p.wait(timeout=10)
