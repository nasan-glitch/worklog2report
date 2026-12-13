---
name: weekly-report
description: 사용자가 "주간보고 만들어줘", "월간보고 초안", "이번 주 업무 정리"처럼 업무 메모를 보고서로 정리해 달라고 할 때 사용. 코드 리뷰나 커밋 메시지 작성에는 쓰지 않는다.
---

# 보고서 초안 만들기

1. 입력 폴더와 기준 날짜를 확인한다. 말이 없으면 `my_data/`가 있으면 그 폴더, 없으면 `sample_data/`, 날짜는 오늘.
2. 실행한다.
   - 주간: `python -m worklog2report weekly --date YYYY-MM-DD --input <폴더>`
   - 월간: `python -m worklog2report monthly --month YYYY-MM --input <폴더>`
3. 생성된 `_changes.md`를 읽고 아래 형식으로 알려준다.
   - 저장한 파일
   - 마감 임박 (날짜순)
   - 확인 필요 항목: 추측해서 고치지 말고 사용자에게 묻는다.
4. 보고서 내용을 고칠 때는 원본 메모에 근거가 있는 것만 반영한다.
