import datetime as dt, sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import sync
class Tests(unittest.TestCase):
    def setUp(self): sync.NOW=dt.datetime(2026,12,29,10,tzinfo=sync.KST);self.hosts=['ulsan.ac.kr'];self.url='https://ustep.ulsan.ac.kr/home/sub/prog-detail?MA_IDX=837&SUB_IDX=1005'
    def fixture(self,title='PASCAL Academy - 160h 단기 집중 과정',major='전체 학과',detail='울산대학교 재학생 2~4학년 대상 프로그램입니다.',closing='2026.12.31.(목) 18:00'):
        card=f'D-2\n2026-겨울학기\n{title}\n신청: 2026.12.22(화) ~ 2026.12.31(목)\n운영: 2027.01.04(월) ~ 2027.01.08(금)\nAI-DX센터\n5 / 20명'
        body=f'{title}\n모집대상\n전체 학생\n학년\n학과\n{major}\n신청 기간\n2026.12.22.(화) 12:00 ~ {closing}\n운영 기간\n2027.01.04.(월) 09:00 ~ 2027.01.08.(금) 18:00\n세부내용\n{detail}'
        return card,body
    def test_structured_ustep(self):
        i,r=sync.parse_ustep(self.url,*self.fixture());self.assertEqual(r,'');self.assertEqual(i['deadline'],'2026-12-31T18:00:00+09:00');self.assertEqual(i['status'],'open');self.assertIn('2~4학년',i['audience']);self.assertIn('5/20명 신청',i['availability']);sync.validate(i,self.hosts)
    def test_restricted_withhold(self):self.assertIsNone(sync.parse_ustep(self.url,*self.fixture(major='에너지화학공학부'))[0])
    def test_body_conflict_withhold(self):self.assertIsNone(sync.parse_ustep(self.url,*self.fixture(detail='에너지화학공학부 재학생 2학년 대상'))[0])
    def test_unknown_deadline_withhold(self):self.assertIsNone(sync.parse_ustep(self.url,*self.fixture(closing='미정'))[0])
    def test_full_count(self):
        c,b=self.fixture();i,_=sync.parse_ustep(self.url,c.replace('5 / 20명','20 / 20명'),b);self.assertEqual(i['status'],'full')
    def test_expired_withhold(self):
        c,b=self.fixture(closing='2026.12.28.(월) 18:00');self.assertIsNone(sync.parse_ustep(self.url,c,b)[0])
    def test_no_wrong_domain(self):self.assertFalse(sync.allowed('https://ulsan.ac.kr.fake.example/a',self.hosts));self.assertFalse(sync.allowed('http://ustep.ulsan.ac.kr/a',self.hosts))
    def test_merge_preserves_existing(self):
        i,_=sync.parse_ustep(self.url,*self.fixture());i['description']='Previously independently verified detail';i['id']='manual-1';j,_=sync.parse_ustep(self.url,*self.fixture());res=sync.merge({'items':[i]},[j],self.hosts);self.assertEqual(len(res),1);self.assertEqual(res[0]['id'],'manual-1');self.assertEqual(res[0]['description'],'Previously independently verified detail');self.assertEqual(sync.merge({'items':[i]},[],self.hosts)[0]['id'],'manual-1')
    def test_unstructured_notice_withhold(self):self.assertIsNone(sync.parse_board('https://mobility.ulsan.ac.kr/mobility/5882?action=view&no=123','대회 참여자 모집','모집대상 울산대 재학생\n신청기간 추후 안내','학부')[0])
    def test_discovery_not_starved(self):
        c,_=self.fixture();cards=[(self.url.replace('1005',str(1100+i)),c) for i in range(85)]
        known={sync.canonical(url):{} for url,_ in cards[:60]}
        selected=sync.prioritize_cards(cards,known,64)
        self.assertEqual(len(selected),64)
        self.assertEqual(len({sync.canonical(url) for url,_ in selected}),64)
        self.assertEqual(sum(sync.canonical(url) not in known for url,_ in selected),25)
        self.assertEqual(len(sync.prioritize_cards(cards[:48],known,64)),48)
    def test_ended_activity_not_discovered(self):
        c,b=self.fixture()
        c=c.replace('2027.01.04(월) ~ 2027.01.08(금)','2026.12.10(목) ~ 2026.12.11(금)')
        self.assertEqual(sync.prioritize_cards([(self.url,c)],{},64),[])
    def test_upcoming_start(self):
        c,b=self.fixture()
        b=b.replace('2026.12.22.(화) 12:00','2026.12.30.(수) 12:00')
        i,_=sync.parse_ustep(self.url,c,b)
        self.assertEqual(i['status'],'upcoming')
        self.assertEqual(i['startAt'],'2026-12-30T12:00:00+09:00')
    def test_body_dates_conflict(self):
        c,b=self.fixture(detail="■ 교육 일시: 2027. 1. 3.(일) ~ 1. 8.(금), 총 21시간\n■ 신청 기간: 2026.12.22. ~ 2026.12.30.")
        i,r=sync.parse_ustep(self.url,c,b)
        self.assertEqual(r,'');self.assertIn('확인 필요',i['period']);self.assertIn('확인 필요',i['deadlineLabel']);self.assertEqual(i['deadline'],'2026-12-30T23:59:00+09:00')
    def test_subprogram_title(self):
        c,b=self.fixture(title='UCTL 우수사례 공모전');b=b.replace('신청 기간','카드뉴스\n신청 기간')
        i,_=sync.parse_ustep(self.url,c,b)
        self.assertTrue(i['title'].endswith('카드뉴스'))
    def test_cross_link_period(self):
        from lxml import html
        doc=html.fromstring(f'<div><a href="{self.url.replace("&","&amp;")}">신청</a><p>신청 방법</p><p>가. 기간: 2026. 12. 29.(화) ~ 2027. 1. 20.(수)</p></div>')
        pair=sync.linked_ustep_deadline(doc,sync.plain_text(doc),self.hosts)
        self.assertEqual(pair[0],sync.canonical(self.url));self.assertEqual(pair[1][1].date(),dt.date(2027,1,20))
    def test_preserves_earlier_secondary_deadline(self):
        i,_=sync.parse_ustep(self.url,*self.fixture())
        i['secondarySource']='https://international.ulsan.ac.kr/international/401?action=view&no=284540'
        sync.deadline_evidence(i,dt.datetime(2026,12,30,23,59,tzinfo=sync.KST),False,'국제교류처')
        j,_=sync.parse_ustep(self.url,*self.fixture())
        row=sync.merge({'items':[i]},[j],self.hosts)[0]
        self.assertEqual(row['deadline'],'2026-12-30T23:59:00+09:00');self.assertIn('재확인',row['dataWarning'])
    def test_confirmed_close(self):
        i,_=sync.parse_ustep(self.url,*self.fixture())
        self.assertEqual(sync.merge({'items':[i]},[],self.hosts,[sync.canonical(self.url)])[0]['status'],'closed')
if __name__=='__main__':unittest.main()
