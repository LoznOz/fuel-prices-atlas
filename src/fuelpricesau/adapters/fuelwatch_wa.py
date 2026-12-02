"""Offline admission and effective-day rules for FuelWatch's RSS selection."""

from datetime import date, datetime, time, timedelta
import re
from types import MappingProxyType
from xml.etree import ElementTree
from zoneinfo import ZoneInfo


PERTH = ZoneInfo("Australia/Perth")
EFFECTIVE_AT = time(6)
PUBLISHED_BY = time(14, 30)
METRO_TITLE = "FuelWatch Prices For All Metro Regions"
PRODUCTS = MappingProxyType({
    1: "u91",
    2: "p95",
    4: "diesel",
    5: "lpg",
    6: "p98",
    10: "e85",
    11: "premium_diesel",
})
_PRODUCT_CODES = frozenset(map(str, PRODUCTS))


def request_day(operation: str, started: datetime) -> date | None:
    """Return the effective date expected for this request, if eligible."""
    if started.utcoffset() is None:
        raise ValueError("missing_acquisition_offset")
    product, _, selector = operation.partition("-")
    if product not in _PRODUCT_CODES or selector not in {"today", "tomorrow"}:
        raise ValueError("invalid_wa_operation")
    local = started.astimezone(PERTH)
    tomorrow = selector == "tomorrow"
    if local.time() < (PUBLISHED_BY if tomorrow else EFFECTIVE_AT):
        return None
    return local.date() + timedelta(days=int(tomorrow))


def effective_period(value: str) -> tuple[datetime, datetime]:
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("invalid_price_date")
    try:
        day = date.fromisoformat(value)
        following_day = day + timedelta(days=1)
    except (ValueError, OverflowError) as error:
        raise ValueError("invalid_price_date") from error
    return (
        datetime.combine(day, EFFECTIVE_AT, PERTH),
        datetime.combine(following_day, EFFECTIVE_AT, PERTH),
    )


def item_text(item: ElementTree.Element, field: str) -> str:
    fields = item.findall(field)
    if len(fields) != 1 or len(fields[0]) or not fields[0].text or len(fields[0].text) > 4096:
        raise ValueError("invalid_rss_field")
    return fields[0].text


def rss_feed(body: bytes, title: str | None) -> tuple[list[ElementTree.Element], str | None, str]:
    try:
        text = body.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError("invalid_wa_xml_encoding") from error
    if "\x00" in text:
        raise ValueError("invalid_wa_xml_encoding")
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)", text, re.IGNORECASE):
        raise ValueError("xml_declarations_forbidden")
    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError as error:
        raise ValueError("invalid_wa_rss_xml") from error
    if root.tag != "rss" or root.get("version", "2.0") != "2.0" or len(root) != 1 or root[0].tag != "channel":
        raise ValueError("unsupported_rss")
    channel = root[0]
    titles = channel.findall("title")
    label = titles[0].text if len(titles) == 1 and not len(titles[0]) else None
    if not label or len(label)>256 or not label.isprintable() or title is not None and label != title:
        raise ValueError("unreviewed_wa_scope")
    items = channel.findall("item")
    if len(items) != sum(1 for _ in channel.iter("item")):
        raise ValueError("unsupported_rss")
    if channel.find("copyright") is None:
        return items, None, label
    notice = item_text(channel, "copyright")
    if not notice.strip() or any(not char.isprintable() and char not in "\r\n\t" for char in notice):
        raise ValueError("invalid_wa_copyright")
    return items, notice, label


def validate_response_day(
    items: list[ElementTree.Element], operation: str, started: datetime
) -> None:
    expected = request_day(operation, started)
    if expected is None:
        raise ValueError("wa_request_period_not_open")
    dates = set()
    for item in items:
        try:
            effective_from, _ = effective_period(item_text(item, "date"))
        except ValueError:
            continue
        dates.add(effective_from.date())
    if items and dates != {expected}:
        raise ValueError("wa_response_period_conflict")
