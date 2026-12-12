"""Bound multipart request bytes before parsing, including chunked requests."""
from fastapi import HTTPException
from starlette.responses import JSONResponse


class UploadBodyLimitMiddleware:
    def __init__(self, app, config):
        self.app, self.config = app, config

    async def __call__(self, scope, receive, send):
        path = scope.get('path', '')
        if scope['type'] != 'http' or scope.get('method') not in ('POST', 'PUT') or not path.startswith('/documents/'):
            return await self.app(scope, receive, send)
        count = self.config.max_batch_files if path == '/documents/upload-multiple' else 1
        limit = count * (self.config.max_upload_bytes + 64 * 1024)
        header = dict(scope.get('headers', [])).get(b'content-length')
        try:
            too_large = header is not None and int(header) > limit
        except ValueError:
            return await JSONResponse({'detail': 'Invalid Content-Length'}, status_code=400)(scope, receive, send)
        if too_large:
            return await JSONResponse({'detail': 'Upload request exceeds the configured body limit'}, status_code=413)(scope, receive, send)
        size = 0

        async def bounded_receive():
            nonlocal size
            message = await receive()
            if message['type'] == 'http.request':
                size += len(message.get('body', b''))
                if size > limit:
                    raise HTTPException(413, 'Upload request exceeds the configured body limit')
            return message

        await self.app(scope, bounded_receive, send)
