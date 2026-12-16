"""Bound body bytes before multipart/JSON parsing, including chunked requests."""

from fastapi.responses import JSONResponse

from api.images import MAX_UPLOAD


class BodyLimitMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or scope['method'] not in {'POST', 'PUT', 'PATCH'}:
            return await self.app(scope, receive, send)
        limit = MAX_UPLOAD + 128 * 1024 if scope['path'] == '/api/v1/photos' else 64 * 1024
        chunks, size = [], 0
        while True:
            message = await receive()
            if message['type'] == 'http.disconnect':
                return
            chunk = message.get('body', b'')
            size += len(chunk)
            if size > limit:
                response = JSONResponse({'code': 'request_too_large', 'message': 'The request is too large.',
                    'request_id': scope.get('state', {}).get('request_id', '')}, status_code=413)
                return await response(scope, receive, send)
            chunks.append(chunk)
            if not message.get('more_body', False):
                break
        body = b''.join(chunks)
        delivered = False

        async def bounded_receive():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {'type': 'http.request', 'body': body, 'more_body': False}
            return await receive()
        await self.app(scope, bounded_receive, send)
