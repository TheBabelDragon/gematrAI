# WASM artifacts

Built from `gematra-wasm` via `wasm-bindgen`. These files **are** the browser
calculation engine — the same Rust code as the native `gematra` CLI.

```bash
cd rust
cargo build -p gematra-wasm --release --target wasm32-unknown-unknown
wasm-bindgen target/wasm32-unknown-unknown/release/gematra_wasm.wasm \
  --out-dir ../wasm --target web --no-typescript
```

## Authority

- Browser loads `gematra_wasm.js` + `gematra_wasm_bg.wasm` via `js/engine-adapter.js`.
- `app.js` refuses silent JS fallback if init fails.
- Parity test: `node tests/browser/wasm_parity.test.mjs` (also run in CI after bindgen).

## Local / CI

CI (`.github/workflows/static.yml` and `rust.yml`) rebuilds on every deploy and PR.
Committed or CI-generated artifacts must pass the parity suite before merge.
