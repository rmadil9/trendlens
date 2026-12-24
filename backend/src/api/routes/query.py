import logging

from fastapi import APIRouter, Depends, HTTPException
from qdrant_client import QdrantClient

from src.api.dependencies import get_qdrant
from src.api.models.request import QueryRequest
from src.api.models.response import QueryResponse, Source
from src.errors import ProviderRateLimitError
from src.generation.answerer import answer_question

logger = logging.getLogger(__name__)

router = APIRouter()

LIMIT_MESSAGE = "Limit reached, try again later."


@router.post("/query", response_model=QueryResponse)
def query(body: QueryRequest, qdrant: QdrantClient = Depends(get_qdrant)) -> QueryResponse:
    # Depends(get_qdrant) tells FastAPI: call get_qdrant(request) and pass the result
    # here as `qdrant`. This is dependency injection — the endpoint never calls get_client()
    # itself, so it stays testable (tests can inject a fake client via Depends override).
    try:
        answer = answer_question(body.question, qdrant, body.time_window)
        return QueryResponse(
            answer=answer.text,
            sources=[Source(**s) for s in answer.sources],
            model=answer.model,
        )
    except ProviderRateLimitError as e:
        logger.warning("Query refused by provider limit: %s", e)
        # 429, not 500: nothing is broken, and the UI shows this text as-is.
        raise HTTPException(status_code=429, detail=LIMIT_MESSAGE) from e
    except Exception as e:
        logger.exception("Query failed for question=%r", body.question)
        # Re-raise as 500 so the client gets a proper JSON error, not an HTML traceback
        raise HTTPException(status_code=500, detail="Internal server error") from e
