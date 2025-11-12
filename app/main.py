from datetime import datetime, timedelta
from fastapi import FastAPI, Query
from app.services.rag_service import RAGService
from app.services.bm25_service import BM25Service
from app.services.hybrid_search import HybridSearchService
from app.services.cause_analyzer import analyze_three_causes_with_events
from app.services.related_stocks_analyzer import analyze_related_stocks
from app.config import settings
from app.schemas.common import AnalyzeStockMovementRequest

app = FastAPI(title="Stock RAG API")


@app.get("/health")
async def health():
    """Health check 엔드포인트"""
    return {"status": "ok", "env": settings.APP_ENV}


@app.post("/api/analyze-stock-movement")
async def analyze_stock_movement(request: AnalyzeStockMovementRequest):
    """
    주식 상승/하락 원인 분석 API - 3개 원인 도출 + 영향받는 종목 분석
    
    Body에 JSON으로 전달:
    {
        "stock_name": "LG화학",
        "date": "2025-10-22",
        "movement_type": "up"  // 또는 "down"
    }
    """
    stock_name = request.stock_name
    date = request.date
    movement_type = request.movement_type
    
    try:
        # 날짜 파싱
        target_date = datetime.fromisoformat(f"{date}T00:00:00+09:00")
    except Exception as e:
        return {"error": f"날짜 파싱 오류: {str(e)}"}
    
    try:
        # 서비스 초기화
        rag_service = RAGService()
        bm25_service = BM25Service()
        
        # BM25 인덱스 구축 (모든 chunk 가져오기)
        all_chunks = rag_service.get_all_chunks()
        if all_chunks:
            bm25_service.build_index(all_chunks)
        
        hybrid_search = HybridSearchService(rag_service, bm25_service)
        
        # 날짜 범위: 2일 전 ~ 해당 날짜
        start_date = target_date - timedelta(days=2)
        end_date = target_date
        
        # 검색 쿼리: 상승/하락에 따라 조정
        movement_text = "상승" if movement_type == "up" else "하락"
        
        # 검색 (1): 명시적 원인 검색
        explicit_query = f"{stock_name} 주가 {movement_text} 원인 이유 급등 급락 배경"
        explicit_chunks = hybrid_search.search(
            query=explicit_query,
            ticker=stock_name,
            start_date=start_date,
            end_date=end_date,
            tags={"ticker": stock_name},
            k=30
        )
        
        # 검색 (2): 단순 Event 검색 (날짜 필터만, 종목명만 쿼리)
        event_query = stock_name  # 종목명만
        event_chunks = hybrid_search.search(
            query=event_query,
            ticker=stock_name,
            start_date=start_date,
            end_date=end_date,
            tags={"ticker": stock_name},
            k=30
        )
        
        if not explicit_chunks and not event_chunks:
            return {
                "ticker": stock_name,
                "date": target_date.date().isoformat(),
                "movement_type": movement_type,
                "causes": [],
                "summary": "관련 뉴스를 찾을 수 없습니다.",
                "total_confidence": "Low",
                "explicit_chunks_found": 0,
                "event_chunks_found": 0,
                "related_stocks": []
            }
        
        # 3개 원인 분석
        result = analyze_three_causes_with_events(
            explicit_cause_chunks=explicit_chunks,
            event_chunks=event_chunks,
            ticker=stock_name,
            date=target_date,
            movement_type=movement_type
        )
        
        # 메타 정보 추가
        result["explicit_chunks_found"] = len(explicit_chunks)
        result["event_chunks_found"] = len(event_chunks)
        result["movement_type"] = movement_type
        
        # 영향받는 종목 분석 추가
        related_stocks_result = analyze_related_stocks(
            stock_name=stock_name,
            movement_type=movement_type,
            causes=result.get("causes", [])
        )
        result["related_stocks"] = related_stocks_result.get("related_stocks", [])
        
        return result
        
    except Exception as e:
        return {
            "error": f"분석 중 오류 발생: {str(e)}",
            "ticker": stock_name,
            "date": target_date.date().isoformat() if 'target_date' in locals() else date,
            "movement_type": movement_type
        }


@app.get("/rag/search")
async def rag_search(
    stock_name: str = Query(..., description="종목명"),
    target_date: str = Query(..., description="목표 날짜 (ISO 형식: YYYY-MM-DD 또는 YYYY-MM-DDTHH:MM:SS)"),
    n_results: int = Query(default=10, description="반환할 결과 수"),
):
    """
    특정 종목이 특정 날짜에 왜 올랐는지(또는 내렸는지) RAG로 검색합니다.
    
    - stock_name: 종목명 (예: "삼성전자")
    - target_date: 목표 날짜 (예: "2025-10-22" 또는 "2025-10-22T09:28:00")
    - n_results: 반환할 chunk 수
    
    예시: /rag/search?stock_name=삼성전자&target_date=2025-10-22&n_results=10
    """
    try:
        # 날짜 파싱
        if "T" in target_date:
            target_dt = datetime.fromisoformat(target_date.replace("Z", "+00:00"))
        else:
            target_dt = datetime.fromisoformat(f"{target_date}T00:00:00+09:00")
    except Exception as e:
        return {"error": f"날짜 파싱 오류: {str(e)}"}
    
    rag_service = RAGService()
    results = rag_service.search_by_stock_and_date(
        stock_name=stock_name,
        target_date=target_dt,
        n_results=n_results
    )
    
    # 결과 포맷팅
    if results:
        contents = [r["content"] for r in results]
        summary = "\n\n".join([f"[{i+1}] {content}" for i, content in enumerate(contents)])
    else:
        summary = "관련 뉴스를 찾을 수 없습니다."
    
    return {
        "stock_name": stock_name,
        "target_date": target_dt.isoformat(),
        "results_count": len(results),
        "results": results,
        "summary": summary
    }


@app.get("/rag/stats")
async def rag_stats():
    """RAG 인덱스 통계 정보를 조회합니다."""
    rag_service = RAGService()
    stats = rag_service.get_collection_stats()
    return stats

