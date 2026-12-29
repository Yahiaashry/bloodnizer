#!/usr/bin/env python3
"""Bloodnizer Phase 5 Pre-Flight Static Auditor for Blood v0.0.26+ (.blood) files.

Zero external dependencies (Python 3.9+ stdlib only).
Catches the top LLM syntax hallucinations and deprecated constructs BEFORE invoking
`blood check` (and serves as a fast safety net when `blood` is not installed locally).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

SKIP_DIRS = {".git", ".blood", "target", "build", "dist", "node_modules"}
MANIFEST_NAMES = {"package.blood", "workspace.blood"}


@dataclass
class Finding:
    file: str
    line: int
    severity: str  # "error" or "warning"
    code: str
    message: str
    fix: str


def strip_strings_and_comments(source: str) -> tuple[list[str], list[tuple[int, str]]]:
    """Return code-only lines (strings/comments blanked, preserving line count)
    and any raw syntax errors detected during lexical scanning (e.g. /* */)."""
    lex_errors: list[tuple[int, str]] = []
    out: list[str] = []
    i = 0
    n = len(source)
    line = 1

    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""

        # Line comment //
        if ch == "/" and nxt == "/":
            while i < n and source[i] != "\n":
                i += 1
            continue

        # Forbidden block comment /* ... */
        if ch == "/" and nxt == "*":
            lex_errors.append((line, "block_comment"))
            i += 2
            while i < n:
                if source[i] == "\n":
                    out.append("\n")
                    line += 1
                    i += 1
                elif source[i] == "*" and i + 1 < n and source[i + 1] == "/":
                    i += 2
                    break
                else:
                    i += 1
            continue

        # Triple-quoted block string """..."""
        if ch == '"' and source[i : i + 3] == '"""':
            out.append('""')
            i += 3
            while i < n:
                if source[i : i + 3] == '"""':
                    i += 3
                    break
                if source[i] == "\n":
                    out.append("\n")
                    line += 1
                i += 1
            continue

        # Raw string r"..." or r#"..."#
        if ch == "r" and nxt in ('"', "#"):
            j = i + 1
            hashes = 0
            while j < n and source[j] == "#":
                hashes += 1
                j += 1
            if j < n and source[j] == '"':
                out.append('""')
                i = j + 1
                closer = '"' + ("#" * hashes)
                while i < n:
                    if source[i : i + len(closer)] == closer:
                        i += len(closer)
                        break
                    if source[i] == "\n":
                        out.append("\n")
                        line += 1
                    i += 1
                continue

        # Byte string b"..." or regular string "..."
        if ch == '"' or (ch == "b" and nxt == '"'):
            if ch == "b":
                i += 1
            out.append('""')
            i += 1
            while i < n:
                if source[i] == "\\":
                    i += 2
                    continue
                if source[i] == '"':
                    i += 1
                    break
                if source[i] == "\n":
                    out.append("\n")
                    line += 1
                i += 1
            continue

        # Char literal 'x' or '\n'
        if ch == "'":
            out.append("''")
            i += 1
            while i < n:
                if source[i] == "\\":
                    i += 2
                    continue
                if source[i] == "'":
                    i += 1
                    break
                if source[i] == "\n":
                    out.append("\n")
                    line += 1
                    break
                i += 1
            continue

        if ch == "\n":
            line += 1
        out.append(ch)
        i += 1

    return "".join(out).splitlines(), lex_errors


