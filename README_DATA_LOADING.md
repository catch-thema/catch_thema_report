# RAG 데이터 로딩 가이드

## 방법 1: Docker로 실행 (권장)

### 1. Docker 컨테이너가 실행 중인지 확인
```bash
docker-compose ps
```

### 2. Docker 컨테이너가 실행 중이 아니라면 시작
```bash
docker-compose up -d
```

### 3. Docker 컨테이너 내에서 스크립트 실행
```bash
docker-compose exec api python scripts/load_jsonl_to_rag.py data/chroma_db/asiae_0hop_news.jsonl
```

또는 컨테이너 이름을 직접 사용:
```bash
docker exec -it report_server-api-1 python scripts/load_jsonl_to_rag.py data/chroma_db/asiae_0hop_news.jsonl
```

---

## 방법 2: 로컬에서 직접 실행

### 1. Python 가상환경 활성화
```bash
# Windows
venv\Scripts\activate

# Linux/Mac
source venv/bin/activate
```

### 2. 의존성 설치 확인
```bash
pip install -r requirements.txt
```

### 3. 환경 변수 확인
`.env` 파일이 프로젝트 루트에 있고 `OPENAI_API_KEY`가 설정되어 있어야 합니다:
```env
OPENAI_API_KEY=your_openai_api_key_here
APP_ENV=dev
```

### 4. 스크립트 실행
```bash
python scripts/load_jsonl_to_rag.py data/chroma_db/asiae_0hop_news.jsonl
```

---

## 문제 해결

### 오류: "ModuleNotFoundError: No module named 'app'"
- **해결**: 프로젝트 루트에서 실행해야 합니다
- 현재 디렉토리 확인: `pwd` (Linux/Mac) 또는 `cd` (Windows)
- 프로젝트 루트로 이동: `cd C:\Users\USER\Desktop\univ_document\git\report_server`

### 오류: "OPENAI_API_KEY not found"
- **해결**: `.env` 파일을 확인하고 `OPENAI_API_KEY`가 설정되어 있는지 확인

### 오류: "FileNotFoundError: data/chroma_db/asiae_0hop_news.jsonl"
- **해결**: 파일 경로가 올바른지 확인
- 절대 경로 사용 가능: `python scripts/load_jsonl_to_rag.py C:\Users\USER\Desktop\univ_document\git\report_server\data\chroma_db\asiae_0hop_news.jsonl`

---

## 실행 예시 출력

```
JSONL 파일 로드 중: data/chroma_db/asiae_0hop_news.jsonl
총 437개의 기사를 로드했습니다.
기사를 chunk로 분할 중...
총 1234개의 chunk가 생성되었습니다.
RAG에 chunk 추가 중...
Added 100 chunks (total: 100/1234)
Added 100 chunks (total: 200/1234)
...
완료! 1234개의 chunk가 RAG에 추가되었습니다.

컬렉션 통계:
  - 컬렉션 이름: news_chunks
  - 총 chunk 수: 1234
  - 저장 디렉토리: /app/data/chroma_db
```

