"""Bound multipart request bytes before parsing, including chunked requests."""
from fastapi import HTTPException
from starlette.responses import JSONResponse


class UploadBodyLimitMiddleware:
    def __init__(self, app, config):
        self.app, self.config = app, config

    async def __call__(self, scope, receive, send):
        path = scope.get('path', '')
        generation = path.startswith('/generate-') or path == '/expand-query'
        if scope['type'] != 'http' or scope.get('method') not in ('POST', 'PUT') or not (path.startswith('/documents/') or generation):
            return await self.app(scope, receive, send)
        count = self.config.max_batch_files if path == '/documents/upload-multiple' else 1
        limit = self.config.max_generation_body_bytes if generation else count * (self.config.max_upload_bytes + 64 * 1024)
        header = dict(scope.get('headers', [])).get(b'content-length')
        try:
            too_large = header is not None and int(header) > limit
        except ValueError:
            return await JSONResponse({'detail': 'Invalid Content-Length'}, status_code=400)(scope, receive, send)
        if too_large:
            return await JSONResponse({'detail': 'Request exceeds the configured body limit'}, status_code=413)(scope, receive, send)
        # Validate before passing through HTTP session middleware, which can wrap
        # receive exceptions and turn a chunked overflow into a parser error.
        import tempfile
        with tempfile.SpooledTemporaryFile(max_size=1024 * 1024) as body:
            size = 0
            while True:
                message = await receive()
                if message['type'] == 'http.disconnect':
                    return
                chunk = message.get('body', b'')
                size += len(chunk)
                if size > limit:
                    return await JSONResponse({'detail':'Request exceeds the configured body limit'}, status_code=413)(scope, receive, send)
                body.write(chunk)
                if not message.get('more_body', False):
                    break
            body.seek(0)
            async def bounded_receive():
                chunk = body.read(65536)
                return {'type':'http.request', 'body':chunk, 'more_body':body.tell() < size}
            await self.app(scope, bounded_receive, send)
