"""C-ALL TECH public-notice synchronizer. No AI, no sign-in, no paid API.
Only a clearly verified official notice is automatically published. Other notices are review candidates.
"""
from __future__ import annotations
import argparse, datetime as dt, hashlib, json, re, time, sys, os, urllib.parse as u
from pathlib import Path
from urllib.robotparser import RobotFileParser
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from zoneinfo import ZoneInfo
ROOT = Path(__file__).resolve().parent
KST = ZoneInfo('Asia/Seoul')
NOW = dt.datetime.now(KST)
UA = 'CALLTECH-Public-Notice-Reader/1.0 (public university events; no login)'
CATS = {'공모전','설계·해석','AI·로봇','자격·취업','기타'}
STATUS = {'open','upcoming','full','closed'}
RELEVANT = re.compile(r'공모|경진|경쟁|대회|모집|특강|교육|아카데미|프로그램|워크숍|캠프|실습|세미나|멘토|봉사|교류|창업|해커톤|스쿨|체험|탐방|견학|취업|자격|학습법|강좌|지원사업|필드업|Academy|과정|해외|문화|축제|행사|동아리|스터디|스터디그룹',re.I)
EXCLUDE = re.compile(r'교직원|대학원생만|교수법|기말고사|휴.?복학|자진유급|성적.?정정|수강신청|테스트$|사후|학사학위취득|재직자|기업지원|정산|만족도.?조사|졸업사정|등록금|개인정보|수요조사|이수구분|재입학',re.I)
DATE = re.compile(r'(20\d{2})\s*[.년/\-]\s*(\d{1,2})\s*[.월/\-]\s*(\d{1,2})(?:\s*[.일])?(?:\s*\([^)]{1,5}\))?\s*(?:(\d{1,2})\s*[:시]\s*(\d{2})(?:분)?)?')

def read(path, default):
    return json.loads(path.read_text('utf-8')) if path.exists() else default

def atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True); tmp=path.with_suffix('.tmp'); tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n','utf-8'); tmp.replace(path)

def clean(s): return re.sub(r'\s+',' ',str(s)).strip()

def lines(s): return [clean(x) for x in s.splitlines() if clean(x)]

def date_values(s):
    values=[]
    for m in DATE.finditer(s):
        try:
            y,mo,d=map(int,m.groups()[:3]); has=m[4] is not None
            h,mi=(int(m[4]),int(m[5])) if has else (23,59)
            values.append((dt.datetime(y,mo,d,h,mi,tzinfo=KST),has))
        except ValueError: continue
    return values

def iso(d): return d.isoformat(timespec='seconds')
def day(d): return f'{d.month}/{d.day}'

def classify(title):
    if re.search('공모전|경진대회|아이디어톤|해커톤|대회',title): return '공모전'
    if re.search('CATIA|CAD|Ansys|차체|기계설계|해석|3D.?프린팅|모델링',title,re.I): return '설계·해석'
    if re.search('AI|로봇|스마트팩토리|파이썬|머신러닝|데이터|코딩|소프트웨어|디지털트윈',title,re.I): return 'AI·로봇'
    if re.search('자격|NCS|취업|채용|직무|인턴|토익',title,re.I): return '자격·취업'
    return '기타'

def allowed(url,hosts):
    p=u.urlsplit(url); return p.scheme=='https' and not p.username and not p.password and any(p.hostname==h or (p.hostname or '').endswith('.'+h) for h in hosts)

def canonical(url):
    p=u.urlsplit(url); q=u.parse_qsl(p.query,keep_blank_values=True); ids={k:v for k,v in q if k in ('MA_IDX','SUB_IDX','action','no','mCode')}; return u.urlunsplit((p.scheme,p.netloc.lower(),p.path,u.urlencode(sorted(ids.items())) if ids else u.urlencode(sorted(q)),''))

def stable_id(url): return 'auto-'+hashlib.sha256(canonical(url).encode()).hexdigest()[:14]

