"""Read-only live browser check for ID46~50 and past #43/#45; no AI button or uploads."""
import json
from pathlib import Path
import subprocess
import tempfile

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.support.ui import WebDriverWait

root = Path(__file__).resolve().parents[1]
output = root / 'reports/screenshots/final-tcp-udp'
output.mkdir(parents=True, exist_ok=True)
key = next(s.split('=',1)[1].strip().strip('\"\'') for s in (root/'.env').read_text().splitlines() if s.startswith('AGENT_API_KEY='))
options = Options(); options.add_argument('-headless')
with tempfile.TemporaryDirectory(prefix='netdoctor-final-', dir=Path.home()/'snap/firefox/common') as profile:
    service = Service('/snap/bin/geckodriver', service_args=['--profile-root',profile], log_output=subprocess.DEVNULL)
    driver = webdriver.Firefox(options=options, service=service)
    wait = WebDriverWait(driver,20)
    results = []
    try:
        driver.set_window_size(1600,1100)
        driver.get('http://127.0.0.1:3001/')
        wait.until(lambda d:d.find_elements(By.ID,'api-key'))
        driver.execute_script('window.__errors=[]; addEventListener("error",e=>__errors.push(e.message)); addEventListener("unhandledrejection",e=>__errors.push(String(e.reason)));')
        driver.find_element(By.ID,'api-key').send_keys(key)
        driver.find_element(By.CSS_SELECTOR,'.key-form button').click()
        wait.until(lambda d:d.find_elements(By.CSS_SELECTOR,'.agent-strip'))
        nav = lambda name: driver.find_element(By.XPATH,f'//nav/button[.//span[text()="{name}"]]')
        for mid in (46,47,48,49,50,43,45):
            driver.find_element(By.XPATH,f'//button[contains(@class,"table-link") and normalize-space(.)="#{mid}"]').click()
            wait.until(lambda d:f'선택 측정 #{mid}' in d.find_element(By.CSS_SELECTOR,'.measurement-stamp').text)
            panel = driver.find_element(By.CSS_SELECTOR,'.performance-panel')
            if mid>=46:
                assert 'LAB 기준 위반 미관측' in panel.text and '0 / 1037' in panel.text
                assert all('수집 성공' in e.text for e in driver.find_elements(By.CSS_SELECTOR,'.protocol-card'))
            elif mid==43:
                assert '측정 실패' in panel.text and '미측정' in panel.text
            else:
                assert '표본 부족' in panel.text and '0 / 519' in panel.text
            if mid in (46,48,50,43,45):
                panel.screenshot(str(output/f'measurement-{mid}-performance.png'))
            results.append({'id':mid,'detail_rendered':True})
        driver.find_element(By.XPATH,'//button[contains(@class,"table-link") and normalize-space(.)="#50"]').click()
        nav('AI 진단').click()
        wait.until(lambda d:len(d.find_elements(By.CSS_SELECTOR,'.evidence-block'))==4)
        assert not driver.find_elements(By.CSS_SELECTOR,'.diagnosis-panel .notice')
        driver.find_element(By.CSS_SELECTOR,'.diagnosis-panel').screenshot(str(output/'measurement-50-stored-ai.png'))
        nav('이력').click()
        wait.until(lambda d:len(d.find_elements(By.CSS_SELECTOR,'.chart-panel'))==11)
        selected=driver.find_element(By.CSS_SELECTOR,'.performance-filter select').get_attribute('value')
        conditions=json.loads(selected)
        assert conditions['tcp_duration']==conditions['udp_duration']==6
        history=driver.find_element(By.CSS_SELECTOR,'.performance-history')
        assert '5건' in history.text
        history.screenshot(str(output/'wired-history-46-50.png'))
        assert not driver.find_elements(By.CSS_SELECTOR,'.error-banner')
        assert not driver.execute_script('return window.__errors')
        print('PASS live UI: ID46~50, #43 failure/#45 short-test, stored AI, five-point History, JS errors=0',flush=True)
        presentation=root/'reports/final_tcp_udp_presentation.html'
        if presentation.exists():
            driver.get(presentation.as_uri())
            wait.until(lambda d:d.find_elements(By.TAG_NAME,'svg'))
            assert '격리 veth' in driver.find_element(By.TAG_NAME,'body').text
            driver.save_screenshot(str(output/'isolated-presentation.png'))
        (root/'reports/final_tcp_udp_browser_validation.json').write_text(json.dumps({'measurements':results,'history_group_size':5,'stored_ai_rendered':True,'js_errors':[],'read_only':True},ensure_ascii=False,indent=2)+'\n')
    finally:
        driver.quit()
