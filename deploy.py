"""Single-process deployment: API routes first, maintained Gradio UI at /."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'src'))

from ragchallenge.api.config import settings

# GUI callbacks use HTTP on loopback, never the public hostname. Set before GUI import.
port = int(os.environ.get('PORT', '7860'))
settings.api_base_url = f'http://127.0.0.1:{port}'

import gradio as gr
from ragchallenge.api.api import app as api
from ragchallenge.gui.enhanced_main import create_interface
from ragchallenge.gui.cache_cleanup import cache_lifespan

# Seed the synthetic shared collection before accepting requests. Other API/local
# launchers keep their existing storage behavior; they can use the preparation CLI.
api.state.prepare_demo_samples = True

app = gr.mount_gradio_app(
    api, create_interface(), path='/', show_error=False,
    max_file_size=settings.max_upload_bytes,
    blocked_paths=[str(settings.storage_root), str(Path(__file__).parent / '.env')],
    enable_monitoring=False,
    app_kwargs={'lifespan': cache_lifespan},
)

if __name__ == '__main__':
    import uvicorn
    uvicorn.run(app, host='0.0.0.0', port=port, workers=1, proxy_headers=False)
