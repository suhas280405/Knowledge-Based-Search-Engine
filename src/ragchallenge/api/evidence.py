"""Local evidence selection. Keep vector distances separate from ranking."""
import json
import re


STOP = set('what where when which does with from have this that were will would should could '
           'only missing applies apply requirement requirements'.split())


def terms(text):
    return {t for t in re.findall(r'\w+(?:[-.]\w+)*', text.casefold())
            if len(t) >= 4 or any(c.isdigit() for c in t)} - STOP


def weak_match(query_terms, document, distance, best, limit, covered=None):
    """Prune weak, unrelated prose while retaining strong semantic paraphrases."""
    if limit is None or not query_terms or document.metadata.get('file_type') == '.pdf':
        return False
    # Generic document/question words should not rescue a near-threshold match.
    informative = query_terms - {'company', 'document', 'documents', 'information', 'policy', 'explain', 'long'}
    hits = informative.intersection(terms(document.page_content))
    if (covered is not None and best <= .20 and distance > best + .10
            and not (hits - covered)
            and not any(any(c.isdigit() for c in hit) for hit in hits)):
        return True
    # With a strong anchor, a much weaker hit sharing at most one term often
    # reflects generic wording. Retain exact identifiers and numbers, which
    # can distinguish a second part of a question despite weak semantics.
    if best <= .20 and distance > best + .12 and len(hits) <= 1:
        if not any(any(c.isdigit() for c in hit) for hit in hits):
            return True
    if distance <= min(best + .12, limit * .9):
        return False
    return not hits


def rerank(question, candidates):
    query = terms(question)
    identifiers = {t for t in query if any(c.isdigit() for c in t)}

    def priority(candidate):
        doc, distance, _ = candidate
        hits = terms(doc.page_content) & query
        # Small lexical tie-breaker, with extra weight for literal codes/numbers.
        bonus = .025 * len(hits) / max(1, len(query))
        return distance - bonus - (.025 if hits & identifiers else 0)

    return sorted(candidates, key=priority)


def redundant(document, store, sources):
    """Skip contained chunks only within the same document and location."""
    meta = document.metadata
    if not meta.get('document_id'):
        return False
    text = ' '.join(document.page_content.split())
    return any(s['knowledge_base'] == store and
               all(s[key] == meta.get(key) for key in ('document_id', 'page', 'section')) and
               text in ' '.join(s['passage'].split()) for s in sources)


def prompt_context(sources):
    # Internal storage keys and similarity scores are not evidence.
    fields = ('citation_id', 'filename', 'page', 'section', 'passage')
    return json.dumps([{k: s[k] for k in fields if s.get(k) is not None}
                       for s in sources], ensure_ascii=False)


def unsupported_absence(answer, sources, cited):
    """Require explicit wording for categorical absence claims even after an audit."""
    def normalize(text):
        return ' '.join(text.casefold().replace('*', '').split())

    evidence = [normalize(s['passage']) for s in sources if s['citation_id'] in cited]
    for match in re.finditer(r"\bthere (?:is|are) (no [^.!?\[\n]+)", normalize(answer)):
        claim = re.split(r'\s+(?:under|according to|in the supplied|in the provided)\s+', match[1])[0].strip()
        if re.match(r'no (?:evidence|information|mention|indication|reference|details?)\b', claim):
            continue
        if not any(re.search(r'\b' + re.escape(claim) + r'\b', text) for text in evidence):
            return True
    return False
