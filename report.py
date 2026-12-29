import json
from pathlib import Path
p=Path(__file__).resolve().parent/'pending.json'
d=json.loads(p.read_text('utf-8'))
print('# 공고 수집 결과\n\n- 검증된 항목: '+str(d['verifiedItems'])+'\n- 확인된 출처: '+str(d['successfulSources']))
print('\n## 검토 필요 (공개 사이트에는 미게시)')
for i in d['review']:
    title=i['title'].replace('[','').replace(']','').replace('<','').replace('>','')
    print(f"- [{title}]({i['url']}) — {i['reason']}")
print('\n## 접근/검증 문제')
for i in d['errors']:
    source=str(i['source']).replace('<','').replace('>','')
    # avoid dumping private or arbitrary raw error text into summary
    print(f'- {source} — 확인 필요')
