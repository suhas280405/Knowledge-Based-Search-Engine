import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), 'src'))

import uvicorn
from ragchallenge.api.api import app
from ragchallenge.api.config import settings


if __name__ == '__main__':
    uvicorn.run(app, host=settings.api_host, port=settings.api_port, log_level='info')
