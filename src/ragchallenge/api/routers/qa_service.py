
from ragchallenge.api.rag import get_rag_model, get_user_rag_model, get_combined_rag_model
from fastapi import APIRouter, HTTPException, Query
from ragchallenge.api.schemas.messages import ChatResponse, ChatRequest, ChatMessage
from typing import Optional, Literal
from ragchallenge.api.llm import ModelUnavailableError, get_answer_llm
from ragchallenge.api.config import settings

router = APIRouter(responses={404: {"description": "Not Found"}})


# ---------------------------- Endpoints --------------------------- #


@router.post("/generate-answer", response_model=ChatResponse)
def generate_answer(
    request: ChatRequest, 
    user_id: Optional[str] = Query(None, description="User ID for personal knowledge base"),
    use_combined: bool = Query(False, description="Search both personal and default knowledge base"),
    provider: Optional[Literal["google", "groq"]] = Query(None)
):
    """Default: no user_id. Personal: user_id. Combined: user_id and use_combined=true.

    User IDs select local stores; they are not authenticated until R6.
    """
    if use_combined and not user_id:
        raise HTTPException(status_code=422, detail='Combined search requires a user ID')
    try:
        # Get the user's question from the last message in the list
        user_message = request.messages[-1].content
        
        # Select appropriate RAG model based on user preferences
        if use_combined and user_id:
            rag_model = get_combined_rag_model(user_id)
        elif user_id:
            rag_model = get_user_rag_model(user_id)
        else:
            rag_model = get_rag_model()
        
        response = rag_model.answer_question(user_message, model=get_answer_llm(provider)) if provider else rag_model.answer_question(user_message)
        request.messages.append(ChatMessage(role="assistant", content=response.get("answer")))

        # Return the updated messages list with the generated answer appended
        return ChatResponse(
            retrieval=response.get('retrieval', {}),
            provider=provider or settings.llm_provider,
            model=settings.groq_chat_model if provider == "groq" else settings.chat_model if (provider or settings.llm_provider) == "google" else "mock",
            expansion_status=response.get('expansion_status', 'disabled'),
            messages=request.messages, 
            questions=response.get("question"), 
            documents=response.get("documents"),
            sources=response.get("sources", []), citations=response.get("citations", []),
            user_id=str(user_id) if user_id is not None else "",
            knowledge_base_type="personal" if user_id and not use_combined else "combined" if use_combined else "default"
        )

    except ModelUnavailableError as e:
        raise HTTPException(status_code=429 if e.code in ('rate_limit', 'quota_exhausted') else 503, detail=str(e), headers={'X-Provider-Error': e.code, **({'Retry-After':str(e.retry_after)} if e.retry_after else {})}) from None
    except Exception as e:
        raise HTTPException(status_code=503, detail="Question answering is temporarily unavailable") from None


@router.post("/generate-answer-personal", response_model=ChatResponse)
def generate_answer_personal(request: ChatRequest, user_id: str, provider: Optional[Literal["google", "groq"]] = Query(None)):
    """Generate an answer using only the user's personal knowledge base."""
    try:
        user_message = request.messages[-1].content
        rag_model = get_user_rag_model(user_id)
        response = rag_model.answer_question(user_message, model=get_answer_llm(provider)) if provider else rag_model.answer_question(user_message)
        request.messages.append(ChatMessage(role="assistant", content=response.get("answer")))

        return ChatResponse(
            retrieval=response.get('retrieval', {}),
            provider=provider or settings.llm_provider,
            model=settings.groq_chat_model if provider == "groq" else settings.chat_model if (provider or settings.llm_provider) == "google" else "mock",
            expansion_status=response.get('expansion_status', 'disabled'),
            messages=request.messages, 
            questions=response.get("question"), 
            documents=response.get("documents"),
            sources=response.get("sources", []), citations=response.get("citations", []),
            user_id=user_id,
            knowledge_base_type="personal"
        )

    except ModelUnavailableError as e:
        raise HTTPException(status_code=429 if e.code in ('rate_limit', 'quota_exhausted') else 503, detail=str(e), headers={'X-Provider-Error': e.code, **({'Retry-After':str(e.retry_after)} if e.retry_after else {})}) from None
    except Exception as e:
        raise HTTPException(status_code=503, detail="Question answering is temporarily unavailable") from None
