"""Read-only live UI regression: uv run --with selenium python frontend/tests/browser_smoke.py.

Uses the existing local API key without printing it. No registration or uploads.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import urllib.request

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.support.ui import Select, WebDriverWait


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--url', default='http://127.0.0.1:3001/')
    parser.add_argument('--screenshots', default='reports/screenshots')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    # Keep this check independent from the application's Python dependencies.
    key = os.environ.get('NETDOCTOR_TEST_KEY')
    if not key:
        value = next(line.split('=', 1)[1].strip() for line in (root / '.env').read_text().splitlines() if line.startswith('AGENT_API_KEY='))
        key = value.strip('\"\'')
    output = root / args.screenshots
    output.mkdir(parents=True, exist_ok=True)
    options = Options()
    options.add_argument('-headless')
    profile_parent = Path.home() / 'snap/firefox/common'
    with tempfile.TemporaryDirectory(prefix='netdoctor-browser-', dir=profile_parent if profile_parent.is_dir() else None) as profile:
        service = Service('/snap/bin/geckodriver', service_args=['--profile-root', profile], log_output=subprocess.DEVNULL)
        driver = webdriver.Firefox(options=options, service=service)
        wait = WebDriverWait(driver, 20)
        try:
            driver.set_window_size(1600, 1100)
            driver.get(args.url)
            wait.until(lambda d: d.find_elements(By.CSS_SELECTOR, '.welcome-state'))
            driver.execute_script('''
                window.__ndErrors = [];
                addEventListener('error', e => window.__ndErrors.push(e.message));
                addEventListener('unhandledrejection', e => window.__ndErrors.push(String(e.reason)));
            ''')
            assert driver.find_element(By.CSS_SELECTOR, '.connection-settings').get_attribute('open')
            driver.find_element(By.ID, 'api-key').send_keys(key)
            driver.find_element(By.CSS_SELECTOR, '.key-form button').click()
            wait.until(lambda d: d.find_elements(By.CSS_SELECTOR, '.agent-strip'))
            assert not driver.find_elements(By.CSS_SELECTOR, '.error-banner')
            assert len(driver.find_elements(By.CSS_SELECTOR, '.kpi-card')) == 6
            assert len(driver.find_elements(By.CSS_SELECTOR, '.chart-panel')) == 6
            assert not driver.find_element(By.CSS_SELECTOR, '.connection-settings').get_attribute('open')
            assert not driver.find_element(By.CSS_SELECTOR, '.health-explanation').get_attribute('open')
            driver.save_screenshot(str(output / 'dashboard-binance-overview.png'))
            print('PASS: real Agent, 6 metrics/charts, hidden key, collapsed evidence, overview screenshot')

            driver.find_elements(By.CSS_SELECTOR, '.category-score')[2].click()
            wait.until(lambda d: d.find_element(By.CSS_SELECTOR, '.health-explanation').get_attribute('open'))
            assert 'DNS' in driver.find_element(By.CSS_SELECTOR, '.score-breakdown h4').text
            print('PASS: category click opens score evidence')

            nav = lambda name: driver.find_element(By.XPATH, f'//nav[@aria-label="대시보드 메뉴"]/button[.//span[text()="{name}"]]')
            nav('이력').click()
            wait.until(lambda d: len(d.find_elements(By.CSS_SELECTOR, '.chart-panel')) == 11)
            assert len(driver.find_elements(By.CSS_SELECTOR, '.table-link')) > 0
            driver.find_element(By.CSS_SELECTOR, '.connection-settings > summary').click()
            selects = driver.find_elements(By.CSS_SELECTOR, '.select-control select')
            Select(selects[1]).select_by_value('100')
            assert len(driver.find_elements(By.CSS_SELECTOR, 'tbody tr')) <= 100
            driver.find_element(By.CSS_SELECTOR, '.connection-settings > summary').click()
            print('PASS: History preserves 7 charts plus 4 condition-grouped performance charts, table, Last 100 filter')

            links = driver.find_elements(By.CSS_SELECTOR, '.table-link')
            representative = next((link for link in links if link.text == '#34'), links[0])
            representative.click()
            wait.until(lambda d: d.find_elements(By.CSS_SELECTOR, '.collector-list'))
            assert '측정 상세' in driver.find_element(By.CSS_SELECTOR, 'nav button[aria-current="page"]').text
            expected_id = driver.find_element(By.CSS_SELECTOR, '.measurement-stamp').text
            assert driver.find_elements(By.CSS_SELECTOR, '.score-breakdown')
            print('PASS: table selection -> Measurement Detail, collectors, deductions')

            driver.find_element(By.CSS_SELECTOR, '.connection-settings > summary').click()
            Select(driver.find_elements(By.CSS_SELECTOR, '.select-control select')[2]).select_by_value('health-score-v1')
            wait.until(lambda d: d.find_element(By.CSS_SELECTOR, '.score-version').text.startswith('health-score-v1 ·'))
            assert expected_id == driver.find_element(By.CSS_SELECTOR, '.measurement-stamp').text
            assert 'v1 · 점수만으로 판단한 상태' in driver.find_element(By.CSS_SELECTOR, '.health-status').text
            driver.find_element(By.CSS_SELECTOR, '.connection-settings > summary').click()
            Select(driver.find_elements(By.CSS_SELECTOR, '.select-control select')[2]).select_by_value('health-score-v1.1')
            wait.until(lambda d: d.find_element(By.CSS_SELECTOR, '.score-version').text.startswith('health-score-v1.1'))
            print('PASS: selected measurement preserved across v1/v1.1 policy switch')

            nav('AI 진단').click()
            wait.until(lambda d: len(d.find_elements(By.CSS_SELECTOR, '.evidence-block')) == 4)
            assert [block.text.splitlines()[1] for block in driver.find_elements(By.CSS_SELECTOR, '.evidence-block')] == ['실측 사실', '규칙 판단 근거', '가능한 원인 · AI 가설', '권장 조치 · AI 제안']
            driver.save_screenshot(str(output / 'dashboard-binance-diagnosis.png'))
            print('PASS: AI screen separates facts/rules/hypotheses/recommendations')

            nav('TCP/UDP 성능').click()
            driver.find_element(By.XPATH, '//button[contains(@class,"table-link") and normalize-space(.)="#43"]').click()
            wait.until(lambda d: '선택 측정 #43' in d.find_element(By.CSS_SELECTOR, '.measurement-stamp').text)
            tcp = driver.find_element(By.CSS_SELECTOR, '[data-protocol="tcp"]')
            udp = driver.find_element(By.CSS_SELECTOR, '[data-protocol="udp"]')
            assert '수집 성공' in tcp.text and '측정 실패' in udp.text and '미측정' in udp.text
            driver.find_element(By.CSS_SELECTOR, '.performance-panel').screenshot(str(output / 'performance-43-partial.png'))
            driver.find_element(By.XPATH, '//button[contains(@class,"table-link") and normalize-space(.)="#45"]').click()
            wait.until(lambda d: '선택 측정 #45' in d.find_element(By.CSS_SELECTOR, '.measurement-stamp').text)
            nav('TCP/UDP 성능').click()
            wait.until(lambda d: len(d.find_elements(By.CSS_SELECTOR, '.protocol-card')) == 2)
            panel = driver.find_element(By.CSS_SELECTOR, '.performance-panel')
            assert '0 / 519' in panel.text and '표본 부족' in panel.text
            assert all('수집 성공' in element.text for element in driver.find_elements(By.CSS_SELECTOR, '.protocol-card'))
            assert '최대 대역폭 시험이 아닙니다' in panel.text
            panel.screenshot(str(output / 'performance-45-success.png'))
            assert driver.find_elements(By.CSS_SELECTOR, '.performance-filter select')
            driver.find_element(By.CSS_SELECTOR, '.performance-history').screenshot(str(output / 'performance-history.png'))
            driver.execute_script('''
                const original = window.fetch;
                window.fetch = async (...args) => {
                    const response = await original(...args);
                    if (String(args[0]).endsWith('/performance-analysis'))
                        window.__ndPerformanceResult = await response.clone().json();
                    return response;
                };
            ''')
            driver.find_element(By.CSS_SELECTOR, '.performance-ai-button').click()
            ai = WebDriverWait(driver, 150).until(lambda d: d.execute_script('return window.__ndPerformanceResult'))
            assert ai['available'] and ai['stored'] is False, ai.get('error')
            request = urllib.request.Request(args.url.rstrip('/') + '/api/v1/measurements/45', headers={'X-NetDoctor-Key': key})
            with urllib.request.urlopen(request, timeout=10) as response:
                stored = json.load(response)['metrics']['throughput']
            facts = ai['analysis']['measured_facts']
            allowed = {'tcp_sender_mbps', 'tcp_receiver_mbps', 'tcp_retransmits', 'tcp_duration_seconds',
                       'udp_sender_mbps', 'udp_receiver_mbps', 'udp_jitter_ms', 'udp_loss_pct', 'udp_lost_packets',
                       'udp_total_packets', 'udp_receiver_packets', 'udp_duration_seconds'}
            assert len(facts) == len(allowed)
            for fact in facts:
                path, value = fact.split('=', 1)
                field = path.removeprefix('throughput.')
                assert field in allowed and str(stored[field]) == value, fact
            (output / 'performance-45-ai-response.json').write_text(json.dumps(ai, ensure_ascii=False, indent=2) + '\n')
            assert 'LOW' in driver.find_element(By.CSS_SELECTOR, '.performance-ai-result').text
            driver.find_element(By.CSS_SELECTOR, '.performance-ai-result').screenshot(str(output / 'performance-45-ai.png'))
            print('PASS: #43 partial failure, #45 measured success/short-test, grouped History, actual non-saving AI')

            nav('개요').click()
            driver.find_element(By.CSS_SELECTOR, '.theme-toggle').click()
            wait.until(lambda d: 'dark' not in d.find_element(By.TAG_NAME, 'html').get_attribute('class').split())
            for width in (1600, 1024):
                driver.set_window_size(width, 1000)
                try:
                    wait.until(lambda d: d.execute_script('return document.documentElement.scrollWidth <= window.innerWidth'))
                except Exception:
                    print(driver.execute_script('return Array.from(document.querySelectorAll("main *")).filter(e => e.getBoundingClientRect().right > innerWidth + 1).slice(0,12).map(e => ({tag:e.tagName, class:e.className, right:e.getBoundingClientRect().right}))'))
                    raise
                print('PASS viewport:', driver.execute_script('return {width: innerWidth, documentWidth: document.documentElement.scrollWidth}'))
            # A real 390px iframe viewport avoids Firefox's 500px window minimum.
            driver.set_window_size(1600, 1100)
            driver.execute_script('''
                const frame = document.createElement('iframe');
                frame.id = 'mobile-ui-check'; frame.src = location.href;
                frame.style.cssText = 'position:fixed;left:0;top:0;width:390px;height:900px;border:0;z-index:9999;background:white';
                document.body.append(frame);
            ''')
            frame = driver.find_element(By.ID, 'mobile-ui-check')
            driver.switch_to.frame(frame)
            wait.until(lambda d: d.find_elements(By.CSS_SELECTOR, '.agent-strip'))
            assert driver.execute_script('return innerWidth') == 390
            wait.until(lambda d: d.execute_script('return document.documentElement.scrollWidth <= innerWidth'))
            nav('TCP/UDP 성능').click()
            wait.until(lambda d: d.find_elements(By.CSS_SELECTOR, '.protocol-card'))
            wait.until(lambda d: d.execute_script('return document.documentElement.scrollWidth <= innerWidth'))
            driver.switch_to.default_content()
            frame.screenshot(str(output / 'dashboard-binance-mobile.png'))
            driver.execute_script('document.getElementById("mobile-ui-check").remove()')
            assert not driver.execute_script('return window.__ndErrors')
            print('PASS: light theme; no document overflow at desktop/tablet/mobile widths')

            driver.set_window_size(1600, 1100)
            driver.find_element(By.CSS_SELECTOR, '.button.primary').click()
            wait.until(lambda d: not d.find_elements(By.CSS_SELECTOR, '.loading-banner'))
            assert not driver.find_elements(By.CSS_SELECTOR, '.error-banner')
            driver.find_element(By.CSS_SELECTOR, '.connection-settings > summary').click()
            key_input = driver.find_element(By.ID, 'api-key')
            key_input.send_keys(Keys.CONTROL, 'a')
            key_input.send_keys(Keys.BACKSPACE)
            key_input.send_keys('intentionally-invalid-ui-test-key')
            driver.find_element(By.CSS_SELECTOR, '.key-form button').click()
            wait.until(lambda d: d.find_elements(By.CSS_SELECTOR, '.error-banner'))
            assert '마지막으로 불러온 데이터' in driver.find_element(By.CSS_SELECTOR, '.error-banner').text
            print('PASS: refresh and invalid-key Error preserve explicit stale-data notice')

            # Restore the known-good session without retyping private credentials.
            driver.execute_script('sessionStorage.setItem("netdoctor-key", arguments[0]);', key)
            driver.refresh()
            wait.until(lambda d: d.find_elements(By.CSS_SELECTOR, '.agent-strip'))
            assert not driver.find_elements(By.CSS_SELECTOR, '.error-banner')
            driver.execute_script('''
                const original = window.fetch;
                window.fetch = (...args) => new Promise(resolve => setTimeout(resolve, 800)).then(() => original(...args));
            ''')
            driver.find_element(By.CSS_SELECTOR, '.button.primary').click()
            wait.until(lambda d: d.find_elements(By.CSS_SELECTOR, '.loading-banner'))
            wait.until(lambda d: not d.find_elements(By.CSS_SELECTOR, '.loading-banner'))
            print('PASS: Loading state with browser-only delayed GET responses')

            driver.execute_script('''
                const original = window.fetch;
                window.fetch = (...args) => String(args[0]).endsWith('/agents')
                    ? Promise.resolve(new Response('[]', {headers: {'Content-Type': 'application/json'}}))
                    : original(...args);
            ''')
            driver.find_element(By.CSS_SELECTOR, '.button.primary').click()
            wait.until(lambda d: '등록된 Agent가 없습니다' in d.find_element(By.CSS_SELECTOR, '.empty-state').text)
            assert not driver.find_elements(By.CSS_SELECTOR, '.kpi-card')
            print('PASS: Empty state with browser-only empty GET response; no DB writes')
        finally:
            driver.quit()


if __name__ == '__main__':
    main()
