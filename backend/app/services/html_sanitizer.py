"""Safe HTML email sanitization and plain-text extraction utilities (Stage 3)."""

import html
from html.parser import HTMLParser
import re

BLOCKED_TAGS = {
    "script",
    "style",
    "iframe",
    "frame",
    "frameset",
    "object",
    "embed",
    "applet",
    "form",
    "input",
    "button",
    "textarea",
    "select",
    "link",
    "meta",
    "base",
    "svg",
    "math",
}

ALLOWED_TAGS = {
    "a",
    "b",
    "blockquote",
    "br",
    "code",
    "div",
    "em",
    "h1",
    "h2",
    "h3",
    "h4",
    "hr",
    "i",
    "li",
    "ol",
    "p",
    "pre",
    "span",
    "strong",
    "table",
    "tbody",
    "td",
    "th",
    "thead",
    "tr",
    "u",
    "ul",
}

VOID_TAGS = {"br", "hr"}
SAFE_URL_RE = re.compile(r"^(?:https?://|mailto:)", re.IGNORECASE)
WHITESPACE_LINE_RE = re.compile(r"[ \t]+")
MULTI_NEWLINE_RE = re.compile(r"\n{3,}")


class _SafeHTMLSanitizer(HTMLParser):
    """Strip unsafe tags, event handlers, and non-HTTP/mailto URLs from HTML bodies."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self._chunks: list[str] = []
        self._blocked_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()
        if tag_l in BLOCKED_TAGS:
            self._blocked_depth += 1
            return
        if self._blocked_depth > 0 or tag_l not in ALLOWED_TAGS:
            return

        safe_attrs: list[str] = []
        for attr_name, attr_val in attrs:
            key = (attr_name or "").lower().strip()
            if not key or key.startswith("on") or key == "style":
                continue
            val = (attr_val or "").strip()
            if tag_l == "a" and key == "href":
                if SAFE_URL_RE.match(val):
                    safe_attrs.append(f'href="{html.escape(val, quote=True)}"')
                    safe_attrs.append('rel="noopener noreferrer nofollow"')
                    safe_attrs.append('target="_blank"')
            elif tag_l == "a" and key == "title" and val:
                safe_attrs.append(f'title="{html.escape(val, quote=True)}"')
            elif key in {"colspan", "rowspan"} and val.isdigit():
                safe_attrs.append(f'{key}="{val}"')

        attr_str = f" {' '.join(safe_attrs)}" if safe_attrs else ""
        self._chunks.append(f"<{tag_l}{attr_str}>")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()
        if tag_l in VOID_TAGS and self._blocked_depth == 0:
            self._chunks.append(f"<{tag_l}>")

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if tag_l in BLOCKED_TAGS:
            if self._blocked_depth > 0:
                self._blocked_depth -= 1
            return
        if self._blocked_depth == 0 and tag_l in ALLOWED_TAGS and tag_l not in VOID_TAGS:
            self._chunks.append(f"</{tag_l}>")

    def handle_data(self, data: str) -> None:
        if self._blocked_depth == 0 and data:
            self._chunks.append(html.escape(data, quote=False))

    def handle_entityref(self, name: str) -> None:
        if self._blocked_depth == 0:
            self._chunks.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        if self._blocked_depth == 0:
            self._chunks.append(f"&#{name};")

    def get_html(self) -> str:
        return "".join(self._chunks).strip()


class _PlainTextExtractor(HTMLParser):
    """Convert HTML email content into clean readable plain text."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._blocked_depth = 0

    def handle_starttag(self, tag: str, _attrs: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()
        if tag_l in BLOCKED_TAGS:
            self._blocked_depth += 1
            return
        if self._blocked_depth == 0 and tag_l in {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4"}:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if tag_l in BLOCKED_TAGS:
            if self._blocked_depth > 0:
                self._blocked_depth -= 1
            return
        if self._blocked_depth == 0 and tag_l in {"p", "div", "li", "tr", "blockquote"}:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._blocked_depth == 0 and data:
            self._parts.append(data)

    def get_text(self) -> str:
        raw = "".join(self._parts)
        lines = [WHITESPACE_LINE_RE.sub(" ", line).strip() for line in raw.splitlines()]
        joined = "\n".join(lines)
        return MULTI_NEWLINE_RE.sub("\n\n", joined).strip()


def sanitize_html_email(raw_html: str | None) -> str | None:
    """Return strictly sanitized HTML safe for rendering in a user inbox preview."""
    if not raw_html or not raw_html.strip():
        return None
    parser = _SafeHTMLSanitizer()
    parser.feed(raw_html)
    parser.close()
    result = parser.get_html()
    return result or None


def html_to_text(raw_html: str | None) -> str:
    """Extract readable plain text from HTML email markup safely."""
    if not raw_html or not raw_html.strip():
        return ""
    parser = _PlainTextExtractor()
    parser.feed(raw_html)
    parser.close()
    return parser.get_text()
