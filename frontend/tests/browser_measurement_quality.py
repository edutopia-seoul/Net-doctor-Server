"""GET-only live regression plus clearly labelled in-browser fixture; no DB uploads."""
import json
from pathlib import Path
import subprocess
import tempfile

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.support.ui import WebDriverWait


root = Path(__file__).resolve().parents[2]
output = root / "reports/screenshots/measurement-quality"
output.mkdir(parents=True, exist_ok=True)
key = next(line.split("=", 1)[1].strip().strip("\"'") for line in (root / ".env").read_text().splitlines() if line.startswith("AGENT_API_KEY="))
fixture = json.loads((root / "backend/tests/fixtures/measurement_quality.json").read_text())
dns = fixture["metrics"]["dns"]
dns.update(google_ms=None, query_success={"system": True, "google": False, "cloudflare": False})
dns["resolver_results"]["google"] = {"status": "connection_refused", "rcode": None, "transport": "tcp"}
dns["resolver_results"]["cloudflare"] = {"status": "dns_error", "rcode": "REFUSED", "transport": "udp"}
options = Options()
options.add_argument("-headless")
with tempfile.TemporaryDirectory(prefix="netdoctor-quality-", dir=Path.home() / "snap/firefox/common") as profile:
    service = Service("/snap/bin/geckodriver", service_args=["--profile-root", profile], log_output=subprocess.DEVNULL)
    driver = webdriver.Firefox(options=options, service=service)
    wait = WebDriverWait(driver, 25)
    try:
        driver.set_window_size(1600, 1200)
        driver.get("http://127.0.0.1:3001/")
        driver.execute_script('window.__errors=[]; addEventListener("error",e=>__errors.push(e.message)); addEventListener("unhandledrejection",e=>__errors.push(String(e.reason)));')
        wait.until(lambda d: d.find_elements(By.ID, "api-key"))
        driver.find_element(By.ID, "api-key").send_keys(key)
        driver.find_element(By.CSS_SELECTOR, ".key-form button").click()
        wait.until(lambda d: d.find_elements(By.CSS_SELECTOR, ".agent-strip"))
        for mid in (43, 45, 46, 50):
            driver.find_element(By.XPATH, f'//button[contains(@class,"table-link") and normalize-space(.)="#{mid}"]').click()
            panel = wait.until(lambda d: d.find_element(By.CSS_SELECTOR, ".measurement-quality"))
            assert "미측정" in panel.text and "상태 미제공" in panel.text
            assert "통계적 신뢰성" in panel.text
            performance = driver.find_element(By.CSS_SELECTOR, ".performance-panel").text
            assert ("측정 실패" in performance) if mid == 43 else ("수집 성공" in performance)
        panel.screenshot(str(output / "live-50-legacy-quality.png"))
        driver.find_element(By.XPATH, '//nav/button[.//span[text()="이력"]]').click()
        wait.until(lambda d: d.find_elements(By.CSS_SELECTOR, ".performance-history"))
        assert not driver.find_elements(By.CSS_SELECTOR, ".error-banner")

        # Supply only quality fields to this browser's GET responses; never send a POST.
        driver.execute_script("""
          const metrics = arguments[0], original = window.fetch.bind(window);
          window.__requests=[];
          window.fetch = async (url, options) => {
            const method = options?.method || 'GET';
            window.__requests.push(method);
            if (method !== 'GET') throw new Error('browser quality check prohibits writes');
            const response = await original(url, options);
            if (!String(url).includes('/api/v1/')) return response;
            const body = await response.clone().json();
            const patch = row => {
              const m = row.measurement || row;
              if (m.id === 50 && m.metrics) {
                m.metrics = {...m.metrics, dns: metrics.dns, tcp: metrics.tcp};
              }
            };
            (Array.isArray(body) ? body : [body]).forEach(patch);
            return new Response(JSON.stringify(body), {status: response.status, headers: response.headers});
          };
        """, fixture["metrics"])
        driver.find_element(By.CSS_SELECTOR, ".top-actions .primary").click()
        wait.until(lambda d: not d.find_elements(By.CSS_SELECTOR, ".loading-banner"))
        driver.find_element(By.XPATH, '//button[contains(@class,"table-link") and normalize-space(.)="#50"]').click()
        wait.until(lambda d: "전송 연결 거부" in d.find_element(By.CSS_SELECTOR, ".measurement-quality").text)
        panel = driver.find_element(By.CSS_SELECTOR, ".measurement-quality")
        driver.execute_script("""
          const label=document.createElement('p');
          label.textContent='UI 검증 Fixture · 운영 실측 데이터가 아닙니다';
          label.className='notice'; arguments[0].prepend(label);
        """, panel)
        assert "0 ms" in panel.text and "REFUSED" in panel.text
        assert "30 packets" in panel.text and "200 packets" in panel.text
        assert "20 / 20" in panel.text and "작은 표본" in panel.text
        if driver.execute_script("return document.documentElement.classList.contains('dark')"):
            driver.find_element(By.CSS_SELECTOR, ".theme-toggle").click()
        panel.screenshot(str(output / "fixture-quality-light.png"))
        driver.find_element(By.CSS_SELECTOR, ".theme-toggle").click()
        panel.screenshot(str(output / "fixture-quality-dark.png"))
        driver.set_window_size(500, 3600)
        assert driver.execute_script("return document.documentElement.scrollWidth <= window.innerWidth")
        panel.screenshot(str(output / "fixture-quality-mobile.png"))
        assert not driver.execute_script("return window.__errors")
        assert set(driver.execute_script("return window.__requests")) == {"GET"}
        result = {"live_legacy_ids": [43, 45, 46, 50], "history": True, "fixture_only_in_browser": True,
                  "fixture_labels_visible": True, "light_dark_mobile": True,
                  "narrow_viewport_width": driver.execute_script("return window.innerWidth"), "js_errors": [], "writes": 0}
        (root / "reports/measurement_quality_browser.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        print("PASS: live legacy/Performance/History; labelled quality fixture light/dark/mobile; GET only, JS errors=0")
    finally:
        driver.quit()
