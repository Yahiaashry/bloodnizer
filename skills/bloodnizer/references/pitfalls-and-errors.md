# Porting Traps, Silent Clones & Checker Diagnostic Playbook

Consult this file during **Phase 5** and **Phase 6** whenever `audit_blood.py`,
`blood check`, `blood lint`, or `blood test` reports an issue.

## 1. Top 12 Porting Traps (LLM Hallucination Killers)

1. **`let mut` is rejected (`old_syntax`):** Locals declared with `let` are mutable by default (`let i: u64 = 0; i += 1`). Use `mut` only on function parameters (`fn f(mut x: T)`), call arguments (`f(mut x)`), and `for x in mut xs`.
2. **`::` does not exist:** Write `std.u64.MAX`, `Option.Some(x)`, `Currency.Usd` — never `u64::MAX` or `Option::Some`.
3. **`as` casts do not exist (`old_syntax`):** Write `x.to_u64()`, `x.to_i64()`, `x.to_f64()`, `x.to_u8()`. Integer `to_*()` conversions are unchecked; float `to_*()` conversions truncate and saturate.
4. **No `/* ... */` block comments (`syntax_error`):** Use `//` per line or `///` for doc comments.
5. **No `|x|` Rust closures or `foo(x)` Python lambdas:** Write `{ x => x + 1 }`, `{ a, b => ... }`, `retry() { ... }`. In `if`/`while`/`for`/`match` headers, wrap trailing closures in parens: `if (xs.any { x => x > 0 }) { ... }`.
6. **No `import` / `use` statements:** Blood uses `namespace a.b` and qualified references (`a.b.fn_name()`).
7. **No `+` on `str`:** Build strings with interpolation (`"$a$b"`), `out.push(part)`, or `std.bytes.Bytes`.
8. **Bare `Some(x)` / `None` / `Ok(x)` / `Err(e)` fail in expressions (`unbound_name`):** Always prefix with `.` (`.Some(x)`, `.None`, `.Ok(x)`, `.Err(e)`) or the enum name (`Option.Some(x)`).
9. **Signed division & overflow semantics differ from Python/JS/C:**
   - Blood integer `+`, `-`, `*`, unary `-`, `MIN / -1`, `/ 0`, and out-of-range shifts **trap** even in release builds. Add `@overflow(wrap)` or `.wrapping_add()` when porting wrapping math (hashes, bitfields, C/JS unsigned math).
   - Blood `/` truncates toward zero and `%` preserves the left operand's sign (unlike Python floor division). Adjust negative division/modulo explicitly if Python parity requires it.
10. **Reserved keywords as identifiers:** `region`, `recur`, and `test` are keywords; write `r#region`, `r#recur`, `r#test` when porting struct fields or variables with those names.
11. **`Map` is not iterable with `for`:** `for k, v in m` fails. Use `m.for_each { k, v => ... }`, `m.for_each_mut { k, mut v => ... }`, or `m.into_entries()`.
12. **`std.os.args()[0]` is the FIRST CLI argument** (not the binary path like Python `sys.argv[0]` or C `argv[0]`!).

## 2. Silent-Clone Elimination Table

Blood uses zero-RC 24-byte owned buffers. Several short-named collection methods clone by default; replace them in ported hot paths:

