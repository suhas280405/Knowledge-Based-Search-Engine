
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.prompts import ChatPromptTemplate
from ragchallenge.api.llm import get_llm
from ragchallenge.api.config import settings
from langchain_core.runnables import RunnableLambda
from ragchallenge.api.interfaces.paraphraser import QueryParaphraser

# ---------------------------- Load Paraphraser --------------------------- #

messages = [
    SystemMessage(
        role="system",
        content="Generate 3 paraphrased versions of the question provided by the user. "
                "The results should be formatted as a list, each paraphrase separated by a newline."
    ),
    HumanMessage(
        role="user",
        content="Generate 3 paraphrased versions of the following question: {question}"
    ),
]

# Create the ChatPromptTemplate from the messages
prompt_template_paraphrase = ChatPromptTemplate.from_messages(
    [(msg.role, msg.content) for msg in messages]
)

# Create an instance of QueryParaphraser
def invoke_expansion(prompt):
    # A single bounded request, initialized only when expansion is requested.
    config = settings.model_copy(update={'llm_timeout': settings.rag_expansion_timeout,
                                          'llm_max_retries': 0,
                                          'llm_max_output_tokens': 256})
    return get_llm(config).invoke(prompt)

PARAPHRASER = QueryParaphraser(
    model=RunnableLambda(invoke_expansion), prompt_template=prompt_template_paraphrase)
