"""VPN switcher abstraction: switch Surfshark region for price comparison."""
import os
import subprocess
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional

import requests

from src.config_loader import get_vpn_config_dir, get_vpn_regions

# How long to wait for connectivity after switching (seconds)
CONNECTIVITY_TIMEOUT = 15
CONNECTIVITY_CHECK_URL = "https://api.amadeus.com/v1/security/oauth2/token"
CONNECTIVITY_CHECK_TIMEOUT = 5

_current_region: Optional[str] = None


def _check_connectivity() -> bool:
    """Return True if we can reach the internet (e.g. Amadeus)."""
    try:
        # HEAD to avoid large response; use a small GET if HEAD not allowed
        r = requests.get("https://httpbin.org/get", timeout=CONNECTIVITY_CHECK_TIMEOUT)
        return r.status_code == 200
    except Exception:
        return False


def wait_until_connected(timeout: float = CONNECTIVITY_TIMEOUT) -> bool:
    """Poll until connectivity is available or timeout. Returns True if connected."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if _check_connectivity():
            return True
        time.sleep(1)
    return False


class VPNSwitcher(ABC):
    """Abstract interface for switching VPN region."""

    @abstractmethod
    def switch_to(self, region: str) -> bool:
        """Switch VPN to the given region. Return True if successful and connected."""
        pass

    @abstractmethod
    def disconnect(self) -> bool:
        """Disconnect VPN if needed. Return True if disconnected or already disconnected."""
        pass

    def get_current_region(self) -> Optional[str]:
        return _current_region


def _set_current_region(region: Optional[str]) -> None:
    global _current_region
    _current_region = region


class WireGuardVPNSwitcher(VPNSwitcher):
    """Switch regions using WireGuard config files (e.g. Surfshark manual configs)."""

    def __init__(self, config_dir: Optional[str] = None):
        self.config_dir = Path(config_dir or get_vpn_config_dir() or "")
        self._active_interface: Optional[str] = None

    def _config_path(self, region: str) -> Path:
        # Allow region.conf or region.lower().conf
        for name in (f"{region}.conf", f"{region.lower()}.conf"):
            p = self.config_dir / name
            if p.exists():
                return p
        return self.config_dir / f"{region}.conf"

    def switch_to(self, region: str) -> bool:
        self.disconnect()
        path = self._config_path(region)
        if not path.exists():
            return False
        try:
            subprocess.run(
                ["sudo", "wg-quick", "up", str(path)],
                check=True,
                capture_output=True,
                timeout=30,
            )
            self._active_interface = path.stem
            _set_current_region(region)
            return wait_until_connected()
        except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
            _set_current_region(None)
            return False

    def disconnect(self) -> bool:
        if not self._active_interface:
            return True
        try:
            subprocess.run(
                ["sudo", "wg-quick", "down", self._active_interface],
                capture_output=True,
                timeout=15,
            )
        except Exception:
            pass
        self._active_interface = None
        _set_current_region(None)
        return True


class OpenVPNVPNSwitcher(VPNSwitcher):
    """Switch regions using OpenVPN config files (e.g. Surfshark manual configs)."""

    def __init__(self, config_dir: Optional[str] = None):
        self.config_dir = Path(config_dir or get_vpn_config_dir() or "")
        self._process: Optional[subprocess.Popen] = None

    def _config_path(self, region: str) -> Path:
        for name in (f"{region}.conf", f"{region.lower()}.conf"):
            p = self.config_dir / name
            if p.exists():
                return p
        return self.config_dir / f"{region}.conf"

    def switch_to(self, region: str) -> bool:
        self.disconnect()
        path = self._config_path(region)
        if not path.exists():
            return False
        try:
            self._process = subprocess.Popen(
                ["sudo", "openvpn", "--config", str(path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            pass
        # Give OpenVPN time to connect, then check connectivity
        _set_current_region(region)
        return wait_until_connected()

    def disconnect(self) -> bool:
        if self._process:
            try:
                self._process.terminate()
                self._process.wait(timeout=5)
            except Exception:
                self._process.kill()
            self._process = None
        # Kill any openvpn for our configs (platform-dependent)
        try:
            subprocess.run(["sudo", "killall", "openvpn"], capture_output=True, timeout=5)
        except Exception:
            pass
        _set_current_region(None)
        return True


class NoOpVPNSwitcher(VPNSwitcher):
    """No-op: no VPN switching; all searches use current network. For testing or single-region."""

    def switch_to(self, region: str) -> bool:
        _set_current_region(region)
        return True

    def disconnect(self) -> bool:
        _set_current_region(None)
        return True


def get_vpn_switcher() -> VPNSwitcher:
    """Return a VPN switcher implementation based on config and available tools."""
    config_dir = get_vpn_config_dir()
    if config_dir:
        path = Path(config_dir)
        if path.exists():
            # Prefer WireGuard if wg-quick exists
            try:
                subprocess.run(["which", "wg-quick"], check=True, capture_output=True)
                return WireGuardVPNSwitcher(config_dir)
            except subprocess.CalledProcessError:
                try:
                    subprocess.run(["which", "openvpn"], check=True, capture_output=True)
                    return OpenVPNVPNSwitcher(config_dir)
                except subprocess.CalledProcessError:
                    pass
    return NoOpVPNSwitcher()
