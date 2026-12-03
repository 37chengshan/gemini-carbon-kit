"""Cross-platform path validator, byte-exact text codec (UTF-8/BOM/GBK/CRLF), and unified diff engine."""

from __future__ import annotations

import difflib
import os
import re
from dataclasses import dataclass
from pathlib import Path


WINDOWS_RESERVED_STEMS: frozenset[str] = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        "CONIN$",
        "CONOUT$",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
        "COM\u00b9",
        "COM\u00b2",
        "COM\u00b3",
        "LPT\u00b9",
        "LPT\u00b2",
        "LPT\u00b3",
    }
)

WINDOWS_DRIVE_RE = re.compile(r"^([A-Za-z]):(.*)$")
WINDOWS_BATCH_META_RE = re.compile(r'[&|<>^%!"\r\n]')
WINDOWS_83_SHORTNAME_RE = re.compile(r"~[0-9]+(?:\.|$)")
UNIFIED_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
WIN32_INVALID_SEGMENT_CHARS = frozenset(':*?"<>|')

FILE_ATTRIBUTE_REPARSE_POINT = 0x0400


def strip_win32_extended_prefix(path: Path) -> Path:
    """Strip Win32 extended-length path prefix on Windows so `is_relative_to` stays symmetric."""
    if os.name != "nt":
        return path
    raw = str(path)
    sep = chr(92)
    unc_prefix = sep + sep + "?" + sep + "UNC" + sep
    ext_prefix = sep + sep + "?" + sep
    if raw.startswith(unc_prefix):
        return Path(sep + sep + raw[len(unc_prefix) :])
    if raw.startswith(ext_prefix):
        return Path(raw[len(ext_prefix) :])
    return path


