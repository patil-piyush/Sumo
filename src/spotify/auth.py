"""Spotify OAuth 2.0 Authorization Code with PKCE (no client secret, ADR-009)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import logging
import secrets
import threading
import time
import webbrowser
from collections.abc import Callable, Sequence
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

from src.spotify.errors import NetworkError, ServerError, SpotifyError, UnauthorizedError
from src.spotify.models import TokenData
from src.spotify.scopes import DEFAULT_SCOPES
from src.spotify.token_store import KeyringTokenStore, TokenStore

logger = logging.getLogger(__name__)

SPOTIFY_AUTHORIZE_URL = "https://accounts.spotify.com/authorize"
SPOTIFY_TOKEN_URL = "https://accounts.spotify.com/api/token"


def generate_code_verifier(length: int = 64) -> str:
    """Generate a high-entropy PKCE code verifier (RFC 7636: 43..128 chars)."""
    if not 43 <= length <= 128:
        raise ValueError("PKCE code_verifier length must be between 43 and 128 characters.")
    # token_urlsafe produces ~4/3 chars per byte; trim to exact length.
    return secrets.token_urlsafe(length)[:length]


def build_code_challenge(code_verifier: str) -> str:
    """Compute the S256 PKCE code challenge for a given verifier."""
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def generate_state() -> str:
    """Generate a cryptographically random OAuth state parameter."""
    return secrets.token_urlsafe(32)


def build_authorize_url(
    *,
    client_id: str,
    redirect_uri: str,
    code_challenge: str,
    state: str,
    scopes: Sequence[str] = DEFAULT_SCOPES,
    show_dialog: bool = False,
) -> str:
    """Build the Spotify OAuth PKCE authorization URL."""
    params: dict[str, str] = {
        "client_id": client_id,
        "response_type": "code",
        "redirect_uri": redirect_uri,
        "scope": " ".join(scopes),
        "state": state,
        "code_challenge_method": "S256",
        "code_challenge": code_challenge,
    }
    if show_dialog:
        params["show_dialog"] = "true"
    return f"{SPOTIFY_AUTHORIZE_URL}?{urlencode(params)}"


class _CallbackResult:
    """Thread-safe container for the loopback OAuth callback outcome."""

    def __init__(self) -> None:
        self.event = threading.Event()
        self.code: str | None = None
        self.error: str | None = None


def _wait_for_callback(
    *,
    host: str,
    port: int,
    expected_path: str,
    expected_state: str,
    timeout_seconds: float,
) -> str:
    """Bind strictly to the loopback address and wait for Spotify's OAuth redirect."""
    result = _CallbackResult()
    normalized_expected_path = expected_path or "/callback"

    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path != normalized_expected_path:
                self.send_response(404)
                self.end_headers()
                return

            params = parse_qs(parsed.query)
            err = params.get("error", [None])[0]
            returned_state = params.get("state", [""])[0]
            code = params.get("code", [None])[0]

            if err:
                result.error = f"Spotify authorization denied: {err}"
                body = (
                    "<h2>Spotify login failed</h2>"
                    f"<p>{html.escape(result.error)}</p><p>You may close this tab.</p>"
                )
                status = 400
            elif not hmac.compare_digest(returned_state, expected_state):
                result.error = "OAuth state mismatch. Login aborted for security."
                body = (
                    "<h2>Spotify login failed</h2>"
                    "<p>State verification failed. Please retry login from Sumo.</p>"
                )
                status = 400
            elif not code:
                result.error = "Spotify callback did not include an authorization code."
                body = "<h2>Spotify login failed</h2><p>Missing authorization code.</p>"
                status = 400
            else:
                result.code = code
                body = (
                    "<h2>Sumo connected to Spotify</h2>"
                    "<p>Authentication succeeded. You may close this browser tab.</p>"
                )
                status = 200

            encoded = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)
            result.event.set()

        def log_message(self, format: str, *args: object) -> None:
            # Suppress default stderr HTTP logging so query codes are never printed.
            return

    server = HTTPServer((host, port), _Handler)
    server.timeout = 0.5
    thread = threading.Thread(target=_serve_until_event, args=(server, result.event), daemon=True)
    thread.start()
    try:
        finished = result.event.wait(timeout=timeout_seconds)
    finally:
        result.event.set()
        thread.join(timeout=2.0)
        server.server_close()

    if not finished:
        raise UnauthorizedError("Timed out waiting for Spotify browser login. Please try again.")
    if result.error:
        raise UnauthorizedError(result.error)
    if not result.code:
        raise UnauthorizedError("Spotify login did not return an authorization code.")
    return result.code


def _serve_until_event(server: HTTPServer, done: threading.Event) -> None:
    while not done.is_set():
        server.handle_request()


