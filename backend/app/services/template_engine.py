from __future__ import annotations

import base64
import re
from typing import Any

TAG_PATTERN = re.compile(r"{{\s*([\w\.]+)\s*}}")
HREF_PATTERN = re.compile(r"href=(['\"])(https?://[^'\"]+)\1", re.IGNORECASE)


def _lookup(payload: dict[str, Any], key: str) -> str:
    """Resolve dotted key paths from payload values for merge tags."""
    current: Any = payload
    for part in key.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return ""
    return "" if current is None else str(current)


def render_template(template: str, payload: dict[str, Any]) -> str:
    """Render `{{tag}}` placeholders using recipient payload values."""

    def _replace(match: re.Match[str]) -> str:
        """Resolve one tag match against the payload map."""
        return _lookup(payload, match.group(1))

    return TAG_PATTERN.sub(_replace, template)


def rewrite_links_for_tracking(html: str, base_url: str, token: str) -> str:
    """Rewrite all hyperlinks to click-tracking redirect endpoint."""

    def _replace(match: re.Match[str]) -> str:
        """Replace one href attribute with tracked redirect URL."""
        quote = match.group(1)
        original_url = match.group(2)
        encoded = base64.urlsafe_b64encode(original_url.encode()).decode().rstrip("=")
        tracked = f"{base_url}/api/track/click/{token}?u={encoded}"
        return f"href={quote}{tracked}{quote}"

    return HREF_PATTERN.sub(_replace, html)


def append_tracking_pixel(html: str, base_url: str, token: str) -> str:
    """Append open-tracking pixel to HTML email body."""
    pixel = f'<img src="{base_url}/api/track/open/{token}.png" width="1" height="1" style="display:none" alt="" />'
    if re.search(r"</body>", html, flags=re.IGNORECASE):
        return re.sub(r"</body>", pixel + "</body>", html, flags=re.IGNORECASE)
    return html + pixel


def build_tracked_html(html: str, base_url: str, token: str) -> str:
    """Build final HTML with tracked links and open-tracking pixel."""
    html_with_tracked_links = rewrite_links_for_tracking(html, base_url, token)
    return append_tracking_pixel(html_with_tracked_links, base_url, token)
