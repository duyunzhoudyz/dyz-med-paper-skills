"""Find a unique visible short quotation without matching part of another number."""
import re


def visible_text(text):
    """Keep line numbers while excluding Markdown fences and HTML comments, including unclosed ones."""
    lines = []
    fence = None
    comment = False
    for line in text.split('\n'):
        marker = re.match(r'^\s*(`{3,}|~{3,})(.*)$', line)
        if fence:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = None
            line = ''
        elif marker and not comment:
            fence, line = marker[1], ''
        else:
            visible = []
            while line:
                before, token, line = line.partition('-->' if comment else '<!--')
                if not comment:
                    visible.append(before)
                if token:
                    comment = not comment
            line = ' '.join(visible)
        lines.append(line)
    return '\n'.join(lines)


def position(text, quote):
    """Return the zero-based offset, -1 for no match, or -2 for ambiguous text."""
    if not quote.strip():
        return -1
    start = matched = -1
    while (start := text.find(quote, start + 1)) >= 0:
        end = start + len(quote)
        if quote[0].isdigit() and re.search(r'(?:[\d+−-]|\d[.,，eE])$', text[max(0, start - 2):start]):
            continue
        if quote[-1].isdigit() and re.match(r'(?:\d|[.,，]\d|[eE][+−-]?\d)', text[end:end + 3]):
            continue
        if matched != -1:
            return -2
        matched = start
    return matched
