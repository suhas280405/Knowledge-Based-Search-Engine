from .config import settings
from .interfaces.database import DocumentStore

DATABASE = None

def get_database():
    global DATABASE
    if DATABASE is None:
        DATABASE = DocumentStore(config=settings)
    return DATABASE