# Regex checks applied to code-only lines
LINE_RULES: list[tuple[str, str, re.Pattern[str], str, str]] = [
    (
        "error",
        "let_mut",
        re.compile(r"\blet\s+mut\b"),
        "`let mut` is rejected (`Code.OldSyntax`); `let` bindings are mutable by default in Blood",
        "Write `let x = ...` (reserve `mut` for function parameters and call sites)",
    ),
    (
        "error",
        "if_let",
        re.compile(r"\bif\s+let\b"),
        "`if let` is Rust syntax; Blood uses `is` patterns or `let ... else`",
        "Write `if x is .Some(v) { ... }` or `let .Some(v) = x else { return }`",
    ),
    (
        "error",
        "double_colon",
        re.compile(r"::"),
        "Blood uses `.` for module/type paths, not `::`",
        "Replace `::` with `.` (e.g. `std.u64.MAX`, `Option.Some(x)`)",
    ),
    (
        "error",
        "as_cast",
        re.compile(r"\bas\s+(?:u8|u16|u32|u64|i8|i16|i32|i64|f16|f32|f64|bool|usize|isize|str)\b"),
        "`as` casts do not exist in Blood (`Code.OldSyntax`)",
        "Use conversion methods like `.to_u64()`, `.to_i64()`, `.to_f64()`, `.to_u8()`",
    ),
    (
        "error",
        "usize_isize",
        re.compile(r"\b(?:usize|isize)\b"),
        "Blood has no `usize` or `isize` type",
        "Use `u64` for indices/lengths and `i64` for signed integers",
    ),
    (
        "error",
        "derive_clone",
        re.compile(r"@derive\([^)]*\b(?:std\.)?Clone\b"),
        "`@derive(Clone)` is refused (`derive_attr`); `.clone()` is built-in and structural",
        "Remove `Clone` from `@derive(...)`",
    ),
    (
        "error",
        "copy_struct_enum",
        re.compile(r"\bcopy\s+(?:struct|enum)\b"),
        "`copy struct`/`copy enum` is obsolete syntax",
        "Use `@derive(Copy)` above `struct` or `enum`",
    ),
    (
        "error",
        "import_or_use",
        re.compile(r"^\s*(?:import|use)\s+\w+"),
        "Blood has no `import` or `use` statements",
        "Declare `namespace pkg.mod` and reference symbols by qualified path (or `@prelude`)",
    ),
    (
        "error",
        "rust_macro",
        re.compile(r"\b(?:println|eprintln|format|vec|panic|assert_eq|assert_ne)!"),
        "Rust-style `!` macros do not exist in Blood",
        "Use `std.sys.Stdio.write_out`, `dbg(x)`, `\"$x\"`, `[]`, and `assert a == b`",
    ),
    (
        "error",
        "recur_keyword",
        re.compile(r"\brecur\s*\("),
        "`recur(...)` is retired syntax",
        "Use `continue(...)` inside a stateful `loop (...)`",
    ),
    (
        "error",
        "region_block",
        re.compile(r"\bregion\s*\{"),
        "`region { ... }` is retired syntax",
        "Use `provide { std.mem.Arena } { ... }`",
    ),
    (
        "error",
        "old_option_record_ctor",
        re.compile(r"\b(?:Option\.Some|Result\.Ok|Result\.Err)\s*\{\s*(?:value|error)\s*:"),
        "Verbose record constructor for `Option`/`Result`",
        "Use `.Some(x)`, `.None`, `.Ok(x)`, `.Err(e)`",
    ),
    (
        "error",
        "bare_option_result_expr",
        re.compile(r"(?:(?<!\.)(?:\breturn\s+|=\s*))(?:Some|Ok|Err)\s*\(|(?:(?<!\.)(?:\breturn\s+|=\s*))None\b"),
        "Bare `Some`/`None`/`Ok`/`Err` in expressions fails with `unbound_name`",
        "Prefix with `.` (`.Some(x)`, `.None`, `.Ok(x)`, `.Err(e)`) or `Option.Some(x)`",
    ),
    (
        "error",
        "empty_map_colon",
        re.compile(r"\[:\]"),
        "`[:]` is refused in Blood",
        "Use `Map.new()` or `[]`",
    ),
    (
        "error",
        "string_type",
        re.compile(r"(?::|->|<|,)\s*String\b"),
        "Blood uses `str` (owned 24B SSO UTF-8) and `view str`, not `String`",
        "Replace `String` with `str` (or `view str` for borrowed slices)",
    ),
    (
        "error",
        "str_plus_concat",
        re.compile(r'""\s*\+|\+\s*""'),
        "Blood does not allow `+` concatenation on `str`",
        "Use interpolation (`\"$a$b\"`), `s.push(t)`, or `std.bytes.Bytes`",
    ),
    (
        "error",
        "typed_for_binder",
        re.compile(r"\bfor\s+\w+\s*:\s*[\w.<>]+\s+in\b"),
        "Do not write type annotations on `for` loop binders",
        "Write `for x in xs` or `for i in 0..n`",
    ),
    (
        "error",
        "needs_fails_before_arrow",
        re.compile(r"\bfn\b[^\n{]*\b(?:needs|fails)\s*\{[^\n{]*->"),
        "`needs { ... }` and `fails { ... }` must appear AFTER `-> ReturnType`",
        "Reorder to `fn f(...) -> ReturnType needs { ... } fails { ... }`",
    ),
    (
        "warning",
        "match_try",
        re.compile(r"\bmatch\s*\(\s*try\b"),
        "Prefer `?`, `f() catch { ... }`, or `f() ?? default` over `match (try f())`",
        "Handle failures directly with `catch` or propagate with `?`",
    ),
    (
        "warning",
        "ffi_print_exit",
        re.compile(r"\bstd\.os\.(?:print|eprint|exit)\b"),
        "`std.os.print`/`exit` requires `std.os.Libc` (FFI); prefer capability-safe `std.sys.Stdio` and `pub fn main() -> u8`",
        "Use `std.sys.Stdio.write_out(s)?` / `eprintln(s)` and return `u8` exit codes from `main()`",
    ),
    (
        "warning",
        "rust_pipe_closure",
        re.compile(r"(?:^|[\s(,=])\|[a-zA-Z_][\w,\s:]*\|\s*[^|]"),
        "Legacy pipe closure `|x|` detected",
        "Prefer canonical brace closure `{ x => ... }`",
    ),
    (
        "warning",
        "trailing_semicolon",
        re.compile(r";\s*$"),
        "Trailing `;` is non-idiomatic in Blood (omit `;` except on bodiless service/trait ops)",
        "Remove trailing `;`",
    ),
    (
        "warning",
        "len_field",
        re.compile(r"\.len\b(?!\s*\()"),
        "Prefer `.len()` method over `.len` field (valid only on `std.sys.Stat`)",
        "Use `.len()` on `str`, `Vec`, `Map`, and slices",
    ),
    (
        "warning",
        "vec_new_turbofish",
        re.compile(r"\bVec\.new<"),
        "Redundant `Vec.new<T>()` when type is inferred",
        "Prefer `[]` (or `let v: Vec<T> = []`)",
    ),
]


