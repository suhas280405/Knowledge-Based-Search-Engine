"""Shared embedding configuration and Chroma collection for all read/write paths."""
from functools import lru_cache
from pathlib import Path
from .config import Settings, settings


@lru_cache(maxsize=4)
def _load_embeddings(model, device, normalize, local_files_only):
    from langchain_huggingface import HuggingFaceEmbeddings
    return HuggingFaceEmbeddings(
        model_name=model,
        model_kwargs={'device': device, 'local_files_only': local_files_only},
        encode_kwargs={'normalize_embeddings': normalize},
    )


def get_embeddings(config: Settings = settings):
    if config.embedding_provider == 'cloudflare':
        from .cloudflare_embeddings import CloudflareEmbeddings
        return CloudflareEmbeddings(config.cloudflare_accountid, config.cloudflare_apitoken.get_secret_value())
    config.validate_device()
    return _load_embeddings(config.embedding_model, config.embedding_model_device,
                            config.embedding_normalize, config.embedding_local_files_only)


def open_vectorstore(path: Path | str, config: Settings = settings, embeddings=None, *, metadata_only=False):
    if config.storage_provider == 'supabase':
        from .supabase_storage import PostgresVectorStore, namespace_for
        return PostgresVectorStore(config, namespace_for(path, config),
            None if metadata_only else (embeddings if embeddings is not None else get_embeddings(config)))
    from .managed_vectorstore import ManagedChroma
    from .document_catalog import DocumentCatalog
    Path(path).mkdir(parents=True, exist_ok=True)
    return ManagedChroma(
        catalog=DocumentCatalog(path, config.vector_collection, config.document_lock_timeout),
        collection_name=config.vector_collection, persist_directory=str(path),
        embedding_function=None if metadata_only else (embeddings if embeddings is not None else get_embeddings(config)),
    )
