# Blood v0.0.26 Language & Stdlib Reference

Quick, verified reference for `anomalyco/blood` v0.0.26+. When the `blood` CLI is
available, confirm exact signatures with `blood map --sig 'std.*'` or
`blood show --docs <symbol>`.

## 1. File Layout, Namespaces & Visibility

- Every file starts with a dotted `namespace` (e.g., `namespace app.ledger`).
- There are **no imports**. Reference other namespaces by full path (`app.model.Item`).
- `@prelude` items resolve bare: `Vec`, `Box`, `Option`, `Result`, `Map`, `Set`, `Ordering`, `NotFound`, `Eq`, `Copy`, `Storable`, `Shared`, `Mutex`, `Atomic`.
- Visibility: mark exported items/fields `pub`, package-internal helpers `priv`. Never leave new top-level definitions bare.
- Comments: `//` and `///` doc comments only. `/* */` is a syntax error.
- Statements: one statement per line, **no trailing semicolons**. Empty block is `{}`.

## 2. Types, Structs, Enums & Methods

```blood
namespace shop.model

@derive(Copy, Eq, Ord, Hash, Show)
pub enum Currency {
    Usd
    Eur
}

@derive(Eq, Show, std.Json)
pub struct Item {
    name: str
    cents: i64
    qty: u64 = 1
}

/// Companion method: first parameter is the receiver (`item.total()`).
pub fn Item.total(item: Item) -> i64 {
    item.cents * item.qty.to_i64()
}

/// Struct update syntax & defaults:
pub fn with_qty(item: Item, qty: u64) -> Item {
    Item { qty, ..item }
}
```

