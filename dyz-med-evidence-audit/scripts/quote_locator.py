"""Find a unique visible short quotation without matching part of another number."""
from html.parser import HTMLParser
import re


class _VisibleHTML(HTMLParser):
    """Extract inline text without treating tag attributes or hidden contents as evidence."""
    def __init__(self):
        super().__init__()
        self.hidden = []
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ('area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'):
            return
        attrs = dict(attrs)
        if (tag in self.hidden or tag in ('head', 'script', 'style', 'template', 'title') or 'hidden' in attrs
                or re.search(r'(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden)\b', attrs.get('style') or '', re.I)):
            self.hidden.append(tag)

    def handle_endtag(self, tag):
        if self.hidden and tag == self.hidden[-1]:
            self.hidden.pop()

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def visible_text(text):
    """Preserve source line numbers, including across comments, hidden tags and fenced examples."""
    lines = []
    markup = _VisibleHTML()
    fence = None
    comment = False
    for line in text.split('\n'):
        marker = re.match(r'^\s*(?:>\s*)*(`{3,}|~{3,})(.*)$', line)
        if fence:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = None
            line = ''
        elif marker and not comment and not markup.hidden:
            fence, line = marker[1], ''
        else:
            visible = []
            while line:
                before, token, line = line.partition('-->' if comment else '<!--')
                if not comment:
                    visible.append(before)
                if token:
                    comment = not comment
            # Inline comments and hidden spans do not split the digits on either side.
            line = ''.join(visible)
            if '<' in line or markup.hidden or markup.rawdata:
                markup.parts.clear()
                markup.feed(line + '\n')
                line = ''.join(markup.parts).rstrip('\n')
        lines.append(line)
    return '\n'.join(lines)


def position(text, quote):
    """Return the zero-based offset, -1 for no match, or -2 for ambiguous text."""
    if not quote.strip():
        return -1
    start = matched = -1
    while (start := text.find(quote, start + 1)) >= 0:
        end = start + len(quote)
        if re.match(r'\.?\d', quote) and re.search(r'(?:[\d.+−-]|\d[,，eE])$', text[max(0, start - 2):start]):
            continue
        if quote[-1].isdigit() and re.match(r'(?:\d|[.,，]\d|[eE][+−-]?\d)', text[end:end + 3]):
            continue
        if matched != -1:
            return -2
        matched = start
    return matched
