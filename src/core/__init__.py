"""
Koala's Forge Core Modules
"""

from .platform_detection import (
    PlatformDetector,
    PlatformInfo,
    PlatformType,
    Architecture,
    get_platform,
    is_wsl,
    is_wsl2,
    is_macos,
    is_linux,
    is_apple_silicon
)

def __getattr__(name):
    # Only the optional downloader needs aiohttp and aiofiles.
    if name in {"DownloadManager", "DownloadProgress", "DownloadStatus", "DownloadTask", "download_file"}:
        from . import download_manager
        return getattr(download_manager, name)
    raise AttributeError(name)


from .errors import (
    KoalasForgeError,
    ErrorCategory,
    ErrorSeverity,
    NetworkError,
    PermissionError,
    DependencyError,
    PlatformError,
    DiskSpaceError,
    PackageManagerError,
    ChecksumError,
    ConfigurationError,
    create_error
)

__all__ = [
    # Platform detection
    'PlatformDetector',
    'PlatformInfo',
    'PlatformType',
    'Architecture',
    'get_platform',
    'is_wsl',
    'is_wsl2',
    'is_macos',
    'is_linux',
    'is_apple_silicon',

    # Download manager
    'DownloadManager',
    'DownloadProgress',
    'DownloadStatus',
    'DownloadTask',
    'download_file',

    # Errors
    'KoalasForgeError',
    'ErrorCategory',
    'ErrorSeverity',
    'NetworkError',
    'PermissionError',
    'DependencyError',
    'PlatformError',
    'DiskSpaceError',
    'PackageManagerError',
    'ChecksumError',
    'ConfigurationError',
    'create_error',
]

__version__ = '1.1.1'
