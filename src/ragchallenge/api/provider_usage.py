"""Metadata-only provider accounting. Never record prompts, keys or document text."""
from contextlib import contextmanager
from contextvars import ContextVar
import json
import logging
import time
from uuid import uuid4

logger = logging.getLogger('ragchallenge.provider_usage')
_call = ContextVar('provider_call', default=None)


def event(provider, kind, **fields):
    logger.info('provider_usage %s', json.dumps(dict(provider=provider, event=kind,
                **(_call.get() or {}), **fields), sort_keys=True))


@contextmanager
def logical_call(provider, phase):
    token = _call.set({'call_id': uuid4().hex, 'phase': phase})
    event(provider, 'logical_start')
    try:
        yield
    except Exception as exc:
        event(provider, 'logical_end', outcome=getattr(exc, 'code', 'failed'))
        raise
    else:
        event(provider, 'logical_end', outcome='ok')
    finally:
        _call.reset(token)


def transport_call(provider, send, *args, **kwargs):
    """Count each transport send, including SDK retries, without logging arguments."""
    request_id = uuid4().hex
    event(provider, 'transport_send', request_id=request_id)
    started = time.monotonic()
    try:
        response = send(*args, **kwargs)
    except Exception:
        event(provider, 'transport_result', request_id=request_id, outcome='transport_error',
              seconds=round(time.monotonic() - started, 3))
        raise
    event(provider, 'transport_result', request_id=request_id,
          status=response.status_code, seconds=round(time.monotonic() - started, 3))
    return response


def observe_google(model):
    # Pin the synchronous REST transport at construction. Its requests session
    # send boundary observes GAPIC retries as well as application retries.
    session = model.client.transport._session
    original = session.send
    session.send = lambda *a, **kw: transport_call('google', original, *a, **kw)
    # LangChain filters unknown invocation kwargs before calling this SDK;
    # retry=None at model.invoke alone is therefore insufficient. Disable the
    # GAPIC default retry at the actual client boundary instead.
    generate = model.client.generate_content
    def generate_once(*args, **kwargs):
        kwargs['retry'] = None
        return generate(*args, **kwargs)
    model.client.generate_content = generate_once
    return model
