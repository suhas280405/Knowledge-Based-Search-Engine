"""FastAPI startup and dependency diagnostics without remote calls on import."""
from contextlib import asynccontextmanager
import tempfile

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import settings
from .llm import get_llm, ModelUnavailableError
from .storage import get_embeddings, open_vectorstore
from .routers import qa_service, query_service, question_service, document_router
from .document_processor import DocumentProcessor
from .upload_limits import UploadBodyLimitMiddleware


def create_app(config=settings):
    @asynccontextmanager
    async def lifespan(app):
        config.create_directories()
        config.validate_device()
        yield

    app = FastAPI(title=config.app_name, description=config.app_description,
                  version=config.app_version, lifespan=lifespan)
    from .sessions import install_sessions
    install_sessions(app, config)
    app.state.document_processor = DocumentProcessor(config)
    app.add_middleware(UploadBodyLimitMiddleware, config=config)
    app.add_middleware(CORSMiddleware, allow_origins=config.cors_origins,
                       allow_credentials=True, allow_methods=['*'], allow_headers=['*'])

    @app.get('/health', tags=['Diagnostics'])
    def health():
        """Liveness: the HTTP process is responding, not proof that RAG is ready."""
        return {'status': 'alive'}

    @app.get('/ready', tags=['Diagnostics'])
    def ready():
        """Local dependency initialization; no paid provider request is performed."""
        checks = {}
        try:
            config.create_directories()
            # A probe must verify writable storage, not just that a directory exists.
            with tempfile.NamedTemporaryFile(dir=config.storage_root):
                pass
            checks['storage'] = 'writable'
        except OSError:
            return JSONResponse(status_code=503, content={'status': 'not_ready', 'checks': {'storage': 'unavailable'}})
        try:
            get_llm(config)
            checks['llm'] = 'mock' if config.llm_provider == 'mock' else 'initialized_credentials_unverified'
        except ModelUnavailableError as exc:
            checks['llm'] = str(exc)
        try:
            embeddings = get_embeddings(config)
            store = open_vectorstore(config.data_dir, config, embeddings)
            store.get(limit=1)
            checks['retrieval'] = 'initialized'
        except Exception:
            checks['retrieval'] = 'unavailable: prepare the embedding model and check vector storage/device settings'
        ok = checks.get('llm') in ('mock', 'initialized_credentials_unverified') and checks.get('retrieval') == 'initialized'
        return JSONResponse(status_code=200 if ok else 503, content={
            'status': 'ready' if ok else 'not_ready', 'mode': config.llm_provider,
            'provider_request_verified': False, 'checks': checks,
        })

    @app.exception_handler(ModelUnavailableError)
    async def model_unavailable(request, exc):
        return JSONResponse(status_code=503, content={'detail': str(exc)})

    app.include_router(qa_service.router, tags=['Answer Generation'])
    app.include_router(query_service.router, tags=['Query Expansion'])
    app.include_router(question_service.router, tags=['Hypothetical Question Generation'])
    app.include_router(document_router.router, tags=['Document Management'])
    return app


app = create_app()
