"""CI-only vulnerability lookup of the verified installed package inventory."""
import json
import sys
import urllib.request
from pathlib import Path

MAX_RESPONSE=8*1024*1024

def queries(packages):
    if not isinstance(packages,dict) or not packages or len(packages)>500:
        raise ValueError('Invalid package inventory')
    if any(not isinstance(k,str) or not k or not isinstance(v,str) or not v for k,v in packages.items()):
        raise ValueError('Invalid package identity')
    return [{'package':{'name':name,'ecosystem':'PyPI'},'version':version}
            for name,version in sorted(packages.items())]

def findings(requests,response):
    results=response.get('results') if isinstance(response,dict) else None
    if not isinstance(results,list) or len(results)!=len(requests):
        raise ValueError('Incomplete vulnerability response')
    found=[]
    for query,result in zip(requests,results):
        if not isinstance(result,dict) or 'error' in result:
            raise ValueError('Invalid vulnerability result')
        if result.get('next_page_token'):
            raise ValueError('Incomplete paginated vulnerability result')
        vulns=result.get('vulns',[])
        if not isinstance(vulns,list): raise ValueError('Invalid vulnerability list')
        for vuln in vulns:
            if not isinstance(vuln,dict) or not isinstance(vuln.get('id'),str) or not vuln['id']:
                raise ValueError('Invalid vulnerability identity')
            found.append({'package':query['package']['name'],'version':query['version'],'id':vuln['id']})
    return found

def audit(packages):
    items=queries(packages)
    request=urllib.request.Request('https://api.osv.dev/v1/querybatch',
        data=json.dumps({'queries':items}).encode(),headers={'Content-Type':'application/json'},method='POST')
    with urllib.request.urlopen(request,timeout=60) as response:
        payload=response.read(MAX_RESPONSE+1)
    if len(payload)>MAX_RESPONSE: raise ValueError('Vulnerability response exceeds limit')
    return findings(items,json.loads(payload))

def main():
    marker=Path(sys.argv[1])
    packages=json.loads(marker.read_text(encoding='utf-8'))['packages']
    result={'source':'OSV PyPI querybatch','packages':packages,'findings':audit(packages)}
    print(json.dumps(result,indent=2,sort_keys=True))
    if result['findings']: raise SystemExit(1)

if __name__=='__main__': main()
