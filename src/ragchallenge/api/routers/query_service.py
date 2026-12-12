from fastapi import APIRouter, HTTPException
from ragchallenge.api.paraphraser import PARAPHRASER
from ragchallenge.api.schemas.messages import ChatRequest, QueryResponse
from ragchallenge.api.llm import ModelUnavailableError

router = APIRouter(responses={404: {"description": "Not Found"}})


# ---------------------------- Endpoints --------------------------- #

@router.post("/expand-query", response_model=QueryResponse)
def generate_queries(request: ChatRequest):
    """Generate optional alternative queries using the configured provider."""
    try:
        # Get the user's question from the last message in the list and expand it
        user_message = request.messages[-1].content
        expanded_queries = PARAPHRASER.rephrase(user_message)
        return QueryResponse(original_query=user_message, expanded_queries=expanded_queries)

    except ModelUnavailableError as e:
        raise HTTPException(status_code=503, detail=str(e)) from None
    except Exception:
        raise HTTPException(status_code=503, detail='Query expansion is temporarily unavailable') from None