def val_after(ls,label):
    pattern=re.compile(r'^'+label+r'\s*[:：]?\s*(.*)$')
    for i,line in enumerate(ls):
        m=pattern.match(line)
        if m:
            if m[1]:return m[1]
            if i+1<len(ls):return ls[i+1]
    return ''

def nearby(ls,label,count=3):
    rx=re.compile(r'^'+label+r'\s*[:：]?')
    for i,l in enumerate(ls):
        if rx.match(l):return ' '.join(ls[i:i+count])
    return ''

def active_card(card):
    ds=date_values(card)
    # A same-day mismatch between activity end and registration end needs a detail check.
    return not (len(ds)>=4 and (ds[1][0]<NOW or ds[3][0].date()<NOW.date()))

def prioritize_cards(cards,known,limit):
    # A large queue must never starve discoveries behind already-known records.
    active=[(url,card) for url,card in cards if (t:=title_from_card(card)) and RELEVANT.search(t) and not EXCLUDE.search(t) and active_card(card)]
    fresh=[p for p in active if canonical(p[0]) not in known]
    existing=[p for p in active if canonical(p[0]) in known]
    if len(active)<=limit:return existing+fresh
    def rotated(seq):
        if not seq:return seq
        n=NOW.date().toordinal()%len(seq)
        return seq[n:]+seq[:n]
    # Reserve at least half for discovery, but refresh known items every day as capacity allows.
    kept=rotated(existing)[:min(len(existing),limit//2)]
    new=rotated(fresh)[:limit-len(kept)]
    return kept+new+rotated(existing)[len(kept):len(kept)+max(0,limit-len(kept)-len(new))]

def status_for(start,end,count):
    if end<NOW:return 'closed'
    if start>NOW:return 'upcoming'
    if count and count[1]>0 and count[0]>=count[1]:return 'full'
    return 'open'

def count_from(card):
    m=re.search(r'(\d+)\s*/\s*(\d+)\s*명',card)
    return (int(m[1]),int(m[2])) if m else None

def public_count(count):
    if count is None:return '신청 인원 확인 필요 — 공식 공고 확인'
    prefix=f'{count[0]}/{count[1]}명 신청' if count[1]>0 else f'{count[0]}명 신청'
    return f'{prefix} ({NOW.month}/{NOW.day} 확인)'

def dates_between(value):
    ds=date_values(value)
    if len(ds)!=2 or not re.search(r'~|～|–|부터|까지',value):return None
    (s,_),(e,exact)=ds
    if s>e or (e-NOW).days>400:return None
    # For date-only openings, midnight is only a sorting approximation.
    if not ds[0][1]:s=s.replace(hour=0,minute=0)
    return s,e,exact

def title_from_card(card):
    for l in lines(card):
        if re.fullmatch(r'D[-+]?\d+|시작전|마감|모집중|진행중|종료|20\d{2}[- ].*학기',l):continue
        if re.match(r'^(신청|운영|전체\s*\d+)',l):continue
        if re.fullmatch(r'\d+\s*/\s*\d+\s*명',l):continue
        return l
    return ''

def labeled_date_range(value):
    # A missing year in the second date may be resolved only from an explicitly
    # given first date in this same range; never infer a time or an unrelated date.
    ds=date_values(value)
    if len(ds)==2:return dates_between(value)
    if len(ds)!=1:return None
    m=DATE.search(value)
    tail=value[m.end():] if m else ''
    short=re.match(r'\s*[~～–-]\s*(\d{1,2})\s*[.월/\-]\s*(\d{1,2})(?:\s*[.일])?(?:\s*\([^)]{1,5}\))?',tail)
    if not short:return None
    first=ds[0][0];month,dom=map(int,short.groups())
    try:
        second=dt.datetime(first.year+(month<first.month),month,dom,23,59,tzinfo=KST)
        start=first if ds[0][1] else first.replace(hour=0,minute=0)
        if second<start or (second-NOW).days>400:return None
        return start,second,False
    except ValueError:return None

def body_range(ls,pattern):
    for l in ls:
        m=re.match(r'^(?:[■□●•※]|[가-힣]\.|\d+\.)?\s*'+pattern+r'\s*[:：]\s*(.*)$',l)
        if m:
            d=labeled_date_range(m[1])
            if d:return d
    return None

def detail_section(ls):
    try:return ls[ls.index('세부내용')+1:]
    except ValueError:return []

def deadline_evidence(item,other_end,other_exact,label):
    old=dt.datetime.fromisoformat(item['deadline'])
    # A date-only statement cannot establish a conflicting hour on the same day.
    if old.date()==other_end.date() and (not other_exact or old==other_end):return
    earlier=min(old,other_end)
    prior=item.get('deadlineLabel') or f'U-STEP {day(old)} {old:%H:%M}'
    alternate=f'{label} {day(other_end)}'+(f' {other_end:%H:%M}' if other_exact else ' (시간 미공개)')
    # Keep both source facts visible; the earlier deadline is for conservative sorting.
    item['deadline']=iso(earlier)
    item['deadlineLabel']=f'{prior} / {alternate} · 확인 필요'
    msg='신청 마감 표기가 서로 다릅니다. 먼저 끝나는 일정 전에 공식 공고를 확인하세요.'
    item['dataWarning']=(' '.join([item['dataWarning'],msg]) if item.get('dataWarning') and msg not in item['dataWarning'] else msg)
    if earlier<NOW:item['status']='closed'

def subprogram(ls,title):
    for i,l in enumerate(ls):
        if re.fullmatch(r'신청\s*기간',l) and i:
            v=ls[i-1]
            if v!=title and len(v)<=60 and not re.search(r'\d+\s*점|마일리지|^신청|^운영|^모집',v):
                # Only explicit sub-program names placed directly before the application dates.
                if re.search(r'수기|카드뉴스|영상|주차|반$|차수|분반|과정|[1-4]회차|특강|교육|캠프|프로그램',v):return v
    return ''

def eligibility_ustep(ls):
    target=val_after(ls,'모집대상'); major=val_after(ls,'학과'); grade=val_after(ls,'학년')
    if not target or major!='전체 학과':return None
    if not re.search('학생|재학|휴학|졸업|학부|학년',target):return None
    # Header and body may differ. Prefer exact wording; no inference of all grades.
    relevant=[]
    for l in ls:
        if len(l)<180 and re.search(r'(모집대상|신청대상|참여대상|선발\s*인원|재학생|휴학생|학년)',l) and re.search(r'([1-4]\s*[~–-]\s*[1-4]|[1-4]\s*학년|재학생|휴학생|학부생|졸업생)',l):
            if l not in relevant:relevant.append(l)
    # Specific major-only body restrictions are not guessed at; require a human review.
    if any(re.search(r'(학부|학과|학전공|트랙)\s*(재학생|학생|\d\s*학년)',l) and not re.search(r'전체|모든|전\s*학과|울산대학교|전공\s*무관',l) for l in relevant):return None
    for l in relevant:
        m=re.search(r'(?:(?:울산대학교|울산대)\s*)?(재학생|휴학생|학부생)\s*([1-4]\s*[~–-]\s*[1-4]\s*학년|[1-4]\s*학년)',l)
        if m:return '울산대 '+clean(m[0])
    if grade and re.search(r'\d\s*학년',grade):return f'{target} · {grade} (세부 조건 공식 공고 확인)'
    return f'공식 모집대상: {target} · 세부 자격 확인 필요'

def parse_ustep(url,card,body,host='울산대학교 U-STEP'):
    t=title_from_card(card); ls=lines(body)
    if not t or not RELEVANT.search(t) or EXCLUDE.search(t):return None,'제목 또는 활동 유형 확인 필요'
    if t not in clean(body):return None,'목록과 상세 제목 불일치'
    raw=nearby(ls,r'신청\s*기간',2); d=dates_between(raw)
    if not d:return None,'상세 신청 기간 확인 필요'
    start,end,exact=d
    if end<NOW:return None,'종료'
    op=nearby(ls,r'운영\s*기간',2); od=date_values(op)
    if len(od)!=2:return None,'운영 기간 확인 필요'
    details=detail_section(ls)
    body_op=body_range(details,r'(?:교육|행사|활동|운영|대회)\s*(?:기간|일시|일정)')
    if od[1][0].date()<NOW.date() and (not body_op or body_op[1]<NOW):return None,'활동 이미 종료'
    audience=eligibility_ustep(ls)
    if audience is None:return None,'대상 학년·학과 범위 확인 필요'
    c=count_from(card); st=status_for(start,end,c)
    sub=subprogram(ls,t)
    title=t+(f' · {sub}' if sub and sub not in t else '')
    item={'id':stable_id(url),'category':classify(t),'title':title,'subtitle':'학교 공식 비교과 모집','deadline':iso(end),'startAt':iso(start),'period':clean(op.removeprefix('운영 기간').strip(' :')),'audience':audience,'description':'신청 자격, 활동 세부 내용 및 준비 사항은 원문에서 확인해주세요.','availability':public_count(c),'status':st,'url':url,'host':host,'verifiedAt':iso(NOW)}
    if not exact:item['deadlineLabel']=f'{day(end)} · 마감 시간 확인 필요'
    if body_op and (body_op[0].date()!=od[0][0].date() or body_op[1].date()!=od[1][0].date()):
        item['period']=f'{day(body_op[0])}~{day(body_op[1])} (세부 안내) / {day(od[0][0])}~{day(od[1][0])} (U-STEP 표기) · 확인 필요'
        item['dataWarning']='운영 기간 표기가 서로 다릅니다. 공식 세부 안내를 확인하세요.'
    if od[1][0]<end and od[1][0].date()==end.date():
        item['dataWarning']='운영 종료와 접수 마감 시간이 다릅니다. 접수 가능 여부를 원문에서 확인하세요.'
    body_due=body_range(details,r'(?:신청|접수|모집)\s*기간')
    if body_due:deadline_evidence(item,body_due[1],body_due[2],'세부 안내')
    return item,''

def parse_board(url,title,body,host):
    ls=lines(body)
    if not RELEVANT.search(title) or EXCLUDE.search(title):return None,'관련 활동 제목 확인 필요'
    d=dates_between(nearby(ls,r'(?:■\s*|\d+\.\s*)?(?:신청|접수|모집)\s*기간',3))
    if not d:return None,'정확한 신청 시작·종료 기간 확인 필요'
    start,end,exact=d
    if end<NOW:return None,'종료'
    audience=val_after(ls,r'(?:■\s*|\d+\.\s*)?(?:모집|신청|참여)\s*대상')
    if not audience or not re.search(r'울산대|학부생|대학생|재학생|휴학생|전체\s*학생',audience) or len(audience)>200:return None,'지원 자격 확인 필요'
    if re.search(r'전공|학부|학과|트랙|대학원',audience) and not re.search(r'전체|무관|학부생|공학계열',audience):return None,'제한 대상 확인 필요'
    op=nearby(ls,r'(?:■\s*|\d+\.\s*)?(?:교육|행사|운영|활동|대회)\s*기간',2)
    if not op:return None,'활동 일정 확인 필요'
    item={'id':stable_id(url),'category':classify(title),'title':title,'subtitle':'학교 공식 모집 공고','deadline':iso(end),'startAt':iso(start),'period':op,'audience':audience,'description':' 세부 내용·신청 방식·제한 사항은 공식 공고를 확인해주세요.'.strip(),'availability':'정원·신청 인원 확인 필요 — 공식 공고 확인','status':status_for(start,end,None),'url':url,'host':host,'verifiedAt':iso(NOW)}
    if not exact:item['deadlineLabel']=f'{day(end)} · 마감 시간 확인 필요'
    return item,''

def validate(item,hosts):
    required=('id','category','title','deadline','period','audience','description','status','url','host')
    if any(not isinstance(item.get(k),str) or not item[k].strip() for k in required):raise ValueError('필수 필드 누락')
    if item['category'] not in CATS or item['status'] not in STATUS or not allowed(item['url'],hosts):raise ValueError('공식 URL/분류/상태 오류')
    if item.get('secondarySource') and not allowed(item['secondarySource'],hosts):raise ValueError('추가 공식 출처 URL 오류')
    if dt.datetime.fromisoformat(item['deadline']).utcoffset()!=dt.timedelta(hours=9):raise ValueError('KST 마감일 필요')
    if any(not isinstance(v,str) or len(v)>2000 for v in item.values()):raise ValueError('비정상 데이터')
    return item

ROBOT={}
def can_fetch(url):
    p=u.urlsplit(url); origin=f'{p.scheme}://{p.netloc}'
    if origin not in ROBOT:
        try:
            with urlopen(Request(origin+'/robots.txt',headers={'User-Agent':UA}),timeout=15) as r: raw=r.read(200_000).decode('utf-8','replace')
            rp=RobotFileParser();rp.parse(raw.splitlines());ROBOT[origin]=rp
        except HTTPError as e:
            if e.code==404:ROBOT[origin]=True
            else:ROBOT[origin]=False
        except Exception:ROBOT[origin]=False
    rp=ROBOT[origin];return rp if isinstance(rp,bool) else rp.can_fetch(UA,url)

def safe_visit(page,url,hosts):
    if not allowed(url,hosts) or not can_fetch(url):raise RuntimeError('도메인 또는 robots.txt 검토 필요')
    resp=page.goto(url,wait_until='domcontentloaded',timeout=25000)
    if not resp or resp.status>=400 or not allowed(page.url,hosts):raise RuntimeError(f'공개 페이지 접근 실패 ({getattr(resp,"status",None)})')
    title=page.title();
    if re.search(r'access denied|verify you are human|challenge',title,re.I):raise RuntimeError('사이트 접근 제한 — 우회하지 않음')
    time.sleep(1)

def get_ustep_cards(page,url,hosts,maxpages):
    safe_visit(page,url,hosts);page.get_by_role('button',name='조회',exact=True).click(timeout=12000)
    page.locator('a[href*="prog-detail"]').first.wait_for(timeout=20000)
    allcards={}
    for pn in range(1,maxpages+1):
        for loc in page.locator('a[href*="prog-detail"]').all():
            href=loc.get_attribute('href') or '';link=u.urljoin(page.url,href)
            if allowed(link,hosts):allcards[canonical(link)]=(link,loc.inner_text())
        nextlink=page.get_by_role('link',name=str(pn+1),exact=True)
        if pn>=maxpages or not nextlink.count() or not nextlink.first.is_visible():break
        nextlink.first.click();page.get_by_text(re.compile(r'현재 페이지\s*'+str(pn+1)+r'\s*/')).wait_for(timeout=12000);time.sleep(1)
    return list(allcards.values())

def get_html(url,hosts):
    from lxml import html
    if not allowed(url,hosts) or not can_fetch(url):raise RuntimeError('도메인 또는 robots.txt 검토 필요')
    with urlopen(Request(url,headers={'User-Agent':UA}),timeout=15) as r:
        if r.status>=400 or not allowed(r.geturl(),hosts):raise RuntimeError('공식 페이지 접근 실패')
        data=r.read(2_000_001)
        if len(data)>2_000_000:raise RuntimeError('페이지 용량이 너무 큼')
    time.sleep(0.7)
    doc=html.fromstring(data)
    for elem in doc.xpath('//script|//style|//noscript|//template|//*[@hidden]'):elem.drop_tree()
    return doc

def plain_text(doc):
    # Only readable body text, retaining visible block boundaries; never use hidden APIs or script data.
    for elem in doc.xpath('//br|//p|//div|//li|//tr|//h1|//h2|//h3|//td|//th|//ol|//ul'):
        elem.text='\n'+(elem.text or '')
        elem.tail='\n'+(elem.tail or '')
    return doc.text_content()

def board_candidates(board,hosts):
    doc=get_html(board['url'],hosts); ans=[]
    for loc in doc.xpath('//a[@href]'):
        href=loc.get('href') or ''; title=clean(loc.text_content())
        if not title or not RELEVANT.search(title) or EXCLUDE.search(title):continue
        url=u.urljoin(board['url'],href)
        if not allowed(url,hosts) or not re.search(r'(action=view|[?&]no=|/notice/view|/notices/\d+|/prog-notice-view\?idx=|[?&](?:boardIdx|nttId|boardSeq)=)',url,re.I):continue
        ans.append((url,title))
        if len(ans)>=10:break
    return ans

def linked_ustep_deadline(doc, text, hosts):
    links=set()
    for a in doc.xpath('//a[@href]'):
        url=a.get('href','')
        if allowed(url,hosts) and u.urlsplit(url).hostname=='ustep.ulsan.ac.kr' and '/prog-detail' in url:
            links.add(canonical(url))
    if len(links)!=1:return None
    ls=lines(text)
    d=body_range(ls,r'(?:신청|접수|모집)\s*기간')
    if not d:
        # Official pages commonly write "신청 방법" followed by "가. 기간:".
        for i,l in enumerate(ls):
            if re.fullmatch(r'(?:\d+\.\s*)?(?:신청|접수|모집)\s*방법',l):
                d=body_range(ls[i+1:i+5],r'기간')
                if d:break
    return (next(iter(links)),d) if d else None

def merge(board,found,hosts,closed=(),reviewed=()):

    old={canonical(x['url']):dict(x) for x in board['items']}; seen=set()
    for key in closed:
        if key in old:old[key]['status']='closed'
    for key in reviewed:
        if key in old:old[key]['dataWarning']='최신 상세 조건을 모두 확인하지 못했습니다. 공식 공고를 확인하세요.'
    for item in found:
        validate(item,hosts);key=canonical(item['url']);seen.add(key)
        if key in old:
            prev=old[key]
            # Keep separately verified richer text/eligibility, but make a newly observed deadline and counts current.
            # A secondary official source that was checked previously must not silently
            # disappear on a temporary failure. Keep the earlier deadline until resolved.
            if prev.get('secondarySource') and not item.get('secondarySource'):
                if dt.datetime.fromisoformat(prev['deadline'])<dt.datetime.fromisoformat(item['deadline']):
                    item['deadline']=prev['deadline'];item['deadlineLabel']=prev.get('deadlineLabel','공식 마감 확인 필요')
                item['secondarySource']=prev['secondarySource']
                item['dataWarning']='이전 공식 안내와의 불일치 재확인 필요. 공식 공고를 확인하세요.'
            prev.update({k:item[k] for k in ('deadline','startAt','period','status','availability','verifiedAt','dataWarning','secondarySource') if k in item})
            if not item.get('dataWarning'):prev.pop('dataWarning',None)
            if item.get('deadlineLabel'):prev['deadlineLabel']=item['deadlineLabel']
            else:prev.pop('deadlineLabel',None)
            if prev['id'].startswith('auto-'):prev.update(item)
        else:old[key]=item
    for item in old.values():
        if dt.datetime.fromisoformat(item['deadline'])<NOW:item['status']='closed'
    return [v for v in old.values() if dt.datetime.fromisoformat(v['deadline'])>=NOW-dt.timedelta(days=60)]

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--dry-run',action='store_true');ap.add_argument('--max-details',type=int);ap.add_argument('--browser-executable');args=ap.parse_args()
    from playwright.sync_api import sync_playwright
    cfg=read(ROOT/'sources.json',{});hosts=cfg['allowed_hosts'];old=read(ROOT/'board.json',{'checkedAt':iso(NOW),'items':[]});found=[];review=[];errors=[];successful=0
    approvals=read(ROOT/'approved.json',[]);closed=set();reviewed=set();cross_checks={}
    for i in approvals:
        try:found.append(validate(i,hosts))
        except Exception as e:errors.append({'source':'manual approvals','reason':str(e)})
    budget=args.max_details or cfg['max_details_per_run']
    run_deadline=time.monotonic()+11*60
    known={canonical(i['url']):i for i in old['items']}
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True, **({'executable_path':args.browser_executable} if args.browser_executable else {}))
            page=browser.new_page(user_agent=UA)
            cards=get_ustep_cards(page,cfg['ustep'],hosts,cfg['max_listing_pages'])
            if not cards:raise RuntimeError('목록 항목 없음')
            successful+=1
            ustep_budget=min(cfg.get('max_ustep_details_per_run',64), max(0,budget-len(cfg['boards'])*3))
            chosen=prioritize_cards(cards,known,ustep_budget)
            for url,card in chosen:
                if time.monotonic()>run_deadline:
                    errors.append({'source':cfg['ustep'],'reason':'이번 회차 실행 제한 도달, 다음 회차에서 재확인'});break
                t=title_from_card(card)
                budget-=1
                try:
                    safe_visit(page,url,hosts);page.get_by_text('신청 기간',exact=True).wait_for(timeout=12000)
                    page.get_by_role('link',name='프로그램 개요',exact=True).click(timeout=10000);time.sleep(1)
                    item,reason=parse_ustep(url,card,page.locator('body').inner_text())
                    if item:found.append(item)
                    elif reason in ('종료','활동 이미 종료'):closed.add(canonical(url))
                    else:
                        reviewed.add(canonical(url));review.append({'title':t,'url':url,'reason':reason,'source':'U-STEP'})
                except Exception as e:errors.append({'source':url,'reason':str(e)[:180]})
            browser.close()
    except Exception as e:errors.append({'source':cfg['ustep'],'reason':'U-STEP 브라우저 확인 실패 (기존 자료 유지)'})
    for board in cfg['boards']:
        if budget<=0 or time.monotonic()>run_deadline:break
        try:
            candidates=board_candidates(board,hosts)
            if not candidates:errors.append({'source':board['url'],'reason':'활동 공고 목록 확인 필요'});continue
            successful+=1
            for url,t in candidates[:cfg.get('max_board_details_per_source',5)]:
                if budget<=0 or time.monotonic()>run_deadline:break
                budget-=1
                try:
                    doc=get_html(url,hosts);body=plain_text(doc);item,reason=parse_board(url,t,body,board['name'])
                    cross=linked_ustep_deadline(doc,body,hosts)
                    if cross:
                        key,d=cross;cross_checks.setdefault(key,[]).append((d,url,board['name']))
                    if item and not cross:found.append(item)
                    elif reason=='종료':closed.add(canonical(url))
                    elif not cross:reviewed.add(canonical(url));review.append({'title':t,'url':url,'reason':reason,'source':board['name']})
                except Exception as e:errors.append({'source':url,'reason':str(e)[:180]})
        except Exception as e:errors.append({'source':board['url'],'reason':str(e)[:180]})
    for i in found:
        for d,url,label in cross_checks.get(canonical(i['url']),[]):
            deadline_evidence(i,d[1],d[2],label);i['secondarySource']=url
    # No partial outage erases verified records. Update only after at least one genuine verified item.
    out={'checkedAt':iso(NOW) if any(canonical(i['url']) not in {canonical(x['url']) for x in approvals} for i in found) else old['checkedAt'],'items':merge(old,found,hosts,closed,reviewed),'sourceHealth':{'checked':successful,'total':1+len(cfg['boards']),'issues':len(errors)}}
    report={'checkedAt':iso(NOW),'successfulSources':successful,'verifiedItems':len(found),'review':review,'errors':errors}
    print(json.dumps({'successfulSources':successful,'verifiedItems':len(found),'reviewCandidates':len(review),'errors':len(errors)},ensure_ascii=False))
    atomic(ROOT/'pending.json',report)
    if not args.dry_run and found and (successful>0 or approvals): atomic(ROOT/'board.json',out)
    if not found or (successful==0 and not approvals):sys.exit(2)
if __name__=='__main__':main()
