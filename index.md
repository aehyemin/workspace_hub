# Workspace Hub

Windows에서 ZIP 전체를 풀고 Python 3.9 이상으로 `run.bat`을 실행해. 연결 주소는 터미널의 127.0.0.1이고 종료는 Ctrl+C야. index.html만 열면 미리보기로 동작해. OpenCode 조회에는 로컬 CLI가 필요해. 작업 폴더와 보관 위치는 아래처럼 바꿀 수 있어.

```powershell
python "C:\Tools\workspace_hub\hub.py" --project . --workspace "$HOME\WorkspaceHub-Local"
```

## 업무 하나에 자료 모으기

통합 맥락 → ＋ 업무 묶음에서 분야와 세부 업무를 입력해. 예를 들어 DataStage / 일배치 페이징을 선택하고 관련 자료만 연결해. 같은 이름만으로 자동 분류하지 않아.

| 출처 | 가져오는 방법 |
|---|---|
| Git | 설정에 내 저장소 또는 팀 저장소, 브랜치, 하위 폴더를 등록해. 첫 ZIP은 기준이고 다음 ZIP부터 변경 파일을 보여 줘. 업무에 연결을 누르면 당시 목록을 기록해. 전체 커밋 번호를 알면 해당 커밋으로, 없으면 이력으로 이동해. |
| 로컬 | 내부 문서에서 Documents와 Projects 아래 파일의 경로·크기·수정 시각을 연결해. 일반 문서 본문은 읽지 않아. |
| DataStage | DataStage 폴더에 Flow JSON을 두거나 직접 선택해. 이전 버전과 비교 후 구조와 분석 결과를 업무에 연결해. 내보내기 형식에 따라 일부 단계가 빠질 수 있어. |
| 개인 GPT | [기록 규격](.agent/index.md)에 맞춘 JSON 또는 해당 기록이 든 저장소 ZIP을 선택해. 개인 계정의 대화를 직접 조회하지 않아. |
| OpenCode | 활동 기록에서 세션을 열고 대화를 연결해. 검색은 전체 페이지에 적용돼. |
| Obsidian | 설정에서 로컬 보관함 경로를 입력한 뒤 활동 기록에서 필요한 구역을 골라. YYYY-MM-DD.md 한 파일 안에서 제목과 태그로 업무를 구분해. 날짜 없는 메모도 읽고 _attachments는 첨부 참조에만 사용해. |

**로컬 저장**을 누르면 모든 업무 묶음과 연결한 대화·메모 사본, 저장소 비교 기준을 사용자 폴더 아래 WorkspaceHub-Local/.hub-state.json에 평문으로 저장해. 사내에서 허용한 비동기화 폴더를 사용해. Git 작업 폴더와 앱 내부는 피해야 해. 다시 실행하면 저장본을 복원해. 저장 한도는 32MB야. 원본 문서와 Flow JSON은 제자리에 남아.

전체 새로고침은 로컬 목록을 갱신해. 연결한 기록을 바꾸려면 해당 자료를 다시 연결하고 저장해. Git과 GPT는 새 ZIP이나 JSON을 직접 가져와야 해. GitHub 자동 업로드나 실시간 조회는 없어. 보관함 경로, 임시 모델 답변, 예시 할 일은 저장 대상에서 제외해.

## 기준 버전과 분석

같은 업무 안의 GPT와 OpenCode 수정 기록을 파일 경로별로 비교해. 해시가 같으면 같은 내용이고, 수정 시각이 없거나 변경이 갈라졌거나 ZIP과 다르면 확인 대상으로 표시해. 대화 시각으로 코드를 덮어쓰지 않아. 결정과 남은 일은 원문 확인이 필요한 후보야. 홈과 할 일 등에는 예시 데이터가 섞여 있어.

사내 모델은 선택 기능이야. 사내 승인 경로로 httpx를 설치하고 환경 변수 HUB_LLM_URL에 사내 OpenAI 호환 Chat Completions 전체 HTTPS 주소, HUB_LLM_MODEL에 모델 ID를 지정해. 필요하면 HUB_LLM_KEY와 HUB_CA_FILE을 설정해. 앱은 입력한 주소가 사내인지 판별할 수 없어. 전송 전 화면에서 발췌문, 파일명과 민감 정보를 검토하고 수정해. 확인 후 전송을 눌러야 요청해. 긴 대화는 앞뒤 일부만 전송돼.

## 파일 안내

- index.html — 화면, 업무 연결, 버전 비교와 Flow 구조 분석
- run.bat — Windows 시작 명령
- hub.py — 로컬 서버와 OpenCode 조회
- reader.js — 실제 세션 조회와 대화 검색 화면
- notes.py — 메모 구역 및 ZIP 기록 읽기
- local_hub.py — 로컬 자료 목록, 저장과 사내 모델 호출
- test_hub.py — 세션 조회 테스트
- test_workspace.py — 메모, ZIP, 로컬 저장과 모의 게이트웨이 테스트
- test_ui.cjs — 화면과 다섯 출처 연결 및 복원 테스트
- index.md — 설치와 사용 안내
- .agent/ — 공개 가능한 작업 기록과 형식 설명

테스트는 `python -m unittest`와 `node test_ui.cjs`로 실행해.
