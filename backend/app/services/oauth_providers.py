import os
from typing import Any, Optional
from urllib.parse import urlencode, urlparse
import httpx
from fastapi import Request

OAUTH_PROVIDERS: dict[str, dict[str, Any]] = {
    "google": {
        "label": "Google",
        "client_id_env": "GOOGLE_CLIENT_ID",
        "client_secret_env": "GOOGLE_CLIENT_SECRET",
        "authorize_url": "https://accounts.google.com/o/oauth2/v2/auth",
        "token_url": "https://oauth2.googleapis.com/token",
        "userinfo_url": "https://www.googleapis.com/oauth2/v2/userinfo",
        "scope": "openid email profile",
    },
    "facebook": {
        "label": "Facebook",
        "client_id_env": "FACEBOOK_CLIENT_ID",
        "client_secret_env": "FACEBOOK_CLIENT_SECRET",
        "authorize_url": "https://www.facebook.com/v19.0/dialog/oauth",
        "token_url": "https://graph.facebook.com/v19.0/oauth/access_token",
        "userinfo_url": "https://graph.facebook.com/me?fields=id,name,email",
        "scope": "email,public_profile",
    },
    "github": {
        "label": "GitHub",
        "client_id_env": "GITHUB_CLIENT_ID",
        "client_secret_env": "GITHUB_CLIENT_SECRET",
        "authorize_url": "https://github.com/login/oauth/authorize",
        "token_url": "https://github.com/login/oauth/access_token",
        "userinfo_url": "https://api.github.com/user",
        "scope": "read:user user:email",
    },
    "microsoft": {
        "label": "Microsoft",
        "client_id_env": "MICROSOFT_CLIENT_ID",
        "client_secret_env": "MICROSOFT_CLIENT_SECRET",
        "authorize_url": "https://login.microsoftonline.com/{tenant}/oauth2/v2.0/authorize",
        "token_url": "https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token",
        "userinfo_url": "https://graph.microsoft.com/v1.0/me",
        "scope": "openid profile email User.Read",
    },
}


def _is_valid_http_origin(value: Optional[str]) -> bool:
    if not value:
        return False
    parsed = urlparse(value.strip())
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def get_backend_public_url(request: Optional[Request] = None) -> str:
    configured = (os.getenv("BACKEND_PUBLIC_URL") or "").strip().rstrip("/")
    if configured:
        return configured
    if request is not None:
        proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "http").split(",")[0].strip()
        host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc).split(",")[0].strip()
        if host:
            return f"{proto}://{host}".rstrip("/")
        return str(request.base_url).rstrip("/")
    return "http://127.0.0.1:8000"


def get_frontend_origin(explicit_origin: Optional[str] = None, request: Optional[Request] = None) -> str:
    if _is_valid_http_origin(explicit_origin):
        parsed = urlparse(explicit_origin.strip())
        return f"{parsed.scheme}://{parsed.netloc}"

    env_origin = (os.getenv("FRONTEND_ORIGIN") or "").strip().rstrip("/")
    if env_origin and env_origin != "*" and _is_valid_http_origin(env_origin):
        return env_origin

    if request is not None:
        header_origin = request.headers.get("origin") or request.headers.get("referer")
        if _is_valid_http_origin(header_origin):
            parsed = urlparse(header_origin.strip())
            return f"{parsed.scheme}://{parsed.netloc}"
        return get_backend_public_url(request)

    return "http://localhost:5173"


def get_callback_url(provider: str, request: Optional[Request] = None) -> str:
    return f"{get_backend_public_url(request)}/api/auth/oauth/{provider}/callback"


def get_provider_credentials(provider: str) -> tuple[str, str]:
    cfg = OAUTH_PROVIDERS.get(provider)
    if not cfg:
        raise ValueError(f"Unsupported OAuth provider: {provider}")
    client_id = (os.getenv(cfg["client_id_env"]) or "").strip()
    client_secret = (os.getenv(cfg["client_secret_env"]) or "").strip()
    return client_id, client_secret


def get_provider_statuses(request: Optional[Request] = None) -> list[dict[str, Any]]:
    items = []
    for key, cfg in OAUTH_PROVIDERS.items():
        client_id, client_secret = get_provider_credentials(key)
        items.append(
            {
                "id": key,
                "label": cfg["label"],
                "configured": bool(client_id and client_secret),
                "env_vars": [cfg["client_id_env"], cfg["client_secret_env"]],
                "callback_url": get_callback_url(key, request),
            }
        )
    return items


