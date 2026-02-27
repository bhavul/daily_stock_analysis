# -*- coding: utf-8 -*-
"""
===================================
Formatting Utility Module
===================================

Provides various content formatting utility functions for converting
generic formats to platform-specific formats.
"""

import re
import time
from typing import List, Callable

import markdown2


TRUNCATION_SUFFIX = "\n\n...(content too long, truncated)"
MIN_MAX_WORDS = 10

# Unicode code point ranges for emoji (symbols that count as 2 for effective length).
_EMOJI_RANGES = [
    (0x2600, 0x26FF),   # Misc symbols
    (0x2700, 0x27BF),   # Dingbats
    (0x1F300, 0x1F5FF), # Misc Symbols and Pictographs
    (0x1F600, 0x1F64F), # Emoticons
    (0x1F650, 0x1F67F),
    (0x1F680, 0x1F6FF), # Transport and Map
    (0x1F900, 0x1F9FF), # Supplemental Symbols and Pictographs
    (0x1F1E0, 0x1F1FF), # Flags
]


def _is_emoji(c: str) -> bool:
    """Check whether a character is an emoji

    Args:
        c: Character

    Returns:
        True if the character is an emoji, False otherwise
    """
    if len(c) != 1:
        return False
    cp = ord(c)
    return any(lo <= cp <= hi for lo, hi in _EMOJI_RANGES)


def _effective_len(s: str, emoji_len: int = 2) -> int:
    """
    Calculate the effective length of a string

    Args:
        s: String
        emoji_len: Length of each emoji, default 2

    Returns:
        Effective length of s
    """
    n = len(s)
    n += sum(emoji_len - 1 for c in s if _is_emoji(c))
    return n


def _slice_at_effective_len(s: str, effective_len: int, emoji_len: int = 2) -> tuple[str, str]:
    """
    Split a string at an effective length boundary

    Args:
        s: String
        effective_len: Effective length to split at
        emoji_len: Length of each emoji, default 2

    Returns:
        Tuple of (before, after) the split point
    """
    if _effective_len(s, emoji_len) <= effective_len:
        return s, ""
    eff = 0
    for i, c in enumerate(s):
        eff += emoji_len if _is_emoji(c) else 1
        if eff > effective_len:
            return s[:i], s[i:]
    return s, ""


