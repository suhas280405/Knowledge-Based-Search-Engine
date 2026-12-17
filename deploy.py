"""Single-process deployment of the application and its API."""
import os
import sys
import logging
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'src'))

from ragchallenge.api.config import settings

# Keep provider accounting available in server logs without enabling verbose
# third-party HTTP logs. Events contain metadata only, never evidence or keys.
usage_logger = logging.getLogger('ragchallenge.provider_usage')
usage_logger.setLevel(logging.INFO)
if not usage_logger.handlers:
    usage_logger.addHandler(logging.StreamHandler())
usage_logger.propagate = False

# GUI callbacks use HTTP on loopback, never the public hostname. Set before GUI import.
port = int(os.environ.get('PORT', '7860'))
settings.api_base_url = f'http://127.0.0.1:{port}'

from ragchallenge.api.api import app as api

# Seed the synthetic shared collection before accepting requests. Other API/local
# launchers keep their existing storage behavior; they can use the preparation CLI.
api.state.prepare_demo_samples = True

app = api

if __name__ == '__main__':
    import uvicorn
    uvicorn.run(app, host='0.0.0.0', port=port, workers=1, proxy_headers=False)
