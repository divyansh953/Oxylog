"""Run from the project root with Playwright and Chrome installed. No board required."""
from http.server import ThreadingHTTPServer
from pathlib import Path
import json
import sys
import tempfile
import threading
import time

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from runtime import handler, Settings, Monitor


def local(page, folder):
    path = folder / 'monitor.sqlite3'
    app = Monitor(path)
    settings = Settings(folder / 'settings.json')
    status = dict(ports=[], usb='Waiting for Uno', connectedPort=None, email='Not configured',
                  sync='Disabled', canFlash=False)
    server = ThreadingHTTPServer(('127.0.0.1', 0), handler(app, status, settings, {}, path))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f'http://127.0.0.1:{server.server_port}'
    try:
        page.goto(url)
        expect(page.locator('#state')).to_have_text('Waiting')
        assert page.request.get(url+'/secrets/host.json').status == 404
        assert page.request.post(url+'/settings', data={}).status == 403
        page.click('#settings')
        expect(page.locator('#flash')).to_be_disabled()
        page.fill('[name=limit]', '500')
        page.fill('[name=jump]', '110')
        page.check('[name=ready]')
        page.click('#rules .primary')
        expect(page.locator('#rules')).to_be_hidden()
        assert app.ready
        status.update(usb='Connected', connectedPort='COM7', ports=['COM7'])
        for i, val in enumerate([130]*5+[610]):
            app.receive(f'{i},{val}', time.time()-5+i)
        expect(page.locator('#state')).to_have_text('Active alert')
        expect(page.locator('#value')).to_have_text('610')
        expect(page.locator('#entries tr')).to_have_count(1)
        with page.expect_download() as csv:
            page.click('#export')
        assert len(csv.value.path().read_text().splitlines()) == 7
        status.update(usb='Disconnected', connectedPort=None, ports=[])
        expect(page.locator('#state')).to_have_text('Stale')
        print('Local settings, isolation, chart, CSV and disconnection passed')
    finally:
        server.shutdown()
        server.server_close()
        app.close()


def demo(page, target):
    page.goto(target)
    expect(page.locator('#mode')).to_have_text('Sample data')
    page.click('[data-range="60"]')
    page.click('#simulate')
    expect(page.locator('#state')).to_have_text('Active alert')
    page.click('#seeAll')
    page.select_option('#filter', label='Active')
    expect(page.locator('#entries tr')).to_have_count(1)
    page.set_viewport_size(dict(width=375, height=812))
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    with page.expect_download() as csv:
        page.click('#export')
    assert 'raw_adc' in csv.value.path().read_text()
    print('Demo spike, history filter, export and small viewport passed')


def team(page):
    config = json.loads((ROOT/'secrets/host.json').read_text())
    page.goto(config['url'])
    page.fill('#signin input', (ROOT/'secrets/owner.txt').read_text().strip())
    page.click('#signin button')
    expect(page.locator('#panel')).to_be_visible(timeout=30000)
    page.get_by_text('Sign out', exact=True).click()
    expect(page.locator('#signin')).to_be_visible()
    print('Private team sign in and sign out passed')


if __name__ == '__main__':
    with sync_playwright() as pw, tempfile.TemporaryDirectory() as folder:
        browser = pw.chromium.launch(channel='chrome', headless=True)
        page = browser.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        local(page, Path(folder))
        demo(page, 'https://divyansh953.github.io/Oxylog/' if '--public' in sys.argv
             else (ROOT / 'web/index.html').as_uri())
        if '--team' in sys.argv:
            team(page)
        browser.close()
        assert not errors, errors
