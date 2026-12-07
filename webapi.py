# Общее для переводчиков с ключом: запрос к сервису и понятная причина ошибки.
#
# Причины пишем простыми словами: «неверный ключ», «закончился лимит»,
# «адрес не отвечает», «нет такой модели», «нет интернета».
# Ключ в тексте ошибки никогда не показывается.

import json
import socket
import urllib.error
import urllib.request

import keystore
import paths
from ui import t


class TranslateError(Exception):
    """Перевод не удался. Текст — понятная причина."""


# Код ответа сервиса -> причина. Отдельные модули могут уточнить (например, DeepL 456).
REASONS = {
    400: "web.400",
    401: "web.401",
    403: "web.403",
    404: "web.404",
    413: "web.413",
    429: "web.429",
    456: "web.456",
    500: "web.500",
    502: "web.502",
    503: "web.502",
}


def request(url, body, headers=None, timeout=10, keys=(), reasons=None, method="POST"):
    """Отправляет JSON, возвращает JSON-ответ. Ошибка -> TranslateError с причиной."""
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    all_headers = {"Content-Type": "application/json", "User-Agent": paths.APP_NAME}
    all_headers.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=all_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as answer:
            return json.loads(answer.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        try:
            details = error.read().decode("utf-8", errors="replace")[:300]
        except Exception:
            details = ""
        reason = (t(reasons[error.code]) if reasons and error.code in reasons else None) or (t(REASONS[error.code]) if error.code in REASONS
                                                     else t("web.answered", code=error.code))
        reason = refine(reason, details)
        raise TranslateError(keystore.hide_in(t("web.with_code", reason=reason, code=error.code), keys)) from None
    except (socket.timeout, TimeoutError):
        raise TranslateError(t("web.timeout")) from None
    except urllib.error.URLError as error:
        raise TranslateError(keystore.hide_in(connection_reason(error.reason), keys)) from None
    except ValueError:
        raise TranslateError(t("web.not_json")) from None


def refine(reason, details):
    """Уточняет причину по тексту ответа сервиса."""
    low = details.lower()
    if "api key not valid" in low or "invalid api key" in low or "invalid_api_key" in low \
            or "incorrect api key" in low or "unauthorized" in low:
        return t("web.401")
    if "quota" in low or ("limit" in low and "exceed" in low):
        return t("web.456")
    if "model" in low and ("not found" in low or "does not exist" in low):
        return t("web.no_model")
    return reason


def connection_reason(reason):
    text = str(reason).lower()
    if isinstance(reason, (socket.timeout, TimeoutError)) or "timed out" in text:
        return t("web.timeout")
    if isinstance(reason, socket.gaierror) or "getaddrinfo" in text or "name or service" in text:
        return t("web.no_internet")
    if "refused" in text or "10061" in text:
        return t("web.refused")
    return t("web.no_connection", error=reason)
