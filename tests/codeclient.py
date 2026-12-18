"""
Minimal CodeClient websocket client for recording what DiamondFire stores when pyre's templates are placed.

Behavior verified in game with a probe script (Dec 2026):
  - Every connection starts with only the `default` scope. `token <t>` restores approved scopes
    (valid until the game restarts); the `token` command replies "token <t>".
  - Missing scope -> "unauthed", unknown command -> "invalid".
  - `place`, `place <mode>`, `place <template>` and `mode <mode>` send no reply.
  - `place go` replies "place done", or "aborted" if the player aborts it in game.
    A template CodeClient can't parse makes `place go` hang (the player is frozen until they
    abort), so templates are validated before sending.
  - `scan` replies with one message: every template on the plot, one per line, or "empty".
  - `clear` doesn't work with DF's current plot clear menus, so it isn't used.
"""

import json
import os
import queue
import threading
import time
from pathlib import Path
from typing import Callable

import websocket
from dfpyre.util.util import df_decode

CODECLIENT_URL = 'ws://localhost:31375'
SCOPES = ('read_plot', 'write_code', 'movement')
TOKEN_PATH = Path(os.environ.get('XDG_CACHE_HOME', Path.home() / '.cache')) / 'dfpyre' / 'codeclient_token'


class CodeClientError(Exception):
    pass


def decode_template(template_code: str) -> dict:
    """Decodes a template code, raising CodeClientError if CodeClient wouldn't be able to place it."""
    try:
        template_dict = json.loads(df_decode(template_code))
    except Exception as e:
        raise CodeClientError(f'Invalid template code ({e}): {template_code[:40]}...') from e
    if not isinstance(template_dict, dict) or not template_dict.get('blocks'):
        raise CodeClientError(f'Template has no blocks: {template_code[:40]}...')
    return template_dict


class CodeClientSession:
    def __init__(self, notify: Callable[[str], None]=print, url: str=CODECLIENT_URL, token_path: Path=TOKEN_PATH):
        self.notify = notify
        self.url = url
        self.token_path = token_path
        self.replies: queue.Queue[str | None] = queue.Queue()
        self.ws: websocket.WebSocket | None = None

    def __enter__(self) -> 'CodeClientSession':
        self.ws = websocket.WebSocket()
        try:
            self.ws.connect(self.url)
        except ConnectionRefusedError as e:
            raise CodeClientError('Could not connect to CodeClient. Is Minecraft open with the CodeClient API enabled?') from e
        threading.Thread(target=self._receive_loop, daemon=True).start()
        return self

    def __exit__(self, *_):
        if self.ws is not None:
            self.ws.close()
            self.ws = None

    def _receive_loop(self):
        while True:
            try:
                message = self.ws.recv()
            except Exception:
                self.replies.put(None)
                return
            if message:  # An empty message arrives when the connection closes
                self.replies.put(message)

    def _send(self, command: str):
        self.ws.send(command)

    def _clear_replies(self):
        while not self.replies.empty():
            self.replies.get_nowait()

    def _expect(self, command: str, timeout: float) -> str:
        try:
            reply = self.replies.get(timeout=timeout)
        except queue.Empty:
            raise CodeClientError(f'No reply to "{command}" after {timeout}s')
        if reply is None:
            raise CodeClientError(f'Connection closed while waiting for a reply to "{command}"')
        if reply in {'unauthed', 'invalid'}:
            raise CodeClientError(f'CodeClient replied "{reply}" to "{command}"')
        return reply

    def authorize(self, approval_timeout: float=120):
        """Restores scopes from a cached token, or requests them (the player approves with /auth)."""
        if self.token_path.exists():
            self._clear_replies()
            self._send(f'token {self.token_path.read_text().strip()}')
            try:
                if self._expect('token', 5) == 'auth':
                    return
            except CodeClientError:
                pass  # Cached token is from an earlier game session

        self._clear_replies()
        self._send(f'scopes {" ".join(SCOPES)}')
        self.notify('Approve the CodeClient scope request in game with /auth...')
        deadline = time.monotonic() + approval_timeout
        while (remaining := deadline - time.monotonic()) > 0:
            if self._expect('scopes', remaining) == 'auth':
                break
        else:
            raise CodeClientError('The scope request was not approved in time')

        self._send('token')
        token = self._expect('token', 5).removeprefix('token ').strip()
        self.token_path.parent.mkdir(parents=True, exist_ok=True)
        self.token_path.write_text(token)

    def ensure_code_mode(self, timeout: float=15):
        self._clear_replies()
        self._send('mode')
        if self._expect('mode', 5) == 'code':
            return
        self._send('mode code')  # No reply, so poll until the mode changes
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            time.sleep(1)
            self._send('mode')
            if self._expect('mode', 5) == 'code':
                return
        raise CodeClientError('Could not switch to code mode')

    def place(self, template_codes: list[str], mode: str='swap', timeout: float=30):
        """
        Places templates. `swap` replaces templates with the same starting block and places the rest,
        so placing the same templates again doesn't create duplicates.
        """
        for code in template_codes:
            decode_template(code)  # An invalid template would freeze the player

        self._clear_replies()
        self._send('place')
        self._send(f'place {mode}')
        for code in template_codes:
            self._send(f'place {code}')
        self._send('place go')

        try:
            reply = self._expect('place go', timeout)
        except CodeClientError as e:
            raise CodeClientError(f'{e}. Placement may be stuck: if the player is frozen, run the CodeClient abort command in game.') from e
        if reply == 'aborted':
            raise CodeClientError('Placement was aborted in game')
        if reply != 'place done':
            raise CodeClientError(f'Unexpected reply to "place go": {reply!r}')

    def scan(self, timeout: float=30) -> list[dict]:
        """Returns every template on the plot as a dict."""
        self._clear_replies()
        self._send('scan')
        reply = self._expect('scan', timeout)
        if reply == 'empty':
            return []
        return [decode_template(line.strip()) for line in reply.split('\n') if line.strip()]
