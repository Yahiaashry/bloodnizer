#!/usr/bin/env python3
"""Bloodnizer Phase 1 Scanner — Codebase Inventory, Effect Detection & Porting Plan.

Zero external dependencies (Python 3.9+ stdlib only).
Supports TypeScript, JavaScript, Python, Rust, Go, Ruby, Java, C, C++, PHP,
C#, Kotlin, and Swift (plus Zig, Lua, Shell).

Scans a single file or repository and emits:
  - Language breakdown, source vs. test file counts, & line counts
  - Leaf-first topological porting waves
  - Detected side-effect boundaries -> Blood `needs { ... }` & test layers
  - Third-party libraries (from imports + manifests) -> Blood `std` / `pkg/` equivalents
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".blood",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    "node_modules",
    "dist",
    "build",
    "target",
    "out",
    "vendor",
    ".next",
    ".nuxt",
    ".idea",
    ".vscode",
    "coverage",
    ".gradle",
    "bin",
    "obj",
}

EXT_TO_LANG: dict[str, str] = {
    ".py": "Python",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".rs": "Rust",
    ".go": "Go",
    ".c": "C",
    ".h": "C/C++ Header",
    ".cc": "C++",
    ".cpp": "C++",
    ".cxx": "C++",
    ".hpp": "C++",
    ".java": "Java",
    ".cs": "C#",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".swift": "Swift",
    ".rb": "Ruby",
    ".php": "PHP",
    ".zig": "Zig",
    ".lua": "Lua",
    ".sh": "Shell",
    ".blood": "Blood",
}

TEST_FILE_RE = re.compile(
    r"(?:^|/)(?:test_[^/]+|[^/]+_(?:test|tests|spec)\.[^/]+|[^/]+\.(?:test|spec)\.[^/]+|"
    r"[^/]+(?:Test|Tests|Spec)\.(?:java|kt|cs|swift|php))$",
    re.IGNORECASE,
)

# Effect heuristics: (name, blood_service, test_layer, pattern)
EFFECT_RULES: list[tuple[str, str, str, re.Pattern[str]]] = [
    (
        "Fs",
        "std.sys.Fs",
        "std.sys.MemFs",
        re.compile(
            r"\b(open\(|os\.path|pathlib|Path\(|shutil|fs\.read|fs\.write|readFile|writeFile|"
            r"std::fs|os\.Open|os\.ReadFile|os\.WriteFile|fopen|ifstream|ofstream|"
            r"File\.ReadAllText|File\.WriteAllText|Files\.readString|File\.read|File\.write|"
            r"file_get_contents|file_put_contents|FileManager\.default)\b"
        ),
    ),
    (
        "Env",
        "std.sys.Env",
        "std.sys.Env.Test",
        re.compile(
            r"\b(?:os\.environ|os\.getenv|process\.env|process\.argv|sys\.argv|std::env|"
            r"os\.Getenv|os\.Args|getenv\(|Environment\.GetEnvironmentVariable|System\.getenv|"
            r"ENV\[|ProcessInfo\.processInfo\.environment)|\$_ENV\b"
        ),
    ),
    (
        "Clock",
        "std.sys.Clock",
        "std.sys.Clock.Test",
        re.compile(
            r"\b(?:datetime\.|time\.time|time\.monotonic|time\.sleep|Date\.now|performance\.now|"
            r"SystemTime|Instant::now|Instant\.now|time\.Now\(|Time\.now|clock_gettime|"
            r"DateTime\.UtcNow|DateTimeImmutable|Date\(\))"
        ),
    ),
    (
        "Stdio",
        "std.sys.Stdio",
        "std.sys.Stdio.Capture",
        re.compile(
            r"\b(print\(|println\(|sys\.stdout|sys\.stderr|sys\.stdin|console\.log|console\.error|"
            r"println!|eprintln!|fmt\.Print|printf\(|std::cout|Console\.WriteLine|"
            r"System\.out\.print|puts\s|echo\s)\b"
        ),
    ),
    (
        "Net",
        "std.sys.Net / http",
        "std.sim.NetEnv / http.Call.Loopback",
        re.compile(
            r"\b(socket\.|urllib|requests\.|httpx\.|aiohttp|fetch\(|http\.createServer|"
            r"axios|reqwest|hyper::|net/http|net\.Dial|TcpStream|HttpClient|Net::HTTP|"
            r"curl_exec|URLSession|OkHttpClient)\b"
        ),
    ),
    (
        "Process",
        "std.sys.Process",
        "std.sys.Process.Test",
        re.compile(
            r"\b(subprocess\.|child_process|std::process::Command|exec\.Command|os\.system|"
            r"popen\(|ProcessBuilder|Process\.Start|Open3\.|shell_exec|proc_open)\b"
        ),
    ),
    (
        "Random",
        "std.sys.Random",
        "std.rand (seeded)",
        re.compile(
            r"\b(random\.|secrets\.|Math\.random|crypto\.randomBytes|rand::|math/rand|"
            r"SecureRandom|Random\.Shared|random_bytes|Int\.random)\b"
        ),
    ),
    (
        "Tasks",
        "std.tasks.Tasks",
        "std.tasks.Tasks.Deterministic",
        re.compile(
            r"\b(asyncio|threading\.|multiprocessing|Promise\.all|tokio::|std::thread|"
            r"go\s+\w+\(|sync\.WaitGroup|async\s+def|async\s+fn|async\s+function|"
            r"suspend\s+fun|CompletableFuture|Task\.WhenAll|TaskGroup|Thread\.new)\b"
        ),
    ),
]

# External package/module name -> (blood_equiv, note)
PKG_MAPPINGS: dict[str, tuple[str, str]] = {
    "json": ("std.json", "Built-in (@derive(std.Json), std.json.Cursor)"),
    "serde_json": ("std.json", "Built-in (@derive(std.Json))"),
    "jackson": ("std.json", "Built-in (@derive(std.Json))"),
    "gson": ("std.json", "Built-in (@derive(std.Json))"),
    "newtonsoft.json": ("std.json", "Built-in (@derive(std.Json))"),
    "kotlinx-serialization": ("std.json", "Built-in (@derive(std.Json))"),
    "csv": ("pkg: csv", "blood pkg add csv"),
    "toml": ("pkg: toml", "blood pkg add toml"),
    "tomllib": ("pkg: toml", "blood pkg add toml"),
    "yaml": ("pkg: yaml", "blood pkg add yaml (early)"),
    "pyyaml": ("pkg: yaml", "blood pkg add yaml (early)"),
    "js-yaml": ("pkg: yaml", "blood pkg add yaml (early)"),
    "xml": ("pkg: xml", "blood pkg add xml"),
    "nokogiri": ("pkg: xml / html", "blood pkg add xml html"),
    "re": ("pkg: regex", "blood pkg add regex"),
    "regex": ("pkg: regex", "blood pkg add regex"),
    "requests": ("pkg: http", "blood pkg add http (add http.tls for HTTPS; unaudited)"),
    "httpx": ("pkg: http", "blood pkg add http"),
    "axios": ("pkg: http", "blood pkg add http"),
    "express": ("pkg: http", "blood pkg add http (@derive(http.Api))"),
    "hono": ("pkg: http", "blood pkg add http (@derive(http.Api))"),
    "fastapi": ("pkg: http", "blood pkg add http (@derive(http.Api))"),
    "flask": ("pkg: http", "blood pkg add http"),
    "reqwest": ("pkg: http", "blood pkg add http"),
    "axum": ("pkg: http", "blood pkg add http (@derive(http.Api))"),
    "sinatra": ("pkg: http", "blood pkg add http (@derive(http.Api))"),
    "faraday": ("pkg: http", "blood pkg add http"),
    "httparty": ("pkg: http", "blood pkg add http"),
    "guzzle": ("pkg: http", "blood pkg add http"),
    "guzzlehttp": ("pkg: http", "blood pkg add http"),
    "okhttp": ("pkg: http", "blood pkg add http"),
    "ktor": ("pkg: http", "blood pkg add http (@derive(http.Api))"),
    "alamofire": ("pkg: http", "blood pkg add http"),
    "vapor": ("pkg: http", "blood pkg add http (@derive(http.Api))"),
    "sqlite3": ("pkg: sql + sql.sqlite (or bsqlite)", "blood pkg add sql sql.sqlite"),
    "better-sqlite3": ("pkg: sql + sql.sqlite (or bsqlite)", "blood pkg add sql sql.sqlite"),
    "rusqlite": ("pkg: sql + sql.sqlite (or bsqlite)", "blood pkg add sql sql.sqlite"),
    "psycopg": ("pkg: sql + sql.pg (or pg)", "blood pkg add sql sql.pg"),
    "psycopg2": ("pkg: sql + sql.pg (or pg)", "blood pkg add sql sql.pg"),
    "pg": ("pkg: sql + sql.pg (or pg)", "blood pkg add sql sql.pg"),
    "npgsql": ("pkg: sql + sql.pg (or pg)", "blood pkg add sql sql.pg"),
    "pdo": ("pkg: sql (sql.sqlite / sql.pg)", "blood pkg add sql"),
    "redis": ("pkg: redis", "blood pkg add redis (early)"),
    "ioredis": ("pkg: redis", "blood pkg add redis (early)"),
    "predis": ("pkg: redis", "blood pkg add redis (early)"),
    "argparse": ("std: cli.Command", "Built-in @derive(cli.Command)"),
    "click": ("std: cli.Command", "Built-in @derive(cli.Command)"),
    "typer": ("std: cli.Command", "Built-in @derive(cli.Command)"),
    "clap": ("std: cli.Command", "Built-in @derive(cli.Command)"),
    "commander": ("std: cli.Command", "Built-in @derive(cli.Command)"),
    "swift-argument-parser": ("std: cli.Command", "Built-in @derive(cli.Command)"),
    "logging": ("std.Log + pkg: log", "blood pkg add log"),
    "monolog": ("std.Log + pkg: log", "blood pkg add log"),
    "serilog": ("std.Log + pkg: log", "blood pkg add log"),
    "slf4j": ("std.Log + pkg: log", "blood pkg add log"),
    "tracing": ("pkg: otel / log", "blood pkg add otel log"),
    "gzip": ("std.compress.gzip", "Built-in std.compress"),
    "zlib": ("std.compress.deflate", "Built-in std.compress"),
    "zstandard": ("std.compress.zstd", "Built-in std.compress"),
    "zipfile": ("pkg: zip", "blood pkg add zip"),
    "tarfile": ("pkg: tar", "blood pkg add tar"),
    "decimal": ("pkg: decimal", "blood pkg add decimal (early)"),
    "fractions": ("pkg: rational", "blood pkg add rational (early)"),
    "urllib": ("std.url + pkg: http", "URL parsing in std.url; HTTP in pkg http"),
    "base64": ("std.enc.base64_str", "Built-in std.enc"),
    "hashlib": ("std.hash / std.crypto", "WARNING: Blood crypto/BLAKE3 is unaudited — not for production"),
    "cryptography": ("pkg: crypto / tls", "WARNING: Blood crypto/TLS is unaudited — not for production"),
    "jsonwebtoken": ("pkg: jwt", "WARNING: Blood jwt/crypto is unaudited — not for production"),
    "jwt": ("pkg: jwt", "WARNING: Blood jwt/crypto is unaudited — not for production"),
    "pyjwt": ("pkg: jwt", "WARNING: Blood jwt/crypto is unaudited — not for production"),
    "markdown": ("pkg: md", "blood pkg add md"),
    "marked": ("pkg: md", "blood pkg add md"),
    "dotenv": ("pkg: config", "blood pkg add config"),
    "python-dotenv": ("pkg: config", "blood pkg add config"),
    "pydantic": ("@derive(std.Json) + where refinements", "Built-in struct derives & refinements"),
    "zod": ("@derive(std.Json) + where refinements", "Built-in struct derives & refinements"),
    "pytest": ("Blood `test \"...\"` + `provide { ... }`", "Native built-in test runner"),
    "unittest": ("Blood `test \"...\"` + `provide { ... }`", "Native built-in test runner"),
    "vitest": ("Blood `test \"...\"` + `provide { ... }`", "Native built-in test runner"),
    "jest": ("Blood `test \"...\"` + `provide { ... }`", "Native built-in test runner"),
    "rspec": ("Blood `test \"...\"` + `provide { ... }`", "Native built-in test runner"),
    "minitest": ("Blood `test \"...\"` + `provide { ... }`", "Native built-in test runner"),
    "phpunit": ("Blood `test \"...\"` + `provide { ... }`", "Native built-in test runner"),
    "junit": ("Blood `test \"...\"` + `provide { ... }`", "Native built-in test runner"),
    "xunit": ("Blood `test \"...\"` + `provide { ... }`", "Native built-in test runner"),
    "xctest": ("Blood `test \"...\"` + `provide { ... }`", "Native built-in test runner"),
    "grpc": ("pkg: grpc", "blood pkg add grpc"),
    "protobuf": ("pkg: proto", "blood pkg add proto"),
    "semver": ("pkg: semver", "blood pkg add semver (early)"),
}

PY_IMPORT_RE = re.compile(r"^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w.,\s]+))", re.MULTILINE)
JS_IMPORT_RE = re.compile(
    r"""(?:import\s+.*?\s+from\s+|require\s*\(\s*)['"]([^'"]+)['"]""", re.MULTILINE
)
RS_MOD_RE = re.compile(r"^\s*(?:pub\s+)?(?:mod|use)\s+([\w:]+)", re.MULTILINE)
GO_IMPORT_RE = re.compile(r'^\s*(?:\w+\s+)?"([^"]+)"', re.MULTILINE)
C_INCLUDE_RE = re.compile(r'^\s*#include\s+[<"]([^>"]+)[>"]', re.MULTILINE)
JAVA_KT_IMPORT_RE = re.compile(r"^\s*import\s+(?:static\s+)?([\w.]+)", re.MULTILINE)
CS_USING_RE = re.compile(r"^\s*using\s+(?:static\s+)?([\w.]+)\s*;", re.MULTILINE)
RB_REQUIRE_RE = re.compile(r"""^\s*require(?:_relative)?\s*\(?\s*['"]([^'"]+)['"]""", re.MULTILINE)
PHP_USE_RE = re.compile(
    r"""^\s*(?:use\s+([\w\\]+)|(?:require|include)(?:_once)?\s*\(?\s*['"]([^'"]+)['"])""",
    re.MULTILINE,
)
SWIFT_IMPORT_RE = re.compile(r"^\s*import\s+(?:struct\s+|class\s+|func\s+|enum\s+)?([\w.]+)", re.MULTILINE)


def collect_files(target: Path) -> list[Path]:
    if target.is_file():
        return [target]
    files: list[Path] = []
    for root, dirs, filenames in os.walk(target):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
        for fname in sorted(filenames):
            p = Path(root) / fname
            if p.suffix.lower() in EXT_TO_LANG:
                files.append(p)
    return files


def scan_manifests(root: Path) -> list[str]:
    """Extract dependency tokens from project manifests across supported ecosystems."""
    deps: list[str] = []

    pkg_json = root / "package.json"
    if pkg_json.is_file():
        try:
            data = json.loads(pkg_json.read_text(encoding="utf-8", errors="replace"))
            for section in ("dependencies", "devDependencies", "peerDependencies"):
                if isinstance(data.get(section), dict):
                    deps.extend(k.lower() for k in data[section].keys())
        except (OSError, ValueError):
            pass

    req_txt = root / "requirements.txt"
    if req_txt.is_file():
        for line in req_txt.read_text(encoding="utf-8", errors="replace").splitlines():
            clean = line.split("#", 1)[0].strip()
            if clean and not clean.startswith("-"):
                name = re.split(r"[=<>!~\[;\s]", clean, maxsplit=1)[0].lower()
                if name:
                    deps.append(name)

    cargo_toml = root / "Cargo.toml"
    if cargo_toml.is_file():
        in_deps = False
        for line in cargo_toml.read_text(encoding="utf-8", errors="replace").splitlines():
            stripped = line.strip()
            if stripped.startswith("["):
                in_deps = "dependencies" in stripped.lower()
                continue
            if in_deps and "=" in stripped and not stripped.startswith("#"):
                name = stripped.split("=", 1)[0].strip().strip('"').lower()
                if name:
                    deps.append(name)

    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        text = pyproject.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r'["\']([a-zA-Z0-9_-]+)\s*(?:[=<>!~]|["\'])', text):
            deps.append(m.group(1).lower())

    go_mod = root / "go.mod"
    if go_mod.is_file():
        for m in re.finditer(r"^\s*([\w.-]+/[\w./-]+)\s+v", go_mod.read_text(encoding="utf-8", errors="replace"), re.MULTILINE):
            deps.append(m.group(1).split("/")[-1].lower())

    gemfile = root / "Gemfile"
    if gemfile.is_file():
        for m in re.finditer(r"""^\s*gem\s+['"]([^'"]+)['"]""", gemfile.read_text(encoding="utf-8", errors="replace"), re.MULTILINE):
            deps.append(m.group(1).lower())

    composer = root / "composer.json"
    if composer.is_file():
        try:
            data = json.loads(composer.read_text(encoding="utf-8", errors="replace"))
            for section in ("require", "require-dev"):
                if isinstance(data.get(section), dict):
                    for k in data[section].keys():
                        deps.append(k.split("/")[-1].lower())
        except (OSError, ValueError):
            pass

    for gradle_name in ("build.gradle", "build.gradle.kts", "pom.xml"):
        gp = root / gradle_name
        if gp.is_file():
            text = gp.read_text(encoding="utf-8", errors="replace").lower()
            for token in PKG_MAPPINGS:
                if token in text:
                    deps.append(token)

    for csproj in root.glob("*.csproj"):
        for m in re.finditer(r'Include="([^"]+)"', csproj.read_text(encoding="utf-8", errors="replace")):
            deps.append(m.group(1).lower())

    pkg_swift = root / "Package.swift"
    if pkg_swift.is_file():
        text = pkg_swift.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r'url:\s*"[^"]+/([^"/]+?)(?:\.git)?"', text):
            deps.append(m.group(1).lower())

    return deps


def extract_imports(lang: str, text: str) -> list[str]:
    found: list[str] = []
    if lang == "Python":
        for m in PY_IMPORT_RE.finditer(text):
            if m.group(1):
                found.append(m.group(1).lstrip("."))
            elif m.group(2):
                for part in m.group(2).split(","):
                    mod = part.strip().split(" as ")[0].strip()
                    if mod:
                        found.append(mod)
    elif lang in ("TypeScript", "JavaScript"):
        for m in JS_IMPORT_RE.finditer(text):
            found.append(m.group(1))
    elif lang == "Rust":
        for m in RS_MOD_RE.finditer(text):
            found.append(m.group(1).split("::")[0])
    elif lang == "Go":
        for m in GO_IMPORT_RE.finditer(text):
            found.append(m.group(1))
    elif lang in ("C", "C++", "C/C++ Header"):
        for m in C_INCLUDE_RE.finditer(text):
            found.append(m.group(1))
    elif lang in ("Java", "Kotlin"):
        for m in JAVA_KT_IMPORT_RE.finditer(text):
            found.append(m.group(1))
    elif lang == "C#":
        for m in CS_USING_RE.finditer(text):
            found.append(m.group(1))
    elif lang == "Ruby":
        for m in RB_REQUIRE_RE.finditer(text):
            found.append(m.group(1))
    elif lang == "PHP":
        for m in PHP_USE_RE.finditer(text):
            val = m.group(1) or m.group(2)
            if val:
                found.append(val.replace("\\", "/"))
    elif lang == "Swift":
        for m in SWIFT_IMPORT_RE.finditer(text):
            found.append(m.group(1))
    return found


def build_waves(rel_paths: list[str], deps: dict[str, set[str]]) -> list[list[str]]:
    """Compute leaf-first topological porting waves (breaks cycles deterministically)."""
    remaining = set(rel_paths)
    waves: list[list[str]] = []
    while remaining:
        ready = sorted(f for f in remaining if not (deps.get(f, set()) & remaining))
        if not ready:
            ready = [min(sorted(remaining), key=lambda f: len(deps.get(f, set()) & remaining))]
        waves.append(ready)
        remaining -= set(ready)
    return waves


def analyze(target: Path) -> dict[str, Any]:
    root = target.parent if target.is_file() else target
    files = collect_files(target)

    lang_counts: dict[str, dict[str, int]] = defaultdict(lambda: {"files": 0, "lines": 0})
    file_records: list[dict[str, Any]] = []
    all_effects: dict[str, dict[str, Any]] = {}
    detected_pkgs: dict[str, dict[str, str]] = {}
    stem_to_rel: dict[str, str] = {}
    raw_imports: dict[str, list[str]] = {}

    if target.is_dir():
        for dep in scan_manifests(root):
            if dep in PKG_MAPPINGS and dep not in detected_pkgs:
                blood_equiv, note = PKG_MAPPINGS[dep]
                detected_pkgs[dep] = {"blood": blood_equiv, "note": note}

    for f in files:
        rel = f.relative_to(root).as_posix()
        lang = EXT_TO_LANG.get(f.suffix.lower(), "Unknown")
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue

        lines = text.count("\n") + (1 if text and not text.endswith("\n") else 0)
        is_test = bool(TEST_FILE_RE.search(rel))
        lang_counts[lang]["files"] += 1
        lang_counts[lang]["lines"] += lines
        stem_to_rel[f.stem] = rel
        stem_to_rel[rel.rsplit(".", 1)[0].replace("/", ".")] = rel

        file_effects: list[str] = []
        for eff_name, service, test_layer, pattern in EFFECT_RULES:
            if pattern.search(text):
                file_effects.append(eff_name)
                entry = all_effects.setdefault(
                    eff_name,
                    {"service": service, "test_layer": test_layer, "files": []},
                )
                entry["files"].append(rel)

        imports = extract_imports(lang, text)
        raw_imports[rel] = imports
        for imp in imports:
            parts = [p.lower() for p in re.split(r"[./\\]", imp) if p]
            for token in parts[:2] + ([imp.lower()] if imp.lower() in PKG_MAPPINGS else []):
                if token in PKG_MAPPINGS and token not in detected_pkgs:
                    blood_equiv, note = PKG_MAPPINGS[token]
                    detected_pkgs[token] = {"blood": blood_equiv, "note": note}

        file_records.append(
            {
                "path": rel,
                "language": lang,
                "lines": lines,
                "is_test": is_test,
                "effects": file_effects,
            }
        )

    rel_list = [r["path"] for r in file_records if not r["is_test"]]
    test_list = [r["path"] for r in file_records if r["is_test"]]
    internal_deps: dict[str, set[str]] = defaultdict(set)
    for rel, imps in raw_imports.items():
        for imp in imps:
            candidate = imp.lstrip("./").replace("/", ".").rsplit(".", 1)[0] if "/" in imp else imp
            tail = imp.split(".")[-1].split("/")[-1]
            target_rel = stem_to_rel.get(imp) or stem_to_rel.get(candidate) or stem_to_rel.get(tail)
            if target_rel and target_rel != rel:
                internal_deps[rel].add(target_rel)

    waves = build_waves(rel_list, internal_deps)
    if test_list:
        waves.append(sorted(test_list))

    return {
        "root": root.resolve().as_posix(),
        "total_files": len(file_records),
        "source_files": len(rel_list),
        "test_files": len(test_list),
        "total_lines": sum(r["lines"] for r in file_records),
        "languages": dict(sorted(lang_counts.items())),
        "effects": all_effects,
        "package_mappings": detected_pkgs,
        "porting_waves": waves,
        "files": file_records,
    }


def render_markdown(report: dict[str, Any]) -> str:
    out: list[str] = []
    out.append("# Bloodnizer Porting Inventory")
    out.append("")
    out.append(f"- **Source root:** `{report['root']}`")
    out.append(
        f"- **Files:** {report['total_files']} "
        f"({report['source_files']} source, {report['test_files']} test, "
        f"{report['total_lines']} lines)"
    )
    out.append("")

    out.append("## Languages")
    out.append("| Language | Files | Lines |")
    out.append("|---|---:|---:|")
    for lang, stats in report["languages"].items():
        out.append(f"| {lang} | {stats['files']} | {stats['lines']} |")
    out.append("")

    out.append("## Detected Side-Effect Boundaries (`needs` / `provide`)")
    if report["effects"]:
        out.append("| Capability | Blood Service (`needs`) | Built-in Test Layer (`provide`) | Files |")
        out.append("|---|---|---|---|")
        for eff, info in report["effects"].items():
            f_list = ", ".join(f"`{p}`" for p in info["files"][:5])
            if len(info["files"]) > 5:
                f_list += f" (+{len(info['files']) - 5} more)"
            out.append(f"| `{eff}` | `{info['service']}` | `{info['test_layer']}` | {f_list} |")
    else:
        out.append("_No host side effects detected — candidate for 100% pure Blood code._")
    out.append("")

    out.append("## Library -> Blood `std` / `pkg` Mapping")
    if report["package_mappings"]:
        out.append("| Source Library | Blood Equivalent | Action / Note |")
        out.append("|---|---|---|")
        for src_pkg, info in sorted(report["package_mappings"].items()):
            out.append(f"| `{src_pkg}` | `{info['blood']}` | {info['note']} |")
    else:
        out.append("_No mapped third-party dependencies detected; standard library only._")
    out.append("")

    out.append("## Recommended Leaf-First Porting Waves")
    for idx, wave in enumerate(report["porting_waves"], start=1):
        items = ", ".join(f"`{p}`" for p in wave)
        out.append(f"- **Wave {idx}:** {items}")
    out.append("")
    return "\n".join(out)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Analyze a source file or repository for porting into Blood."
    )
    parser.add_argument("path", help="Source file or repository directory to scan")
    parser.add_argument("--json", action="store_true", help="Emit structured JSON instead of Markdown")
    parser.add_argument("--markdown", action="store_true", help="Emit Markdown (default)")
    args = parser.parse_args()

    target = Path(args.path)
    if not target.exists():
        print(f"error: path does not exist: {target}", file=sys.stderr)
        return 2

    report = analyze(target)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(render_markdown(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
