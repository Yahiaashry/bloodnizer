# Source-Language to Blood Translation Guide

Use this reference during **Phase 4** when porting idioms from a source language
into idiomatic Blood (`anomalyco/blood` v0.0.26+).

## 1. Universal Concept Map

| Source Concept | Idiomatic Blood |
|---|---|
| `import` / `use` / `#include` | None — declare `namespace a.b` and use qualified names (`a.b.Item`) |
| Class with methods | `pub struct Foo { ... }` + companion `pub fn Foo.bar(f: Foo)` |
| Inheritance / subclassing | Composition (embedded struct) or tagged `enum` ADT |
| Interface / ABC / Trait object (`dyn`) | `trait` with static `<T: Trait>` generics, `enum`, or `service` + `layer` |
| Exceptions (`try`/`raise`/`throw`) | `fails { MyError }`, `fail MyError { ... }`, `?`, `??`, `try { ... } catch { ... }` |
| `null` / `None` / `nil` / `undefined` | `Option<T>` (`.Some(v)`, `.None`), `is .Some(v)`, `let .Some(v) = x else { ... }`, `??` |
| Global state / singletons / DI | Explicit `service` + `layer` wired via `provide { ... }`, declared in `needs { ... }` |
| Environment / FS / Clock / Net / Stdio | `std.sys.{Env, Fs, Clock, Net, Stdio, Process}` with `MemFs`/`Clock.Test`/`Env.Test`/`Stdio.Capture` in tests |
| Closures / lambdas | `{ x => x + 1 }`, `{ a, b => a + b }`, `retry() { ... }`, `{ => expr }` |
| String formatting | `"hi $name (${x + 1})"` (interpolation requires `std.Show`); raw `r"..."`; block `"""` |
| String concatenation (`a + b`) | `let out = ""` + `out.push(a)` + `out.push(b)`, or `"$a$b"`, or `std.bytes.Bytes` |
| Untrusted hash maps | `std.SecureMap<K, V>` (`Map`/`Set` are unseeded) |
| Deterministic cleanup (`with`/`defer`/`finally`) | `defer cleanup(move r)` and `errdefer ...` |

---

## 2. Python -> Blood

