# C-ALL TECH 활동 공고 — 독립 운영판

울산대학교 학생의 교내외 활동 기회를 모아 보여주는 공개 게시판입니다. 기존의 검증된 공고를 초기 데이터로 이전했으며, 화면은 정적 HTML로 동작합니다. 이 저장소는 ChatGPT 계정, 모모, 유료 AI API에 의존하지 않습니다.

## 운영 구성

- `index.html`: 모바일·PC 공고 검색, 분류, 마감일, 원문 링크
- `board.json`: 공개된 공식 공고 목록 (개인정보/비밀 키를 넣지 않음)
- `sources.json`: 검색할 공식 학교 출처 목록 및 요청량 설정
- `sync.py`: 공식 공고 읽기, 안전한 정보만 병합, 중복 제거, 종료 공고 처리. 접근 제한 시 우회하지 않음.
- `admin.html`: 회장단이 원문 검증한 공고 입력 후 승인 목록을 만든 로컬 양식
- `approved.json`: 회장단이 직접 확인한 공식 공고 추가용 목록
- `.github/workflows/update.yml`: 매일 한국 시간 오전 9시 자동 수집 및 GitHub Pages 배포
- `test_sync.py`: 날짜/정원/대상/미확인 공고 처리 회귀 테스트

## 최초 설치 (GitHub 무료 공개 저장소)

1. 공식 동아리 운영용 GitHub Organization을 만들고 회장·부회장이 각자 계정을 사용해 소유자가 됩니다. 개인 계정 로그인 정보를 공유하지 않습니다.
2. Organization 아래 새 공개 저장소 `c-all-tech.github.io`를 만듭니다. 이 폴더의 모든 파일(숨김 폴더 `.github` 포함)을 main 브랜치에 올립니다. 유료 기능과 대형 러너는 사용하지 않습니다.
3. 저장소 **Settings → Pages → Build and deployment → Source → GitHub Actions**를 선택합니다.
4. **Actions → Update public activity board → Run workflow**를 실행합니다. `prepare`와 `deploy`가 성공했는지, `official-notice-review` 결과에 반복 오류가 없는지 확인합니다.
5. **Settings → Pages**에서 발급된 공개 사이트 URL을 열어 공고·검색·종료 필터·원문 링크를 확인합니다. 실제 수집 성공과 페이지 결과를 확인하기 전에는 기존 사이트를 대체하지 않습니다.

## 매일 운영

자동 수집은 공식 공개 페이지만 확인합니다. 검색 결과가 아니라 해당 공고 원문에서 마감, 대상을 읽어 검증합니다. 확인할 수 없는 공고는 게시하지 않고 Actions의 **Summary** 및 `official-notice-review` 자료에 남깁니다. 이미 검증된 공고는 일시적 인터넷 오류로 삭제하지 않습니다. 마감 시간이 공고에 없으면 `확인 필요`로 표시합니다. **정원 도달은 신청 인원이 찼다는 뜻이지 선발 확정이 아닙니다.** 공고의 정확한 내용, 신청 가능 여부는 공식 원문에서 확인합니다.

관리자 게시: `admin.html`을 브라우저에서 열고 기존 `approved.json`을 불러와 공고를 입력하고 승인 목록을 다운로드합니다. Actions 검토 목록에서 공고 원문을 확인한 후 `approved.json`에 항목을 추가(아래 예시의 값은 예시일 뿐 실제 공고가 아님)하거나 `board.json`에서 내용을 편집합니다. GitHub 파일 편집 권한이 있는 회장단만 수정할 수 있습니다. 자동 수집에서 정확한 정보를 가져오지 못할 때는 필요한 필드에 ‘확인 필요 — 공식 공고 확인’을 쓰거나 보류합니다. `sources.json`에 공식 출처 추가 가능하며 `allowed_hosts` 허용 범위를 준수해야 합니다. URL 크롤링이 정책상 허용되는지 먼저 확인합니다. 로그인, CAPTCHA, 접근 제한 우회는 하지 않습니다.

```json
{
  "id": "manual-unique-id",
  "category": "기타",
  "title": "공식 공고 제목",
  "subtitle": "활동 설명",
  "deadline": "2027-01-31T18:00:00+09:00",
  "period": "공식 활동 일정",
  "audience": "공식 신청 대상",
  "description": "직접 확인한 핵심 내용",
  "availability": "신청 인원 확인 필요 — 공식 공고 확인",
  "status": "open",
  "url": "https://공식-학교-주소/실제-상세-공지",
  "host": "주최기관"
}
```

마감 시간이 명확하지 않으면 내부 정렬에는 해당 날짜 23:59를 쓰더라도 반드시 `deadlineLabel`에 “마감 시간 확인 필요”를 표시합니다. 확인한 시간과 대상이 달라지면 공식 내용을 다시 읽고 수정합니다. 지연·오류·선발 여부는 사용자에게 사실대로 표시합니다.

## 로컬 테스트

```sh
python -m unittest -v test_sync
pip install -r requirements.txt
python -m playwright install chromium
python sync.py --dry-run
python -m http.server 8000
```

`--dry-run`은 공개 데이터에 손대지 않으며 검토 자료만 생성합니다. 브라우저가 없거나 설치 실패 시 일반 HTML 공지 확인은 계속 수행합니다. 동적 U-STEP의 브라우저 기반 수집은 GitHub Actions에서 실제 실행을 반드시 확인해야 합니다. 처음 배포 때 자동 수집의 모든 출처가 완전히 검증된다고 가정하지 마세요. 페이지 구조 변경, 접근 제한, 이미지·첨부파일 위주 공고는 관리자가 원문을 읽어야 합니다. Github 예약 실행은 지연될 수 있고 장기간 저장소 활동이 없으면 비활성화될 수 있어 Actions 탭을 확인합니다. 비용은 공개 저장소의 기본 러너·GitHub Pages 무료 조건과 플랫폼 한도에 의존합니다. 도메인 구매나 추가 서비스는 선택 사항입니다.

## 회장단 인계

- 최소 2명의 Organization 소유자를 유지하고 새 회장단 계정을 추가한 뒤 이전 회장 계정의 권한을 조정합니다.
- 저장소 URL, Pages URL, 공고 검색 출처, 자동 실행 상태 및 오류 확인 방법을 전달합니다.
- 자동 수집이 실패하더라도 기존에 검증한 공고를 유지하며, 실제 장애 원인을 검토한 후 복구합니다.
