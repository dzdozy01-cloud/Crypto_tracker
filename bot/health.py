import logging
import os
from aiohttp import web

logger = logging.getLogger("NorthflankHealth")

async def _health_probe_handler(request: web.Request) -> web.Response:
    """Lightweight HTTP health check response for Northflank load balancer probes."""
    return web.json_response({
        "status": "healthy", 
        "service": "Multi-Chain Crypto Tracker Bot", 
        "platform": "Northflank",
        "worker": "active"
    })

async def start_health_server():
    """Starts an embedded aiohttp web server on port 8080 to satisfy Northflank HTTP health checks."""
    port = int(os.getenv("PORT", "8080"))
    app = web.Application()
    
    # Register standard health probe endpoints
    routes = [
        web.get("/", _health_probe_handler),
        web.get("/health", _health_probe_handler),
        web.get("/live", _health_probe_handler),
        web.get("/ready", _health_probe_handler)
    ]
    app.add_routes(routes)

    try:
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "0.0.0.0", port)
        await site.start()
        logger.info(f"✅ Embedded HTTP Health Check Server actively listening on 0.0.0.0:{port} for Northflank probes.")
    except Exception as e:
        logger.error(f"Failed to start embedded HTTP health check server on port {port}: {e}")
