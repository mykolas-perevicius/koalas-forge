"""
Package Installer with Event System Integration
Handles actual package installation using platform package managers
"""

import asyncio
import subprocess
import platform
import re
import yaml
from pathlib import Path
from typing import Dict, List, Optional, Any
from dataclasses import dataclass
from enum import Enum

from .event_system import EventBus, Event, EventType, get_event_bus


class InstallMethod(Enum):
    """Installation method types"""
    BREW = "brew"
    BREW_CASK = "cask"
    APT = "apt"
    DNF = "dnf"
    PACMAN = "pacman"
    SNAP = "snap"
    WINGET = "winget"
    CHOCOLATEY = "choco"
    MANUAL = "manual"


@dataclass
class Package:
    """Represents an installable package"""
    name: str
    package: str
    platforms: List[str]
    install_type: str
    category: str = "other"
    notes: Optional[str] = None
    priority: str = "medium"
    size: Optional[str] = None
    version: Optional[str] = None


class PackageInstaller:
    """
    Handles package installation with event system integration
    """

    def __init__(self, event_bus: Optional[EventBus] = None):
        self.event_bus = event_bus or get_event_bus()
        self.platform_info = {'os': platform.system()}
        self.packages_db = self._load_packages()

    def _load_packages(self) -> Dict[str, Package]:
        """Load packages from apps.yaml"""
        apps_file = Path(__file__).parent.parent.parent / "apps.yaml"

        if not apps_file.exists():
            return {}

        with open(apps_file, 'r') as f:
            data = yaml.safe_load(f)

        packages = {}

        if not data or 'apps' not in data:
            return packages

        # Parse all categories
        for category, apps in data['apps'].items():
            for app in apps:
                pkg_name = app.get('name', '').lower().replace(' ', '-')
                packages[pkg_name] = Package(
                    name=app.get('name', pkg_name),
                    package=app.get('package', pkg_name),
                    platforms=app.get('platforms', []),
                    install_type=app.get('install_type', 'brew'),
                    category=category,
                    notes=app.get('notes'),
                    priority=app.get('priority', 'medium'),
                    size=app.get('size'),
                    version=app.get('version')
                )

        return packages

    def search_packages(self, query: str) -> List[Package]:
        """Search for packages matching query"""
        query = query.lower()
        results = []

        for pkg_name, pkg in self.packages_db.items():
            if (query in pkg_name.lower() or
                query in pkg.name.lower() or
                query in pkg.package.lower() or
                query in pkg.category.lower() or
                (pkg.notes and query in pkg.notes.lower())):
                results.append(pkg)

        return results

    def get_package(self, name: str) -> Optional[Package]:
        """Get package by name"""
        name = name.lower().replace(' ', '-')
        return self.packages_db.get(name) or next(
            (pkg for pkg in self.packages_db.values() if pkg.package.lower() == name), None
        )

    def list_packages(self, category: Optional[str] = None) -> List[Package]:
        """List all packages, optionally filtered by category"""
        packages = list(self.packages_db.values())

        if category:
            packages = [p for p in packages if p.category == category]

        return sorted(packages, key=lambda p: p.name)

    def get_categories(self) -> List[str]:
        """Get list of all categories"""
        categories = set(pkg.category for pkg in self.packages_db.values())
        return sorted(categories)

    def supports_package(self, pkg: Package) -> bool:
        """Use the same platform and identifier checks as the install command."""
        try:
            self._build_install_command(pkg)
        except ValueError:
            return False
        return True

    async def is_installed(self, package_name: str) -> bool:
        """Check if a package is already installed"""
        pkg = self.get_package(package_name)
        if not pkg:
            return False

        try:
            self._build_install_command(pkg)
        except ValueError:
            return False

        if pkg.install_type in ('brew', 'cask'):
            kind = '--cask' if pkg.install_type == 'cask' else '--formula'
            cmd = ['brew', 'list', kind, pkg.package]
        elif pkg.install_type == 'apt':
            cmd = ['dpkg-query', '-W', '-f=${Status}', pkg.package]
        elif pkg.install_type == 'snap':
            cmd = ['snap', 'list', pkg.package]
        elif pkg.install_type == 'dnf':
            cmd = ['rpm', '-q', pkg.package]
        else:
            return False

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                timeout=5
            )
            if pkg.install_type == 'apt':
                return result.returncode == 0 and result.stdout == b'install ok installed'
            return result.returncode == 0
        except Exception:
            return False

    async def install(self, package_name: str, dry_run: bool = False, force: bool = False) -> Dict[str, Any]:
        """
        Install a package with event system integration

        Args:
            package_name: Name of package to install
            dry_run: If True, only simulate installation

        Returns:
            Dictionary with installation result
        """
        pkg = self.get_package(package_name)

        if not pkg:
            await self.event_bus.emit(Event(
                type=EventType.INSTALL_FAILED,
                data={
                    'app': package_name,
                    'error': f'Package not found: {package_name}'
                },
                source='installer'
            ))
            return {'success': False, 'error': 'Package not found'}

        try:
            install_cmd = self._build_install_command(pkg)
        except ValueError as exc:
            return {'success': False, 'error': str(exc)}
        if not dry_run and await self.is_installed(package_name):
            if not force:
                print(f"  ℹ️  {pkg.name} is already installed")
                return {'success': True, 'already_installed': True}
            if pkg.install_type not in ('brew', 'cask'):
                return {'success': False, 'error': 'Reinstall requires Homebrew'}
            install_cmd[1] = 'reinstall'

        if dry_run:
            print(f"  🔍 Would run: {' '.join(install_cmd)}")
            return {'success': True, 'dry_run': True, 'command': install_cmd}

        # Emit install started event
        await self.event_bus.emit(Event(
            type=EventType.INSTALL_STARTED,
            data={
                'app': pkg.name,
                'package': pkg.package,
                'category': pkg.category
            },
            source='installer'
        ))

        try:
            # Execute installation
            print(f"  ⬇️  Installing {pkg.name}...")
            result = await self._run_command(install_cmd, pkg.name)

            if result['success']:
                # Emit success event
                await self.event_bus.emit(Event(
                    type=EventType.INSTALL_COMPLETED,
                    data={
                        'app': pkg.name,
                        'package': pkg.package,
                        'success': True
                    },
                    source='installer'
                ))

                print(f"  ✅ {pkg.name} installed successfully")
                return {'success': True, 'package': pkg.name}

            else:
                # Emit failure event
                await self.event_bus.emit(Event(
                    type=EventType.INSTALL_FAILED,
                    data={
                        'app': pkg.name,
                        'error': result.get('error', 'Unknown error')
                    },
                    source='installer'
                ))

                return result

        except Exception as e:
            error_msg = str(e)

            await self.event_bus.emit(Event(
                type=EventType.INSTALL_FAILED,
                data={
                    'app': pkg.name,
                    'error': error_msg
                },
                source='installer'
            ))

            return {'success': False, 'error': error_msg}

    def _build_install_command(self, pkg: Package) -> List[str]:
        """Only catalog identifiers may become package manager arguments."""
        if not re.fullmatch(r'(?:[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*/)?[A-Za-z0-9][A-Za-z0-9@+_.-]*', pkg.package):
            raise ValueError("Invalid package identifier")
        system = self.platform_info['os']
        platform_id = {'Darwin': 'mac', 'Linux': 'linux', 'Windows': 'windows'}.get(system)
        if platform_id in pkg.platforms:
            if system == 'Darwin' and pkg.install_type == 'cask':
                return ['brew', 'install', '--cask', pkg.package]
            if system in ('Darwin', 'Linux') and pkg.install_type == 'brew':
                return ['brew', 'install', pkg.package]
            if system == 'Linux' and pkg.install_type in ('apt', 'dnf'):
                manager = 'apt-get' if pkg.install_type == 'apt' else 'dnf'
                return ['sudo', manager, 'install', '-y', pkg.package]
            if system == 'Linux' and pkg.install_type == 'snap':
                return ['sudo', 'snap', 'install', pkg.package]
            if system == 'Windows' and pkg.install_type == 'winget':
                return ['winget', 'install', pkg.package, '-e']
            if system == 'Windows' and pkg.install_type == 'choco':
                return ['choco', 'install', pkg.package, '-y']
        raise ValueError(f"{pkg.name} ({pkg.install_type}) is unsupported on {system}")

    async def _run_command(self, cmd: List[str], app_name: str) -> Dict[str, Any]:
        """Run installation command asynchronously"""
        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )

            try:
                stdout, stderr = await process.communicate()
            except asyncio.CancelledError:
                if process.returncode is None:
                    process.kill()
                await process.wait()
                raise

            if process.returncode == 0:
                return {'success': True}
            else:
                error = (stderr or stdout).decode(errors='replace').strip() or f'Exit {process.returncode}'
                return {'success': False, 'error': error}

        except Exception as e:
            return {'success': False, 'error': str(e)}

    async def uninstall(self, package_name: str) -> Dict[str, Any]:
        """Uninstall a package"""
        pkg = self.get_package(package_name)

        if not pkg:
            return {'success': False, 'error': 'Package not found'}

        try:
            self._build_install_command(pkg)
        except ValueError as exc:
            return {'success': False, 'error': str(exc)}
        if pkg.install_type not in ('brew', 'cask'):
            return {'success': False, 'error': 'This operation requires Homebrew'}

        # Emit uninstall started event
        await self.event_bus.emit(Event(
            type=EventType.UNINSTALL_STARTED,
            data={'app': pkg.name},
            source='installer'
        ))

        try:
            kind = '--cask' if pkg.install_type == 'cask' else '--formula'
            cmd = ['brew', 'uninstall', kind, pkg.package]
            print(f"  🗑️  Uninstalling {pkg.name}...")
            result = await self._run_command(cmd, pkg.name)

            if result['success']:
                await self.event_bus.emit(Event(
                    type=EventType.UNINSTALL_COMPLETED,
                    data={'app': pkg.name},
                    source='installer'
                ))
                print(f"  ✅ {pkg.name} uninstalled successfully")

            else:
                await self.event_bus.emit(Event(
                    type=EventType.UNINSTALL_FAILED,
                    data={'app': pkg.name, 'error': result.get('error')},
                    source='installer'
                ))
            return result

        except Exception as e:
            await self.event_bus.emit(Event(
                type=EventType.UNINSTALL_FAILED,
                data={'app': pkg.name, 'error': str(e)},
                source='installer'
            ))
            return {'success': False, 'error': str(e)}

    async def update(self, package_name: str) -> Dict[str, Any]:
        """Update a package to latest version"""
        pkg = self.get_package(package_name)

        if not pkg:
            return {'success': False, 'error': 'Package not found'}

        try:
            self._build_install_command(pkg)
        except ValueError as exc:
            return {'success': False, 'error': str(exc)}
        if pkg.install_type not in ('brew', 'cask'):
            return {'success': False, 'error': 'This operation requires Homebrew'}

        # Emit update started event
        await self.event_bus.emit(Event(
            type=EventType.UPDATE_STARTED,
            data={'app': pkg.name},
            source='installer'
        ))

        try:
            kind = '--cask' if pkg.install_type == 'cask' else '--formula'
            cmd = ['brew', 'upgrade', kind, pkg.package]
            print(f"  ⬆️  Updating {pkg.name}...")
            result = await self._run_command(cmd, pkg.name)

            if result['success']:
                await self.event_bus.emit(Event(
                    type=EventType.UPDATE_COMPLETED,
                    data={'app': pkg.name},
                    source='installer'
                ))
                print(f"  ✅ {pkg.name} updated successfully")

            else:
                await self.event_bus.emit(Event(
                    type=EventType.UPDATE_FAILED,
                    data={'app': pkg.name, 'error': result.get('error')},
                    source='installer'
                ))
            return result

        except Exception as e:
            await self.event_bus.emit(Event(
                type=EventType.UPDATE_FAILED,
                data={'app': pkg.name, 'error': str(e)},
                source='installer'
            ))
            return {'success': False, 'error': str(e)}


# Singleton instance
_installer = None


def get_installer() -> PackageInstaller:
    """Get singleton installer instance"""
    global _installer
    if _installer is None:
        _installer = PackageInstaller()
    return _installer
