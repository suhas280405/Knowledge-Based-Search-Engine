from fastapi import APIRouter, HTTPException
from ragchallenge.api.generator import QUESTION_GENERATOR
from ragchallenge.api.schemas.messages import DocumentRequest, QuestionsResponse

router = APIRouter(responses={404: {'description': 'Not Found'}})

@router.post('/generate-questions', response_model=QuestionsResponse)
def generate_questions(request: DocumentRequest):
    """Use the same configured provider as answering and paraphrasing."""
    try:
        return QuestionsResponse(document=request.document,
            generated_questions=QUESTION_GENERATOR.generate(request.document))
    except Exception:
        raise HTTPException(status_code=503, detail='Question generation is temporarily unavailable') from None
