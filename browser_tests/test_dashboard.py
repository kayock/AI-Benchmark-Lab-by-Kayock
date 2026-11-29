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


def test_model_preflight_and_context_selection(dashboard):
    # Intercept only external backend inspection; the application and other
    # API requests are real. No installed model or paid endpoint is needed.
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page()
        errors=[]
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.route('**/api/preflight/*',lambda route:route.fulfill(json={'models':[{'id':'exact-model:fixture','context':16384,'state':'loaded'}],'note':'Fixture backend inspection'}))
        page.goto(dashboard)
        page.get_by_role('button',name='Benchmark',exact=True).click()
        expect(page.locator('#targetEp option').first).to_be_attached()
        page.get_by_role('button',name='Find exact model IDs').click()
        expect(page.locator('#liveModel option')).to_have_count(2)
        page.once('dialog',lambda dialog:dialog.dismiss())
        page.locator('#liveModel').select_option('0')
        expect(page.locator('#targetModel')).to_have_value('exact-model:fixture')
        import json
        assert json.loads(page.locator('#settings').input_value())['context']==4096
        page.locator('#liveModel').select_option('')
        page.once('dialog',lambda dialog:dialog.accept())
        page.locator('#liveModel').select_option('0')
        assert json.loads(page.locator('#settings').input_value())['context']==16384
        page.get_by_role('button',name='Add target',exact=True).click()
        expect(page.locator('#targets')).to_contain_text('exact-model:fixture')
        assert not errors
        browser.close()

def test_history_pagination_and_detail(dashboard):
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page()
        def history(route):
            offset=50 if 'offset=50' in route.request.url else 0
            items=[{'id':str(i),'kind':'run','model':'fixture-'+str(i),'category':'math','status':'success','score':1} for i in range(offset,min(51,offset+50))]
            route.fulfill(json={'items':items,'total':51,'offset':offset,'limit':50})
        page.route('**/api/runs/page?*',history)
        page.route('**/api/runs/detail/run/*',lambda route:route.fulfill(json={'response':'fixture detail'}))
        page.goto(dashboard)
        page.get_by_role('button',name='Results',exact=True).click()
        expect(page.locator('#historyPage')).to_contain_text('1–50 / 51')
        page.get_by_role('button',name='Details',exact=True).first.click()
        expect(page.locator('#detail')).to_contain_text('fixture detail')
        page.get_by_role('button',name='Next',exact=True).click()
        expect(page.locator('#historyPage')).to_contain_text('51–51 / 51')
        expect(page.locator('#detail')).to_be_empty()
        expect(page.locator('#runs')).to_contain_text('fixture-50')
        page.get_by_role('button',name='Previous',exact=True).click()
        expect(page.locator('#historyPage')).to_contain_text('1–50 / 51')
        browser.close()

def test_catalog_actions_use_stable_model_id(dashboard):
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page()
        models=[{'id':'hf:one','name':'One','source':'huggingface','url':'https://huggingface.co/one','size':100},{'id':'hf:two','name':'Two','source':'huggingface','url':'https://huggingface.co/two','size':100}]
        page.route('**/api/models',lambda route:route.fulfill(json=models))
        requests_seen=[]
        def reset(route):
            requests_seen.append(route.request.post_data_json)
            route.fulfill(json={'removed':[]})
        page.route('**/api/downloads/reset',reset)
        page.on('dialog',lambda dialog:dialog.accept())
        page.goto(dashboard)
        page.get_by_role('button',name='Discovery',exact=True).click()
        expect(page.locator('button[data-model="hf:one"]').first).to_be_attached()
        page.locator('#models details').first.evaluate('(el)=>el.open=true')
        # Mutate the in-memory order without rerendering the original button.
        page.evaluate('catalog.reverse()')
        page.locator('button[data-model="hf:one"]').filter(has_text='Reset partial files').click()
        assert requests_seen==[{'id':'hf:one','confirm':True}]
        browser.close()