| Python | Blood | Notes |
|---|---|---|
| `@dataclass class User:` | `@derive(Eq, Show) pub struct User { ... }` | Add default values inline: `qty: u64 = 1` |
| `class Status(Enum):` | `@derive(Copy, Eq, Show) pub enum Status { Open, Closed }` | Tagged unions replace union types / subclasses |
| `def f(x: int) -> str:` | `pub fn f(x: i64) -> str` | Use `u64` for counts/indices/lengths, `i64` for signed ints |
| `raise ValueError(msg)` | `fail BadInput { msg }` + `fails { BadInput }` | Define `pub struct BadInput { msg: str }` |
| `try: ... except E as e:` | `try { ... } catch { E { .. } => ... }` | Catch must be exhaustive or end with `_ => ?` |
| `x is None` / `x or default` | `x is .None` / `x ?? default` | Use `Option<T>` instead of `None` sentinel |
| `list[T]` / `[1, 2, 3]` | `Vec<T>` / `let v: Vec<i64> = [1, 2, 3]` | Indexing `v[i]` takes `u64` (no negative indexing!) |
| `d: dict[str, int] = {}` | `let d: Map<str, i64> = Map.new()` | `d.lookup(k) ?? 0`, `d.get_view(k)`, `d.insert(k, v)` |
| `for k, v in d.items():` | `d.for_each { k, v => ... }` | `Map` has no `Iter`; `for` does not work on `Map` |
| `for i, x in enumerate(xs):` | `for i in 0..xs.len() { let x = xs[i] ... }` | `0..xs.len()` is `u64` |
| `[f(x) for x in xs if p(x)]` | `for` loop pushing into `Vec` (or comprehension `[x * 2 for x in xs]`) | In-place `xs.retain { x => p(x) }` avoids cloning |
| `sorted(xs, key=lambda x: (-x.a, x.b))` | `xs.sort_by { a, b => match b.a.cmp(a.a) { .Equal => a.b.cmp(b.b), o => o } }` | `sort_by` sorts in place (`mut`) |
| `f"hi {u.name}: {n + 1}"` | `"hi ${u.name}: ${n + 1}"` | Bare `$var` only for simple identifiers |
| `s.strip()`, `s.split(",")`, `"\n".join(xs)` | `s.trim()`, `s.split(",")`, `std.text.join(xs, "\n")` | `s.split_once(",")?` returns `{ before, after }` |
| `int(s)` / `float(s)` | `std.num.parse_i64(s)?` / `std.num.parse_f64(s)?` | Fails `{ std.Malformed, std.Overflow }` |
| `open(p).read()` | `std.sys.Fs.read_text(p)?` | Function declares `needs { std.sys.Fs } fails { std.sys.IoError, std.Malformed }` |
| `os.environ.get("K", "d")` | `std.sys.Env.var("K") ?? "d"` | Function declares `needs { std.sys.Env }` |
| `print(msg)` | `std.sys.Stdio.write_out("$msg\n")?` | Function declares `needs { std.sys.Stdio } fails { std.sys.IoError }` |
| `json.loads` / `json.dumps` | `std.json.decode<T>(s)?` / `std.json.encode(v)` | Annotate structs with `@derive(std.Json)` |
| `assert a == b` in `unittest`/`pytest` | `test "case" { assert a == b }` | Mock OS with `provide { std.sys.MemFs, ... }` |
| Arbitrary-precision Python `int` | `i64` / `u64`, or `pkg/uint` (`u128`/`u256`/`u512`), or `pkg/decimal` | Note: Blood ints trap on overflow by default! |
| Python `//` (floor div) & `%` (Python mod) | Blood `/` truncates toward zero; `%` keeps left sign | For negative operands, adjust explicitly to preserve Python floor-div semantics! |

---

## 3. TypeScript / JavaScript -> Blood

| TypeScript / JS | Blood | Notes |
|---|---|---|
| `interface User { id: number; name?: string }` | `pub struct User { id: i64, name: Option<str> = .None }` | Use `i64`/`u64` for ints, `f64` for floats |
| Discriminated union `type Ev = { kind: 'a', x: number } \| { kind: 'b' }` | `pub enum Ev { A { x: i64 }, B }` | Exhaustive `match` checks all variants |
| `const` / `let` | `const` (compile-time) / `let` (mutable local) | Never write `let mut` |
| `arr.map(x => ...)` / `arr.filter(x => ...)` | `for` loop or `v.retain { x => ... }` | Avoid cloning chains in hot loops |
| `async` / `await` / `Promise.all` / `Promise.race` | `std.tasks` structured concurrency: `scope`, `all`, `race`, `fork` | No function coloring; needs `std.tasks.Tasks` |
| `throw new Error(...)` | `fail MyError { msg: "..." }` | Declare in `fails { MyError }` |
| `a ?? b` | `a ?? b` | Works on `Option<T>` and failing calls |
| `JSON.parse` / `JSON.stringify` | `@derive(std.Json)` + `std.json.decode` / `encode` | Or zero-alloc `std.json.Cursor.new(bytes)` |
| `fetch(url)` / Express / Hono | `http` package (`@derive(http.Api)`, `http.Client`) | Test with `http.Call.Loopback` (no sockets!) |
| `Map<K, V>` / `Record<string, V>` | `Map<K, V>` or `std.SecureMap<str, V>` | `Map` keeps insertion order until `.remove` (`.shift_remove` preserves it) |
| Bitwise JS ops (`x \| 0`, `>>>`) | `@overflow(wrap)` on hash/bit-twiddling functions | Blood traps on signed/unsigned overflow otherwise |

---

## 4. Rust -> Blood

