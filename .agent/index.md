# GPT 작업 기록

- index.md — 기록 작성 방법
- review.json — 이 저장소의 공개 가능한 변경 요약

통합 맥락에서 JSON을 직접 선택하거나 저장소 ZIP 안의 .agent/review.json, context.json, tasks.json을 읽어. 팀 저장소에는 이 파일이 필요 없어. 내부 문서나 대화 원문, 인증 정보는 공개 저장소에 넣지 마.

```json
{
  "task_id": "DEMO-01",
  "title": "일배치 페이징",
  "repository": "owner/demo",
  "request": "페이지 누락 확인",
  "completed": ["재시도 처리 추가"],
  "decisions": ["실패 구간만 재실행"],
  "pending": ["키 중복 확인"],
  "artifacts": [{"path":"src/load.py","modified_at":"2026-12-24T10:00:00+09:00"}]
}
```

선택 항목 source_commit은 실제 코드 커밋 40자리야. sha256은 경로를 키로 한 파일 해시 모음이야. artifacts에 파일별 sha256과 분기 전 base_sha256을 넣어도 돼. modified_at이 없으면 공통 code_modified_at을 사용해. 시간대를 포함한 실제 수정 시각만 적어. 알 수 없는 정보는 생략해.