class SpotifyAuth:
    """Manages PKCE login, secure token persistence, and automatic refresh."""

    def __init__(
        self,
        *,
        client_id: str,
        redirect_uri: str,
        scopes: Sequence[str] = DEFAULT_SCOPES,
        token_store: TokenStore | None = None,
        http_client: httpx.Client | None = None,
        clock: Callable[[], float] = time.time,
        refresh_leeway_seconds: float = 60.0,
    ) -> None:
        self._client_id = client_id
        self._redirect_uri = redirect_uri
        self._scopes = tuple(scopes)
        self._token_store = token_store if token_store is not None else KeyringTokenStore()
        self._owns_client = http_client is None
        self._http = http_client if http_client is not None else httpx.Client(timeout=15.0)
        self._clock = clock
        self._refresh_leeway_seconds = refresh_leeway_seconds

    def close(self) -> None:
        """Close the internal HTTP client if owned by this instance."""
        if self._owns_client:
            self._http.close()

    @property
    def redirect_uri(self) -> str:
        return self._redirect_uri

    @property
    def scopes(self) -> tuple[str, ...]:
        return self._scopes

    def load_token(self) -> TokenData | None:
        """Load the stored token set without printing or refreshing it."""
        return self._token_store.load()

    def logout(self) -> None:
        """Clear stored tokens from the OS credential store."""
        self._token_store.clear()

    def login(
        self,
        *,
        open_browser: bool = True,
        timeout_seconds: float = 180.0,
        show_dialog: bool = False,
        url_printer: Callable[[str], None] | None = None,
    ) -> TokenData:
        """Run interactive OAuth PKCE login using a loopback HTTP callback server."""
        parsed = urlparse(self._redirect_uri)
        host = parsed.hostname
        port = parsed.port
        if not host or port is None:
            raise ValueError(
                "Redirect URI must include an explicit loopback host and port "
                "(e.g. http://127.0.0.1:8765/callback)."
            )

        verifier = generate_code_verifier()
        challenge = build_code_challenge(verifier)
        state = generate_state()
        auth_url = build_authorize_url(
            client_id=self._client_id,
            redirect_uri=self._redirect_uri,
            code_challenge=challenge,
            state=state,
            scopes=self._scopes,
            show_dialog=show_dialog,
        )

        if url_printer is not None:
            url_printer(auth_url)
        if open_browser:
            webbrowser.open(auth_url)

        code = _wait_for_callback(
            host=host,
            port=port,
            expected_path=parsed.path or "/callback",
            expected_state=state,
            timeout_seconds=timeout_seconds,
        )
        return self.exchange_code(code=code, code_verifier=verifier)

    def exchange_code(self, *, code: str, code_verifier: str) -> TokenData:
        """Exchange an authorization code and PKCE verifier for OAuth tokens."""
        token = self._post_token(
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": self._redirect_uri,
                "client_id": self._client_id,
                "code_verifier": code_verifier,
            }
        )
        self._token_store.save(token)
        logger.info("Stored Spotify OAuth token (%s)", token.redacted_summary())
        return token

    def refresh(self, refresh_token: str) -> TokenData:
        """Refresh an access token; clears stored tokens if Spotify rejects the refresh token."""
        try:
            new_token = self._post_token(
                {
                    "grant_type": "refresh_token",
                    "refresh_token": refresh_token,
                    "client_id": self._client_id,
                },
                fallback_refresh_token=refresh_token,
            )
        except UnauthorizedError:
            logger.warning("Spotify refresh token rejected; clearing stored tokens.")
            self._token_store.clear()
            raise

        self._token_store.save(new_token)
        logger.info("Refreshed Spotify OAuth token (%s)", new_token.redacted_summary())
        return new_token

    def get_valid_access_token(self, *, force_refresh: bool = False) -> str:
        """Return a valid Bearer access token, refreshing automatically when needed."""
        token = self._token_store.load()
        if token is None:
            raise UnauthorizedError(
                "Not logged in to Spotify. Run the login command first to authenticate."
            )

        if not force_refresh and not token.is_expired(
            leeway_seconds=self._refresh_leeway_seconds,
            now=self._clock(),
        ):
            return token.access_token

        if not token.refresh_token:
            self._token_store.clear()
            raise UnauthorizedError(
                "Your Spotify access token expired and no refresh token is stored. "
                "Please log in again."
            )

        refreshed = self.refresh(token.refresh_token)
        return refreshed.access_token

    def _post_token(
        self,
        form_data: dict[str, str],
        *,
        fallback_refresh_token: str | None = None,
    ) -> TokenData:
        try:
            response = self._http.post(
                SPOTIFY_TOKEN_URL,
                data=form_data,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
        except (httpx.TimeoutException, httpx.RequestError) as exc:
            raise NetworkError(
                "Could not reach Spotify's authentication server. Check your internet connection.",
                reason=type(exc).__name__,
            ) from exc

        if response.status_code >= 500:
            raise ServerError(
                "Spotify's authentication server had a temporary error.",
                status_code=response.status_code,
            )

        if response.status_code >= 400:
            err_code, err_desc = _parse_oauth_error(response)
            if err_code in {"invalid_grant", "invalid_token"} or response.status_code == 401:
                raise UnauthorizedError(
                    "Your Spotify login is no longer valid (token expired or revoked). "
                    "Please log in again.",
                    status_code=response.status_code,
                    reason=err_code or None,
                )
            detail = f" ({err_desc})" if err_desc else ""
            raise SpotifyError(
                f"Spotify authentication failed{detail}.",
                status_code=response.status_code,
                reason=err_code or None,
            )

        payload = response.json()
        access_token = payload.get("access_token")
        if not isinstance(access_token, str) or not access_token:
            raise SpotifyError("Spotify token response did not include an access token.")

        expires_in = float(payload.get("expires_in", 3600))
        refresh_token = payload.get("refresh_token") or fallback_refresh_token
        return TokenData(
            access_token=access_token,
            token_type=str(payload.get("token_type", "Bearer")),
            refresh_token=str(refresh_token) if refresh_token else None,
            scope=str(payload.get("scope", "")),
            expires_at=self._clock() + expires_in,
        )


def _parse_oauth_error(response: httpx.Response) -> tuple[str, str]:
    try:
        data = response.json()
    except ValueError:
        return "", ""
    if not isinstance(data, dict):
        return "", ""
    err = str(data.get("error", ""))
    desc = str(data.get("error_description", ""))
    return err, desc
