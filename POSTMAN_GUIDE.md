# Postman 테스트 가이드

## 서버 실행 확인

먼저 서버가 실행 중인지 확인하세요:
- Docker: `docker-compose up`
- 로컬: `uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload`

## Postman 요청 설정

### 1. Health Check (가장 간단한 테스트)

**요청 설정:**
- **Method**: `GET`
- **URL**: `http://localhost:8000/health`
- **Headers**: 없음
- **Body**: 없음

**예상 응답:**
```json
{
  "status": "ok",
  "env": "dev"
}
```

---

### 2. RAG 통계 조회 (간단한 테스트)

**요청 설정:**
- **Method**: `GET`
- **URL**: `http://localhost:8000/rag/stats`
- **Headers**: 없음
- **Body**: 없음

**예상 응답:**
```json
{
  "collection_name": "news_chunks",
  "total_chunks": 1234,
  "persist_directory": "/app/data/chroma_db"
}
```

---

### 3. RAG 검색 (GET 요청)

**요청 설정:**
- **Method**: `GET`
- **URL**: `http://localhost:8000/rag/search`
- **Params 탭**에서 다음 추가:
  - `stock_name`: `삼성전자`
  - `target_date`: `2025-10-22`
  - `n_results`: `10`

**또는 URL에 직접:**
```
http://localhost:8000/rag/search?stock_name=삼성전자&target_date=2025-10-22&n_results=10
```

**예상 응답:**
```json
{
  "stock_name": "삼성전자",
  "target_date": "2025-10-22T00:00:00+09:00",
  "results_count": 10,
  "results": [
    {
      "content": "뉴스 chunk 내용...",
      "metadata": {
        "article_title": "기사 제목",
        "article_url": "https://...",
        "published_at": "2025-10-22T...",
        "stock_name": "삼성전자"
      },
      "distance": 0.123
    }
  ],
  "summary": "[1] 첫 번째 chunk 내용...\n\n[2] 두 번째 chunk 내용..."
}
```

---

### 4. 주식 상승 원인 분석 (POST 요청)

**요청 설정:**
- **Method**: `POST`
- **URL**: `http://localhost:8000/api/analyze-stock-movement`
- **Params 탭**에서 다음 추가:
  - `stock_name`: `삼성전자`
  - `date`: `2025-10-27`

**또는 URL에 직접:**
```
http://localhost:8000/api/analyze-stock-movement?stock_name=삼성전자&date=2025-10-27
```

**Headers**: 없음 (자동으로 설정됨)
**Body**: 없음 (Query Parameters 사용)

**예상 응답:**
```json
{
  "ticker": "삼성전자",
  "date": "2025-10-27",
  "causes": [
    {
      "cause_number": 1,
      "description": "호실적 발표로 인한 주가 상승",
      "probability": 45,
      "event_type": "earnings",
      "evidence": [
        {
          "quote": "삼성전자가 분기 실적을 발표하며...",
          "source_url": "https://...",
          "source_title": "삼성전자 분기 실적 발표",
          "is_explicit": true
        }
      ],
      "confidence": "High"
    },
    {
      "cause_number": 2,
      "description": "반도체 수요 증가 전망",
      "probability": 35,
      "event_type": "macro",
      "evidence": [...],
      "confidence": "Medium"
    },
    {
      "cause_number": 3,
      "description": "목표가 상향 조정",
      "probability": 20,
      "event_type": "price_target",
      "evidence": [...],
      "confidence": "Medium"
    }
  ],
  "summary": "삼성전자 주가는 호실적 발표, 반도체 수요 증가 전망, 목표가 상향 조정 등의 요인으로 상승했습니다.",
  "total_confidence": "High",
  "explicit_chunks_found": 25,
  "event_chunks_found": 18
}
```

---

## Postman Collection 설정 방법

### Step 1: Collection 생성
1. Postman에서 "New" → "Collection" 클릭
2. Collection 이름: "Stock RAG API"

### Step 2: Environment Variables 설정
1. "Environments" 탭 클릭
2. "Add" 버튼 클릭
3. Environment 이름: "Local"
4. Variables 추가:
   - `base_url`: `http://localhost:8000`

### Step 3: 요청 추가

각 요청을 Collection에 추가하고, URL에 `{{base_url}}` 사용:

1. **Health Check**
   - URL: `{{base_url}}/health`

2. **RAG Stats**
   - URL: `{{base_url}}/rag/stats`

3. **RAG Search**
   - URL: `{{base_url}}/rag/search`
   - Params:
     - `stock_name`: `삼성전자`
     - `target_date`: `2025-10-22`
     - `n_results`: `10`

4. **Analyze Stock Movement**
   - URL: `{{base_url}}/api/analyze-stock-movement`
   - Params:
     - `stock_name`: `삼성전자`
     - `date`: `2025-10-27`

---

## 테스트 순서 추천

1. **Health Check** → 서버가 정상 작동하는지 확인
2. **RAG Stats** → 데이터베이스에 데이터가 있는지 확인
3. **RAG Search** → 검색 기능이 작동하는지 확인
4. **Analyze Stock Movement** → 전체 파이프라인 테스트

---

## 문제 해결

### 1. Connection Error
- 서버가 실행 중인지 확인
- 포트 8000이 사용 중인지 확인
- 방화벽 설정 확인

### 2. 500 Internal Server Error
- `.env` 파일에 `OPENAI_API_KEY`가 설정되어 있는지 확인
- `data/chroma_db` 디렉토리가 존재하는지 확인
- 서버 로그 확인

### 3. 422 Validation Error
- Query Parameters가 올바르게 전달되었는지 확인
- 날짜 형식이 `YYYY-MM-DD`인지 확인
- 필수 파라미터가 모두 포함되었는지 확인

### 4. 빈 결과 반환
- RAG 데이터베이스에 해당 종목/날짜의 데이터가 있는지 확인
- 날짜 범위를 조정해보세요 (예: 최근 날짜로)

---

## 빠른 테스트용 샘플 요청

### cURL 명령어 (터미널에서 테스트)

```bash
# Health Check
curl http://localhost:8000/health

# RAG Stats
curl http://localhost:8000/rag/stats

# RAG Search
curl "http://localhost:8000/rag/search?stock_name=삼성전자&target_date=2025-10-22&n_results=5"

# Analyze Stock Movement
curl -X POST "http://localhost:8000/api/analyze-stock-movement?stock_name=삼성전자&date=2025-10-27"
```

### PowerShell 명령어 (Windows)

```powershell
# Health Check
Invoke-RestMethod -Uri "http://localhost:8000/health"

# RAG Stats
Invoke-RestMethod -Uri "http://localhost:8000/rag/stats"

# RAG Search
Invoke-RestMethod -Uri "http://localhost:8000/rag/search?stock_name=삼성전자&target_date=2025-10-22&n_results=5"

# Analyze Stock Movement
Invoke-RestMethod -Method POST -Uri "http://localhost:8000/api/analyze-stock-movement?stock_name=삼성전자&date=2025-10-27"
```


