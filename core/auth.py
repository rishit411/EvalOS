from __future__ import annotations

from fastapi import Header, HTTPException, status

from config import get_settings


class AuthGuard:
    def __init__(self) -> None:
        settings = get_settings()
        self.required = settings.require_api_key
        self.key_roles: dict[str, str] = {}
        # Format: "key1:admin,key2:analyst"
        raw = settings.api_keys.strip()
        if raw:
            for part in raw.split(","):
                token = part.strip()
                if not token:
                    continue
                if ":" in token:
                    key, role = token.split(":", 1)
                    self.key_roles[key.strip()] = role.strip().lower()
                else:
                    self.key_roles[token] = "analyst"

    def _role_rank(self, role: str) -> int:
        ranks = {"viewer": 1, "analyst": 2, "admin": 3}
        return ranks.get(role.lower(), 0)

    def enforce(self, x_api_key: str | None, min_role: str = "analyst") -> str:
        if not self.required:
            return "local"
        if not x_api_key:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing API key.")
        role = self.key_roles.get(x_api_key, "")
        if not role:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key.")
        if self._role_rank(role) < self._role_rank(min_role):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role for this endpoint.")
        return role


guard = AuthGuard()


def require_analyst(x_api_key: str | None = Header(default=None)) -> str:
    return guard.enforce(x_api_key, min_role="analyst")


def require_admin(x_api_key: str | None = Header(default=None)) -> str:
    return guard.enforce(x_api_key, min_role="admin")