def audit_file(path: Path, root: Path) -> list[Finding]:
    findings: list[Finding] = []
    rel = path.relative_to(root).as_posix() if path.is_relative_to(root) else path.as_posix()
    text = path.read_text(encoding="utf-8", errors="replace")
    code_lines, lex_errors = strip_strings_and_comments(text)

    for line_no, code in lex_errors:
        if code == "block_comment":
            findings.append(
                Finding(
                    file=rel,
                    line=line_no,
                    severity="error",
                    code="block_comment",
                    message="Blood refuses `/* ... */` block comments (`syntax_error`)",
                    fix="Replace with `//` line comments or `///` doc comments",
                )
            )

    is_manifest = path.name in MANIFEST_NAMES
    has_namespace = False
    in_service_or_trait = False
    brace_depth = 0
    service_depth = -1

    for idx, line in enumerate(code_lines, start=1):
        stripped = line.strip()
        if stripped.startswith("namespace "):
            has_namespace = True

        # Track whether we're inside a `service` or `trait` block (where bodiless op `;` is legal)
        if re.search(r"\b(?:service|trait)\s+\w+", stripped) and "{" in stripped:
            in_service_or_trait = True
            service_depth = brace_depth + stripped.count("{") - stripped.count("}")
        brace_depth += stripped.count("{") - stripped.count("}")
        if in_service_or_trait and brace_depth < service_depth:
            in_service_or_trait = False
            service_depth = -1

        for severity, code, pattern, message, fix in LINE_RULES:
            if code == "trailing_semicolon" and in_service_or_trait:
                continue
            if code == "trailing_semicolon" and stripped.startswith("fn ") and "{" not in stripped:
                continue
            if pattern.search(line):
                findings.append(
                    Finding(
                        file=rel,
                        line=idx,
                        severity=severity,
                        code=code,
                        message=message,
                        fix=fix,
                    )
                )

    if not is_manifest and not has_namespace:
        findings.append(
            Finding(
                file=rel,
                line=1,
                severity="warning",
                code="missing_namespace",
                message="Source `.blood` file has no `namespace` declaration",
                fix="Add `namespace <pkg>.<module>` at the top of the file",
            )
        )

    return findings


def collect_blood_files(target: Path) -> list[Path]:
    if target.is_file():
        return [target]
    files: list[Path] = []
    for root, dirs, filenames in os.walk(target):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for fname in sorted(filenames):
            if fname.endswith(".blood"):
                files.append(Path(root) / fname)
    return files


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Static pre-flight auditor for Blood v0.0.26+ `.blood` files."
    )
    parser.add_argument("path", help="`.blood` file or project directory to audit")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as failures")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args()

    target = Path(args.path)
    if not target.exists():
        print(f"error: path does not exist: {target}", file=sys.stderr)
        return 2

    root = target.parent if target.is_file() else target
    files = collect_blood_files(target)
    if not files:
        print(f"error: no .blood files found under {target}", file=sys.stderr)
        return 2

    all_findings: list[Finding] = []
    for f in files:
        all_findings.extend(audit_file(f, root))

    errors = [f for f in all_findings if f.severity == "error"]
    warnings = [f for f in all_findings if f.severity == "warning"]
    ok = len(errors) == 0 and (not args.strict or len(warnings) == 0)

    if args.json:
        print(
            json.dumps(
                {
                    "ok": ok,
                    "files_checked": len(files),
                    "errors": len(errors),
                    "warnings": len(warnings),
                    "findings": [asdict(f) for f in all_findings],
                },
                indent=2,
            )
        )
    else:
        for f in all_findings:
            print(f"[{f.severity.upper()}] {f.file}:{f.line} ({f.code}): {f.message}")
            print(f"  fix: {f.fix}")
        status = "PASS" if ok else "FAIL"
        print(
            f"\nBloodnizer audit {status}: {len(files)} file(s), "
            f"{len(errors)} error(s), {len(warnings)} warning(s)."
        )

    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