| Rust | Blood | Notes |
|---|---|---|
| `let mut x = 0;` | `let x: u64 = 0` | `let` is mutable by default; `let mut` is a syntax error! |
| `fn f<'a>(s: &'a str) -> &'a str` | `fn f(s: str) -> view str` | Zero lifetime annotations; `from { s }` only if ambiguous |
| `fn f(v: &mut Vec<T>)` + `f(&mut v)` | `fn f(mut v: Vec<T>)` + `f(mut v)` | Receiver dot-calls infer `mut` automatically |
| `fn f(v: Vec<T>)` (by value) | `fn f(move v: Vec<T>)` + `f(move v)` | Bare params borrow; `move` takes ownership |
| `#[derive(Clone, Copy, Debug, PartialEq)]` | `@derive(Copy, Eq, Show)` | **Never** write `@derive(Clone)` — `.clone()` is structural & built-in! |
| `Option::Some(x)` / `None` / `Ok(x)` / `Err(e)` | `.Some(x)` / `.None` / `.Ok(x)` / `.Err(e)` | `::` does not exist; use `.` |
| `if let Some(v) = x { ... }` | `if x is .Some(v) { ... }` | `let .Some(v) = x else { return }` also works |
| `x as u64` | `x.to_u64()` | `as` is `Code.OldSyntax` |
| `u64::MAX` | `std.u64.MAX` | Dot paths everywhere |
| `\|a, b\| a.cmp(b)` | `{ a, b => a.cmp(b) }` | Brace closures; `A -> B` closure types |
| `String` vs `&str` | `str` (24B SSO owned) vs `view str` | `str` stores `<= 23` bytes inline without heap alloc |
| `usize` | `u64` | Blood has no `usize`; indices are `u64` |
| `Result<T, E>` everywhere | `-> T fails { E }` + `?` + `catch` | Use `Result<T, E>` only as stored data (`try f()`) |
| `Arc<Mutex<T>>` | `Shared<Mutex<T>>` (linear!) | Release via `Shared.release_mutex` or `defer` |
| `#[cfg(test)] mod tests` | `test "name" { ... }` | Sibling `*_tests.blood` files can call `priv fn` |

---

## 5. Go -> Blood

| Go | Blood | Notes |
|---|---|---|
| `func f(x int) (int, error)` | `pub fn f(x: i64) -> i64 fails { MyError }` | Return value directly; error moves to `fails` row |
| `if err != nil { return err }` | `let v = f()?` | Propagate cleanly with `?` |
| `defer f.Close()` | `defer std.sys.Fs.close_quiet(move fd)` | Blood `defer` is block-scoped (not function-scoped!) |
| `struct` + receiver `(s *S) M()` | `pub struct S` + `pub fn S.m(mut s: S)` | Dot call `s.m()` passes `mut` automatically |
| `interface { ... }` (for IO/DB/Clock) | `service` + `layer` + `needs` + `provide` | Compile-time resolved; zero vtable overhead |
| `[]T` slice / `append(s, x)` | `Vec<T>` / `v.push(x)` (owned) or `[T]` (borrowed slice) | `Vec<T>` auto-borrows to `[T]` |
| `map[K]V` + `v, ok := m[k]` | `Map<K, V>` + `if m.get_view(k) is .Some(v)` | `m.lookup(k)` clones; `m.get_view(k)` borrows |
| `goroutine` + `chan` + `context.Context` | `std.tasks` (`scope`, `fork`, `Channel<T>`, `CancelToken`) | Structured: scopes always join before returning |
| `fmt.Sprintf("%s: %d", s, n)` | `"$s: $n"` | Native string interpolation |

---

## 6. C / C++ -> Blood

