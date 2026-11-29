"""Real legacy rows plus labelled in-browser fixtures; never uploads telemetry."""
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
output = root / "reports/screenshots/link-layer"
output.mkdir(parents=True, exist_ok=True)
key = next(line.split("=", 1)[1].strip().strip("\"'") for line in (root / ".env").read_text().splitlines() if line.startswith("AGENT_API_KEY="))
fixtures = json.loads((root / "reports/link_layer_ui_fixtures.json").read_text())["cases"]
options = Options(); options.add_argument("-headless")
with tempfile.TemporaryDirectory(prefix="nd-link-", dir=Path.home() / "snap/firefox/common") as profile:
    driver = webdriver.Firefox(options=options, service=Service("/snap/bin/geckodriver", service_args=["--profile-root", profile], log_output=subprocess.DEVNULL))
    wait = WebDriverWait(driver, 25)
    try:
        driver.set_window_size(1600, 2200)
        driver.get("http://127.0.0.1:3001/")
        driver.execute_script("""
          window.__errors=[]; window.__methods=[]; window.__linkFixture=null;
          addEventListener('error',e=>__errors.push(e.message));
          addEventListener('unhandledrejection',e=>__errors.push(String(e.reason)));
          const original=window.fetch.bind(window);
          window.fetch=(url,options)=>{
            const method=options?.method||'GET'; __methods.push(method);
            if(method!=='GET') throw Error('read-only UI validation');
            const parsed=new URL(String(url),location.href);
            if(window.__linkFixture && parsed.pathname.endsWith('/network-layers') && parsed.searchParams.get('policy_version')==='network-layer-v1.1')
              return Promise.resolve(new Response(JSON.stringify(window.__linkFixture),{status:200,headers:{'Content-Type':'application/json'}}));
            return original(url,options);
          };
        """)
        wait.until(lambda d: d.find_elements(By.ID, "api-key"))
        driver.find_element(By.ID, "api-key").send_keys(key)
        driver.find_element(By.CSS_SELECTOR, ".key-form button").click()
        wait.until(lambda d: d.find_elements(By.CSS_SELECTOR, ".agent-strip"))
        nav = lambda name: driver.find_element(By.XPATH, f'//nav/button[.//span[text()="{name}"]]')
        nav("OSI 계층 분석").click()
        wait.until(lambda d: len(d.find_elements(By.CSS_SELECTOR, ".layer-select")) == 7)
        assert Select(driver.find_element(By.CSS_SELECTOR, '[aria-label="계층 분석 정책"]')).first_selected_option.get_attribute("value") == "network-layer-v1.1"
        driver.find_element(By.CSS_SELECTOR, '[data-layer="1"]').click()
        assert "데이터가 없습니다" in driver.find_element(By.CSS_SELECTOR, ".layer-detail").text
        driver.find_element(By.CSS_SELECTOR, ".layer-detail").screenshot(str(output / "real51-link-unmeasured.png"))
        Select(driver.find_element(By.CSS_SELECTOR, '[aria-label="계층 분석 정책"]')).select_by_value("network-layer-v1")
        wait.until(lambda d: len(d.find_elements(By.CSS_SELECTOR, ".layer-select")) == 7 and "network-layer-v1 ·" in d.find_element(By.CSS_SELECTOR, ".layer-intro").text)
        assert not driver.find_elements(By.CSS_SELECTOR, ".link-layer-details")
        Select(driver.find_element(By.CSS_SELECTOR, '[aria-label="계층 분석 정책"]')).select_by_value("network-layer-v1.1")
        wait.until(lambda d: len(d.find_elements(By.CSS_SELECTOR, ".layer-select")) == 7 and "network-layer-v1.1 ·" in d.find_element(By.CSS_SELECTOR, ".layer-intro").text)
        for scenario in ("normal", "errors", "reset", "carrier_down", "unsupported"):
            case = fixtures[scenario]
            driver.execute_script("window.__linkFixture=arguments[0]", case)
            driver.find_element(By.CSS_SELECTOR, ".layer-intro button").click()
            wait.until(lambda d: len(d.find_elements(By.CSS_SELECTOR, ".layer-select")) == 7 and case["link_layer"]["interface"] in d.find_element(By.CSS_SELECTOR, ".link-layer-details").text)
            selected = 1 if scenario == "carrier_down" else 2
            driver.find_element(By.CSS_SELECTOR, f'[data-layer="{selected}"]').click()
            panel = driver.find_element(By.CSS_SELECTOR, ".layer-detail")
            driver.execute_script("""
              document.querySelectorAll('.link-fixture-label').forEach(e=>e.remove());
              const p=document.createElement('p'); p.className='notice link-fixture-label';
              p.textContent='UI 검증 Fixture · 실제 Agent 측정이 아닙니다';arguments[0].prepend(p);
            """, panel)
            table = driver.find_element(By.CSS_SELECTOR, ".link-counter-scroll")
            if scenario == "normal":
                assert "평가 범위 내 위반 미관측" in panel.text and "100 Mbps" in panel.text
                assert "RX Errors 8 8 0" in table.text
            elif scenario == "errors":
                assert "품질 저하 관측" in panel.text and "rx_errors +3" in panel.text
                assert "RX Errors 8 11 3" in table.text
            elif scenario == "reset":
                assert "counter_decreased" in panel.text and "무효 구간" in panel.text
                assert "RX Packets 1,000 5 미측정" in table.text and "데이터 부족" in panel.text
            elif scenario == "carrier_down":
                assert "감지되지 않음 · false" in panel.text and "품질 저하 관측" in panel.text
            else:
                assert "미측정" in panel.text and "구간 유효성 미확인" in panel.text and "데이터 부족" in panel.text
            panel.screenshot(str(output / f"fixture-{scenario}.png"))
            for number in (5, 6): assert "미평가" in driver.find_element(By.CSS_SELECTOR, f'[data-layer="{number}"]').text
        driver.find_element(By.CSS_SELECTOR, ".theme-toggle").click()
        driver.set_window_size(500, 2800)
        assert driver.execute_script("return document.documentElement.scrollWidth<=innerWidth")
        driver.find_element(By.CSS_SELECTOR, ".layer-detail").screenshot(str(output / "fixture-unsupported-narrow.png"))
        driver.execute_script("window.__linkFixture=null")
        driver.set_window_size(1600, 1400)
        nav(" 개요".strip()).click()
        assert "100" in driver.find_element(By.CSS_SELECTOR, ".health-panel").text
        nav("측정 상세").click()
        assert "236 packets" in driver.find_element(By.CSS_SELECTOR, ".measurement-quality").text
        nav("AI 진단").click(); assert driver.find_elements(By.CSS_SELECTOR, ".diagnosis-panel")
        nav("이력").click(); assert driver.find_elements(By.CSS_SELECTOR, ".chart-panel")
        nav("TCP/UDP 성능").click(); assert "미실행" in driver.find_element(By.CSS_SELECTOR, ".performance-panel").text
        assert not driver.execute_script("return __errors")
        assert set(driver.execute_script("return __methods")) == {"GET"}
        result = {"actual_legacy_id":51,"v1_v11_switch":True,"new_fields_fixture_only":True,"labelled_cases":list(fixtures),"l5_l6_unassessed":True,"narrow500_no_page_overflow":True,"existing_five_pages":True,"js_errors":[],"posts":0}
        (root / "reports/link_layer_browser.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        print("PASS live51 legacy/version switch; labelled normal/errors/reset/down/unsupported UI; narrow500; existing5 pages; JS errors0; GET only")
    finally:
        driver.quit()
