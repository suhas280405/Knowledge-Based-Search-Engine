"""Retrieval sees only the catalog's committed document generations."""
from langchain_chroma import Chroma
from .document_catalog import DocumentCatalog


class ManagedChroma(Chroma):
    def __init__(self, *, catalog, **kwargs):
        super().__init__(**kwargs)
        self.catalog: DocumentCatalog = catalog

    def similarity_search_with_score(self, query, k=4, filter=None, **kwargs):
        if k <= 0:
            return []
        total = self._collection.count()
        if not total:
            return []
        records, legacy_ids = self.catalog.visibility()

        def visible(doc):
            document_id = doc.metadata.get('document_id')
            record = records.get(document_id) if document_id else legacy_ids.get(doc.id)
            if record is None:
                # Preserve untouched historical indexes. Managed chunks without
                # a record are unpublished and must never be retrieved.
                return document_id is None
            return (record['status'] == 'ready' and
                    (document_id is None or (doc.metadata.get('generation') == record['generation'] and
                                              doc.metadata.get('owner_id') == record['owner_id'])))

        # Fetch additional candidates only if unpublished/retired chunks crowd
        # out live ones. Recovery physically removes them on the next mutation.
        count = min(max(k * 2, 4), total)
        while True:
            candidates = super().similarity_search_with_score(query, k=count, filter=filter, **kwargs)
            result = [(doc, score) for doc, score in candidates if visible(doc)]
            if len(result) >= k or count >= total or len(candidates) < count:
                return result[:k]
            count = min(count * 2, total)
