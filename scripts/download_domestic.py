"""Download the public portal's permitted 50,000-row export, no API key required."""
import argparse,json,urllib.request,urllib.parse
from pathlib import Path
BASE='https://www.data.go.kr'

def fetch(url):
    with urllib.request.urlopen(url,timeout=60) as response:return response.read()

def main():
    parser=argparse.ArgumentParser();parser.add_argument('output',type=Path);args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    header=fetch(BASE+'/download/columList.json?pk=15100064&ext=JSON');meta=json.loads(header)
    (args.output/'food-header.json').write_bytes(header)
    total=min(int(meta['totalCount']),50000)
    for page in range(1,(total+9999)//10000+1):
        params={key:meta['tableVO'][key] for key in ('colNmList','svcTableNm')}
        params.update(totalCount=total,perPage=10000,page=page,publicDataPk='15100064')
        data=fetch(BASE+'/download/standard.json?'+urllib.parse.urlencode(params,doseq=True))
        rows=json.loads(data)
        if not isinstance(rows,list):raise ValueError('Unexpected download format')
        (args.output/f'foods-{page}.json').write_bytes(data)
        print(f'{page}: {len(rows)} rows')
if __name__=='__main__':main()
