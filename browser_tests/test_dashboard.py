"""Actual browser smoke coverage against the application and isolated fixture DB."""
import os
import socket
import subprocess
import sys
import time
import pytest
import requests
from playwright.sync_api import sync_playwright, expect

@pytest.fixture
def dashboard(tmp_path):
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        port=s.getsockname()[1]
    base=f'http://127.0.0.1:{port}'
    proc=subprocess.Popen([sys.executable,'-m','uvicorn','lab.app:app','--host','127.0.0.1','--port',str(port)],env={**os.environ,'LAB_DATA':str(tmp_path)},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            if proc.poll() is not None: pytest.fail('Application exited before startup')
            try:
                if requests.get(base+'/api/version',timeout=1).ok: break
            except requests.RequestException: pass
            time.sleep(.1)
        else: pytest.fail('Application startup timed out')
        yield base
    finally:
        proc.terminate()
        try: proc.wait(timeout=15)
        except subprocess.TimeoutExpired: proc.kill(); proc.wait()

def test_dashboard_navigation_and_queue_form(dashboard):
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page()
        errors=[]
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.goto(dashboard)
        expect(page.locator('#appVersion')).not_to_be_empty()
        page.get_by_role('button',name='Benchmark',exact=True).click()
        expect(page.locator('#targetEp option').first).to_be_attached()
        page.locator('#targetModel').fill('fixture-model')
        page.get_by_role('button',name='Add target',exact=True).click()
        expect(page.locator('#targets')).to_contain_text('fixture-model')
        page.get_by_role('button',name='Results',exact=True).click()
        expect(page.locator('#historyPage')).to_contain_text('/ 0')
        page.get_by_role('button',name='Backends',exact=True).click()
        expect(page.get_by_role('button',name='Launch managed server')).to_be_visible()
        expect(page.get_by_role('button',name='Run fresh/resident experiment')).to_be_visible()
        assert not errors
        browser.close()
