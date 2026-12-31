#!/usr/bin/env python3
"""
🐨 Koala's Forge - Web Server
Modern web-based application installer with full control
"""

import asyncio
import json
import logging
import os
import subprocess
import sys
import weakref
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, Optional, List, Set

import argparse
import websockets
from aiohttp import web
import yaml

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.core.installer import get_installer
from src.core.profiles import CATALOG, READY, plan, read_document

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class KoalasForgeServer:
    def __init__(self, host='localhost', port=8080, ws_port=8765):
        self.host = host
        self.port = port
        self.ws_port = ws_port
        @web.middleware
        async def local_only(request, handler):
            if request.host.split(':')[0] not in ('localhost', '127.0.0.1'):
                raise web.HTTPForbidden()
            if request.method == 'POST':
                if request.headers.get('Origin', request.scheme + '://' + request.host) != request.scheme + '://' + request.host:
                    raise web.HTTPForbidden()
                if request.content_type != 'application/json':
                    raise web.HTTPUnsupportedMediaType()
            return await handler(request)

        self.app = web.Application(middlewares=[local_only])
        self.app.on_response_prepare.append(self.frame_headers)
        # CRITICAL FIX: Use WeakSet for WebSocket clients to prevent memory leaks
        self.websocket_clients = weakref.WeakSet()
        self.installation_task = None
        self.installation_paused = False
        self.installation_queue: List[str] = []
        self.current_install_index = 0

        self.install_stats = {
            'installed': 0,
            'failed': 0,
            'total': 0,
            'diskUsed': 0,
            'startTime': None,
            'currentApp': None
        }

        # Get project root
        self.project_root = Path(__file__).parent.parent

        # Ensure directories exist
        (self.project_root / 'logs').mkdir(exist_ok=True)
        (self.project_root / 'configs').mkdir(exist_ok=True)

        # Load app database
        self.apps_db = self.load_apps_database()

        # Setup routes
        self.setup_routes()

    def load_apps_database(self) -> Dict[str, Any]:
        """Load applications from apps.yaml"""
        try:
            config_path = self.project_root / 'apps.yaml'
            with open(config_path, 'r') as f:
                return yaml.safe_load(f)
        except Exception as e:
            logger.error(f"Error loading apps database: {e}")
            return {'apps': {}}

    @staticmethod
    async def frame_headers(request, response):
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers.setdefault('Content-Security-Policy', "frame-ancestors 'none'")

    def setup_routes(self):
        """Setup HTTP routes"""
        self.app.router.add_get('/', self.index)

        # API endpoints
        self.app.router.add_get('/api/status', self.get_status)
        self.app.router.add_get('/api/apps', self.get_apps)
        self.app.router.add_get('/api/installed-apps', self.get_installed_apps)
        self.app.router.add_post('/api/plan', self.preview_profile)
        self.app.router.add_post('/api/install', self.start_install)
        self.app.router.add_post('/api/pause', self.pause_install)
        self.app.router.add_post('/api/resume', self.resume_install)
        self.app.router.add_post('/api/cancel', self.cancel_install)
        self.app.router.add_post('/api/uninstall', self.uninstall_apps)
        self.app.router.add_post('/api/update', self.update_apps)
        self.app.router.add_get('/api/hardware', self.detect_hardware)
        self.app.router.add_post('/api/export-config', self.export_config)

    async def index(self, request):
        """Serve the main HTML interface"""
        html_path = self.project_root / 'gui' / 'koalas_forge.html'
        if html_path.exists():
            with open(html_path, 'r') as f:
                content = f.read()
            # Send the same fixed inventory regardless of what is later pasted.
            snapshot = await asyncio.to_thread(plan, {'packages': list(CATALOG)})
            data = {'plan': snapshot, 'ready': {key: read_document(key) for key in READY}}
            content = content.replace('<!--PLAN_DATA-->', json.dumps(data).replace('<', r'\u003c'))
            return web.Response(text=content, content_type='text/html', headers={
                'Cache-Control': 'no-store',
                'Content-Security-Policy': "default-src 'none'; script-src 'unsafe-inline'; "
                                           "style-src 'unsafe-inline'; connect-src 'none'; "
                                           "form-action 'none'; base-uri 'none'; frame-ancestors 'none'"
            })
        else:
            return web.Response(text="Koala's Forge interface not found", status=404)

    async def get_status(self, request):
        """Get current installation status"""
        status = {
            'running': self.installation_task is not None,
            'paused': self.installation_paused,
            'stats': self.install_stats,
            'system': await self.get_system_info(),
            'queue': self.installation_queue,
            'currentIndex': self.current_install_index
        }
        return web.json_response(status)

    async def get_apps(self, request):
        """Get all available applications"""
        return web.json_response(self.apps_db)

    async def get_installed_apps(self, request):
        """Check which apps are already installed"""
        installed = []

        try:
            # Check for common package managers
            if sys.platform == 'darwin':
                # macOS - check with brew
                result = subprocess.run(
                    ['brew', 'list', '--formula'],
                    capture_output=True,
                    text=True,
                    timeout=10
                )
                brew_formulas = set(result.stdout.strip().split('\n'))

                result = subprocess.run(
                    ['brew', 'list', '--cask'],
                    capture_output=True,
                    text=True,
                    timeout=10
                )
                brew_casks = set(result.stdout.strip().split('\n'))

                # Check each app
                for category, apps in self.apps_db.get('apps', {}).items():
                    for app in apps:
                        package = app.get('package', '')
                        if package in brew_formulas or package in brew_casks:
                            installed.append(app.get('name', package))

            elif sys.platform.startswith('linux'):
                # Linux - check common package managers
                # This is simplified - would need to check apt, dnf, pacman etc.
                pass

        except Exception as e:
            logger.error(f"Error checking installed apps: {e}")

        return web.json_response({'installed': installed})

    async def preview_profile(self, request):
        """Only accept an inline profile or a bundled name, never a local path."""
        try:
            data = await request.json()
            if isinstance(data, str) and data in READY:
                data = read_document(data)
            result = await asyncio.to_thread(plan, data)
            return web.json_response(result, headers={'Cache-Control': 'no-store'})
        except ValueError:
            return web.json_response({'error': 'Choose a ready profile or valid Koala profile JSON.'},
                                     status=400)

    async def start_install(self, request):
        """Start installation process"""
        try:
            data = await request.json()
            if not isinstance(data, dict):
                return web.json_response({'error': 'Expected JSON object'}, status=400)
            app_ids = data.get('apps', [])
            dry_run = data.get('dry_run', False)

            if (not isinstance(app_ids, list) or not app_ids or type(dry_run) is not bool
                    or not all(isinstance(app, str) and self.find_app_by_id(app) for app in app_ids)):
                return web.json_response({'error': 'Invalid app selection'}, status=400)

            if not dry_run and data.get('confirmed') is not True:
                return web.json_response({'error': 'Confirm the installation first'}, status=400)
            if self.installation_task:
                return web.json_response(
                    {'error': 'Installation already in progress'},
                    status=400
                )

            # Reset stats
            self.install_stats = {
                'installed': 0,
                'planned': 0,
                'failed': 0,
                'total': len(app_ids),
                'diskUsed': 0,
                'startTime': datetime.now().isoformat(),
                'currentApp': None,
                'dryRun': dry_run
            }

            self.installation_queue = app_ids
            self.current_install_index = 0
            self.installation_paused = False

            # Start installation in background
            self.installation_task = asyncio.create_task(self.run_installation(app_ids, dry_run))

            return web.json_response({
                'status': 'started',
                'total': len(app_ids),
                'dry_run': dry_run
            })

        except ValueError:
            return web.json_response({'error': 'Invalid JSON'}, status=400)
        except Exception as e:
            logger.error(f"Error starting installation: {e}")
            return web.json_response({'error': str(e)}, status=500)

    async def pause_install(self, request):
        """Pause installation"""
        self.installation_paused = True
        await self.broadcast({
            'type': 'status',
            'message': 'Installation paused',
            'level': 'warning'
        })
        return web.json_response({'status': 'paused'})

    async def resume_install(self, request):
        """Resume installation"""
        self.installation_paused = False
        await self.broadcast({
            'type': 'status',
            'message': 'Installation resumed',
            'level': 'info'
        })
        return web.json_response({'status': 'resumed'})

    async def cancel_install(self, request):
        if not self.installation_task:
            return web.json_response({'error': 'No installation in progress'}, status=400)
        self.installation_task.cancel()
        try:
            await self.installation_task
        except asyncio.CancelledError:
            pass
        self.installation_task = None
        self.installation_queue = []
        return web.json_response({'status': 'cancelled'})

    async def uninstall_apps(self, request):
        return await self.change_apps(request, get_installer().uninstall)

    async def update_apps(self, request):
        return await self.change_apps(request, get_installer().update)

    async def change_apps(self, request, operation):
        data = await request.json()
        apps = data.get('apps') if isinstance(data, dict) else None
        if not isinstance(apps, list) or not apps or not all(
                isinstance(app, str) and self.find_app_by_id(app) for app in apps):
            return web.json_response({'error': 'Invalid app selection'}, status=400)
        results = [await operation(app) for app in apps]
        success = all(result['success'] for result in results)
        return web.json_response({'success': success, 'results': results}, status=200 if success else 422)

    async def export_config(self, request):
        """Export current configuration"""
        try:
            data = await request.json()
            config = {
                'version': '1.0',
                'created': datetime.now().isoformat(),
                'apps': data.get('apps', []),
                'presets': data.get('presets', [])
            }

            config_file = self.project_root / 'configs' / f'config_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json'
            with open(config_file, 'w') as f:
                json.dump(config, f, indent=2)

            return web.json_response({
                'status': 'exported',
                'file': str(config_file)
            })

        except Exception as e:
            logger.error(f"Error exporting config: {e}")
            return web.json_response({'error': str(e)}, status=500)

    async def detect_hardware(self, request):
        """Detect system hardware"""
        try:
            info = await self.get_system_info()
            return web.json_response(info)
        except Exception as e:
            logger.error(f"Error detecting hardware: {e}")
            return web.json_response({'error': str(e)}, status=500)

    async def get_system_info(self) -> Dict[str, str]:
        """Get system information"""
        info = {}

        try:
            # OS Info
            if sys.platform == 'darwin':
                os_version = subprocess.run(
                    ['sw_vers', '-productVersion'],
                    capture_output=True,
                    text=True
                ).stdout.strip()
                info['os'] = f"macOS {os_version}"

                # CPU Info
                cpu = subprocess.run(
                    ['sysctl', '-n', 'machdep.cpu.brand_string'],
                    capture_output=True,
                    text=True
                ).stdout.strip()
                info['cpu'] = cpu

                # RAM Info
                mem = subprocess.run(
                    ['sysctl', '-n', 'hw.memsize'],
                    capture_output=True,
                    text=True
                ).stdout.strip()
                if mem:
                    mem_gb = int(mem) / (1024**3)
                    info['ram'] = f"{mem_gb:.1f}GB"

            elif sys.platform.startswith('linux'):
                # Linux system info
                try:
                    info['os'] = subprocess.run(
                        ['lsb_release', '-d'],
                        capture_output=True,
                        text=True
                    ).stdout.strip().replace('Description:', '').strip()
                except:
                    info['os'] = 'Linux'

                # CPU info from /proc/cpuinfo
                try:
                    with open('/proc/cpuinfo', 'r') as f:
                        for line in f:
                            if 'model name' in line:
                                info['cpu'] = line.split(':')[1].strip()
                                break
                except:
                    pass

                # Memory info
                try:
                    with open('/proc/meminfo', 'r') as f:
                        for line in f:
                            if 'MemTotal' in line:
                                mem_kb = int(line.split()[1])
                                info['ram'] = f"{mem_kb / (1024**2):.1f}GB"
                                break
                except:
                    pass

            # Disk space
            try:
                df = subprocess.run(
                    ['df', '-h', '/'],
                    capture_output=True,
                    text=True
                ).stdout.split('\n')[1].split()
                if len(df) >= 4:
                    info['storage'] = f"{df[3]} free of {df[1]}"
            except:
                pass

        except Exception as e:
            logger.error(f"Error getting system info: {e}")
            info['error'] = str(e)

        return info

    def find_app_by_id(self, app_id: str) -> Optional[Dict[str, Any]]:
        """Find app info by ID"""
        for category, apps in self.apps_db.get('apps', {}).items():
            for app in apps:
                if app.get('package') == app_id or app.get('name', '').lower().replace(' ', '-') == app_id:
                    return app
        return None

    async def run_installation(self, app_ids: List[str], dry_run: bool = False):
        """Run the installation process"""
        try:
            mode_msg = "🧪 DRY RUN MODE - No actual installation will occur" if dry_run else "Starting installation..."
            await self.broadcast({
                'type': 'output',
                'content': mode_msg,
                'level': 'info'
            })

            for index, app_id in enumerate(app_ids):
                # Check if paused
                while self.installation_paused:
                    await asyncio.sleep(1)
                    if not self.installation_queue:  # Cancelled
                        return

                self.current_install_index = index
                app_info = self.find_app_by_id(app_id)

                if not app_info:
                    await self.broadcast({
                        'type': 'output',
                        'content': f'App not found: {app_id}',
                        'level': 'error'
                    })
                    self.install_stats['failed'] += 1
                    continue

                # Update current app
                self.install_stats['currentApp'] = app_info.get('name', app_id)

                await self.broadcast({
                    'type': 'progress',
                    'current': index + 1,
                    'total': len(app_ids),
                    'percent': int((index + 1) / len(app_ids) * 100),
                    'currentApp': app_info.get('name', app_id)
                })

                result = await get_installer().install(app_info['package'], dry_run=dry_run)
                if not result['success']:
                    self.install_stats['failed'] += 1
                    await self.broadcast({'type': 'output', 'level': 'error', 'content': result['error']})
                elif dry_run:
                    self.install_stats['planned'] += 1
                elif not result.get('already_installed'):
                    self.install_stats['installed'] += 1

                # Update stats
                await self.broadcast({
                    'type': 'stats',
                    'installed': self.install_stats['installed'],
                    'failed': self.install_stats['failed'],
                    'total': self.install_stats['total']
                })

            failed = self.install_stats['failed']
            key = 'planned' if dry_run else 'installed'
            await self.broadcast({
                'type': 'complete',
                'message': f"{self.install_stats[key]} {key}, {failed} failed",
                'level': 'error' if failed else 'success'
            })
        except Exception as exc:
            self.install_stats['failed'] += 1
            await self.broadcast({'type': 'error', 'message': str(exc), 'level': 'error'})
        finally:
            self.installation_task = None
            self.installation_queue = []

    async def broadcast(self, message: Dict[str, Any]):
        """
        Broadcast message to all WebSocket clients

        CRITICAL FIX: Uses WeakSet which automatically removes dead references
        """
        if self.websocket_clients:
            message_str = json.dumps(message)
            # Create a snapshot of clients to avoid set changed during iteration
            clients_snapshot = list(self.websocket_clients)

            for client in clients_snapshot:
                try:
                    await client.send(message_str)
                except websockets.exceptions.ConnectionClosed:
                    # Client will be automatically removed from WeakSet when garbage collected
                    logger.debug(f"Skipping disconnected client (will be auto-removed)")
                except Exception as e:
                    logger.error(f"Error broadcasting to client: {e}")

    async def handle_websocket(self, websocket):
        """
        Handle WebSocket connections

        CRITICAL FIX: Proper cleanup with WeakSet to prevent memory leaks
        """
        self.websocket_clients.add(websocket)
        client_count = len(list(self.websocket_clients))
        logger.info(f"🐨 WebSocket client connected. Total: {client_count}")

        try:
            # Send initial system info
            system_info = await self.get_system_info()
            await websocket.send(json.dumps({
                'type': 'system_info',
                **system_info
            }))

            # Handle messages from client
            async for message in websocket:
                try:
                    data = json.loads(message)
                    logger.info(f"Received: {data}")
                except json.JSONDecodeError:
                    logger.error(f"Invalid JSON: {message}")

        except websockets.exceptions.ConnectionClosed:
            logger.debug("WebSocket connection closed normally")
        except Exception as e:
            logger.error(f"WebSocket error: {e}")
        finally:
            # With WeakSet, removal is automatic but we can explicitly discard
            try:
                self.websocket_clients.discard(websocket)
            except:
                pass  # May already be removed

            client_count = len(list(self.websocket_clients))
            logger.info(f"WebSocket client disconnected. Total: {client_count}")

    async def run_http_server(self):
        """Run the HTTP server"""
        runner = web.AppRunner(self.app)
        await runner.setup()
        site = web.TCPSite(runner, self.host, self.port)
        await site.start()
        logger.info(f"🌐 HTTP server: http://{self.host}:{self.port}")

    async def run_websocket_server(self):
        """Run the WebSocket server"""
        server = await websockets.serve(
            self.handle_websocket,
            self.host,
            self.ws_port,
            origins=[None, f"http://localhost:{self.port}", f"http://127.0.0.1:{self.port}"]
        )
        logger.info(f"🔌 WebSocket server: ws://{self.host}:{self.ws_port}")
        await asyncio.Future()  # Run forever

    async def run(self):
        """Run both servers"""
        await asyncio.gather(
            self.run_http_server(),
            self.run_websocket_server()
        )

def main():
    parser = argparse.ArgumentParser(description="Koala's Forge preview")
    parser.add_argument('--port', type=int, default=8080)
    parser.add_argument('--ws-port', type=int, default=8765)
    args = parser.parse_args()
    server = KoalasForgeServer(port=args.port, ws_port=args.ws_port)
    print(f"Open http://localhost:{server.port}", flush=True)

    try:
        asyncio.run(server.run())
    except KeyboardInterrupt:
        print("\n\n👋 Thanks for using Koala's Forge!")
    except Exception as e:
        logger.error(f"Server error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