def is_reparse_or_symlink(path: Path) -> bool:
    """Detect POSIX symlinks as well as Windows NTFS Junctions / Mount Points."""
    try:
        if path.is_symlink():
            return True
        st = os.lstat(path)
    except OSError:
        return False
    if getattr(st, "st_reparse_tag", 0) != 0:
        return True
    if getattr(st, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT:
        return True
    return False


def validate_lexical_path(raw: str, root_dir: Path, error_cls: type[Exception]) -> str:
    """Reject network shares, device namespaces, ADS, drive-relative escapes, and reserved names before I/O."""
    if "\x00" in raw or any(ord(ch) < 32 for ch in raw):
        raise error_cls("Access denied: path contains control or NUL characters")

    bslash = chr(92)
    if raw.startswith("//") or (raw.startswith(bslash) and len(raw) > 1 and raw[1] in (bslash, "?")):
        raise error_cls(f"Access denied: network share and device namespace paths are forbidden: '{raw}'")

    m_drive = WINDOWS_DRIVE_RE.match(raw)
    segment_source = raw
    if m_drive:
        drive_letter, rest = m_drive.group(1), m_drive.group(2)
        if not rest.startswith(("/", bslash)):
            raise error_cls(f"Access denied: Windows drive-relative path '{raw}' is forbidden")
        root_drive = root_dir.drive.rstrip(":").upper()
        if os.name != "nt" or drive_letter.upper() != root_drive:
            raise error_cls(f"Access denied: path '{raw}' resolves outside workspace root")
        segment_source = rest.lstrip("/" + bslash)
    elif os.name == "nt" and raw.startswith(("/", bslash)):
        raise error_cls(f"Access denied: root-anchored path '{raw}' resolves outside workspace root")

    normalized = raw.replace(bslash, "/") if os.name != "nt" else raw

    if os.name != "nt" and normalized.startswith("/"):
        segment_source = normalized.lstrip("/")
    else:
        segment_source = segment_source.replace(bslash, "/")

    for seg in segment_source.split("/"):
        if not seg or seg in (".", ".."):
            continue
        if ":" in seg:
            raise error_cls(
                f"Access denied: NTFS Alternate Data Stream syntax ':' in '{seg}' is forbidden"
            )
        if any(ch in WIN32_INVALID_SEGMENT_CHARS for ch in seg):
            raise error_cls(f"Access denied: invalid Windows filename character in '{seg}'")
        if seg.endswith(".") or seg.endswith(" "):
            raise error_cls(
                f"Access denied: trailing dot or space in path segment '{seg}' is forbidden"
            )
        stem = seg.split(".", 1)[0].rstrip(" .").upper()
        if stem in WINDOWS_RESERVED_STEMS:
            raise error_cls(f"Access denied: Windows reserved device name '{seg}' is forbidden")
        if WINDOWS_83_SHORTNAME_RE.search(seg):
            raise error_cls(f"Access denied: Windows 8.3 short name '{seg}' is forbidden")

    return normalized


@dataclass(frozen=True)
class DecodedText:
    """Decoded text payload together with its detected byte encoding and line-ending style."""

    text: str
    encoding: str
    line_ending: str
    dominant_newline: str


def normalize_encoding_name(encoding: str | None) -> str | None:
    """Validate and canonicalize an optional user-specified encoding name."""
    if encoding is None:
        return None
    norm = encoding.strip().lower().replace("_", "-")
    if not norm or norm in ("auto", "preserve"):
        return None
    aliases = {
        "utf8": "utf-8",
        "utf-8": "utf-8",
        "utf-8-bom": "utf-8-sig",
        "utf8-bom": "utf-8-sig",
        "utf-8-sig": "utf-8-sig",
        "gbk": "gbk",
        "cp936": "gbk",
        "gb2312": "gb18030",
        "gb18030": "gb18030",
        "utf-16": "utf-16-le",
        "utf16": "utf-16-le",
        "utf-16-le": "utf-16-le",
        "utf-16-be": "utf-16-be",
        "latin1": "latin-1",
        "latin-1": "latin-1",
        "iso-8859-1": "latin-1",
    }
    if norm not in aliases:
        raise ValueError(
            f"Unsupported encoding '{encoding}'. Supported: auto, utf-8, utf-8-sig, gbk, gb18030, utf-16-le, utf-16-be, latin-1"
        )
    return aliases[norm]


def decode_text_bytes(
    raw: bytes,
    explicit_encoding: str | None = None,
    error_cls: type[Exception] = PermissionError,
) -> DecodedText:
    """Decode raw file bytes safely while detecting BOM, UTF-8/GBK/GB18030, and CRLF vs LF."""
    chosen = normalize_encoding_name(explicit_encoding)
    detected_enc: str
    decoded_raw: str

    if chosen is not None:
        if chosen == "utf-16-le":
            payload = raw[2:] if raw.startswith(b"\xff\xfe") else raw
            decoded_raw = payload.decode("utf-16-le")
            detected_enc = "utf-16-le"
        elif chosen == "utf-16-be":
            payload = raw[2:] if raw.startswith(b"\xfe\xff") else raw
            decoded_raw = payload.decode("utf-16-be")
            detected_enc = "utf-16-be"
        elif chosen == "gbk":
            if b"\x00" in raw:
                raise error_cls("Binary file detected (contains NUL bytes)")
            decoded_raw = raw.decode("gb18030")
            detected_enc = "gbk"
        else:
            if b"\x00" in raw:
                raise error_cls("Binary file detected (contains NUL bytes)")
            decoded_raw = raw.decode(chosen)
            detected_enc = chosen
    else:
        if raw.startswith(b"\xef\xbb\xbf"):
            if b"\x00" in raw[3:]:
                raise error_cls("Binary file detected (contains NUL bytes)")
            decoded_raw = raw.decode("utf-8-sig")
            detected_enc = "utf-8-sig"
        elif raw.startswith(b"\xff\xfe"):
            decoded_raw = raw[2:].decode("utf-16-le")
            detected_enc = "utf-16-le"
        elif raw.startswith(b"\xfe\xff"):
            decoded_raw = raw[2:].decode("utf-16-be")
            detected_enc = "utf-16-be"
        else:
            if b"\x00" in raw:
                raise error_cls("Binary file detected (contains NUL bytes); refusing text operation")
            try:
                decoded_raw = raw.decode("utf-8")
                detected_enc = "utf-8"
            except UnicodeDecodeError:
                try:
                    decoded_raw = raw.decode("gb18030")
                except UnicodeDecodeError as exc:
                    raise error_cls(
                        "Unable to decode file as UTF-8 or GBK/GB18030; specify an explicit encoding"
                    ) from exc
                try:
                    raw.decode("gbk")
                    detected_enc = "gbk"
                except UnicodeDecodeError:
                    detected_enc = "gb18030"

    crlf_count = decoded_raw.count("\r\n")
    lf_only_count = decoded_raw.count("\n") - crlf_count
    lone_cr_count = decoded_raw.count("\r") - crlf_count

    if crlf_count > 0 and lf_only_count == 0 and lone_cr_count == 0:
        line_ending = "crlf"
        dominant_newline = "\r\n"
    elif lf_only_count > 0 and crlf_count == 0 and lone_cr_count == 0:
        line_ending = "lf"
        dominant_newline = "\n"
    elif crlf_count == 0 and lf_only_count == 0 and lone_cr_count == 0:
        line_ending = "none"
        dominant_newline = "\n"
    else:
        line_ending = "mixed"
        dominant_newline = "\r\n" if crlf_count >= lf_only_count else "\n"

    normalized_text = decoded_raw.replace("\r\n", "\n").replace("\r", "\n")
    return DecodedText(
        text=normalized_text,
        encoding=detected_enc,
        line_ending=line_ending,
        dominant_newline=dominant_newline,
    )


def encode_text_bytes(normalized_lf_text: str, encoding: str, newline: str) -> bytes:
    """Encode LF-normalized text into exact target bytes with requested newline and BOM/codec."""
    if newline not in ("\n", "\r\n"):
        raise ValueError(f"Invalid newline sequence: {newline!r}")
    clean_lf = normalized_lf_text.replace("\r\n", "\n").replace("\r", "\n")
    rendered = clean_lf.replace("\n", "\r\n") if newline == "\r\n" else clean_lf

    norm_enc = normalize_encoding_name(encoding) or "utf-8"
    if norm_enc == "utf-8-sig":
        return b"\xef\xbb\xbf" + rendered.encode("utf-8")
    if norm_enc == "utf-16-le":
        return b"\xff\xfe" + rendered.encode("utf-16-le")
    if norm_enc == "utf-16-be":
        return b"\xfe\xff" + rendered.encode("utf-16-be")
    if norm_enc == "gbk":
        try:
            return rendered.encode("gbk")
        except UnicodeEncodeError:
            return rendered.encode("gb18030")
    return rendered.encode(norm_enc)


def replace_block_normalized(
    norm_text: str,
    old_text: str,
    new_text: str,
    count: int = 1,
) -> tuple[str, int]:
    """Replace old_text -> new_text after normalizing CRLF/LF on both sides."""
    norm_old = old_text.replace("\r\n", "\n").replace("\r", "\n")
    norm_new = new_text.replace("\r\n", "\n").replace("\r", "\n")
    if not norm_old:
        raise ValueError("old_text must not be empty")
    occurrences = norm_text.count(norm_old)
    if occurrences == 0:
        raise ValueError("old_text was not found in target file")
    if count == 1 and occurrences > 1:
        raise ValueError(
            f"old_text matched {occurrences} locations; provide more context or set count={occurrences}"
        )
    updated = norm_text.replace(norm_old, norm_new, count if count > 0 else -1)
    replaced = min(occurrences, count) if count > 0 else occurrences
    return updated, replaced


def apply_unified_diff(norm_text: str, unified_diff: str) -> tuple[str, int]:
    """Apply a standard unified diff (`@@ -l,s +l,s @@`) to LF-normalized text atomically."""
    norm_diff = unified_diff.replace("\r\n", "\n").replace("\r", "\n")
    diff_lines = norm_diff.split("\n")
    if diff_lines and diff_lines[-1] == "":
        diff_lines = diff_lines[:-1]

    had_trailing_nl = norm_text.endswith("\n")
    src_lines = norm_text.split("\n")
    if had_trailing_nl:
        src_lines = src_lines[:-1]
    elif norm_text == "":
        src_lines = []

    hunks: list[tuple[int, list[tuple[str, str]]]] = []
    idx = 0
    while idx < len(diff_lines):
        line = diff_lines[idx]
        if line.startswith(("diff --git ", "index ", "--- ", "+++ ")):
            idx += 1
            continue
        m = UNIFIED_HUNK_RE.match(line)
        if not m:
            idx += 1
            continue
        old_start = int(m.group(1))
        idx += 1
        ops: list[tuple[str, str]] = []
        while idx < len(diff_lines):
            hline = diff_lines[idx]
            if UNIFIED_HUNK_RE.match(hline) or hline.startswith(("diff --git ", "--- ")):
                break
            if hline.startswith(chr(92)):
                if hline.lower().startswith(chr(92) + " no newline"):
                    ops.append((chr(92), ""))
                idx += 1
                continue
            if hline == "":
                ops.append((" ", ""))
            elif hline[0] in (" ", "+", "-"):
                ops.append((hline[0], hline[1:]))
            else:
                raise ValueError(f"Malformed unified diff line: {hline!r}")
            idx += 1
        hunks.append((old_start, ops))

    if not hunks:
        raise ValueError("No valid unified diff hunks ('@@ -a,b +c,d @@') found in unified_diff")

    working = list(src_lines)
    offset = 0
    no_eof_nl = not had_trailing_nl and norm_text != ""

    for hunk_idx, (old_start, ops) in enumerate(hunks, start=1):
        expected_old = [val for tag, val in ops if tag in (" ", "-")]
        replacement_new = [val for tag, val in ops if tag in (" ", "+")]
        target_pos = max(old_start - 1 + offset, 0)

        match_pos: int | None = None
        if not expected_old:
            match_pos = min(target_pos, len(working))
        elif working[target_pos : target_pos + len(expected_old)] == expected_old:
            match_pos = target_pos
        else:
            candidates: list[int] = []
            lo = max(0, target_pos - 40)
            hi = min(len(working) - len(expected_old), target_pos + 40)
            for pos in range(lo, hi + 1):
                if working[pos : pos + len(expected_old)] == expected_old:
                    candidates.append(pos)
            if len(candidates) == 1:
                match_pos = candidates[0]
            elif len(candidates) == 0:
                match_pos = None
            else:
                raise ValueError(
                    f"Hunk #{hunk_idx} context is ambiguous ({len(candidates)} nearby matches)"
                )

        if match_pos is None:
            raise ValueError(f"Hunk #{hunk_idx} failed to match file content near line {old_start}")

        touches_eof = (match_pos + len(expected_old)) == len(working)
        working[match_pos : match_pos + len(expected_old)] = replacement_new
        offset += len(replacement_new) - len(expected_old)

        if touches_eof:
            if any(tag == chr(92) for tag, _ in ops):
                no_eof_nl = True
            elif replacement_new:
                no_eof_nl = False

    if not working:
        return "", len(hunks)
    result_text = "\n".join(working) + ("" if no_eof_nl else "\n")
    return result_text, len(hunks)


def render_unified_diff_preview(original_lf: str, updated_lf: str, rel_posix: str, limit: int = 4000) -> str:
    return "".join(
        difflib.unified_diff(
            original_lf.splitlines(keepends=True),
            updated_lf.splitlines(keepends=True),
            fromfile=f"a/{rel_posix}",
            tofile=f"b/{rel_posix}",
            n=3,
        )
    )[:limit]
