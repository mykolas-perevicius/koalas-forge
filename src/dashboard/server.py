#!/usr/bin/env python3
"""
Dashboard Server for Koala's Forge
Serves web interface and API endpoints
"""

import asyncio
import json
import os
import sys
from src.core.installer import get_installer
import subprocess
import webbrowser
from pathlib import Path
from typing import Dict, List, Any
from http.server import HTTPServer, SimpleHTTPRequestHandler
import socketserver
import threading
from datetime import datetime


class DashboardHandler(SimpleHTTPRequestHandler):
    """Custom HTTP handler for dashboard"""

    def do_GET(self):
        """Handle GET requests"""
        if not self.local_host():
            self.send_error(403)
            return
        if self.path == '/api/status':
            self.send_json_response(self.get_system_status())
        elif self.path == '/api/packages':
            self.send_json_response(self.get_packages())
        elif self.path == '/api/installed':
            self.send_json_response(self.get_installed_packages())
        elif self.path == '/api/history':
            self.send_json_response(self.get_install_history())
        elif self.path == '/api/stats':
            self.send_json_response(self.get_stats())
        elif self.path == '/' or self.path == '/index.html':
            self.serve_dashboard()
        else:
            self.send_error(404)

    def local_host(self):
        return self.headers.get('Host', '').split(':')[0] in ('localhost', '127.0.0.1')

    def do_POST(self):
        if not self.local_host():
            self.send_error(403)
            return
        if self.path not in ('/api/install', '/api/uninstall'):
            self.send_error(404)
            return
        expected = f"http://{self.headers.get('Host')}"
        if (self.headers.get('Origin', expected) != expected or
                self.headers.get_content_type() != 'application/json'):
            self.send_error(403)
            return
        try:
            size = int(self.headers.get('Content-Length', 0))
            if not 0 < size <= 4096:
                raise ValueError
            package = json.loads(self.rfile.read(size))['package']
            if not isinstance(package, str) or not get_installer().get_package(package):
                raise ValueError
        except (KeyError, TypeError, ValueError):
            self.send_error(400, "Invalid package")
            return
        self.send_json_response(self.change_package(self.path[5:], package))

    def send_json_response(self, data: Dict):
        """Send JSON response"""
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def serve_dashboard(self):
        """Serve the dashboard HTML"""
        dashboard_path = Path(__file__).parent / 'index.html'
        if dashboard_path.exists():
            with open(dashboard_path, 'rb') as f:
                content = f.read()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html')
            self.end_headers()
            self.wfile.write(content)
        else:
            self.send_error(404, "Dashboard not found")

    def get_system_status(self) -> Dict:
        """Get system status"""
        try:
            result = subprocess.run(
                [sys.executable, './koala', 'status'],
                capture_output=True,
                text=True,
                timeout=5
            )
            return {
                'status': 'online',
                'version': '1.9.0',
                'output': result.stdout
            }
        except:
            return {'status': 'error', 'version': '1.9.0'}

    def get_packages(self) -> Dict:
        packages = [{'name': pkg.package, 'category': pkg.category}
                    for pkg in get_installer().list_packages()]
        return {'packages': packages, 'total': len(packages)}

    def get_installed_packages(self) -> Dict:
        installer = get_installer()

        async def installed_ids():
            return [pkg.package for pkg in installer.list_packages()
                    if await installer.is_installed(pkg.package)]

        installed = asyncio.run(installed_ids())
        return {'installed': installed, 'count': len(installed)}

    def get_install_history(self) -> Dict:
        """Get installation history"""
        try:
            result = subprocess.run(
                [sys.executable, './koala', 'history', '--limit', '20'],
                capture_output=True,
                text=True,
                timeout=5
            )
            return {'history': result.stdout}
        except Exception as e:
            return {'error': str(e), 'history': ''}

    def get_stats(self) -> Dict:
        """Get system statistics"""
        installed = self.get_installed_packages()
        packages = self.get_packages()

        return {
            'total_packages': packages.get('total', 0),
            'installed_count': installed.get('count', 0),
            'categories': len(get_installer().get_categories()),
            'version': '1.9.0'
        }

    def change_package(self, action, package):
        try:
            result = subprocess.run(
                [sys.executable, './koala', action, '-y', '--', package],
                capture_output=True, text=True, timeout=600
            )
            return {
                'success': result.returncode == 0 and 'DRY RUN MODE' not in result.stdout,
                'output': result.stdout,
                'error': result.stderr or result.stdout
            }
        except (OSError, subprocess.TimeoutExpired) as exc:
            return {'success': False, 'error': str(exc)}


class DashboardServer:
    """Dashboard server manager"""

    def __init__(self, port: int = 8080):
        self.port = port
        self.server = None
        self.thread = None

    def start(self):
        """Start the dashboard server"""
        os.chdir(Path(__file__).parent.parent.parent)  # Change to project root

        Handler = DashboardHandler
        self.server = socketserver.TCPServer(("127.0.0.1", self.port), Handler)

        # Start server in a thread
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.daemon = True
        self.thread.start()

        print(f"🌐 Dashboard server running at http://localhost:{self.port}")

        # Open in browser
        webbrowser.open(f'http://localhost:{self.port}')

        return self.server

    def stop(self):
        """Stop the dashboard server"""
        if self.server:
            self.server.shutdown()
            self.server.server_close()

    async def launch_electron(self):
        """Launch Electron app"""
        electron_path = Path(__file__).parent / 'electron'

        if not electron_path.exists():
            print("⚠️  Electron app not found. Install with: npm install electron")
            return

        try:
            # Check if electron is installed
            result = subprocess.run(
                ['npm', 'list', 'electron'],
                capture_output=True,
                cwd=electron_path
            )

            if result.returncode != 0:
                print("📦 Installing Electron...")
                subprocess.run(['npm', 'install'], cwd=electron_path)

            # Launch Electron
            print("🖥️  Launching Electron GUI...")
            subprocess.Popen(
                ['npm', 'start'],
                cwd=electron_path,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
        except FileNotFoundError:
            print("⚠️  npm not found. Please install Node.js first.")
        except Exception as e:
            print(f"⚠️  Could not launch Electron: {e}")


async def launch_dashboard(open_browser: bool = True, open_electron: bool = False):
    """Launch dashboard in browser and Electron"""
    server = DashboardServer(port=8080)

    # Start web server
    server.start()

    # Launch Electron if requested
    if open_electron:
        await server.launch_electron()

    print("\n✨ Dashboard is running!")
    print("   Browser: http://localhost:8080")
    print("   Press Ctrl+C to stop\n")

    try:
        # Keep running
        while True:
            await asyncio.sleep(1)
    except KeyboardInterrupt:
        print("\n👋 Stopping dashboard...")
        server.stop()


if __name__ == "__main__":
    asyncio.run(launch_dashboard())