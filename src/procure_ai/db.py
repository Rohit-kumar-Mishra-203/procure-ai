import logging
import socket

import httpx
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from procure_ai.config import settings

log = logging.getLogger("procure.db")

# public DNS-over-HTTPS servers, used only if the local DNS refuses the database host
_DOH = (
    ("https://1.1.1.1/dns-query", {"accept": "application/dns-json"}),
    ("https://8.8.8.8/resolve", {}),
)


def _system_resolves(host: str) -> bool:
    try:
        socket.getaddrinfo(host, None)
    except OSError:
        return False
    return True


def _doh_lookup(host: str) -> str | None:
    for url, headers in _DOH:
        try:
            r = httpx.get(
                url,
                params={"name": host, "type": "A"},
                headers=headers,
                timeout=5,
            )
            r.raise_for_status()
            for ans in r.json().get("Answer", []):
                if ans.get("type") == 1:  # A record
                    return str(ans["data"])
        except (httpx.HTTPError, ValueError, KeyError) as e:
            log.warning("DoH lookup via %s failed: %s", url, type(e).__name__)
    return None


def _connect_args() -> dict:
    host = make_url(settings.database_url).host
    if not host or _system_resolves(host):
        return {}
    ip = _doh_lookup(host)
    if ip:
        log.warning("Local DNS cannot resolve the database host; using %s via DoH", ip)
        # host stays for TLS/SNI (Neon needs it); hostaddr is only where to connect
        return {"hostaddr": ip}
    return {}


engine = create_engine(
    settings.database_url, pool_pre_ping=True, connect_args=_connect_args()
)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass