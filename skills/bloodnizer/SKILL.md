---
name: bloodnizer
description: >-
  Rewrite or port any app, library, script, or codebase piece by piece into the
  Blood programming language (anomalyco/blood v0.0.26+), verified against the
  original at every step. Supports TypeScript, JavaScript, Python, Rust, Go,
  Ruby, Java, C, C++, PHP, C#, Kotlin, and Swift. Use whenever the user asks to
  port, migrate, rewrite, or translate a repo or file into Blood (`.blood`),
  convert code to Blood, or verify behavioral parity with Blood.
---

# Bloodnizer — Universal Codebase-to-Blood Porting Skill

Bloodnizer turns any codebase in any source language into idiomatic, zero-GC,
compile-time memory-safe, capability-typed **Blood** (`anomalyco/blood`, v0.0.26+).

Do not transliterate line-by-line from dynamic or GC languages. Re-express the
source program's **exact behavior** using Blood's value semantics, explicit
`needs` / `fails` rows, `provide` test layers, and `std` / first-party packages.

Resolve all `scripts/` and `references/` paths below relative to the directory
containing this `SKILL.md`.

## Porting Workflow

Track every migration with this 6-phase checklist:

```text
Bloodnizer Progress:
- [ ] Phase 1: Inventory & dependency/effect analysis
- [ ] Phase 2: Blood architecture, namespaces, & package.blood design
- [ ] Phase 3: Golden behavioral baseline from source code
- [ ] Phase 4: Leaf-first idiomatic Blood translation
- [ ] Phase 5: Static audit (`audit_blood.py`) + `blood check` / `test` / `lint`
- [ ] Phase 6: Parity verification, clone audit, & hardening
```

### Phase 1 — Inventory & Effect Discovery

Run the bundled scanner on the target file or repository before writing any `.blood`:

```bash
python scripts/inventory.py <source_path> --markdown
```

This produces:
1. Language breakdown, source vs. test split, and line counts.
2. **Leaf-first topological porting order** (pure leaves first, I/O & entrypoints last).
3. **Detected side effects** mapped directly to Blood `needs { ... }` services (`std.sys.Fs`, `std.sys.Env`, `std.sys.Clock`, `std.sys.Stdio`, `std.sys.Process`, `std.sys.Net`, `std.sys.Random`, `std.tasks.Tasks`).
4. **External library equivalents** (from imports and manifests like `package.json`, `Cargo.toml`, `pyproject.toml`, `requirements.txt`, `go.mod`, `Gemfile`, `composer.json`, `pom.xml`, `build.gradle`, `*.csproj`, `Package.swift`) mapped to Blood `std` and first-party `pkg/` packages.

If the `blood` CLI is available, also check existing libraries before hand-rolling helpers:

```bash
blood pkg search <keyword>
blood map --sig 'std.*<keyword>*'
```

### Phase 2 — Target Architecture & Manifest Design

Before translating code, map the source structure to Blood idioms:

- **No imports:** Every `.blood` file starts with a dotted `namespace pkg.sub`. Reference cross-namespace symbols by qualified path (`pkg.sub.Item`). `@prelude` types (`Vec`, `Box`, `Option`, `Result`, `Map`, `Set`, `Ordering`, `NotFound`, `Eq`, `Copy`, `Shared`, `Mutex`, `Atomic`) resolve bare.
- **No inheritance or trait objects (`dyn`):** Flatten class hierarchies into `struct` + companion methods (`pub fn Type.method(self_val: Type)`), closed `enum` ADTs, `<T: Trait>` generics, or `service` + `layer` for swappable backends.
- **Explicit capabilities (`needs`):** Never hide filesystem, network, clock, env, or stdio calls inside pure domain logic. Push I/O to the boundary, declare the narrowest `needs { ... }` on effectful functions, and leave core logic completely pure.
- **Explicit typed errors (`fails`):** Convert exceptions, error codes, and `Result` returns into dedicated error structs/enums declared in `fails { ... }`, propagated with `?`, defaulted with `??`, and handled with exhaustive `catch { ... }`.
- **Project manifest:** Create `package.blood` (and `workspace.blood` for multi-package repos). See [references/porting-checklist.md](references/porting-checklist.md).

### Phase 3 — Capture the Behavioral Baseline

Before porting, run the source project's tests or write a small golden harness capturing:
- Exact outputs for normal, boundary, empty, Unicode, and malformed inputs.
- Exact error/exit-code semantics and tie-breaking sort order.
- Stateful mutations and I/O contracts.

Every captured case becomes a native Blood `test "..." { ... }` block using in-memory test layers (`provide { std.sys.MemFs, std.sys.Clock.Test, std.sys.Env.Test, std.sys.Stdio.Capture }`).

### Phase 4 — Leaf-First Idiomatic Translation

Translate modules strictly from leaves to roots, keeping each unit compiling before moving up.
Consult [references/language-mappings.md](references/language-mappings.md) for the source language and [references/blood-syntax.md](references/blood-syntax.md) for exact Blood v0.0.26 syntax.

#### Mandatory Blood v0.0.26 Syntax Contract (Zero-Hallucination Rules)

