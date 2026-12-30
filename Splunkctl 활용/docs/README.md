splunkctl은 Splunk를 REST API로 조작하는 명령줄 도구(CLI)
사람도 쓸 수 있지만, 처음부터 AI 에이전트, CI 파이프라인, 정기 실행 스크립트처럼 사람이 아닌 호출자를 위해 만들어짐
예를 들어 curl -k -H "Authorization: Bearer ..." https://host:8089/services/data/indexes?output_mode=json 같은 호출을 splunkctl index list 한 줄로 바꿔 줌

핵심 특징
- Splunk 서버에 설치할 것이 없음. REST API만 쓰기 때문에 노트북, CI 러너, 컨테이너 어디서든 단일 바이너리(Go)로 실행됨. 지원 플랫폼은 Linux, macOS, Windows.
- 명령어가 REST API 정의에서 자동 생성. 몇 개만 골라 손으로 만든 도구가 아님. Splunk REST API 정의에서 코드를 생성하므로 검색, 인덱스, 사용자, 앱, 저장된 검색, 룩업, KV Store, HEC, 인덱서/서치헤드 클러스터까지 범위가 넓음
- 조회와 변경을 엄격하게 구분. (이 도구의 철학)
 > 조회(Investigation): 검색, 설정 읽기, 클러스터 상태 확인 등은 사람 개입 없이 끝까지 실행
 > 변경(Change): 무언가를 바꾸는 명령은 반드시 사람의 승인에서 멈춤
- 에이전트 친화적인 출력:
 > 터미널에서는 표(table)로, 파이프나 CI에서는 자동으로 JSON으로 출력.
 > 에러는 항상 stderr로 {"error": "...", "code": "NOT_FOUND"} 같은 구조화된 JSON 형태로 나옴.
 > splunkctl schema --compact 한 번이면 전체 명령 트리를 JSON(약 50KB)으로 받을 수 있어, AI가 쓸 수 있는 명령을 스스로 파악함.
