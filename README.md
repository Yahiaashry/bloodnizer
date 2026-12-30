<div align="center">

<img src="assets/readme-hero.png" alt="Bloodnizer" width="460">

**Port any codebase into [Blood](https://github.com/anomalyco/blood).**

[Install](#install) · [Use](#use) · [What's Inside](#whats-inside) · [Example](examples/python-to-blood/)

</div>

---

Rewrite your app in **[Blood](https://github.com/anomalyco/blood)**, piece by piece, checked against the original at every step. AI agent skill for TypeScript, JavaScript, Python, Rust, Go, Ruby, Java, C/C++, PHP, C#, Kotlin and Swift — works in Claude Code, Cursor, Codex, OpenCode, and Antigravity.

> **For AI Agents:** Load [`skills/bloodnizer/SKILL.md`](skills/bloodnizer/SKILL.md). Run `scripts/inventory.py` first to map files, dependencies, and side effects (`needs`), translate leaves first using `references/`, then validate with `scripts/audit_blood.py --strict` and `blood check` / `blood test` / `blood lint`.

## Install

```bash
# Any agent via skills CLI
npx skills add Yahiaashry/bloodnizer --skill bloodnizer
```

Or clone and run the installer script:

```bash
# macOS / Linux
./scripts/install.sh all
```

```powershell
# Windows (PowerShell)
.\scripts\install.ps1 -Target all
```

## Use

Ask your coding agent:

> "Use bloodnizer to port this repo to Blood."

## What's Inside

- `skills/bloodnizer/SKILL.md` — 6-phase porting workflow and Blood `v0.0.26` syntax rules.
- `skills/bloodnizer/references/` — language translation tables, Blood `std`/`pkg` guide, error fixes, and multi-file checklist.
- `skills/bloodnizer/scripts/inventory.py` — scans any repo to generate a porting order, side-effect list, and package map.
- `skills/bloodnizer/scripts/audit_blood.py` — catches 24 common Blood syntax mistakes before compilation.
- `examples/python-to-blood/` — verified Python → Blood ledger port passing Python tests, `audit_blood.py --strict`, `blood check`, `blood lint`, and `blood test --engine vm`.

## License

MIT
