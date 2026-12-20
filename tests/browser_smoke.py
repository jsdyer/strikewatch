"""Exercise the built project, including nested URLs and the calendar file."""
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import sync_playwright
import os, tempfile, threading, json,shutil

ROOT=Path(__file__).resolve().parents[1]
class Quiet(SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
def check():
    with tempfile.TemporaryDirectory() as tmp,sync_playwright() as pw:
        shutil.copytree(ROOT/'dist',Path(tmp)/'strikewatch')
        server=ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=tmp))
        threading.Thread(target=server.serve_forever,daemon=True).start()
        base=f'http://127.0.0.1:{server.server_port}/strikewatch/'
        shots=ROOT/'browser-checks';shots.mkdir(exist_ok=True)
        b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM'))
        for w in [320,390,1280]:
            p=b.new_page(viewport={'width':w,'height':880})
            errors=[]
            p.set_default_timeout(4500)
            p.route('**/assets/tool-metrics.js',lambda r:r.fulfill(status=200,body=''))
            p.on('pageerror',lambda err:errors.append(str(err)))
            def clean():
                assert not errors,errors
                assert p.evaluate("document.documentElement.scrollWidth <= innerWidth"),(w,p.url)
            p.goto(base)
            assert 'Strike Watch Canada'==p.inner_text('h1')
            clean()
            p.screenshot(path=shots/f'home-{w}.png')
            assert p.locator('#services ~ [data-coolcode-commitments]').count() == 1
            assert not p.is_visible('#list')
            p.locator('#updates > summary').press('Enter')
            assert p.is_visible('#list')
            p.select_option('#sector','Mail & parcels')
            assert p.is_visible('#cupw') and not p.is_visible('#porter')
            p.click('#expand')
            assert p.is_visible('#cupw .impact') and p.is_visible('#canada-post .impact')
            assert not p.locator('#porter').evaluate('el=>el.open')
            p.click('#expand')
            assert not p.is_visible('#cupw .impact')
            p.click('#reset')
            assert p.is_visible('#porter')
            p.locator('#updates > summary').click()
            p.fill('#query','Montreal');assert p.locator('#montreal').is_visible()
            p.fill('#query','<img onerror>');assert p.locator('#empty').is_visible()
            p.click('#reset');p.select_option('#kind','vote');assert p.locator('#burlington-transit').is_visible()
            p.locator('#burlington-transit>summary').click()
            assert p.locator('#burlington-transit .action').is_visible()
            clean()
            p.click('#reset')
            assert 'tentative deal' in p.locator('.spotlight h2').inner_text()
            assert p.locator('#upcoming a[href*="porter-airlines"]').count()==0
            assert p.locator('#porter').get_attribute('data-stage')=='deal'
            p.click('.cta')
            p.wait_for_url('**/porter-airlines/#dates')
            assert p.locator('#trip div').count()==2
            p.fill('#out','2026-12-17')
            p.fill('#back','2026-12-15')
            assert 'on or after' in p.inner_text('#trip')
            p.fill('#back','2026-12-17')
            assert p.locator('#airport option').count()>=32
            assert 'earliest' not in p.inner_text('#trip')
            assert 'strike' not in p.inner_text('#trip')
            assert 'tentative agreement' in p.inner_text('#timeline').lower()
            p.select_option('#airport','CYHZ')
            assert 'CYHZ' in p.locator('#pipes a').first.get_attribute('href')
            clean()
            p.screenshot(path=shots/f'dates-{w}.png')
            p.click('.reminder summary')
            with p.expect_download() as d:p.click('#save')
            assert 'https://coolcode.ca/strikewatch/porter-airlines/' in d.value.path().read_text()
            p.click('a[href*="contract=Porter"]');p.wait_for_url('**/*#calendar')
            assert p.input_value('#employer')=='Porter'
            assert p.locator('[data-contract]:visible').count()>=1
            clean()
            p.click('#clear')
            if p.locator('#load').is_visible():
                n=p.locator('[data-contract]:visible').count();p.click('#load')
                assert p.locator('[data-contract]:visible').count()>n
            p.goto(base+'#services')
            assert p.is_visible('#list')
            p.fill('#query','Porter')
            p.goto(base+'#montreal')
            assert p.locator('#montreal .inside').is_visible()
            clean()
            for sub in ('canada-post','westjet','federal-public-service'):
                p.goto(base+sub+'/')
                assert p.locator('section.entry').count()>=2
                if sub=='canada-post':
                    assert '92% of votes received' in p.inner_text('#canada-post .case-summary')
                    assert p.locator('#canada-post .timeline a').first.get_attribute('href')=='https://cpaa-acmpa.ca/wp/'
                    assert 'Check CPAA for any new result' not in p.inner_text('body')
                    assert '92%' not in p.inner_text('#cupw')
                assert p.locator('link[rel=canonical]').get_attribute('href')=='https://coolcode.ca/strikewatch/'+sub+'/'
                clean()
            p.click('.navlinks a[href$="history/"]')
            p.wait_for_url('**/strikewatch/history/')
            assert 'Canadian strike history'==p.inner_text('h1')
            assert p.locator('#past-list details').count()==len(json.loads((ROOT/'web/data/history.json').read_text())['cases'])
            assert p.locator('.bars .later').count()==4 and '412' in p.inner_text('.recovery')
            clean()
            p.screenshot(path=shots/f'history-{w}.png')
            p.click('[data-group="Mail"]')
            p.fill('#past-search','Canada Post 1981')
            assert p.locator('.past-case:visible').count()==1
            p.click('#canada-post-1981 summary')
            assert 'maternity' in p.inner_text('#canada-post-1981 .case-body')
            clean()
            p.fill('#past-search','never-a-match')
            assert p.is_visible('#past-empty')
            p.click('a[href="#westjet-2024"]')
            p.wait_for_selector('#westjet-2024 .case-body')
            clean()
            p.click('[data-group="Transit"]')
            p.fill('#past-search','Montreal')
            assert p.is_visible('#montreal-stm-2025')
            p.click('#past-reset')
            p.select_option('#past-order','oldest')
            cases=p.locator('.case-year').all_text_contents()
            assert cases==sorted(cases)
            p.goto(base+'history/#fraser-valley-2023')
            p.reload()
            assert p.is_visible('#fraser-valley-2023 .case-body')
            p.click('#fraser-valley-2023 a.compare')
            p.wait_for_selector('#ottawa-oc-transpo-2008 .case-body')
            assert p.is_visible('#fraser-valley-2023 .case-body')
            p.go_back()
            p.wait_for_url('**/history/#fraser-valley-2023')
            assert not p.locator('.spotlight').count()
            clean()
            p.click('a[href="#bargaining"] >> nth=0')
            assert '6 days after' in p.inner_text('#deal-timing')
            assert p.input_value('#deal-select')=='00506-15'
            if not p.is_visible('#deal-search'):
                p.click('#deal-filters summary')
            p.select_option('#deal-previous','linked')
            assert p.locator('#deal-select option').count()==15
            p.select_option('#deal-select','10860-14')
            assert '1 day before' in p.inner_text('#deal-timing')
            p.fill('#deal-search','<img onerror>')
            assert not p.is_visible('#deal-result')
            p.click('#deal-reset')
            p.fill('#deal-search','montreal')
            assert 'Montréal' in p.inner_text('#deal-result')
            p.click('#deal-reset')
            p.select_option('#deal-select','12740-08')
            assert 'already ended' in p.inner_text('#deal-timing')
            assert 'Unlisted' in p.inner_text('#deal-raises')
            p.select_option('#deal-select','09829-08')
            assert '0.0%' in p.inner_text('#deal-raises')
            p.click('.shortcuts a[href="#deal-13008-10"]')
            p.wait_for_function("document.querySelector('#deal-select').value==='13008-10'")
            p.reload()
            assert 'Air Canada' in p.inner_text('#deal-name')
            assert '12.0%' in p.inner_text('#deal-raises')
            assert '1.8%' in p.inner_text('#deal-cpi')
            assert p.get_attribute('#deal-wage','href')=='https://coolcode.ca/wagewindow/?cpi=Canada&from=2025-02&to=2026-02#raise-form'
            assert p.locator('#sector-table tbody tr').count()==10
            p.click('#sector-follow')
            assert p.input_value('#sector-select')=='Transportation'
            clean()
            p.evaluate("document.getElementById('bargaining').scrollIntoView()")
            p.screenshot(path=shots/f'ledger-{w}.png')
            p.click('#deal-links a[href="#air-canada-2025"]')
            p.wait_for_selector('#air-canada-2025 .case-body')
            p.click('#air-canada-2025 a[href="#deal-13008-10"]')
            assert p.input_value('#deal-select')=='13008-10'
            clean()
            p.close()
            print('Verified',w)
        b.close();server.shutdown()
if __name__=='__main__':check()
