import aiohttp.web as web
from bson import json_util
from beacon.views.endpoint import EndpointView
import asyncio
import asyncio

from datetime import datetime, timezone


#from beacon.logs.audit.audit_context import AuditContext

@web.middleware
async def error_middleware(request, handler):

    try:

        response = await handler(request)

        if response.status != 404:
            return response

        response_obj = EndpointView.error_builder(
            EndpointView(request),
            404,
            "Not found"
        )

        return web.Response(
            text=json_util.dumps(response_obj),
            status=404,
            content_type="application/json"
        )

    except web.HTTPException as ex:

        response_obj = EndpointView.error_builder(
            EndpointView(request),
            ex.status,
            str(ex)
        )

        return web.Response(
            text=json_util.dumps(response_obj),
            status=ex.status,
            content_type="application/json"
        )
        
@web.middleware
async def track_requests_middleware(request, handler):
    app = request.app
    task = asyncio.current_task()

    app['pending_requests'].add(task)

    try:
        return await handler(request)

    finally:
        if not app.get('shutting_down'):
            app['pending_requests'].discard(task)