| Write this (Blood v0.0.26) | NEVER write |
|---|---|
| `let x: u64 = 0`; `x += 1` | `let mut x = 0` (`Code.OldSyntax`) |
| `pub fn` / `pub struct` (exported); `priv fn` (local) | bare top-level items |
| `fn f(x: T) -> U needs { S } fails { E }` | `needs`/`fails` before `-> U` |
| `f(mut x)`, `f(move x)` (dot-call `mut` is auto) | `f(x)` for `mut`/`move` params |
| `xs.filter { x => x.ok }`, `A -> B`, `retry() { ... }` | `\|x\| x.ok`, `\|A\| -> B`, bare `retry { ... }` |
| `if (xs.any { x => x > 0 }) { ... }` | unparenthesized trailing closure in `if`/`while`/`for`/`match` header |
| `.Some(x)`, `.None`, `.Ok(x)`, `.Err(e)` | bare `Some(x)`/`None` exprs or `Option.Some { value: x }` |
| `if x is .Some(v)`, `let .Some(v) = x else { return }` | 2-arm `match` or `if let` |
| `std.u64.MAX`, `fail .BadInput`, `Malformed { at: 0 }` | `u64::MAX` (`::` does not exist) |
| `x.to_u64()`, `x.to_i64()`, `x.to_f64()` | `x as u64` (`as` does not exist) |
| `str` (owned UTF-8) and `view str` (borrowed slice) | `String` / `Substring` |
| `"hi $name (${u.age + 1})"`, `s.push(t)` | `"$u.age"` or `a + b` on `str` |
| `s.len()`, `v.len()`, `m.len()` | `s.len` (except `std.sys.Stat.len`) |
| `[]`, `Vec.filled(n, 0)`, `Map.new()` | `Vec.new<T>()` (when inferred), `[:]` |
| `m.for_each { k, v => ... }` | `for k, v in m` (`Map` has no `Iter`) |
| `loop (i: u64 = 0) { ... continue(i + 1) }` | `recur(...)` |
| `//` and `///` comments only; no trailing `;` | `/* ... */` block comments; trailing `;` |
| `@derive(Copy, Eq, Ord, Hash, Show, Default, std.Json)` | `@derive(Clone)` or `copy struct` |
| `for i in 0..n`, `for x in xs` | `for i: u64 in 0..n` (no typed binders) |
| `std.sys.Stdio.write_out(s)?` / `pub fn main() -> u8` | `println!(...)` / `std.os.print` / `std.os.exit` |

### Phase 5 — Audit & Compiler Verification Loop

1. **Pre-flight static audit (always run first, even if `blood` is not installed):**
   ```bash
   python scripts/audit_blood.py <blood_project_dir> --strict
   ```
   Fix every reported error or warning before running the compiler.

2. **Compiler verification loop (when `blood` is installed):**
   ```bash
   blood check
   blood test
   blood lint
   blood build
   ```
   - On platforms without Clang/MSVC/linker configured, run pure tests via the built-in VM:
     ```bash
     blood test --engine vm
     ```
     Note: `--engine vm` executes all pure tests without Clang/LLVM, while tests using `std.sys.*` layers (`MemFs`, `Env.Test`, `Stdio.Capture`) are still fully type-checked by `blood check` and execute under the default native engine once Clang 16+ is installed.
   - If `blood check` fails with `[lower] unsupported construct: callee_facts`, ignore echoes and fix the first root diagnostic.
   - Use [references/pitfalls-and-errors.md](references/pitfalls-and-errors.md) to resolve checker diagnostics on the first retry.

3. **If `blood` is NOT installed on the machine:**
   - Clearly inform the user that the Blood compiler is absent, report the `audit_blood.py` verification status honestly, and provide the official install command (`curl -fsSL https://blood-lang.org/install.sh | sh` on macOS/Linux, or `install.ps1` from `anomalyco/blood` releases on Windows). Never claim code was compiled by `blood` if it was only statically audited.

### Phase 6 — Parity, Ownership & Security Hardening

Before declaring the port complete, verify:
- [ ] **Behavioral parity:** Every source test case and edge case passes in Blood `test "..."` blocks with identical results.
- [ ] **Zero silent clones in hot paths:** Use `v.get_view(i)`, `m.get_view(k)`, `v.retain { ... }`, `Vec.append_move`, `m.for_each`, and `let s: view str = text[a..b]` instead of cloning defaults (`v.get(i)`, `v.filter`, `m.keys()`).
- [ ] **HashDoS safety:** Any `Map`/`Set` keyed by untrusted external input uses `std.SecureMap<K, V>`.
- [ ] **Linear resource cleanup:** File descriptors (`std.os.Fd`), `TempDir`, `Shared<T>`, and channels are closed deterministically via `defer` / `errdefer`.
- [ ] **Visibility hygiene:** Package-internal helpers are `priv fn` (avoiding `unwired_export` lint warnings); exported APIs are `pub`.
- [ ] **Integer & UTF-8 safety:** Division-by-zero, overflow (use `@overflow(wrap)` or `wrapping_add` where the source language wraps, e.g. C/JS/hashes), and UTF-8 slicing (`.chars()` / `.is_char_boundary`) match source semantics.

## Utility Scripts

- **`scripts/inventory.py`** — Execute on any source file or directory to analyze languages, topological porting order, side-effect capabilities, and Blood package mappings:
  ```bash
  python scripts/inventory.py <path> [--json | --markdown]
  ```
- **`scripts/audit_blood.py`** — Execute on generated `.blood` files or directories to catch LLM syntax hallucinations, deprecated constructs, and common ownership traps before compilation:
  ```bash
  python scripts/audit_blood.py <path> [--strict] [--json]
  ```

## Additional Resources

Read these on demand (one level deep):
- Source-language translation tables (TypeScript/JS, Python, Rust, Go, C/C++, Java/C#/Kotlin, Ruby, PHP, Swift): [references/language-mappings.md](references/language-mappings.md)
- Blood v0.0.26 syntax, ownership, effects, and `std` / `pkg` catalog: [references/blood-syntax.md](references/blood-syntax.md)
- Porting traps, silent-clone fixes, and compiler diagnostic playbook: [references/pitfalls-and-errors.md](references/pitfalls-and-errors.md)
- Multi-file & full-repository migration playbook (`package.blood`, `workspace.blood`, parity testing): [references/porting-checklist.md](references/porting-checklist.md)