def test_seeded_queue_submission(dashboard):
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page()
        submitted=[]
        def submit(route):
            submitted.append(route.request.post_data_json)
            route.fulfill(json={'id':'fixture'})
        page.route('**/api/jobs',submit)
        page.goto(dashboard)
        page.get_by_role('button',name='Benchmark',exact=True).click()
        expect(page.locator('#targetEp option').first).to_be_attached()
        page.locator('#targetModel').fill('fixture-model')
        page.locator('#orderSeed').fill('0')
        page.get_by_role('button',name='Run selected model',exact=True).click()
        expect(page.locator('#notice')).to_contain_text('Benchmark queued')
        assert submitted[0]['order_seed']==0
        browser.close()

def test_endpoint_refresh_does_not_replace_search_catalog(dashboard):
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page()
        page.route('**/api/models',lambda route:route.fulfill(json=[{'id':'stored','name':'Stored fixture','source':'local-gguf'}]))
        page.route('**/api/discover?*',lambda route:route.fulfill(json=[{'id':'search','name':'Search fixture','source':'huggingface'}]))
        page.goto(dashboard)
        page.get_by_role('button',name='Discovery',exact=True).click()
        expect(page.locator('#models')).to_contain_text('Stored fixture')
        page.evaluate('discover()')
        expect(page.locator('#models')).to_contain_text('Search fixture')
        page.evaluate('loadEndpoints()')
        expect(page.locator('#models')).to_contain_text('Search fixture')
        assert page.evaluate('storedCatalog[0].id')=='stored'
        browser.close()

def test_custom_optimization_forwards_cases(dashboard):
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page()
        submitted=[]
        def submit(route):
            submitted.append(route.request.post_data_json)
            route.fulfill(json={'id':'fixture'})
        page.route('**/api/optimization',submit)
        page.on('dialog',lambda dialog:dialog.accept())
        page.goto(dashboard)
        page.get_by_role('button',name='Benchmark',exact=True).click()
        expect(page.locator('#targetEp option').first).to_be_attached()
        page.locator('#targetModel').fill('fixture-model')
        page.locator('#mode').select_option('custom')
        page.get_by_text('Custom cases (category, prompt, expected answer or null)',exact=True).click()
        expect(page.locator('#custom')).to_be_visible()
        page.locator('#custom').fill('[["math","Return 2","2"]]')
        page.get_by_role('button',name='Run verified optimization sweep',exact=True).click()
        expect(page.locator('#notice')).to_contain_text('Optimization queued')
        assert submitted[0]['cases']==[['math','Return 2','2']]
        browser.close()

def test_catalog_request_coalescing(dashboard):
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page()
        calls=[]
        def models(route):
            calls.append(route.request.url)
            route.fulfill(json=[{'id':'stored','name':'Stored fixture','source':'local-gguf'}])
        page.route('**/api/models',models)
        page.goto(dashboard)
        page.evaluate('Promise.all([fetchStoredModels(),fetchStoredModels(),fetchStoredModels()])')
        assert len(calls)==1
        browser.close()

def test_download_poll_preserves_search_and_refreshes_once(dashboard):
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page()
        calls=[]
        def models(route):
            calls.append(route.request.url)
            route.fulfill(json=[{'id':'one','name':'Updated fixture','source':'huggingface','download_evidence':{'verified':True}}])
        page.route('**/api/models',models)
        page.route('**/api/downloads/status',lambda route:route.fulfill(json={'status':'completed','id':'one','transfer_id':'fixture-transfer'}))
        page.goto(dashboard)
        page.evaluate("""async()=>{catalog=[{id:'one',name:'Search fixture',source:'huggingface'},{id:'two',name:'Other result',source:'huggingface'}];await pollGGUF();await pollGGUF()}""")
        assert page.evaluate('catalog.map(m=>m.name)')==['Updated fixture','Other result']
        assert len(calls)==1
        browser.close()