- **Variant syntax (Rules P & P'):**
  - Unit variants: `.None`, `Currency.Usd` (no `()` or `{}`).
  - Single-field variants: `.Some(x)`, `.Ok(x)`, `.Err(e)`, `.Tick(n)` (positional works even if field is named).
  - Multi-field variants: `.Failed { code: 404, msg: "missing" }`.
  - In expressions, bare `Some(x)` / `None` / `Ok(x)` / `Err(e)` are rejected (`unbound_name`); always write `.Some(x)` or `Option.Some(x)`.
- **Self-recursive structs** are rejected; break cycles with `Box<T>` or `Vec<T>` index arenas.
- **Refinements & contracts:**
  - `type Percent = u64 where self <= 100` (`Percent(n)` traps; `Percent.check(n)` returns `Option<Percent>`).
  - `requires cond` and `ensures { r => cond }` on free functions.
- **Tuples:** `(a, b)`, read with `.0`, `.1` or destructure in `let`/`match`.
- **Derives:** `Copy`, `Eq`, `Ord`, `Hash`, `Show`, `Default`, `std.Json`, `std.SoA`, `std.Draw`, `bind.Pack`, `cli.Command`, `http.Api`, `sql.Row`, `abi.C`, `abi.Metal`. Never write `@derive(Clone)` — `.clone()` is built-in and structural.

## 3. Ownership & Parameter Modes (Zero-RC, Zero Lifetimes)

- `let x: u64 = 0` is **mutable by default**. Never write `let mut`.
- Parameter passing modes:
  - `x: T` — read borrow (default). Cannot be moved out of or mutated.
  - `mut x: T` — exclusive mutable borrow. Call site must write `f(mut x)` (automatic for dot-calls `v.push(x)`).
  - `move x: T` — takes ownership. Call site must write `f(move x)`.
- Return `view T` to lend a borrow; call `.to_owned()` to convert a `view T` to owned `T` (`.clone()` on a view keeps it a view).
- Ownership categories:
  - `@derive(Copy)`: bitwise copy (scalars, structs of `Copy` fields; never `str` or `Vec`).
  - Default (affine): moved once or explicitly `.clone()`d.
  - `linear struct` / `linear enum`: must be consumed exactly once (sealed to home namespace).
- `for` loop modes on `Vec`/slices/arrays:
  - `for x in xs` (borrows elements)
  - `for x in mut xs` (mutates elements in place; cannot alias `xs` inside body)
  - `for x in move xs` (consumes `Vec`)
- Never write binder types on `for` (`for i in 0..n`, not `for i: u64 in 0..n`).

## 4. Control Flow, Pattern Matching & Closures

- `if cond { a } else { b }` is an expression.
- Pattern checks: `if x is .Some(v) { ... }`, `while step() is .Some(v) { ... }`, `let .Some(v) = x else { return }`.
- Stateful loop:
  ```blood
  loop (i: u64 = 0, acc: u64 = 0) {
      if i >= n { break acc }
      continue(i + 1, acc + i)
  }
  ```
- `match` works on enums, integers, and `str` (with `|` alternatives and `if` pure guards).
- **Brace closures:**
  - Trailing: `xs.sort_by { a, b => a.cmp(b) }`
  - Zero-arg: `retry() { refresh() }` or `schedule({ => refresh() })`
  - Explicit return type: `{ (a: i64, b: i64) -> Ordering => a.cmp(b) }`
  - Function type: `A -> B`, `(A, B) -> R`, `() -> R`, `fn(A) -> B` (storable, non-capturing).
  - Inside `if`/`while`/`for`/`match` headers, parenthesize trailing closures: `if (xs.any { x => x > 0 }) { ... }`.

## 5. Failures, Services & Deterministic Testing

```blood
pub struct ParseError { line: u64, msg: str }

pub fn parse_count(s: str) -> u64 fails { ParseError } {
    let n = std.num.parse_u64(s.trim()) catch {
        std.Malformed { .. } => fail ParseError { line: 1, msg: "not a number" },
        std.Overflow {} => fail ParseError { line: 1, msg: "too large" },
    }
    n
}

pub fn load_count(path: str) -> u64
    needs { std.sys.Fs }
    fails { std.sys.IoError, std.Malformed, ParseError }
{
    let text = std.sys.Fs.read_text(path)?
    parse_count(text)?
}

test "loads count from in-memory fs" {
    provide { std.sys.MemFs } {
        std.sys.write_text("/count.txt", "42\n")?
        assert load_count("/count.txt")? == 42
    }
}
```

- `needs { ... }` and `fails { ... }` ALWAYS come **after** `-> ReturnType`.
- `provide { ... }` wires layers in `main` or `test` blocks:
  - Production host bundle: `provide { std.sys.Host }` (lazy; prefer narrow `needs` in helpers).
  - Built-in test layers: `std.sys.MemFs`, `std.sys.Clock.Test`, `std.sys.Clock.Fixed`, `std.sys.Env.Test`, `std.sys.Stdio.Capture`, `std.sys.Stdio.Null`, `std.sys.Process.Test`, `std.sim.NetEnv`.
- `main` returning exit status: `pub fn main() -> u8 needs { ... }`.

## 6. Everyday `std` & First-Party Packages

### Core `std` Signatures

- **`str` / `std.text`:** `.len()`, `.is_empty()`, `.trim()`, `.starts_with(s)`, `.ends_with(s)`, `.contains(s)`, `.split(sep) -> Vec<str>`, `.split_once(sep) -> { before, after } fails { NotFound }`, `.lines() -> Vec<str>`, `.replace(from, to)`, `.push(s)`, `.chars()`, `.clone()`; `std.text.join(xs, sep)`, `std.text.show(x)`, `std.text.ascii_lower_str(s)`, `std.text.from_utf8(bytes)?`.
- **`std.bytes.Bytes`:** `Bytes.new()`, `.push_byte(u8)`, `.push_str(str)`, `.push_u64(u64)`, `.push_i64(i64)`, `.to_str()?`, `.clear()`, `.len()`.
- **`Vec<T>`:** `[]`, `Vec.with_capacity<T>(n)`, `Vec.filled(n, val)`, `.len()`, `.is_empty()`, `.push(move x)`, `.pop() -> T fails { NotFound }`, `.get_view(i) -> Option<view T>`, `.get_cloned(i) -> Option<T>`, `.get(i) -> T fails { NotFound }`, `v[i]` (borrows, traps OOB), `.retain { x => ... }`, `.sort()`, `.sort_by { a, b => ... }`, `.reverse()`, `.clear()`, `.truncate(n)`, `Vec.append_move(mut a, move b)`.
- **`Map<K, V>` & `OrderedMap<K, V>` & `Set<T>`:** `Map.new()`, `.insert(move k, move v)`, `.remove(k) -> Option<V>`, `.shift_remove(k)`, `.len()`, `.contains(k)`, `.lookup(k) -> Option<V>` (clones), `.get_view(k) -> Option<view V>`, `.get(k) -> V fails { NotFound }`, `.for_each { k, v => ... }`, `.for_each_mut { k, mut v => ... }`, `.into_entries()`. For untrusted keys: `std.SecureMap<K, V>`.
- **`std.num`:** `parse_u64(s)`, `parse_i64(s)`, `parse_f64(s)`, `min(a, b)`, `max(a, b)`, `clamp(x, lo, hi)`; methods `.to_u64()`, `.to_i64()`, `.to_f64()`, `.to_u8()`, `.checked_add()`, `.wrapping_add()`.
- **`std.sys.Fs`:** `read_text(p)`, `read(p)`, `write(p, bytes)`, `std.sys.write_text(p, s)`, `list(p)`, `exists(p)`, `make_dir_all(p)`, `open(p, how)`, `close(move fd)`.
- **`std.sys.Stdio` / `Env` / `Clock` / `Process`:** `Stdio.write_out(s)?`, `Stdio.eprintln(s)`, `Env.var(k) -> Option<str>`, `std.os.args() -> Vec<str>` (`args()[0]` is the **first argument**, not argv[0]!), `Clock.now()`, `Process.run(std.sys.command(cmd))?`.
- **`std.json`:** `@derive(std.Json)`, `std.json.encode(v)`, `std.json.decode<T>(s)?`, `std.json.Cursor.new(bytes)`.
- **`std.path`:** `join`, `parent`, `normalize`, `relative`, `OsPath`.
- **More in `std`:** `std.compress.{gzip, deflate, zstd}`, `std.enc.{hex_str, base64_str}`, `std.url`, `std.time`, `std.rand`, `std.mime`, `std.sort`, `std.sync.{Shared, Mutex, Atomic, SingleFlight}`, `std.tasks`, `cli.Command`.

### First-Party Packages (`blood pkg add <name>`)

Never hand-roll what already exists:
- **Formats:** `csv`, `toml`, `yaml`, `xml`, `html`, `md`, `pdf`, `proto`, `cbor`, `msgpack`, `semver`, `arrow`, `parquet`, `svg`, `mermaid`.
- **Web / Net / RPC:** `http`, `http.tls`, `grpc`, `jsonrpc`, `mcp`, `jwt`, `quic`, `tls`.
- **Data / DB:** `sql`, `sql.sqlite`, `sql.pg`, `bsqlite`, `pg`, `redis`, `kv`, `cache`, `pool`.
- **Text / Search:** `regex`, `diff`, `fuzzy`, `syntax`, `tree_sitter`, `ansi`.
- **Math / Scheduling / Ops:** `math`, `decimal`, `rational`, `uint`, `graph`, `bitmap`, `sketch`, `trie`, `schedule`, `ratelimit`, `config`, `log`, `metrics`, `otel`, `verify`, `walk`, `watch`.
- **Archives:** `zip`, `tar`, `brotli`, `lz4`, `xz`, `snappy`.
- **UI / Media:** `ui`, `ui.app`, `tui`, `terminal`, `image`, `audio`, `color`, `svg`.

> **Security note:** `std.crypto`, BLAKE3, `tls`, `jwt`, `bls`, `kzg`, `merkle`, `secp256k1` are pre-alpha and unaudited — flag them explicitly if porting security-critical code.
