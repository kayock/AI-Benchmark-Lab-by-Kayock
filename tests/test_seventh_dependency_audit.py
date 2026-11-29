import importlib.util
from pathlib import Path
import pytest
spec=importlib.util.spec_from_file_location('audit_dependencies',Path(__file__).resolve().parents[1]/'scripts/audit_dependencies.py')
audit=importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)

def test_vulnerability_queries_and_attribution():
    q=audit.queries({'z':'2','a':'1'})
    assert [x['package']['name'] for x in q]==['a','z']
    assert audit.findings(q,{'results':[{}, {'vulns':[{'id':'GHSA-fixture'}]}]})==[
        {'package':'z','version':'2','id':'GHSA-fixture'}]

@pytest.mark.parametrize('response',[{}, {'results':[]}, {'results':[None]}, {'results':[{'error':'unavailable'}]}, {'results':[{'next_page_token':'more'}]}, {'results':[{'vulns':[{}]}]}])
def test_incomplete_or_invalid_audit_fails_closed(response):
    with pytest.raises(ValueError): audit.findings(audit.queries({'a':'1'}),response)

def test_empty_inventory_rejected():
    with pytest.raises(ValueError): audit.queries({})
