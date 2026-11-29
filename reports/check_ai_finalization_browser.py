"""Read-only real row/UI verification; an explicit AI preview never persists results."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support.ui import Select

root = Path(__file__).resolve().parents[1]
stage = sys.argv[1] if len(sys.argv) > 1 else "before"
output = root / "reports/screenshots/ai-finalization"
output.mkdir(parents=True, exist_ok=True)
key = next(line.split("=", 1)[1].strip().strip("\"'") for line in (root / ".env").read_text().splitlines() if line.startswith("AGENT_API_KEY="))
options = Options(); options.add_argument("-headless")
with tempfile.TemporaryDirectory(prefix="nd-ai-", dir=Path.home() / "snap/firefox/common") as profile:
    driver = webdriver.Firefox(options=options, service=Service("/snap/bin/geckodriver", service_args=["--profile-root", profile], log_output=subprocess.DEVNULL))
    wait = WebDriverWait(driver, 35)
    try:
        driver.set_window_size(1600, 2100)
        driver.get("http://127.0.0.1:3001/")
        driver.execute_script("""
          window.__errors=[];window.__requests=[];
          addEventListener('error',e=>__errors.push(e.message));
          addEventListener('unhandledrejection',e=>__errors.push(String(e.reason)));
          const original=window.fetch.bind(window);
          window.fetch=(url,options)=>{
            const method=options?.method||'GET';__requests.push({url:String(url),method});
            if(method!=='GET' && !String(url).endsWith('/ai-analysis')) throw Error('read-only validation');
            return original(url,options).then(async response=>{
              if(method==='POST') window.__aiResponse=await response.clone().json();
              return response;
            });
          };
        """)
        wait.until(lambda d: d.find_elements(By.ID, "api-key"))
        driver.find_element(By.ID, "api-key").send_keys(key)
        driver.find_element(By.CSS_SELECTOR, ".key-form button").click()
        wait.until(lambda d: d.find_elements(By.CSS_SELECTOR, ".agent-strip"))
        assert "52" in driver.find_element(By.CSS_SELECTOR, ".measurement-stamp").text
        nav = lambda name: driver.find_element(By.XPATH, f'//nav/button[.//span[text()="{name}"]]')
        nav("OSI 계층 분석").click()
        wait.until(lambda d: len(d.find_elements(By.CSS_SELECTOR, ".layer-select")) == 7)
        for n in (1, 2):
            driver.find_element(By.CSS_SELECTOR, f'[data-layer="{n}"]').click()
            panel = driver.find_element(By.CSS_SELECTOR, ".layer-detail")
            assert "enp1s0" in panel.text and "평가 범위 내 위반 미관측" in panel.text
            if n == 2:
                for value in ("61,701", "63,382", "1,681", "73,799", "76,569", "2,770"):
                    assert value in panel.text, value
            panel.screenshot(str(output / f"{stage}-52-layer-{n}.png"))
        nav("AI 진단").click()
        wait.until(lambda d: d.find_elements(By.CSS_SELECTOR, ".diagnosis-panel"))
        driver.find_element(By.CSS_SELECTOR, ".diagnosis-panel").screenshot(str(output / f"{stage}-52-stored-ai.png"))
        if stage == "after":
            for page in ("개요", "측정 상세", "이력", "TCP/UDP 성능", "AI 진단"):
                nav(page).click()
                wait.until(lambda d: d.find_element(By.CSS_SELECTOR, ".breadcrumb strong").text == page)
            nav("개요").click()
            driver.find_element(By.CSS_SELECTOR, '.connection-settings summary').click()
            Select(driver.find_element(By.XPATH, '//select[option[@value="50"]]')).select_by_value('50')
            driver.find_element(By.CSS_SELECTOR, '.connection-settings summary').click()
            for mid in (22, 43, 45, 48, 51, 52):
                nav("개요").click()
                wait.until(lambda d: d.find_elements(By.XPATH, f'//button[@class="table-link" and normalize-space(.)="#{mid}"]'))
                driver.find_element(By.XPATH, f'//button[@class="table-link" and normalize-space(.)="#{mid}"]').click()
                wait.until(lambda d: f'#{mid}' in d.find_element(By.CSS_SELECTOR, '.measurement-stamp').text)
                nav("AI 진단").click()
                assert "기존 버전" in driver.find_element(By.CSS_SELECTOR, ".diagnosis-panel").text
                if mid in (43, 45):
                    nav('TCP/UDP 성능').click()
                    wait.until(lambda d: d.find_elements(By.CSS_SELECTOR, '.protocol-card[data-protocol="udp"]'))
                    if mid == 43:
                        assert '미측정' in driver.find_element(By.CSS_SELECTOR, '.protocol-card[data-protocol="udp"]').text
                    driver.find_element(By.CSS_SELECTOR, '.performance-panel').screenshot(str(output / f'after-{mid}-performance.png'))
            nav('AI 진단').click()
            driver.find_element(By.CSS_SELECTOR, ".ai-preview-button").click()
            WebDriverWait(driver, 145).until(lambda d: d.find_elements(By.CSS_SELECTOR, ".ai-v2-result"))
            panel = driver.find_element(By.CSS_SELECTOR, ".ai-v2-result")
            assert "ai-diagnosis-v2" in panel.text and "저장하지" in panel.text
            assert "측정 한계" in panel.text and "가능한 원인" in panel.text
            driver.set_window_size(1600, 3200)
            driver.execute_script("arguments[0].scrollIntoView({block:'start'})", panel)
            panel.screenshot(str(output / "after-52-v2-preview.png"))
            driver.find_element(By.CSS_SELECTOR, ".theme-toggle").click()
            wait.until(lambda d: d.execute_script("return !document.documentElement.classList.contains('dark')"))
            driver.execute_script("arguments[0].scrollIntoView({block:'start'})", panel)
            panel.screenshot(str(output / "after-52-v2-light.png"))
            driver.set_window_size(500, 1800)
            assert driver.execute_script('return document.documentElement.scrollWidth <= innerWidth'), 'mobile horizontal overflow'
        result = driver.execute_script("return {errors:__errors,requests:__requests}")
        assert not result["errors"], result
        result["real_measurement_id"] = 52
        result["stage"] = stage
        if stage == 'after':
            response = driver.execute_script('return window.__aiResponse')
            assert response['measurement_id'] == 52 and response['stored'] is False
            result['ai_response'] = response
            (root / 'reports/ai_finalization_live_52.json').write_text(json.dumps(response,ensure_ascii=False,indent=2))
        (root / f"reports/ai_finalization_browser_{stage}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
        print(json.dumps({"stage": stage, "measurement": 52, "errors": result["errors"], "screenshots": str(output)}, ensure_ascii=False))
    except Exception:
        print(json.dumps({'stage':stage,'selected_test_id':locals().get('mid'),'page':driver.find_element(By.CSS_SELECTOR,'.breadcrumb strong').text,
                          'table_ids':[e.text for e in driver.find_elements(By.CSS_SELECTOR,'.table-link')]},ensure_ascii=False),flush=True)
        raise
    finally:
        driver.quit()
