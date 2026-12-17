"""FastAPI startup and dependency diagnostics without remote calls on import."""
from contextlib import asynccontextmanager
import asyncio
import logging
import tempfile

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import PROJECT_ROOT, settings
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
        if getattr(app.state, 'prepare_demo_samples', False):
            from .demo_samples import prepare_demo_samples
            await prepare_demo_samples(config)
        from starlette.concurrency import run_in_threadpool
        async def sweep():
            try:
                await run_in_threadpool(app.state.demo.cleanup)
            except Exception as exc:
                logging.getLogger(__name__).warning('Cleanup sweep deferred (%s)', type(exc).__name__)
        await sweep()
        stop = asyncio.Event()
        async def cleanup_loop():
            while not stop.is_set():
                try:
                    await asyncio.wait_for(stop.wait(), config.cleanup_interval_seconds)
                except TimeoutError:
                    await sweep()
        task = asyncio.create_task(cleanup_loop())
        try:
            yield
        finally:
            stop.set()
            await task

    app = FastAPI(title=config.app_name, description=config.app_description,
                  version=config.app_version, lifespan=lifespan)
    app.state.document_processor = DocumentProcessor(config)
    app.add_middleware(UploadBodyLimitMiddleware, config=config)
    # Admission precedes body buffering/parsing, including rejected concurrent uploads.
    from .sessions import install_sessions
    install_sessions(app, config)
    app.add_middleware(CORSMiddleware, allow_origins=config.cors_origins,
                       allow_credentials=True, allow_methods=['*'], allow_headers=['*'])

    @app.get('/health', tags=['Diagnostics'])
    def health():
        """Liveness: the HTTP process is responding, not proof that RAG is ready."""
        return {'status': 'alive'}

    @app.get('/demo-samples', tags=['Diagnostics'])
    def demo_samples():
        from .demo_samples import samples_ready
        try:
            available = samples_ready(config)
        except Exception:
            available = False
        return {'available': available, 'corpus': 'synthetic-v1'}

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
    # Mount the frontend last so API routes take precedence on the same origin.
    prototype = PROJECT_ROOT / 'prototype-2'
    if prototype.is_dir():
        app.mount('/', StaticFiles(directory=prototype, html=True), name='frontend')
    return app


app = create_app()
