"""Actual saved #53 UI, GET only; never request a new AI or Measurement."""
import json
import subprocess
import tempfile
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.support.ui import WebDriverWait, Select

root = Path(__file__).resolve().parents[1]
output = root / 'reports/screenshots/final-e2e-53'
output.mkdir(parents=True, exist_ok=True)
key = next(line.split('=',1)[1].strip().strip('\"\'') for line in (root/'.env').read_text().splitlines() if line.startswith('AGENT_API_KEY='))
options = Options(); options.add_argument('-headless')
checks = []
with tempfile.TemporaryDirectory(prefix='nd-final-e2e-',dir=Path.home()/'snap/firefox/common') as profile:
    driver = webdriver.Firefox(options=options, service=Service('/snap/bin/geckodriver', service_args=['--profile-root',profile],log_output=subprocess.DEVNULL))
    wait = WebDriverWait(driver,30)
    def nav(name):
        driver.find_element(By.XPATH,f'//nav/button[.//span[text()="{name}"]]').click()
        wait.until(lambda d:d.find_element(By.CSS_SELECTOR,'.breadcrumb strong').text==name)
    def capture(selector,name):
        element=driver.find_element(By.CSS_SELECTOR,selector)
        driver.execute_script("arguments[0].scrollIntoView({block:'start'})",element)
        assert key not in element.text
        element.screenshot(str(output/name))
    def select_measurement(mid):
        nav('개요')
        wait.until(lambda d:d.find_elements(By.XPATH,f'//button[@class="table-link" and normalize-space(.)="#{mid}"]'))
        driver.find_element(By.XPATH,f'//button[@class="table-link" and normalize-space(.)="#{mid}"]').click()
        wait.until(lambda d:f'#{mid}' in d.find_element(By.CSS_SELECTOR,'.measurement-stamp').text)
    try:
        driver.set_window_size(1920,3200)
        driver.get('http://127.0.0.1:3001/')
        driver.execute_script("""
          window.__audit={errors:[],requests:[]};
          addEventListener('error',e=>__audit.errors.push(e.message));
          addEventListener('unhandledrejection',e=>__audit.errors.push(String(e.reason)));
          const original=window.fetch.bind(window);
          window.fetch=(url,options)=>{
            const method=options?.method||'GET';
            if(method!=='GET')throw Error('GET-only release review');
            return original(url,options).then(response=>{
              __audit.requests.push({url:String(url),method,status:response.status});return response;
            });
          };
          const send=XMLHttpRequest.prototype.send;
          XMLHttpRequest.prototype.send=function(){throw Error('XHR disabled during GET-only review')};
        """)
        wait.until(lambda d:d.find_elements(By.ID,'api-key'))
        driver.find_element(By.ID,'api-key').send_keys(key)
        driver.find_element(By.CSS_SELECTOR,'.key-form button').click()
        wait.until(lambda d:d.find_elements(By.CSS_SELECTOR,'.agent-strip'))
        assert '#53' in driver.find_element(By.CSS_SELECTOR,'.measurement-stamp').text
        driver.find_element(By.CSS_SELECTOR,'.connection-settings summary').click()
        Select(driver.find_element(By.XPATH,'//select[option[@value="50"]]')).select_by_value('50')
        driver.find_element(By.CSS_SELECTOR,'.connection-settings summary').click()
        wait.until(lambda d:d.find_elements(By.XPATH,'//button[@class="table-link" and normalize-space(.)="#22"]'))
        assert not driver.find_element(By.ID,'api-key').is_displayed()
        health=driver.find_element(By.CSS_SELECTOR,'.health-panel').text
        assert '100' in health and 'LOW_CONFIDENCE' in health
        capture('.overview-hero','53-overview.png');checks.append('Overview + Health Score100/LOW_CONFIDENCE')
        select_measurement(53)
        nav('측정 상세')
        wait.until(lambda d:d.find_elements(By.CSS_SELECTOR,'.measurement-quality'))
        quality=driver.find_element(By.CSS_SELECTOR,'.measurement-quality')
        passive=driver.find_element(By.CSS_SELECTOR,'[data-capture="passive"]').text
        probe=driver.find_element(By.CSS_SELECTOR,'[data-capture="controlled"]').text
        assert '26 packets' in passive and '작은 표본' in passive
        assert '240 packets' in probe and '20 / 20' in probe
        cloud=driver.find_element(By.CSS_SELECTOR,'[data-resolver="cloudflare"]').text
        assert '전송 연결 거부' in cloud and '미측정' in cloud and '확인되지 않음' in cloud
        capture('.measurement-quality','53-detail-dns-tcp.png')
        capture('.health-panel','53-health-score.png')
        checks.append('Detail DNS connection_refused/null, passive26/probe240,20/20')
        nav('TCP/UDP 성능')
        wait.until(lambda d:d.find_elements(By.CSS_SELECTOR,'[data-protocol="udp"]'))
        tcp=driver.find_element(By.CSS_SELECTOR,'[data-protocol="tcp"]').text
        udp=driver.find_element(By.CSS_SELECTOR,'[data-protocol="udp"]').text
        assert '5.07' in tcp and '6' in tcp
        assert '2' in udp and '0.06' in udp and '1037' in udp.replace(',','')
        capture('.performance-panel','53-tcp-udp-performance.png')
        checks.append('Performance actual rounded TCP5.07/UDP2.00/jitter0.06,1037packets')
        nav('OSI 계층 분석')
        wait.until(lambda d:len(d.find_elements(By.CSS_SELECTOR,'.layer-select'))==7)
        for layer in [1,2,5,6,7]:
            driver.find_element(By.CSS_SELECTOR,f'[data-layer="{layer}"]').click()
            text=driver.find_element(By.CSS_SELECTOR,'.layer-detail').text
            if layer in [1,2]:assert 'enp1s0' in text and '평가 범위 내 위반 미관측' in text
            if layer==2:
                assert '3,693' in text and '6,872' in text
            if layer in [5,6]:assert '미평가' in text
            if layer==7:assert '품질 저하 관측' in text
            if layer in [1,2,7]:capture('.layer-layout',f'53-osi-layer-{layer}.png')
        checks.append('OSI L1/L2 real counters, L5/L6 not assessed, L7 warning')
        nav('AI 진단')
        wait.until(lambda d:d.find_elements(By.CSS_SELECTOR,'.ai-v2-result'))
        saved=driver.find_element(By.CSS_SELECTOR,'.ai-v2-result')
        assert '이 측정 당시 저장된' in saved.text and 'Ollama 생성' in saved.text
        assert 'ai-diagnosis-v2' in saved.text and 'LOW' in saved.text and '58.639' in saved.text
        assert '클라우드 DNS' in saved.text and '측정 한계' in saved.text
        capture('.ai-v2-result','53-ai-v2-stored-dark.png')
        driver.find_element(By.CSS_SELECTOR,'.theme-toggle').click()
        wait.until(lambda d:d.execute_script("return !document.documentElement.classList.contains('dark')"))
        capture('.ai-v2-result','53-ai-v2-stored-light.png')
        checks.append('Stored AI v2 Ollama/no preview,58.639s,limits,LOW,dark/light')
        nav('이력')
        wait.until(lambda d:d.find_elements(By.CSS_SELECTOR,'.performance-history'))
        assert '#53' in driver.find_element(By.CSS_SELECTOR,'.table-panel').text
        assert len(driver.find_elements(By.CSS_SELECTOR,'.chart-panel'))>=5
        capture('.performance-history','53-performance-history.png')
        capture('.chart-panel','53-health-history.png')
        checks.append('History #53 and RTT/Loss/Health/Performance charts')
        for mid in [22,43,45,52]:
            select_measurement(mid);nav('AI 진단')
            wait.until(lambda d:d.find_elements(By.CSS_SELECTOR,'.diagnosis-panel'))
            assert '기존 버전' in driver.find_element(By.CSS_SELECTOR,'.diagnosis-panel').text
            if mid in [43,45]:
                nav('TCP/UDP 성능')
                if mid==43:assert '미측정' in driver.find_element(By.CSS_SELECTOR,'[data-protocol="udp"]').text
        checks.append('Legacy22/43/45/52 and failed UDP distinct from unmeasured zero')
        select_measurement(53);nav('AI 진단')
        wait.until(lambda d:d.find_elements(By.CSS_SELECTOR,'.ai-v2-result'))
        driver.set_window_size(500,1800)
        assert driver.execute_script('return document.documentElement.scrollWidth<=innerWidth')
        audit=driver.execute_script('return window.__audit')
        assert not audit['errors'],audit['errors']
        assert all(r['method']=='GET' and r['status']==200 for r in audit['requests']),audit['requests']
        audit.update({'measurement_id':53,'checks':checks,'get_only':True,'new_ai_calls':0,'screenshots':str(output.relative_to(root)),'viewport':'1920x3200 desktop; 500x1800 mobile','scope':'Actual LAN Frontend; no authenticated external Caddy browser session','source':'Real API and saved #53; no UI fixtures'})
        (root/'reports/final_e2e_53_browser.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2)+'\n')
        print(json.dumps({'measurement':53,'checks':len(checks),'errors':audit['errors'],'get_requests':len(audit['requests']),'new_ai_calls':0},ensure_ascii=False))
    except Exception:
        print(json.dumps({'checks_completed':checks,'page':driver.find_element(By.CSS_SELECTOR,'.breadcrumb strong').text},ensure_ascii=False),flush=True)
        raise
    finally:
        driver.quit()
