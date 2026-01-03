"""
Легковесный HTTP сервер для health checks.

Предоставляет endpoints:
- /healthz - liveness probe (проверка что процесс жив)
- /readyz - readiness probe (проверка что система готова к работе)

ВАЖНО: Этот сервер работает в отдельном потоке, поэтому:
- Нельзя напрямую вызывать async функции
- Используем run_coroutine_threadsafe() для async проверок
- Храним ссылку на main event loop
"""
from __future__ import annotations

import asyncio
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from typing import TYPE_CHECKING, Any

from src.config import get_logger

if TYPE_CHECKING:
    from src.common.types import JsonObject

logger = get_logger(__name__)

# Ссылка на main event loop (устанавливается при создании сервера)
_main_loop: asyncio.AbstractEventLoop | None = None


class HealthCheckHandler(BaseHTTPRequestHandler):
    """HTTP handler для health checks."""
    
    def log_message(self, format: str, *args) -> None:
        """Отключаем дефолтное логирование HTTP requests."""
        pass
    
    def do_GET(self) -> None:
        """Обработка GET запросов."""
        if self.path == "/healthz":
            self._handle_liveness()
        elif self.path == "/readyz":
            self._handle_readiness()
        else:
            self.send_error(404, "Not Found")
    
    def _handle_liveness(self) -> None:
        """
        Liveness probe - проверка что процесс жив.
        
        Всегда возвращает 200 OK если процесс запущен.
        """
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"status": "ok"}')
    
    def _handle_readiness(self) -> None:
        """
        Readiness probe - проверка что система готова к работе.
        
        Проверяет:
        - Application state
        - Подключение к БД (если доступен main loop)
        - ML модель загружена
        """
        import json
        
        try:
            health = self._get_health_sync()
            status_code = 200 if health["status"] in ("healthy", "degraded") else 503
            
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(health).encode())
            
        except Exception as e:
            logger.error(f"Health check failed: {e}")
            self.send_response(503)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            error_msg = str(e).replace('"', '\\"')
            self.wfile.write(f'{{"status": "unhealthy", "error": "{error_msg}"}}'.encode())
    
    def _get_health_sync(self) -> dict[str, Any]:
        """
        Синхронная версия health check.
        
        Использует run_coroutine_threadsafe если есть main loop,
        иначе возвращает базовую информацию.
        """
        global _main_loop
        
        # Проверяем Application state (синхронно)
        try:
            from src.app.main import _global_app
            if _global_app is None:
                return {"status": "unhealthy", "error": "Application not initialized"}
            
            from src.app.state import AppState
            app_state = _global_app.state
            
            # Базовый health на основе state
            if app_state == AppState.RUNNING:
                status = "healthy"
            elif app_state == AppState.DEGRADED:
                status = "degraded"
            elif app_state == AppState.STARTING:
                status = "starting"
            else:
                status = "unhealthy"
            
            # ML Worker status
            ml_worker = _global_app.ml_worker
            ml_worker_status = {
                "running": ml_worker is not None and ml_worker.is_running,
                "degraded": ml_worker is not None and ml_worker.is_degraded,
                "version": ml_worker.model_version if ml_worker else None,
            }
            if ml_worker and hasattr(ml_worker, 'stats'):
                stats = ml_worker.stats
                ml_worker_status["stats"] = {
                    "requests_total": stats.requests_total,
                    "requests_failed": stats.requests_failed,
                    "requests_timeout": stats.requests_timeout,
                    "avg_inference_ms": round(stats.avg_inference_time_ms, 2),
                    "error_rate": round(stats.error_rate, 3),
                    "restarts": stats.restarts_count,
                }
            
            health: dict[str, Any] = {
                "status": status,
                "app_state": app_state.name,
                "degradation_reason": _global_app.degradation_reason,
                "components": {
                    "model": _global_app.model is not None,
                    "ml_worker": ml_worker_status,
                    "bot": _global_app.bot_app is not None,
                    "scheduler": _global_app.scheduler is not None,
                },
            }
            
            # Если есть main loop, пытаемся проверить DB асинхронно
            if _main_loop is not None and _main_loop.is_running():
                try:
                    from src.app.health import check_db_health
                    future = asyncio.run_coroutine_threadsafe(
                        check_db_health(), _main_loop
                    )
                    # Ждём не более 2 секунд
                    db_health = future.result(timeout=2.0)
                    health["components"]["database"] = db_health.get("healthy", False)
                except Exception as e:
                    logger.debug(f"Async DB health check skipped: {e}")
                    health["components"]["database"] = "unknown"
            else:
                health["components"]["database"] = "unknown"
            
            return health
            
        except ImportError:
            return {"status": "unhealthy", "error": "Application module not loaded"}
        except Exception as e:
            return {"status": "unhealthy", "error": str(e)}


class HealthServer:
    """Легковесный HTTP сервер для health checks."""
    
    def __init__(self, host: str = "0.0.0.0", port: int = 8080) -> None:
        """
        Args:
            host: хост для привязки
            port: порт для привязки
        """
        self.host = host
        self.port = port
        self._server: HTTPServer | None = None
        self._thread: Thread | None = None
    
    def start(self, main_loop: asyncio.AbstractEventLoop | None = None) -> None:
        """
        Запустить сервер в отдельном потоке.
        
        Args:
            main_loop: Ссылка на main event loop для async health checks
        """
        global _main_loop
        
        if self._server is not None:
            logger.warning("Health server already running")
            return
        
        # Сохраняем ссылку на main loop
        if main_loop is None:
            try:
                main_loop = asyncio.get_running_loop()
            except RuntimeError:
                pass
        _main_loop = main_loop
        
        try:
            self._server = HTTPServer((self.host, self.port), HealthCheckHandler)
            
            def serve_forever():
                if self._server:
                    logger.info(f"Health server listening on http://{self.host}:{self.port}")
                    self._server.serve_forever()
            
            self._thread = Thread(target=serve_forever, daemon=True)
            self._thread.start()
            
            logger.info(f"Health endpoints: /healthz, /readyz")
            
        except Exception as e:
            logger.error(f"Failed to start health server: {e}")
    
    def stop(self) -> None:
        """Остановить сервер."""
        if self._server:
            self._server.shutdown()
            self._server = None
        
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5)
        
        logger.info("Health server stopped")


# Singleton instance
_health_server: HealthServer | None = None


def get_health_server(host: str = "0.0.0.0", port: int = 8080) -> HealthServer:
    """Получить singleton HealthServer."""
    global _health_server
    if _health_server is None:
        _health_server = HealthServer(host=host, port=port)
    return _health_server