| C / C++ | Blood | Notes |
|---|---|---|
| `int32_t`, `uint64_t`, `size_t`, `double` | `i32`, `u64`, `u64`, `f64` | Explicit widths; no UB on signed overflow |
| Unsigned wrap-around math / hashes | `@overflow(wrap)` or `.wrapping_add(...)` | Default Blood arithmetic traps on overflow! |
| `struct __attribute__((packed))` / C ABI | `@repr(C)` + `@derive(abi.C)` | Supports `--emit staticlib`/`cdylib` + `--emit-header` |
| Raw pointer arithmetic / buffers | `[T]` slices, `Vec<T>`, `std.bytes.Bytes`, or `@ptr` (FFI only) | Bounds-checked by default |
| `malloc`/`free` / RAII destructors | Value semantics + `Box<T>` + `provide { std.mem.Arena }` + `linear struct` | Zero GC, zero lifetimes, deterministic drop |
| `switch` with fallthrough | Exhaustive `match` (use `\|` for multi-patterns) | No implicit fallthrough |
| Macros (`#define`) | `const`, generics `<T>`, or `@derive` | Never hand-roll codegen that `@derive` covers |
| `/* block comments */` | `//` line comments | `/* */` is a syntax error in Blood |

---

## 7. Java / C# / Kotlin -> Blood

| Java / C# / Kotlin | Blood | Notes |
|---|---|---|
| `class Service` with constructor DI | `service` + `layer` + `needs` + `provide` | Eliminates DI frameworks and mocking libraries |
| `record Foo(int a, String b)` / `data class Foo(...)` | `@derive(Eq, Show) pub struct Foo { a: i64, b: str }` | Value semantics by default; copy-update via `Foo { a: 2, ..foo }` |
| `sealed interface` / `sealed class` | `pub enum` with named or positional payloads | Exhaustive `match` enforced by compiler |
| Checked exceptions (`throws IOException`) | `fails { std.sys.IoError }` | Checked at compile time with zero runtime exception tables |
| `List<T>` / `Map<K,V>` / `Set<T>` | `Vec<T>` / `Map<K, V>` / `Set<T>` | All in `@prelude` |
| `Optional<T>` / `T?` / `a ?: b` | `Option<T>` (`.Some(v)`, `.None`, `??`, `is .Some(v)`) | First-class syntax; Kotlin `?.let` -> `if x is .Some(v)` |
| `try-with-resources` / `using` / `.use {}` | `linear` handle + `defer close(move h)` | Compiler enforces consumption |
| Kotlin `suspend` / C# `async Task` / `CompletableFuture` | `std.tasks` (`scope`, `all`, `race`, `fork`) | Structured concurrency; scopes join before returning |

> **Framework note:** Pure domain logic, CLIs, and HTTP/SQL services port cleanly; Spring/ASP.NET/Android SDK framework wiring should be re-expressed using `service`/`layer`, `pkg/http` (`@derive(http.Api)`), and `pkg/sql`.

---

## 8. Ruby -> Blood

| Ruby | Blood | Notes |
|---|---|---|
| `Struct.new` / `Data.define` / plain `class` | `@derive(Eq, Show) pub struct` + `pub fn Type.method` | Static fields replace dynamic ivars (`@x`) |
| `:symbol` enum-like tags | `@derive(Copy, Eq, Show) pub enum` | Closed variants checked exhaustively in `match` |
| `nil` / `x \|\|= default` / `x&.foo` | `Option<T>` (`.None`, `x ?? default`, `if x is .Some(v)`) | No silent `NoMethodError` on `nil` |
| `begin ... rescue Err => e` / `raise` | `try { ... } catch { Err { .. } => ... }` / `fail Err { ... }` | Declare errors in `fails { ... }` |
| `arr.select { \|x\| ... }` / `arr.each { \|x\| ... }` | `arr.retain { x => ... }` / `for x in arr` | Brace closures use `=>`, not `\|x\|` |
| `hash = {}` / `hash.each { \|k, v\| ... }` | `let hash: Map<str, V> = Map.new()` / `hash.for_each { k, v => ... }` | Use `std.SecureMap` for untrusted keys |
| `"hi #{user.name}"` | `"hi ${user.name}"` | `$name` for locals, `${expr}` for expressions |
| `File.read(p)` / `ENV["K"]` / `puts s` | `std.sys.Fs.read_text(p)?` / `std.sys.Env.var("K")` / `std.sys.Stdio.write_out("$s\n")?` | Declare explicit `needs { ... }` |
| `RSpec` / `Minitest` with stubs/mocks | `test "..." { provide { std.sys.MemFs, ... } { assert ... } }` | Built-in deterministic test layers |

