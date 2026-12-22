"""Shared settings; relative paths are anchored to the checkout."""
from pathlib import Path
from typing import Literal
from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / '.env', env_file_encoding='utf-8', extra='ignore', hide_input_in_errors=True)
    app_name: str = 'RAG Knowledge-Based Search Engine'
    app_description: str = 'Document upload and retrieval-augmented question answering.'
    app_version: str = '0.1.0'
    contact_name: str = ''
    contact_email: str = ''
    contact_url: str = ''
    license_name: str = ''
    license_url: str = ''
    storage_root: Path = PROJECT_ROOT / 'data'
    data_dir: Path | None = None  # DATA_DIR remains the default vector-store path.
    vector_collection: str = Field(default='langchain', min_length=3)
    storage_provider: Literal['local', 'supabase'] = 'local'
    supabase_database_url: SecretStr = Field(default=SecretStr(''), repr=False)
    embedding_model: str = Field(default='thenlper/gte-small', min_length=1)
    embedding_provider: Literal['local', 'cloudflare'] = 'local'
    cloudflare_accountid: str = ''
    cloudflare_apitoken: SecretStr = Field(default=SecretStr(''), repr=False)
    embedding_model_device: str = 'cpu'
    embedding_normalize: bool = True
    embedding_local_files_only: bool = True
    llm_provider: Literal['google', 'mock'] = 'google'
    chat_model: str = 'gemini-3.5-flash-lite'
    chat_model_task: str = 'text-generation'  # legacy .env compatibility
    google_api_key: SecretStr = Field(default=SecretStr(''), repr=False)
    groq_api_key: SecretStr = Field(default=SecretStr(''), repr=False)
    groq_chat_model: str = 'openai/gpt-oss-20b'
    llm_temperature: float = Field(default=0.2, ge=0, le=2)
    llm_max_output_tokens: int = Field(default=2048, gt=0)
    llm_timeout: float = Field(default=30, gt=0)
    llm_max_retries: int = Field(default=1, ge=0, le=5)
    google_request_interval: float = Field(default=4, ge=0, le=60)
    groq_request_interval: float = Field(default=12, ge=0, le=60)
    api_host: str = '127.0.0.1'
    api_port: int = Field(default=8082, ge=1, le=65535)
    api_base_url: str | None = None
    gui_host: str = '127.0.0.1'
    gui_port: int = Field(default=7860, ge=1, le=65535)
    gui_share: bool = False
    session_ttl_seconds: int = Field(default=86400, ge=60)
    session_creations_per_minute: int = Field(default=30, ge=1)
    session_requests_per_minute: int = Field(default=120, ge=1)
    cleanup_interval_seconds: int = Field(default=300, ge=1)
    max_tracked_workspaces: int = Field(default=1000, ge=1)
    max_sessions_per_day: int = Field(default=100, ge=1)
    max_workspace_documents: int = Field(default=10, ge=1)
    max_workspace_chunks: int = Field(default=2000, ge=1)
    max_workspace_disk_bytes: int = Field(default=64 * 1024 * 1024, ge=1)
    max_demo_disk_bytes: int = Field(default=512 * 1024 * 1024, ge=1)
    # Conservative headroom below the Supabase free database quota.
    supabase_max_database_bytes: int = Field(default=400 * 1024 * 1024, ge=1)
    max_active_requests: int = Field(default=12, ge=1)
    max_concurrent_ingestions: int = Field(default=1, ge=1)
    max_concurrent_generations: int = Field(default=2, ge=1)
    max_session_provider_attempts_per_day: int = Field(default=40, ge=1)
    max_global_provider_attempts_per_day: int = Field(default=400, ge=1)
    max_generation_body_bytes: int = Field(default=64 * 1024, ge=1)
    cors_origins: list[str] = ['http://localhost:7860', 'http://127.0.0.1:7860']
    startup_timeout: float = Field(default=60, gt=0)
    max_upload_bytes: int = Field(default=10 * 1024 * 1024, gt=0)
    max_batch_files: int = Field(default=10, gt=0, le=100)
    max_extracted_chars: int = Field(default=1_000_000, gt=0)
    max_document_pages: int = Field(default=1000, gt=0)
    max_document_chunks: int = Field(default=2000, gt=0)
    max_docx_uncompressed_bytes: int = Field(default=50 * 1024 * 1024, gt=0)
    max_docx_archive_entries: int = Field(default=10000, gt=0)
    document_chunk_size: int = Field(default=1000, ge=10)
    document_chunk_overlap: int = Field(default=200, ge=0)
    document_lock_timeout: float = Field(default=30, gt=0)
    rag_top_k: int = Field(default=4, ge=1, le=20)
    rag_query_expansion: bool = False
    rag_expansion_max_alternatives: int = Field(default=2, ge=1, le=3)
    rag_expansion_timeout: float = Field(default=8, gt=0, le=30)
    rag_context_chars: int = Field(default=12000, ge=100, le=100000)
    # Squared L2; the Cloudflare default is selected below unless overridden.
    rag_max_distance: float | None = Field(default=0.4, ge=0)
    # Keep bounded same-page PDF context once that document/page has a strong hit.
    rag_pdf_page_context: bool = True

    @field_validator('embedding_model_device')
    @classmethod
    def valid_device(cls, value):
        value = value.strip().lower()
        if value not in ('cpu', 'mps', 'cuda') and not (value.startswith('cuda:') and value[5:].isdigit()):
            raise ValueError('EMBEDDING_MODEL_DEVICE must be cpu, mps, cuda, or cuda:N')
        return value

    @model_validator(mode='after')
    def resolve_configuration(self):
        if self.embedding_provider == 'cloudflare' and 'rag_max_distance' not in self.model_fields_set:
            self.rag_max_distance = 0.85
        if self.document_chunk_overlap >= self.document_chunk_size:
            raise ValueError('DOCUMENT_CHUNK_OVERLAP must be smaller than DOCUMENT_CHUNK_SIZE')
        def absolute(path):
            return (PROJECT_ROOT / path).resolve() if not path.is_absolute() else path.resolve()
        self.storage_root = absolute(self.storage_root)
        self.data_dir = absolute(self.data_dir) if self.data_dir is not None else self.storage_root / 'vectorstore'
        if self.llm_provider == 'google' and not self.chat_model.startswith('gemini-'):
            raise ValueError('CHAT_MODEL must be a Gemini model ID when LLM_PROVIDER=google')
        if self.api_base_url is None:
            host = '127.0.0.1' if self.api_host in ('0.0.0.0', '::') else self.api_host
            host = f'[{host}]' if ':' in host else host
            self.api_base_url = f'http://{host}:{self.api_port}'
        if not self.api_base_url.startswith(('http://', 'https://')):
            raise ValueError('API_BASE_URL must start with http:// or https://')
        self.api_base_url = self.api_base_url.rstrip('/')
        return self

    @property
    def upload_dir(self):
        return self.storage_root / 'uploads'

    @property
    def user_vectorstores_dir(self):
        return self.storage_root / 'user_vectorstores'

    @property
    def raw_docs_dir(self):
        return self.storage_root / 'raw'

    def user_vectorstore_path(self, user_id: str):
        # Containment is needed even before R6 adds authorization.
        if not user_id or len(user_id) > 128 or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_' for c in user_id):
            raise ValueError('Invalid user ID: use letters, numbers, hyphens, or underscores')
        root = self.user_vectorstores_dir.resolve()
        path = (root / user_id).resolve()
        if not path.is_relative_to(root):
            raise ValueError('User storage path escapes the configured storage root')
        return path

    def create_directories(self):
        for path in (self.storage_root, self.data_dir, self.upload_dir, self.user_vectorstores_dir, self.raw_docs_dir):
            path.mkdir(parents=True, exist_ok=True)

    def validate_device(self):
        if self.embedding_model_device == 'cpu':
            return
        import torch
        device = self.embedding_model_device
        if device == 'mps' and not torch.backends.mps.is_available():
            raise ValueError('EMBEDDING_MODEL_DEVICE=mps is unavailable; use cpu on this machine')
        if device.startswith('cuda'):
            index = int(device.split(':')[1]) if ':' in device else 0
            if not torch.cuda.is_available() or index >= torch.cuda.device_count():
                raise ValueError('Requested CUDA device is unavailable; use cpu or an available GPU')

settings = Settings()
