"""Document identity API; authenticated owner resolution is introduced in R6."""
import uuid
from typing import Optional
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from ..document_processor import DocumentProcessor

router = APIRouter(prefix='/documents', tags=['documents'])


def get_processor(request: Request) -> DocumentProcessor:
    return request.app.state.document_processor


@router.post('/upload')
async def upload_document(file: UploadFile = File(...), user_id: Optional[str] = Query(None),
                          processor: DocumentProcessor = Depends(get_processor)):
    owner = str(uuid.uuid4()) if user_id is None else user_id
    result = await processor.process_and_store_document(file, owner)
    return dict(result, user_id=owner)


@router.put('/{user_id}/{document_id}')
async def replace_document(user_id: str, document_id: str, file: UploadFile = File(...),
                           processor: DocumentProcessor = Depends(get_processor)):
    result = await processor.process_and_store_document(file, user_id, replace_id=document_id)
    return dict(result, user_id=user_id)


@router.get('/list/{user_id}')
def list_user_documents(user_id: str, processor: DocumentProcessor = Depends(get_processor)):
    documents = processor.list_user_documents(user_id)
    return dict(user_id=user_id, documents=documents, total_documents=len(documents))


@router.delete('/{user_id}/{document_id}')
def delete_document(user_id: str, document_id: str, processor: DocumentProcessor = Depends(get_processor)):
    """Delete exactly one document by the ID returned at upload/list time."""
    return processor.delete_user_document(user_id, document_id)


@router.post('/upload-multiple')
async def upload_multiple_documents(files: list[UploadFile] = File(...), user_id: Optional[str] = Query(None),
                                    processor: DocumentProcessor = Depends(get_processor)):
    owner = str(uuid.uuid4()) if user_id is None else user_id
    try:
        processor._scope(owner)
        if len(files) > processor.config.max_batch_files:
            raise HTTPException(413, 'Batch exceeds MAX_BATCH_FILES')
        results = []
        for file in files:
            try:
                result = await processor.process_and_store_document(file, owner)
                results.append(dict(result, user_id=owner))
            except HTTPException as exc:
                results.append(dict(status='error', document_name=file.filename,
                                    status_code=exc.status_code, error=exc.detail))
        return dict(user_id=owner, total_files=len(files), results=results,
                    successful_uploads=sum(r['status'] == 'success' for r in results),
                    failed_uploads=sum(r['status'] == 'error' for r in results))
    finally:
        for file in files:
            await file.close()


@router.get('/vectorstore/info/{user_id}')
def get_vectorstore_info(user_id: str, processor: DocumentProcessor = Depends(get_processor)):
    documents = processor.list_user_documents(user_id)
    ready = [doc for doc in documents if doc['status'] == 'ready']
    return dict(user_id=user_id, total_documents=len(documents), ready_documents=len(ready),
                total_chunks=sum(doc['chunks'] for doc in ready), documents=documents,
                status='exists' if documents else 'empty')


@router.post('/clear/{user_id}')
def clear_user_vectorstore(user_id: str, confirm: bool = Query(False),
                           processor: DocumentProcessor = Depends(get_processor)):
    if not confirm:
        raise HTTPException(400, 'Explicit confirmation required: confirm=true')
    return processor.clear_user_documents(user_id)
