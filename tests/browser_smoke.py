"""Browser smoke checks using a local Chromium installation in the same process environment."""
import subprocess, time, sys, os
from pathlib import Path
from playwright.sync_api import sync_playwright
port=8766
server=subprocess.Popen([sys.executable,'-m','uvicorn','app.api:app','--host','127.0.0.1','--port',str(port)],stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
try:
    time.sleep(1)
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=os.environ.get("CHROMIUM","/usr/bin/chromium"),headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
        page=browser.new_page(viewport={"width":1440,"height":950})
        page.add_init_script("sessionStorage.setItem('dpi-city-preferred','offline')")
        errors=[];page.on('pageerror',lambda err:errors.append(str(err)))
        page.goto(f'http://127.0.0.1:{port}/',wait_until='domcontentloaded')
        page.locator('.kpi').first.wait_for(timeout=60000);page.screenshot(path='/tmp/dpi_overview.png',full_page=True)
        for target,selector in [('trends','#v'),('areas','#area-table table'),('map','#map'),('transactions','table'),('forecast','#forecast'),('valuation','#estimate'),('analyst','#ask'),('quality','table')]:
            page.locator(f'nav button[data-page="{target}"]').click()
            page.locator(selector).first.wait_for(timeout=60000)
            page.wait_for_timeout(300)
            if target=='map':
                page.screenshot(path='/tmp/dpi_map.png',full_page=True)
                page.locator('#citymetric').select_option('median_sqm');page.locator('#citypitch').click();page.locator('#citysearch').fill('Burj Khalifa');page.locator('#citysuggest [data-result]').first.click();page.locator('#citytransactions table').wait_for();print('Map selected:',page.locator('#cityselected h3').inner_text(),flush=True)
            if target=='valuation':
                page.locator('[name=area]').select_option('Marsa Dubai')
                page.locator('[name=property_type]').select_option('Unit')
                page.locator('#estimate button').click();page.wait_for_timeout(1100);print('Estimate result:',page.locator('#estimate-result').inner_text(),flush=True);page.locator('#estimate-result .big').wait_for(timeout=15000)
                print('valuation',page.locator('#estimate-result .big').inner_text())
            if target=='analyst':
                page.locator('#question').fill('Top areas by transaction count')
                page.locator('#ask button').click();page.locator('#answer table').wait_for(timeout=30000)
            print(target,'OK')
        page.locator('nav button[data-page=overview]').click();page.locator('.kpi').first.wait_for()
        page.locator('#area').select_option('Business Bay');page.wait_for_timeout(1500)
        print('filtered',page.locator('.kpi-value').all_inner_texts())
        page.locator('#theme').click();page.locator('.kpi').first.wait_for()
        page.set_viewport_size({'width':390,'height':844});page.wait_for_timeout(400)
        page.screenshot(path='/tmp/dpi_mobile.png',full_page=True)
        print('JS errors:',errors);assert not errors
        browser.close()
finally:
    server.terminate();server.wait(timeout=10)
