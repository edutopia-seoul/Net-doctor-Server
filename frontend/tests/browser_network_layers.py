"""Actual stored data only. Simulated GET failure checks retry; never POST or infer."""
import json
from pathlib import Path
import subprocess
import tempfile

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.support.ui import Select, WebDriverWait


root = Path(__file__).resolve().parents[2]
output = root / "reports/screenshots/network-layers"
output.mkdir(parents=True, exist_ok=True)
key = next(line.split("=", 1)[1].strip().strip("\"'") for line in (root / ".env").read_text().splitlines() if line.startswith("AGENT_API_KEY="))
options = Options()
options.add_argument("-headless")
with tempfile.TemporaryDirectory(prefix="netdoctor-layers-", dir=Path.home() / "snap/firefox/common") as profile:
    service = Service("/snap/bin/geckodriver", service_args=["--profile-root", profile], log_output=subprocess.DEVNULL)
    driver = webdriver.Firefox(options=options, service=service)
    wait = WebDriverWait(driver, 25)
    try:
        driver.set_window_size(1600, 3400)
        driver.get("http://127.0.0.1:3001/")
        driver.execute_script("""
          window.__errors=[]; window.__methods=[];
          addEventListener('error',e=>__errors.push(e.message));
          addEventListener('unhandledrejection',e=>__errors.push(String(e.reason)));
          const original=window.fetch.bind(window);
          window.fetch=async (url, options)=>{
            const method=options?.method||'GET'; __methods.push(method);
            if(method!=='GET') throw Error('read-only browser check');
            if(String(url).includes('/network-layers') && window.__failLayerOnce){
              window.__failLayerOnce=false;
              return new Response('{}',{status:503,headers:{'Content-Type':'application/json'}});
            }
            if(String(url).includes('/network-layers') && window.__delayLayerOnce){
              window.__delayLayerOnce=false;
              await new Promise(resolve=>setTimeout(resolve,400));
            }
            return original(url,options);
          };
        """)
        wait.until(lambda d: d.find_elements(By.ID, "api-key"))
        driver.find_element(By.ID, "api-key").send_keys(key)
        driver.find_element(By.CSS_SELECTOR, ".key-form button").click()
        wait.until(lambda d: d.find_elements(By.CSS_SELECTOR, ".agent-strip"))
        nav = lambda name: driver.find_element(By.XPATH, f'//nav/button[.//span[text()="{name}"]]')
        driver.execute_script("window.__failLayerOnce=true")
        nav("OSI 계층 분석").click()
        wait.until(lambda d: d.find_elements(By.CSS_SELECTOR, ".network-layers .error-banner"))
        assert "503" in driver.find_element(By.CSS_SELECTOR, ".network-layers .error-banner").text
        driver.execute_script("window.__delayLayerOnce=true")
        driver.find_element(By.CSS_SELECTOR, ".network-layers .error-banner button").click()
        wait.until(lambda d: d.find_elements(By.CSS_SELECTOR, ".network-layers .loading-banner"))
        wait.until(lambda d: len(d.find_elements(By.CSS_SELECTOR, ".layer-select")) == 7)

        def choose(mid):
            Select(driver.find_element(By.CSS_SELECTOR, 'select[aria-label="계층 분석 Measurement"]')).select_by_value(str(mid))
            wait.until(lambda d: f"선택 측정 #{mid}" in d.find_element(By.CSS_SELECTOR, ".measurement-stamp").text and len(d.find_elements(By.CSS_SELECTOR, ".layer-select")) == 7)

        def select_layer(number):
            driver.find_element(By.CSS_SELECTOR, f'[data-layer="{number}"]').click()
            return driver.find_element(By.CSS_SELECTOR, ".layer-detail")

        checked = []
        for mid in (22, 26, 31, 36, 43, 45, 46, 47, 48, 49, 50, 51):
            choose(mid)
            for number in (1, 2):
                assert "데이터 부족" in driver.find_element(By.CSS_SELECTOR, f'[data-layer="{number}"]').text
            for number in (5, 6):
                assert "미평가" in driver.find_element(By.CSS_SELECTOR, f'[data-layer="{number}"]').text
            assert "작은 표본" in driver.find_element(By.CSS_SELECTOR, '[data-layer="4"]').text
            if mid == 26:
                assert "공통 경로의 지연" in driver.find_element(By.CSS_SELECTOR, ".layer-correlations").text
                select_layer(3)
                driver.find_element(By.CSS_SELECTOR, ".layer-layout").screenshot(str(output / "measurement-26-l3.png"))
            if mid == 31:
                assert "손실과 전송 재시도" in driver.find_element(By.CSS_SELECTOR, ".layer-correlations").text
                select_layer(4)
                driver.find_element(By.CSS_SELECTOR, ".layer-layout").screenshot(str(output / "measurement-31-l4.png"))
            if mid == 43:
                assert "부분 성공" in driver.find_element(By.CSS_SELECTOR, ".layer-lab").text
                driver.execute_script("document.querySelectorAll('.layer-lab details').forEach(e=>e.open=true)")
                assert "측정 실패" in driver.find_element(By.CSS_SELECTOR, ".layer-lab").text
            if mid == 45:
                assert "평가 보류" in driver.find_element(By.CSS_SELECTOR, ".layer-lab").text
            if 46 <= mid <= 50:
                assert "LAB 기준 위반 미관측" in driver.find_element(By.CSS_SELECTOR, ".layer-lab").text
            checked.append(mid)
        detail = select_layer(7)
        assert "품질 저하 관측" in detail.text and "cloudflare" in detail.text
        driver.execute_script("document.querySelectorAll('.layer-detail details').forEach(e=>e.open=true)")
        assert "connection_refused" in detail.text and '"rcode": null' in detail.text
        assert "62 ms" in detail.text and "63 ms" in detail.text
        driver.find_element(By.CSS_SELECTOR, ".layer-layout").screenshot(str(output / "measurement-51-l7.png"))
        detail = select_layer(4)
        assert "236" in detail.text and "30" in detail.text and "작은 표본" in detail.text
        assert "평가 범위 내 위반 미관측" in detail.text
        driver.find_element(By.CSS_SELECTOR, ".layer-layout").screenshot(str(output / "measurement-51-l4.png"))
        was_dark = driver.execute_script("return document.documentElement.classList.contains('dark')")
        driver.find_element(By.CSS_SELECTOR, ".theme-toggle").click()
        assert driver.execute_script("return document.documentElement.classList.contains('dark')") != was_dark
        driver.find_element(By.CSS_SELECTOR, ".layer-layout").screenshot(str(output / "measurement-51-alternate-theme.png"))
        select_layer(6)
        assert "미평가" in driver.find_element(By.CSS_SELECTOR, ".layer-detail").text
        driver.find_element(By.CSS_SELECTOR, ".theme-toggle").click()
        select_layer(7)
        driver.set_window_size(500, 6500)
        assert driver.execute_script("return document.documentElement.scrollWidth <= innerWidth")
        driver.find_element(By.CSS_SELECTOR, ".layer-layout").screenshot(str(output / "measurement-51-mobile.png"))
        driver.set_window_size(1600, 1600)
        nav("개요").click()
        assert "100" in driver.find_element(By.CSS_SELECTOR, ".health-panel").text
        assert "LOW_CONFIDENCE" in driver.find_element(By.CSS_SELECTOR, ".health-panel").text
        nav("측정 상세").click()
        assert "236 packets" in driver.find_element(By.CSS_SELECTOR, ".measurement-quality").text
        nav("AI 진단").click()
        assert "규칙 기준에서 뚜렷한 장애 징후" in driver.find_element(By.CSS_SELECTOR, ".diagnosis-panel").text
        nav("이력").click()
        assert driver.find_elements(By.CSS_SELECTOR, ".chart-panel")
        nav("TCP/UDP 성능").click()
        assert "미실행" in driver.find_element(By.CSS_SELECTOR, ".performance-panel").text
        assert not driver.find_elements(By.CSS_SELECTOR, ".error-banner")
        assert not driver.execute_script("return __errors")
        assert set(driver.execute_script("return __methods")) == {"GET"}
        result = {"actual_data": True, "representatives": checked, "all_seven_layers": True,
                  "l5_l6_not_assessed": True, "probe_and_dns_scopes": True, "lab_separate": True,
                  "simulated_get503_retry": True, "existing_five_pages": True, "light_dark_narrow500": True,
                  "loading_state_verified": True,
                  "js_errors": [], "post_or_ai_requests": 0}
        (root / "reports/network_layer_browser.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        print("PASS real browser:12 IDs, all7 layers, LAB split, #51 scopes, retry503, prior5 pages, narrow500, JS errors0, GET only")
    finally:
        driver.quit()
