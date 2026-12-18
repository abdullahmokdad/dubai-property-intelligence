import subprocess,time,sys,os
from playwright.sync_api import sync_playwright
p=subprocess.Popen([sys.executable,'-m','uvicorn','app.api:app','--host','127.0.0.1','--port','8766'],stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
try:
 time.sleep(1)
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM','/tmp/chromium'),headless=True,args=['--no-sandbox','--disable-dev-shm-usage','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-gpu-sandbox'])
  page=browser.new_page(viewport={'width':1440,'height':1050},device_scale_factor=1)
  page.add_init_script("sessionStorage.setItem('dpi-city-preferred','offline')")
  errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('console',lambda m:print('console',m.type,m.text[:180],flush=True) if m.type=='error' else None)
  page.goto('http://127.0.0.1:8766/#map',wait_until='domcontentloaded')
  page.wait_for_selector('.maplibregl-canvas',timeout=30000)
  page.wait_for_function("document.querySelector('#citystatus')?.textContent.includes('Offline geometry')",timeout=45000)
  page.wait_for_timeout(3500)
  page.screenshot(path='/tmp/dpi-map/city_marina.png',full_page=False);print('initial',page.locator('#citystatus').inner_text(),flush=True)
  page.locator('[data-fly=downtown]').click();page.wait_for_timeout(2200)
  page.screenshot(path='/tmp/dpi-map/city_downtown.png',full_page=False)
  page.locator('#citysearch').fill('Burj Khalifa');page.wait_for_timeout(200);print('suggestions',page.locator('#citysuggest').inner_text(),flush=True)
  row=page.locator('#citysuggest [data-result]').first
  if row.count():
   assert row.locator('b').inner_text().lower()=='burj khalifa';row.click();page.wait_for_timeout(2600);page.locator('#citytransactions table').wait_for(timeout=20000);page.screenshot(path='/tmp/dpi-map/city_selected.png',full_page=False)
   print('selected:',page.locator('#cityselected').inner_text(),flush=True)
  page.locator('#citymetric').select_option('median_sqm');page.locator('#citypitch').click();page.wait_for_timeout(1100)
  page.screenshot(path='/tmp/dpi-map/city_2d.png',full_page=False)
  print('JS exceptions:',errors,flush=True);assert not errors
  browser.close()
finally:p.terminate();p.wait(timeout=10)
