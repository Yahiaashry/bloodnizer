# Multi-File & Full-Repository Porting Playbook

Use this playbook when porting an entire repository (multi-module app, CLI, library, or monorepo) to Blood.

## 1. Repository Layout in Blood

### Single Package (`package.blood`)

```blood
/// Package description.
Package {
    name: "my_app"
    src: "src"
    entry: "my_app.main"
    deps: [
        // Official packages (add via `blood pkg add <name>`)
        // Dep { name: "csv", source: .Blood }
        // Dep { name: "http", source: .Blood, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
    ]
}
```

Directory structure:
```text
my_app/
├── package.blood
└── src/
    ├── model.blood          # namespace my_app.model (pure types & invariants)
    ├── core.blood           # namespace my_app.core  (pure business logic)
    ├── core_tests.blood     # namespace my_app.core  (sibling tests can call priv fn!)
    ├── io.blood             # namespace my_app.io    (needs { std.sys.Fs, ... })
    └── main.blood           # namespace my_app       (pub fn main() -> u8)
```

> **Note on sibling test files:** Putting `foo_tests.blood` in the same package and `namespace` lets tests call `priv fn` helpers directly without exposing them as `pub` (avoiding `unwired_export` lint warnings). Private companion methods (`priv fn Type.method`) are file-local only — use free `priv fn` for helpers shared with sibling test files.

### Multi-Package Workspace (`workspace.blood`)

For large source repositories with multiple libraries and binaries, split into cohesive Blood packages:

```blood
Workspace {
    members: [
        "crates/core"
        "crates/storage"
        "crates/cli"
    ]
}
```

## 2. Dependency-Order Migration Strategy

Always port in strict topological waves (use `python scripts/inventory.py <repo>` to generate the wave order):

1. **Wave 0 — Manifest & Golden Harness:**
   - Create `package.blood` (or `workspace.blood`).
   - Run the original project's test suite and record golden fixtures (inputs, stdout, stderr, exit codes, serialized files).
2. **Wave 1 — Pure Value Types & Errors (`model.blood`):**
   - Port structs, enums, refinements (`where`), error structs, and `@derive(Copy, Eq, Ord, Hash, Show, std.Json)`.
   - Zero `needs` clauses allowed in Wave 1.
3. **Wave 2 — Pure Algorithms & Transformations (`core.blood`):**
   - Port parsers, validators, calculators, state machines, and pure helpers.
   - Write unit + property tests right beside each module.
   - Gate: `audit_blood.py` clean + `blood check` + `blood test` passing.
4. **Wave 3 — Capability Boundaries & Services (`io.blood`, `storage.blood`, `api.blood`):**
   - Define Blood `service` traits for external boundaries (DB, HTTP client, clock, storage) and `layer` implementations (`.Live` + `.Memory`/`.Test`).
   - Use Blood's built-in layers (`std.sys.MemFs`, `std.sys.Clock.Test`, `std.sys.Env.Test`, `std.sys.Stdio.Capture`, `std.sim.NetEnv`, `http.Call.Loopback`) for deterministic tests with zero flaky I/O.
5. **Wave 4 — Entrypoints & CLI/Server Wiring (`main.blood`):**
   - Wire `provide { ... }` at `main()` only.
   - Map `cli.Command` (`@derive(cli.Command)`) for CLI argument parsing.
   - Catch all top-level failures cleanly and return an explicit `u8` exit code (`0` success, non-zero matching source exit codes) with human-readable stderr messages.
6. **Wave 5 — Differential Parity & Polish:**
   - Run identical inputs through the original codebase and the Blood binary (or test suite) and diff outputs byte-for-byte.
   - Run `blood lint` and eliminate all warnings, dead exports, and unnecessary clones.

## 3. Handling Unportable / External Features

When a source codebase uses features with no direct Blood `std`/`pkg` equivalent:

- **C libraries / native SDKs:** Bind via `extern service` + `@derive(abi.C)` (`blood guide ffi`) and declare explicit `ffi` authority in `package.blood`.
- **Dynamic reflection / `eval` / monkey-patching:** Replace with compile-time `@derive`, closed `enum` dispatch, or data-driven `Map` tables; document the architectural change in the migration report.
- **Unaudited crypto / TLS:** If the source uses production cryptography or TLS, warn the user that Blood's `std.crypto`/`tls` packages are currently pre-alpha and unaudited, and recommend either FFI bindings (`crypto.openssl` / `tls.openssl`) or keeping crypto at an audited boundary.
- **Dynamic JSON / untyped dicts:** Prefer typed `@derive(std.Json)` structs where schemas are known; use `std.json.Value` or zero-alloc `std.json.Cursor` for genuinely open/schemaless payloads.

## 4. Migration Report Template

At the end of any multi-file port, report:
1. **Files ported:** Source file -> Blood file & namespace mapping.
2. **Capabilities declared:** Every `needs { ... }` service and `package.blood` grant.
3. **Behavioral parity:** Test count & golden cases verified (note clearly whether verified via `blood check`/`blood test` or static `audit_blood.py` only).
4. **Intentional semantic differences / caveats:** Overflow behavior, division rounding, HashDoS (`SecureMap`), or unported FFI stubs.
