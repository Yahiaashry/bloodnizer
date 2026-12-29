# Python -> Blood Example

A complete port of an Expense & Budget Ledger ([python/ledger.py](python/ledger.py)) into Blood `v0.0.26` ([blood/src/main.blood](blood/src/main.blood)).

## Run & Verify

```bash
python examples/python-to-blood/python/ledger.py --test
python skills/bloodnizer/scripts/inventory.py examples/python-to-blood/python/ledger.py
python skills/bloodnizer/scripts/audit_blood.py examples/python-to-blood/blood --strict

cd examples/python-to-blood/blood
blood check
blood lint
blood test --engine vm   # or `blood test` with Clang 16+ for native host-layer tests
```
