"""VietMap Search v4 -> Place v4 (D-035): a place name to one point. Backend only.

The services key goes in the query string of server-to-server calls and is never written to a
page or a log line (errors are rebuilt without the URL). Plain httpx, like the Tavily adapter.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

import httpx

from src.domain.errors import GeocodeError

SEARCH_URL = "https://maps.vietmap.vn/api/search/v4"
PLACE_URL = "https://maps.vietmap.vn/api/place/v4"
REFUSED = {401: "VietMap từ chối key tra cứu (401): key sai, hết hạn hoặc chưa bật Search/Place.",
           403: "VietMap từ chối key tra cứu (403): IP máy chủ chưa được phép dùng key này.",
           423: "VietMap trả 423: hết quota, API chưa bật, hoặc nhầm loại key (key bản đồ "
                "không dùng để tra cứu được).",
           429: "VietMap trả 429: gọi quá nhanh, thử lại sau."}

log = logging.getLogger(__name__)


def _shown(hit: dict[str, Any]) -> str:
    return " ".join(str(hit.get(k) or "") for k in ("name", "display", "address"))


class VietMapGeocoder:
    def __init__(self, services_key: str, timeout: float = 10.0,
                 client: httpx.Client | None = None):
        self._key = services_key
        self._timeout = timeout
        self._client = client or httpx.Client()

    def _get(self, url: str, params: dict[str, Any]) -> Any:
        try:
            resp = self._client.get(url, params={"apikey": self._key, **params},
                                    timeout=self._timeout)
        except httpx.HTTPError as exc:  # the message may hold the URL, hence the key
            raise GeocodeError(f"Không gọi được VietMap ({type(exc).__name__}).") from None
        if resp.status_code in REFUSED:
            raise GeocodeError(REFUSED[resp.status_code])
        if resp.status_code >= 400:
            raise GeocodeError(f"VietMap trả lỗi {resp.status_code}.")
        try:
            return resp.json()
        except ValueError:
            raise GeocodeError("VietMap trả dữ liệu không đọc được.") from None

    def geocode(self, text: str, focus: tuple[float, float] | None = None,
                accept: Callable[[str], bool] | None = None) -> dict[str, Any] | None:
        params: dict[str, Any] = {"text": text}
        if focus:
            params["focus"] = f"{focus[0]},{focus[1]}"  # lat,lng
        found = self._get(SEARCH_URL, params)
        if not isinstance(found, list) or not found:
            return None
        first = next((r for r in found if isinstance(r, dict) and r.get("ref_id")
                      and (accept is None or accept(_shown(r)))), None)
        if first is None:
            return None
        ref = first["ref_id"]
        place = self._get(PLACE_URL, {"refid": ref})
        if not isinstance(place, dict):
            return None
        lat, lng = place.get("lat"), place.get("lng")
        if not isinstance(lat, int | float) or not isinstance(lng, int | float):
            return None
        return {"lat": float(lat), "lng": float(lng),
                "dia_chi": place.get("display") or first.get("display") or "",
                "ref_id": ref}
