from datetime import datetime, timedelta
from fastapi import FastAPI, Query
from app.services.rag_service import RAGService
from app.services.bm25_service import BM25Service
from app.services.hybrid_search import HybridSearchService
from app.services.cause_analyzer import analyze_three_causes_with_events
from app.services.related_stocks_analyzer import analyze_related_stocks
from app.clients.openai_client import extract_query_info
from app.config import settings
from app.schemas.common import AnalyzeStockMovementRequest, ChatQuestionRequest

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
        explicit_query = f"{stock_name} 주가 {movement_text} 원인 이유"
        explicit_chunks = hybrid_search.search(
            query=explicit_query,
            ticker=stock_name,
            start_date=start_date,
            end_date=end_date,
            tags={"ticker": stock_name},
            k=30,
            movement_type=movement_type  # 키워드 확장용
        )
        
        # 검색 (2): 단순 Event 검색 (날짜 필터만, 종목명만 쿼리)
        event_query = stock_name  # 종목명만
        event_chunks = hybrid_search.search(
            query=event_query,
            ticker=stock_name,
            start_date=start_date,
            end_date=end_date,
            tags={"ticker": stock_name},
            k=30,
            movement_type=movement_type  # 키워드 확장용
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


@app.post("/api/chat-analyze")
async def chat_analyze(request: ChatQuestionRequest):
    """
    채팅형 주식 분석 API - 질문에서 정보를 추출하고 분석 리포트 제공
    
    Body에 JSON으로 전달:
    {
        "question": "S-Oil이 2025-10-22에 왜 올랐어?"
    }
    """
    question = request.question
    
    try:
        # 1. 질문에서 정보 추출
        extracted_info = extract_query_info(question)
        
        stock_name = extracted_info.get("stock_name")
        published_at_kst = extracted_info.get("published_at_kst")
        movement_type = extracted_info.get("movement_type")
        
        # 2. 추출 실패 체크
        if not stock_name or not published_at_kst or not movement_type:
            missing_fields = []
            if not stock_name:
                missing_fields.append("stock_name")
            if not published_at_kst:
                missing_fields.append("published_at_kst")
            if not movement_type:
                missing_fields.append("movement_type")
            
            return {
                "success": False,
                "error": "정보 추출 실패",
                "message": f"질문에서 다음 정보를 추출할 수 없습니다: {', '.join(missing_fields)}",
                "extracted_info": extracted_info
            }
        
        # 3. 날짜 파싱
        try:
            target_date = datetime.fromisoformat(published_at_kst.replace("Z", "+00:00"))
        except Exception as e:
            return {
                "success": False,
                "error": "날짜 파싱 오류",
                "message": f"날짜 형식이 올바르지 않습니다: {str(e)}",
                "extracted_info": extracted_info
            }
        
        # 4. ChromaDB에 데이터 존재 여부 확인
        rag_service = RAGService()
        data_exists = rag_service.check_data_exists(stock_name, published_at_kst)
        
        if not data_exists:
            return {
                "success": False,
                "error": "데이터 없음",
                "message": f"ChromaDB에 {stock_name}의 {published_at_kst} 날짜 데이터가 없습니다.",
                "stock_name": stock_name,
                "published_at_kst": published_at_kst
            }
        
        # 5. 기존 분석 로직 실행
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
        explicit_query = f"{stock_name} 주가 {movement_text} 원인 이유"
        explicit_chunks = hybrid_search.search(
            query=explicit_query,
            ticker=stock_name,
            start_date=start_date,
            end_date=end_date,
            tags={"ticker": stock_name},
            k=30,
            movement_type=movement_type
        )
        
        # 검색 (2): 단순 Event 검색 (날짜 필터만, 종목명만 쿼리)
        event_query = stock_name
        event_chunks = hybrid_search.search(
            query=event_query,
            ticker=stock_name,
            start_date=start_date,
            end_date=end_date,
            tags={"ticker": stock_name},
            k=30,
            movement_type=movement_type
        )
        
        if not explicit_chunks and not event_chunks:
            return {
                "success": True,
                "stock_name": stock_name,
                "published_at_kst": published_at_kst,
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
        result["success"] = True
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
            "success": False,
            "error": "분석 중 오류 발생",
            "message": str(e)
        }

