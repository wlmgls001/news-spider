import trafilatura

MIN_CONTENT_LENGTH = 100


def extract_content(html: str) -> tuple[str, bool]:
    content = trafilatura.extract(html) or ""
    is_valid = len(content) >= MIN_CONTENT_LENGTH
    return content, is_valid


def needs_browser(html: str) -> bool:
    content, is_valid = extract_content(html)
    if not is_valid:
        return True
    skeleton_markers = ["loading", "skeleton", "__NEXT_DATA__"]
    return any(m in html.lower() for m in skeleton_markers) and not is_valid
