# GPT 작업 기록

- index.md — 기록 작성 방법
- review.json — 이 저장소의 공개 가능한 변경 요약

자료 추가에서 JSON을 직접 선택하거나 저장소 ZIP 안의 .agent/review.json, context.json, tasks.json을 읽어. 팀 저장소에는 이 파일이 필요 없어. 내부 문서나 대화 원문, 인증 정보는 공개 저장소에 넣지 마.

```json
{
  "chatgpt_project": "Example",
  "task_id": "DEMO-01",
  "title": "일배치 페이징",
  "repository": "owner/demo",
  "request": "페이지 누락 확인",
  "discussion": ["조회 단위와 재시도 횟수를 검토"],
  "rejected": ["전체 재실행은 중복 가능성 때문에 제외"],
  "validation": ["재시작 전후의 키와 행 수 비교"],
  "completed": ["재시도 처리 추가"],
  "decisions": ["실패 구간만 재실행"],
  "pending": ["키 중복 확인"],
  "artifacts": [{"path":"src/load.py","modified_at":"2026-12-24T10:00:00+09:00"}]
}
```

프로젝트 필터를 쓰면 각 작업에 chatgpt_project를 적어. 여러 건은 tasks 배열로 묶고 각 항목에 이름과 고유한 task_id를 넣어. 실제 소속을 확인한 기록만 작성해. 같은 프로젝트, 저장소, 작업 ID, 커밋을 다시 가져오면 기존 업무 안에서 갱신해.

선택 항목 source_commit은 실제 코드 커밋 40자리야. sha256은 경로를 키로 한 파일 해시 모음이야. artifacts에 파일별 sha256과 분기 전 base_sha256을 넣어도 돼. modified_at이 없으면 공통 code_modified_at을 사용해. 시간대를 포함한 실제 수정 시각만 적어. 알 수 없는 정보는 생략해.

작업마다 최초 요청, 공개 가능한 논의 요약, 결정을 내린 이유, 미채택안, 완료한 작업, 남은 일과 검증 방법을 기록해. 실제 파일의 이전 버전을 알면 artifacts의 base_sha256에 기록해. GPT 기록은 직접 작성하고 ZIP으로 반입해. 개인 GPT 대화나 내부 작업을 자동 전송하지 않아.
