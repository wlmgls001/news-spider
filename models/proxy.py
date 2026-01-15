from enum import Enum

from pydantic import BaseModel


class ProxyProtocol(str, Enum):
    HTTP = "http"
    HTTPS = "https"
    SOCKS5 = "socks5"


class Proxy(BaseModel):
    host: str
    port: int
    protocol: ProxyProtocol = ProxyProtocol.HTTP
    username: str = ""
    password: str = ""
    fail_count: int = 0
    last_used: float = 0
    avg_latency: float = 0

    class Config:
        use_enum_values = True

    @property
    def url(self) -> str:
        auth = f"{self.username}:{self.password}@" if self.username else ""
        return f"{self.protocol}://{auth}{self.host}:{self.port}"