| Cloning / Allocating Form | Zero-Clone Preferred Form |
|---|---|
| `v.get(i)?` | `v.get_view(i)` (`Option<view T>`) or `v[i]` (borrows, traps OOB) |
| `v.slice(a, b)` | `v.view_of()[a..b]` |
| `v.filter { x => ... }` | `v.retain { x => ... }` (in place) or `for x in v` |
| `v.find { x => ... }` | `v.find_index { x => ... }` or `for x in v` |
| `Vec.append_cloned(mut a, b)` | `Vec.append_move(mut a, move b)` or `Vec.append_copy(mut a, b)` |
| `m.get(k)` / `m.lookup(k)` | `m.get_view(k)` (`Option<view V>`) |
| `m.keys()` / `m.values()` / `m.entries()` | `m.keys_view()`, `m.values_view()`, `m.for_each`, `m.into_entries()` |
| `let tail = s[a..b]` (allocates if >23B) | `let tail: view str = s[a..b]` (zero-alloc borrowed view) |
| `v.remove(0)` in loop (O(n^2)) | `v.reverse()` then `while (try v.pop()).ok() is .Some(x)` |
| `s.clear()` in pure code | `let s = ""` or `std.bytes.Bytes` (`str.clear` taints `Pure` tests to `HostEffectful`) |
| `std.json.Value.get(v, k)` | `v.get_view(k)` or `std.json.Cursor.new(bytes)` |

## 3. Checker Diagnostics -> Exact Fixes

| Diagnostic Code | Meaning | Exact Fix |
|---|---|---|
| `old_syntax` | Legacy form (`let mut`, `as`, `copy struct`, `recur`) | Replace with Blood v0.0.26 form from SKILL.md table |
| `untyped_literal` | Literal has no inferred numeric type | Annotate binding (`let x: u64 = 0`) or suffix (`0u64`) |
| `convention_mismatch` | Missing/extra `mut` or `move` at call site | Match param mode: `f(mut x)` / `f(move x)` |
| `moved_read_param` | Moving out of a borrowed parameter | Change param to `move x: T`, or `.clone()` |
| `cannot_mutate_immutable_borrow` | Writing through a read borrow | Take `mut x: T` on the parameter |
| `use_after_move` | Local used after being moved | Reorder reads (extract `Copy` fields first) or `.clone()` |
| `view_escapes` | Borrowed `view T` outlives its lender | Return owned value (`.to_owned()` / `.clone()`) or `-> view T` |
| `aliased_loop_source` | Mutating a `Vec` while iterating `for x in vec` (also in `defer`) | Iterate by index `for i in 0..v.len()` or pop loop |
| `service_wiring` | Helper calls a service or `provide` without authority | Add `needs { S }` to helper; wire `provide { ... }` only in `main` / `test` |
| `missing_provider` | A layer in `provide` needs another service | Add the missing layer to the same `provide { ... }` |
| `unhandled_failure` | Fallible call not handled or declared | Handle with `catch` / `??`, or add error to `fails { ... }` |
| `undeclared_failure` | `fail E` where `E` is not in `fails` | Add `E` to `fails { ... }` |
| `invalid_index_type` | Indexing with signed `i64` instead of unsigned | Convert/bound-check to `u64` (`i.to_u64()`) |
| `derive_attr` | Unsupported `@derive` (usually `Clone` or `Copy` on `str`/`Vec`) | Remove `Clone` (it's automatic); drop `Copy` if type owns heap fields |
| `unwired_export` (lint) | `pub fn` or bare `fn` in bin pkg only reached by tests | Mark helper `priv fn` |
| `assertless_test` (lint) | `test` has no `assert`/`?`/`fail` or `assert_*` call | Add `assert` or prefix cross-file helper with `assert_`/`check_` |
| `callee_facts` (lower) | Cascade from an earlier rejected callee | Ignore this line; fix the first root error reported |
| `linear_not_consumed` | `linear` value (e.g., `Fd`, `Shared`, `TempDir`) dropped unused | Consume via `close(move x)`, `release(move x)`, or `defer` |
| `invalid_pattern_guard` | `match`/`catch` guard mutates, moves, fails, or calls `needs` | Move side effects into the arm body |
| `non_exhaustive_match` | Missing `match` or `catch` arm | Cover missing variant/error or end with `_ => ...` |
| `duplicate_definition` | Two items share a name in one package/namespace | Rename one (private + public cannot share a name in one package) |
| `undeclared_dep` | Referenced package missing from `package.blood` | Add `Dep { name: "..." }` (with `caps` if needed) to `package.blood` |