def markdown_to_html_document(markdown_text: str) -> str:
    """
    Convert Markdown to a complete HTML document (for email, md2img, etc.).

    Uses markdown2 with table and code block support, wraps with inline CSS
    for compact, readable layout. Reused by notification email and md2img.

    Args:
        markdown_text: Raw Markdown content.

    Returns:
        Full HTML document string with DOCTYPE, head, and body.
    """
    html_content = markdown2.markdown(
        markdown_text,
        extras=["tables", "fenced-code-blocks", "break-on-newline", "cuddled-lists"],
    )

    css_style = """
            body {
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif;
                line-height: 1.5;
                color: #24292e;
                font-size: 14px;
                padding: 15px;
                max-width: 900px;
                margin: 0 auto;
            }
            h1 {
                font-size: 20px;
                border-bottom: 1px solid #eaecef;
                padding-bottom: 0.3em;
                margin-top: 1.2em;
                margin-bottom: 0.8em;
                color: #0366d6;
            }
            h2 {
                font-size: 18px;
                border-bottom: 1px solid #eaecef;
                padding-bottom: 0.3em;
                margin-top: 1.0em;
                margin-bottom: 0.6em;
            }
            h3 {
                font-size: 16px;
                margin-top: 0.8em;
                margin-bottom: 0.4em;
            }
            p {
                margin-top: 0;
                margin-bottom: 8px;
            }
            table {
                border-collapse: collapse;
                width: 100%;
                margin: 12px 0;
                display: block;
                overflow-x: auto;
                font-size: 13px;
            }
            th, td {
                border: 1px solid #dfe2e5;
                padding: 6px 10px;
                text-align: left;
            }
            th {
                background-color: #f6f8fa;
                font-weight: 600;
            }
            tr:nth-child(2n) {
                background-color: #f8f8f8;
            }
            tr:hover {
                background-color: #f1f8ff;
            }
            blockquote {
                color: #6a737d;
                border-left: 0.25em solid #dfe2e5;
                padding: 0 1em;
                margin: 0 0 10px 0;
            }
            code {
                padding: 0.2em 0.4em;
                margin: 0;
                font-size: 85%;
                background-color: rgba(27,31,35,0.05);
                border-radius: 3px;
                font-family: SFMono-Regular, Consolas, "Liberation Mono", Menlo, monospace;
            }
            pre {
                padding: 12px;
                overflow: auto;
                line-height: 1.45;
                background-color: #f6f8fa;
                border-radius: 3px;
                margin-bottom: 10px;
            }
            hr {
                height: 0.25em;
                padding: 0;
                margin: 16px 0;
                background-color: #e1e4e8;
                border: 0;
            }
            ul, ol {
                padding-left: 20px;
                margin-bottom: 10px;
            }
            li {
                margin: 2px 0;
            }
        """

    return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="utf-8">
            <style>
                {css_style}
            </style>
        </head>
        <body>
            {html_content}
        </body>
        </html>
        """


def format_feishu_markdown(content: str) -> str:
    """
    Convert generic Markdown to Feishu lark_md friendly format

    Conversion rules:
    - Feishu doesn't support Markdown headings (# / ## / ###), use bold instead
    - Block quotes use prefix replacement
    - Horizontal rules unified to thin lines
    - Tables converted to item lists

    Args:
        content: Original Markdown content

    Returns:
        Converted Feishu Markdown format content

    Example:
        >>> markdown = "# Title\\n> Quote\\n| Col1 | Col2 |"
        >>> formatted = format_feishu_markdown(markdown)
        >>> print(formatted)
        **Title**
        Quote
        Col1: Val1 | Col2: Val2
    """
    def _flush_table_rows(buffer: List[str], output: List[str]) -> None:
        """Convert table buffer rows to Feishu format"""
        if not buffer:
            return

        def _parse_row(row: str) -> List[str]:
            """Parse table row, extract cells"""
            cells = [c.strip() for c in row.strip().strip('|').split('|')]
            return [c for c in cells if c]

        rows = []
        for raw in buffer:
            # Skip separator rows (e.g. |---|---|)
            if re.match(r'^\s*\|?\s*[:-]+\s*(\|\s*[:-]+\s*)+\|?\s*$', raw):
                continue
            parsed = _parse_row(raw)
            if parsed:
                rows.append(parsed)

        if not rows:
            return

        header = rows[0]
        data_rows = rows[1:] if len(rows) > 1 else []
        for row in data_rows:
            pairs = []
            for idx, cell in enumerate(row):
                key = header[idx] if idx < len(header) else f"Col{idx + 1}"
                pairs.append(f"{key}: {cell}")
            output.append(f"* {' | '.join(pairs)}")

    lines = []
    table_buffer: List[str] = []

    for raw_line in content.splitlines():
        line = raw_line.rstrip()

        # Handle table rows
        if line.strip().startswith('|'):
            table_buffer.append(line)
            continue

        # Flush table buffer
        if table_buffer:
            _flush_table_rows(table_buffer, lines)
            table_buffer = []

        # Convert headings (# ## ### etc.)
        if re.match(r'^#{1,6}\s+', line):
            title = re.sub(r'^#{1,6}\s+', '', line).strip()
            line = f"**{title}**" if title else ""
        # Convert block quotes
        elif line.startswith('> '):
            quote = line[2:].strip()
            line = f"Quote: {quote}" if quote else ""
        # Convert horizontal rules
        elif line.strip() == '---':
            line = '--------'
        # Convert list items
        elif line.startswith('- '):
            line = f"* {line[2:].strip()}"

        lines.append(line)

    # Handle trailing table
    if table_buffer:
        _flush_table_rows(table_buffer, lines)

    return "\n".join(lines).strip()


def _chunk_by_lines(content: str, max_bytes: int, send_func: Callable[[str], bool]) -> bool:
    """
    Force split and send by lines (fallback when smart splitting fails)

    Args:
        content: Full message content
        max_bytes: Maximum bytes per message
        send_func: Function to send a single message

    Returns:
        Whether all messages were sent successfully
    """
    chunks = []
    current_chunk = ""

    # Split by lines to avoid truncation in the middle of multi-byte characters
    lines = content.split('\n')

    for line in lines:
        test_chunk = current_chunk + ('\n' if current_chunk else '') + line
        if len(test_chunk.encode('utf-8')) > max_bytes - 100:  # Reserve space for page markers
            if current_chunk:
                chunks.append(current_chunk)
            current_chunk = line
        else:
            current_chunk = test_chunk

    if current_chunk:
        chunks.append(current_chunk)

    total_chunks = len(chunks)
    success_count = 0

    for i, chunk in enumerate(chunks):
        # Add page marker
        page_marker = f"\n\n({i+1}/{total_chunks})" if total_chunks > 1 else ""

        try:
            if send_func(chunk + page_marker):
                success_count += 1
        except Exception as e:
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Feishu batch {i+1}/{total_chunks} send error: {e}")

        # Interval between batches to avoid triggering rate limits
        if i < total_chunks - 1:
            time.sleep(1)

    return success_count == total_chunks


def chunk_feishu_content(content: str, max_bytes: int, send_func: Callable[[str], bool]) -> bool:
    """
    Split and send oversized content to Feishu in segments

    Smart splitting strategy:
    1. Prefer splitting by "---" separators (between stocks)
    2. Then split by "### " headings (each stock's title)
    3. Finally force split by lines

    Args:
        content: Full message content
        max_bytes: Maximum bytes per message
        send_func: Function to send a single message, receives content string, returns success status

    Returns:
        Whether all messages were sent successfully
    """
    def get_bytes(s: str) -> int:
        """Get UTF-8 byte count of a string"""
        return len(s.encode('utf-8'))

    def _truncate_to_bytes(text: str, max_bytes: int) -> str:
        """Truncate text by bytes, ensuring no truncation in the middle of multi-byte characters"""
        encoded = text.encode('utf-8')
        if len(encoded) <= max_bytes:
            return text

        # Search backward from max bytes to find a complete UTF-8 character boundary
        truncated = encoded[:max_bytes]
        while truncated and (truncated[-1] & 0xC0) == 0x80:
            truncated = truncated[:-1]

        return truncated.decode('utf-8', errors='ignore')

    # Smart split: prefer splitting by "---" separators (between stocks)
    # If no separators, split by "### " headings (each stock's title)
    if "\n---\n" in content:
        sections = content.split("\n---\n")
        separator = "\n---\n"
    elif "\n### " in content:
        # Split by ###, but preserve the ### prefix
        parts = content.split("\n### ")
        sections = [parts[0]] + [f"### {p}" for p in parts[1:]]
        separator = "\n"
    else:
        # Cannot smart split, force split by lines
        return _chunk_by_lines(content, max_bytes, send_func)

    chunks = []
    current_chunk = []
    current_bytes = 0
    separator_bytes = get_bytes(separator)

    for section in sections:
        section_bytes = get_bytes(section) + separator_bytes

        # If a single section exceeds the limit, force truncate
        if section_bytes > max_bytes:
            # First send the accumulated content
            if current_chunk:
                chunks.append(separator.join(current_chunk))
                current_chunk = []
                current_bytes = 0

            # Force truncate this oversized section (by bytes)
            truncated = _truncate_to_bytes(section, max_bytes - 200)
            truncated += "\n\n...(content too long, truncated)"
            chunks.append(truncated)
            continue

        # Check if adding this section exceeds the limit
        if current_bytes + section_bytes > max_bytes:
            # Save current chunk, start new chunk
            if current_chunk:
                chunks.append(separator.join(current_chunk))
            current_chunk = [section]
            current_bytes = section_bytes
        else:
            current_chunk.append(section)
            current_bytes += section_bytes

    # Add the last chunk
    if current_chunk:
        chunks.append(separator.join(current_chunk))

    # Send in batches
    total_chunks = len(chunks)
    success_count = 0

    for i, chunk in enumerate(chunks):
        # Add page marker
        if total_chunks > 1:
            page_marker = f"\n\n({i+1}/{total_chunks})"
            chunk_with_marker = chunk + page_marker
        else:
            chunk_with_marker = chunk

        try:
            if send_func(chunk_with_marker):
                success_count += 1
        except Exception as e:
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Feishu batch {i+1}/{total_chunks} send error: {e}")

        # Interval between batches to avoid triggering rate limits
        if i < total_chunks - 1:
            time.sleep(1)

    return success_count == total_chunks

def _chunk_by_separators(content: str) -> tuple[list[str], str]:
    """
    Split message content into blocks using separator lines and other special characters

    Args:
        content: Full message content

    Returns:
        sections: List of split blocks
        separator: Separator between blocks, empty string means cannot split
    """
    # Smart split: prefer splitting by "---" separators (between stocks)
    # Then try splitting by heading levels
    if "\n---\n" in content:
        sections = content.split("\n---\n")
        separator = "\n---\n"
    elif "\n# " in content:
        # Split by # (compatible with h1 headings)
        parts = content.split("\n## ")
        sections = [parts[0]] + [f"## {p}" for p in parts[1:]]
        separator = "\n"
    elif "\n## " in content:
        # Split by ## (compatible with h2 headings)
        parts = content.split("\n## ")
        sections = [parts[0]] + [f"## {p}" for p in parts[1:]]
        separator = "\n"
    elif "\n### " in content:
        # Split by ###
        parts = content.split("\n### ")
        sections = [parts[0]] + [f"### {p}" for p in parts[1:]]
        separator = "\n"
    elif "\n**" in content:
        # Split by ** bold headings (compatible with AI not outputting standard Markdown headings)
        parts = content.split("\n**")
        sections = [parts[0]] + [f"**{p}" for p in parts[1:]]
        separator = "\n"
    else:
        return [content], ""
    return sections, separator

def _chunk_by_max_words(content: str, max_words: int, emoji_len: int = 2) -> list[str]:
    """
    Split message content by word count

    Args:
        content: Full message content
        max_words: Maximum words per message
        emoji_len: Length of each emoji, default 2

    Returns:
        List of split blocks
    """
    if _effective_len(content, emoji_len) <= max_words:
        return [content]
    if max_words < MIN_MAX_WORDS:
        raise ValueError(
            f"max_words={max_words} < {MIN_MAX_WORDS}, may cause infinite recursion."
        )

    sections = []
    suffix = TRUNCATION_SUFFIX
    effective_max_words = max_words - len(suffix)  # Reserve space for suffix to avoid boundary overflow
    if effective_max_words <= 0:
        effective_max_words = max_words
        suffix = ""

    while True:
        chunk, content = _slice_at_effective_len(content, effective_max_words, emoji_len)
        sections.append(chunk + suffix)
        effective_len = _effective_len(content, emoji_len)
        if effective_len <= effective_max_words:
            if effective_len > 0:
                sections.append(content)
            break
    return sections

def chunk_content_by_max_words(content: str, max_words: int, emoji_len: int = 2) -> list[str]:
    """
    Smart split message content by word count

    Args:
        content: Full message content
        max_words: Maximum words per message
        emoji_len: Length of each emoji, default 2

    Returns:
        List of split blocks
    """
    if max_words < MIN_MAX_WORDS:
        # Safety guard to avoid infinite recursion
        # Theoretically, max_words can decrease infinitely in each recursion, but practically unlikely
        # unless _chunk_by_separators always returns a separator and max_words initial value is too small.
        raise ValueError(f"max_words={max_words} < {MIN_MAX_WORDS}, may cause infinite recursion.")

    if _effective_len(content, emoji_len) <= max_words:
        return [content]

    sections, separator = _chunk_by_separators(content)
    if separator == "":
        # Cannot smart split, force split by word count
        return _chunk_by_max_words(content, max_words, emoji_len)

    chunks = []
    current_chunk = []
    current_word_len = 0
    separator_len = len(separator) if separator else 0
    effective_max_words = max_words - separator_len # Reserve separator length to avoid boundary overflow

    for section in sections:
        section = section + separator
        section_word_len = _effective_len(section, emoji_len)

        # If a single section exceeds the limit, force truncate
        if section_word_len > max_words:
            # First save the accumulated content
            if current_chunk:
                chunks.append("".join(current_chunk))
                current_chunk = []
                current_word_len = 0

            # Force truncate this oversized section
            section_chunks = chunk_content_by_max_words(
                section[:-separator_len], effective_max_words, emoji_len
                )
            section_chunks[-1] = section_chunks[-1] + separator
            chunks.extend(section_chunks)
            continue

        # Check if adding this section exceeds the limit
        if current_word_len + section_word_len > max_words:
            # Save current chunk, start new chunk
            if current_chunk:
                chunks.append("".join(current_chunk))
            current_chunk = [section]
            current_word_len = section_word_len
        else:
            current_chunk.append(section)
            current_word_len += section_word_len

    # Add the last chunk
    if current_chunk:
        chunks.append("".join(current_chunk))

    # Remove separator from the last chunk
    if (chunks and
        len(chunks[-1]) > separator_len and
        chunks[-1][-separator_len:] == separator
        ):
        chunks[-1] = chunks[-1][:-separator_len]
    return chunks