> **Metaprogramming note:** Dynamic `method_missing` / `define_method` / ActiveRecord magic must be replaced with `@derive`, explicit `struct`s, or closed `enum` dispatch.

---

## 9. PHP -> Blood

| PHP | Blood | Notes |
|---|---|---|
| Associative array `['id' => 1, 'name' => 'Ada']` (fixed shape) | `@derive(Eq, Show, std.Json) pub struct User { id: i64, name: str }` | Never port record-shaped PHP arrays as untyped maps |
| Associative array (dynamic dict) | `Map<str, V>` (or `std.SecureMap<str, V>` for HTTP/user keys) | Typed keys and values |
| Indexed array `[1, 2, 3]` / `$arr[] = $x` | `Vec<i64>` / `arr.push(x)` | 0-based `u64` indexing |
| Backed `enum Status: string` | `@derive(Copy, Eq, Show) pub enum Status` | Add companion `Status.as_str` / `Status.parse` if serialized |
| `?string` / `$x ?? 'default'` | `Option<str>` / `x ?? "default"` | `??` works identically on `Option` and failing calls |
| `throw new DomainException(...)` / `try..catch` | `fail DomainError { ... }` / `try { ... } catch { ... }` | Declare in `fails { DomainError }` |
| `match ($v) { 'a', 'b' => 1, default => 0 }` | `match v { "a" \| "b" => 1, _ => 0 }` | Blood `match` works natively on `str` with `\|` |
| `"hi {$u->name}"` / `$a . $b` | `"hi ${u.name}"` / `"$a$b"` or `out.push(b)` | No `.` or `+` string concat operator |
| `file_get_contents` / `getenv` / `PDO` | `std.sys.Fs.read_text` / `std.sys.Env.var` / `pkg/sql` (`sql.sqlite`/`sql.pg`) | Explicit `needs` + in-memory `provide` layers in tests |
| `json_decode` / `json_encode` | `std.json.decode<T>(s)?` / `std.json.encode(v)` | With `@derive(std.Json)` |

---

## 10. Swift -> Blood

| Swift | Blood | Notes |
|---|---|---|
| `struct Point: Equatable, Hashable, Codable` | `@derive(Copy, Eq, Hash, std.Json) pub struct Point` | Value semantics match Swift structs closely |
| `enum Result` / enum with associated values | `pub enum Event { Tick(u64), Note { tag: str, score: i64 } }` | Exhaustive `match`; `.Tick(1)` leading-dot syntax matches Swift! |
| `if let v = opt { ... }` | `if opt is .Some(v) { ... }` | Also works with guards: `if opt is .Some(v) && v > 0` |
| `guard let v = opt else { return }` | `let .Some(v) = opt else { return }` | Must diverge (`return`, `fail`, `break`, `continue`) |
| `func f() throws -> T` / `try f()` | `pub fn f() -> T fails { MyError }` / `f()?` | Typed error rows instead of untyped `any Error` |
| `inout x: T` + `f(&x)` | `mut x: T` + `f(mut x)` | Dot-calls pass `mut` receiver automatically |
| `consuming x: T` / `~Copyable` | `move x: T` / `linear struct` | Compile-time single-consumption enforcement |
| `defer { cleanup() }` | `defer cleanup(move handle)` | Block-scoped deterministic cleanup |
| `protocol Repo` / `any Repo` | `trait Repo` (static `<T: Repo>`) or `service Repo` + `layer` | No `dyn` existential boxes; `service` resolves at compile time |
| `async` / `await` / `TaskGroup` | `std.tasks` (`scope`, `all`, `race`, `fork`) | Structured concurrency built in |
| `"hi \(user.name)"` | `"hi ${user.name}"` | `$var` for bare locals, `${expr}` for expressions |

> **Apple SDK note:** Pure Swift logic, CLIs, and servers port smoothly; Apple UIKit/SwiftUI/Foundation APIs require rewriting onto Blood's `pkg/ui` or bridging via `pkg/objc` (workspace-only).
