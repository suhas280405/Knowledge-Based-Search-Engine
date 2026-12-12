"""Lazy provider setup. Mock mode is explicit, never a failure fallback."""
from functools import lru_cache
import httpx
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
from .config import settings

class ModelUnavailableError(RuntimeError):
    pass

def get_llm(config=None):
    config = config or settings
    return _build_llm(config.llm_provider, config.chat_model, config.google_api_key,
                      config.llm_temperature, config.llm_max_output_tokens,
                      config.llm_timeout, config.llm_max_retries)


@lru_cache(maxsize=4)
def _build_llm(provider, model, api_key, temperature, max_output_tokens, timeout, max_retries):
    if provider == 'mock':
        from langchain_core.language_models.fake_chat_models import FakeListChatModel
        return FakeListChatModel(responses=['[MOCK MODE] This is a development response, not an AI-generated answer.'])
    key = api_key.get_secret_value().strip()
    if not key or key.lower().startswith(('your_', 'replace_', 'changeme')):
        raise ModelUnavailableError('Set GOOGLE_API_KEY or explicitly use LLM_PROVIDER=mock for offline development.')
    try:
        from langchain_google_genai import ChatGoogleGenerativeAI
        return ChatGoogleGenerativeAI(model=model, google_api_key=key,
            temperature=temperature, max_output_tokens=max_output_tokens,
            timeout=timeout, max_retries=max_retries)
    except ImportError:
        raise ModelUnavailableError('Gemini integration is missing; install the declared project dependencies.') from None
    except Exception:
        raise ModelUnavailableError('Gemini initialization failed. Check provider/model configuration; no mock fallback was used.') from None

def invoke_llm(value):
    model = get_llm()
    try:
        return model.invoke(value)
    except Exception:
        raise ModelUnavailableError('Gemini request failed or timed out. Check credentials, model access, and connectivity.') from None

async def ainvoke_llm(value):
    model = get_llm()
    try:
        return await model.ainvoke(value)
    except Exception:
        raise ModelUnavailableError('Gemini request failed or timed out. Check credentials, model access, and connectivity.') from None

LLM = RunnableLambda(invoke_llm, afunc=ainvoke_llm)


def invoke_groq(value):
    key = settings.groq_api_key.get_secret_value().strip()
    if not key:
        raise ModelUnavailableError('Set GROQ_API_KEY to use Groq answers.')
    messages = value.to_messages()
    roles = {'system': 'system', 'human': 'user', 'ai': 'assistant'}
    payload = dict(model=settings.groq_chat_model,
        messages=[{'role': roles[m.type], 'content': m.content} for m in messages],
        temperature=settings.llm_temperature, max_completion_tokens=settings.llm_max_output_tokens)
    if settings.groq_chat_model.startswith('openai/gpt-oss-'):
        payload['reasoning_effort'] = 'low'
    for attempt in range(settings.llm_max_retries + 1):
        try:
            response = httpx.post('https://api.groq.com/openai/v1/chat/completions',
                headers={'Authorization': f'Bearer {key}'}, json=payload, timeout=settings.llm_timeout)
            if response.status_code == 429 or response.status_code >= 500:
                if attempt < settings.llm_max_retries:
                    continue
            response.raise_for_status()
            content = response.json()['choices'][0]['message']['content']
            if not isinstance(content, str) or not content.strip():
                raise ValueError('Empty answer')
            return AIMessage(content=content, response_metadata={'usage': response.json().get('usage', {})})
        except httpx.TransportError:
            if attempt < settings.llm_max_retries:
                continue
            raise ModelUnavailableError('Groq connection failed or timed out. Please retry.') from None
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 429:
                raise ModelUnavailableError('Groq rate limit reached. Please retry shortly.') from None
            raise ModelUnavailableError(f'Groq request failed (HTTP {exc.response.status_code}). Check key and model access.') from None
        except (KeyError, IndexError, TypeError, ValueError):
            raise ModelUnavailableError('Groq returned an empty or invalid answer. Please retry or select another chat model.') from None
        except Exception:
            pass
        raise ModelUnavailableError('Groq generation failed. Check the key, model access, quota, and connectivity.') from None


GROQ_LLM = RunnableLambda(invoke_groq)


def get_answer_llm(provider):
    if provider == 'google':
        # Explicit provider selection is independent of the development mock setting.
        def invoke_google(value):
            config = settings.model_copy(update={'llm_provider': 'google'})
            try:
                return get_llm(config).invoke(value)
            except ModelUnavailableError:
                raise
            except Exception:
                raise ModelUnavailableError('Gemini generation failed. Check provider configuration and connectivity.') from None
        return RunnableLambda(invoke_google)
    if provider == 'groq':
        return GROQ_LLM
    raise ValueError('Unsupported answer provider')