def build_authorize_url(provider: str, state: str, callback_url: Optional[str] = None) -> str:
    cfg = OAUTH_PROVIDERS.get(provider)
    if not cfg:
        raise ValueError(f"Unsupported OAuth provider: {provider}")
    client_id, client_secret = get_provider_credentials(provider)
    if not client_id or not client_secret:
        raise RuntimeError(
            f"{cfg['label']} sign-in is not configured yet. Set {cfg['client_id_env']} and {cfg['client_secret_env']} in backend/.env."
        )

    tenant = (os.getenv("MICROSOFT_TENANT_ID") or "common").strip()
    auth_url = cfg["authorize_url"].format(tenant=tenant)

    params: dict[str, str] = {
        "client_id": client_id,
        "redirect_uri": callback_url or get_callback_url(provider),
        "response_type": "code",
        "scope": cfg["scope"],
        "state": state,
    }
    if provider == "google":
        params["access_type"] = "online"
        params["prompt"] = "select_account"

    return f"{auth_url}?{urlencode(params)}"


async def exchange_code_and_fetch_profile(
    provider: str,
    code: str,
    callback_url: Optional[str] = None,
) -> dict[str, str]:
    cfg = OAUTH_PROVIDERS.get(provider)
    if not cfg:
        raise ValueError(f"Unsupported OAuth provider: {provider}")
    client_id, client_secret = get_provider_credentials(provider)
    if not client_id or not client_secret:
        raise RuntimeError(f"{cfg['label']} OAuth credentials are not configured.")

    tenant = (os.getenv("MICROSOFT_TENANT_ID") or "common").strip()
    token_url = cfg["token_url"].format(tenant=tenant)
    redirect_uri = callback_url or get_callback_url(provider)

    async with httpx.AsyncClient(timeout=15.0) as client:
        if provider == "facebook":
            token_resp = await client.get(
                token_url,
                params={
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "redirect_uri": redirect_uri,
                    "code": code,
                },
            )
        else:
            token_resp = await client.post(
                token_url,
                data={
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "redirect_uri": redirect_uri,
                    "code": code,
                    "grant_type": "authorization_code",
                },
                headers={"Accept": "application/json"},
            )

        if token_resp.status_code >= 400:
            err_detail = ""
            try:
                err_json = token_resp.json()
                err_detail = err_json.get("error_description") or err_json.get("error") or ""
            except Exception:
                err_detail = ""
            suffix = f": {err_detail}" if err_detail else ""
            raise ValueError(f"{cfg['label']} token exchange failed ({token_resp.status_code}){suffix}")

        token_payload = token_resp.json()
        access_token = token_payload.get("access_token")
        if not access_token:
            raise ValueError(f"{cfg['label']} did not return an access token.")

        if provider == "facebook":
            user_resp = await client.get(
                cfg["userinfo_url"],
                params={"access_token": access_token},
            )
        else:
            user_resp = await client.get(
                cfg["userinfo_url"],
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/json",
                },
            )

        if user_resp.status_code >= 400:
            raise ValueError(f"Could not fetch {cfg['label']} user profile.")

        profile = user_resp.json()
        provider_user_id = str(profile.get("id") or profile.get("sub") or "")
        email = (profile.get("email") or profile.get("mail") or profile.get("userPrincipalName") or "").strip()
        full_name = (profile.get("name") or profile.get("displayName") or profile.get("login") or "").strip()

        if provider == "github" and not email:
            emails_resp = await client.get(
                "https://api.github.com/user/emails",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/json",
                },
            )
            if emails_resp.status_code < 400:
                emails_list = emails_resp.json() or []
                primary = next((e for e in emails_list if e.get("primary") and e.get("verified")), None)
                fallback = next((e for e in emails_list if e.get("verified")), None)
                chosen = primary or fallback or (emails_list[0] if emails_list else None)
                if chosen:
                    email = (chosen.get("email") or "").strip()

        if not provider_user_id:
            raise ValueError(f"{cfg['label']} profile did not include a user identifier.")
        if not email:
            raise ValueError(f"{cfg['label']} did not provide an email address for this account.")

        return {
            "provider_user_id": provider_user_id,
            "email": email,
            "full_name": full_name or email.split("@", 1)[0],
        }
