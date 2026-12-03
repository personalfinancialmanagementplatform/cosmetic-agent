"""Version 2: preserve named variant panels without merging their formulas."""

import html
import re

from collect_product_sources import parse_single_formula


def clean_text(raw):
    text = html.unescape(raw)
    text = text.replace("\\r\\n", "\n").replace("\\n", "\n").replace("\\r", "\n")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)

    def tag(match):
        value = match.group(0)
        if re.match(
            r"</?(?:p|div|span|b|strong|em|i|ul|li|font|a)(?:\s|/?>)", value, re.I
        ):
            return "\n" if re.match(r"</?(?:p|div|li)(?:\s|/?>)", value, re.I) else ""
        # Retailers also encode product headings as <Cream name>. Keep them.
        return "[" + value[1:-1] + "]"

    return re.sub(r"<[^>]*>", tag, text).strip()


def single(raw):
    text = clean_text(raw)
    text = re.sub(r"^\s*[■●]\s*", "", text)
    if text.count("@") >= 2:
        text = text.replace("@", ", ")
    # Newlines immediately after explicit separators are formatting, not
    # invented ingredient boundaries. All other internal newlines stay rejected.
    text = re.sub(r"([,;])\s*\n\s*", r"\1 ", text)
    text = text.rstrip(" ,;\n\t")
    return parse_single_formula(text, max_tokens=512)


def parse(raw):
    tokens = single(raw)
    if tokens:
        return tokens, [], None
    text = clean_text(raw)
    # Only explicit labeled panels with no unassigned prefix can be separated.
    # The complete original text is retained regardless of parsing outcome.
    patterns = [
        r"\[([^\]\n]{2,150})\]\s*:?",
        r"(?m)^\s*((?:\d+\s*[.)]|[-*■●])\s*[^,\n]{3,150}?)(?::\s*|\s*$)",
        r"(?m)^\s*([^,:\n]{3,150}):\s*",
    ]
    for pattern in patterns:
        markers = list(re.finditer(pattern, text))
        if not markers or text[: markers[0].start()].strip():
            continue
        panels = []
        for pos, marker in enumerate(markers):
            body = text[
                marker.end() : markers[pos + 1].start()
                if pos + 1 < len(markers)
                else len(text)
            ].strip()
            body = re.sub(r"^Ingredients\s*:\s*", "", body, flags=re.I)
            inci = single(body)
            if not inci:
                break
            panels.append(
                {
                    "label": marker.group(1).strip(),
                    "source_text": body,
                    "ingredients_inci": inci,
                }
            )
        if len(panels) == len(markers) and len({x["label"] for x in panels}) == len(
            panels
        ):
            return None, panels, None
    reason = (
        "unresolved_source_footnotes"
        if "*" in text
        else "multiple_or_malformed_formula_panels"
    )
    return None, [], reason
