"""Deliver only to Chris's established alert chat; never guess a recipient."""
import json
import urllib.error
import urllib.parse
import urllib.request
import uuid

from . import config, devmode


class TelegramTransport:
    def send(self, message):
        from .messaging import RealTransportRefused, TransportError, Uncertain
        if devmode.faking("messages"):
            raise RealTransportRefused("Telegram is unavailable in the simulator")
        if message["to"] != "chris":
            raise TransportError("this channel delivers only to Chris")
        token = config.ENV.get("MESSAGING_TG_TOKEN") or config.ENV.get("WATCHDOG_TG_TOKEN")
        chat = config.ENV.get("MESSAGING_TG_CHAT") or config.ENV.get("WATCHDOG_TG_CHAT")
        if not token or not chat:
            raise TransportError("Telegram channel is not configured")
        body = message["body"]
        headers = {}
        if len(body.encode("utf-16-le")) // 2 <= 4000:
            method = "sendMessage"
            data = urllib.parse.urlencode({"chat_id": chat, "text": body,
                                           "disable_web_page_preview": "true"}).encode()
        else:
            # Preserve a long result in a document instead of silently cutting
            # it or risking partial delivery of several separate messages.
            method = "sendDocument"
            boundary = uuid.uuid4().hex
            data = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n{chat}\r\n"
                    f"--{boundary}\r\nContent-Disposition: form-data; name=\"document\"; filename=\"jarvis-result.txt\"\r\n"
                    f"Content-Type: text/plain; charset=utf-8\r\n\r\n{body}\r\n--{boundary}--\r\n").encode()
            headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
        req = urllib.request.Request(f"https://api.telegram.org/bot{token}/{method}",
                                     data=data, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                result = json.load(response)
        except urllib.error.HTTPError as e:
            if e.code < 500:
                raise TransportError(f"Telegram refused the message (HTTP {e.code})") from None
            raise Uncertain("Telegram server error; delivery unknown") from None
        except Exception:
            # A lost response may follow an accepted send. Never replay it
            # automatically, and never put the credential-bearing URL in logs.
            raise Uncertain("Telegram response lost; delivery unknown") from None
        if not result.get("ok"):
            raise TransportError("Telegram did not accept the message")
        receipt = (result.get("result") or {}).get("message_id")
        if receipt is None:
            raise Uncertain("Telegram returned no message receipt")
        return f"telegram:{receipt}"
