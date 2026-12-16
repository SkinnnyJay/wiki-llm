"""Encodings, text formats and message fragments shared across the library."""

from __future__ import annotations

from typing import Final

UTF8: Final = "utf-8"
DECODE_REPLACE: Final = "replace"
UTC_SECONDS_FORMAT: Final = "%Y-%m-%dT%H:%M:%SZ"
UTC_OFFSET_SUFFIX: Final = "+00:00"
LOWERCASE_WORD_PATTERN: Final = "[a-z]+"
TRUE_TEXT: Final = "true"
FALSE_TEXT: Final = "false"
UNKNOWN: Final = "unknown"
TITLE_FRONTMATTER_PREFIX: Final = "---\ntitle: "
MISSING_FILE_ERROR_PREFIX: Final = "error: missing "
TASK_MESSAGE_PREFIX: Final = "task "
JSON_ROOT_ERROR: Final = "JSON root must be an object"
DEFAULT_PERSONA_NAME: Final = "Gennie"
HTTPS_SCHEME: Final = "https"
HTTPS_PREFIX: Final = "https://"
PREVIOUS_COMMIT: Final = "HEAD~1"
WIN32_PLATFORM: Final = "win32"
LOOPBACK_HOST: Final = "127.0.0.1"
MAIN_MODULE: Final = "__main__"
WROTE_PREFIX: Final = "Wrote "
