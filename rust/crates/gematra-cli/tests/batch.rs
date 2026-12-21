//! Batch public-API and CLI integration tests.
use gematra_cli::{
    load_batch_items_from_str, parse_norm, resolve_systems, run_batch, BatchItem, BatchLimits,
};
use gematra_core::ENGINE_VERSION;
use gematra_unicode::NormalizationForm;
use serde_json::json;
use std::io::Write;
use std::process::{Command, Stdio};

fn item_json(id: Option<&str>, text: &str, systems: Option<Vec<&str>>) -> String {
    let mut v = json!({ "text": text });
    if let Some(i) = id {
        v["id"] = json!(i);
    }
    if let Some(s) = systems {
        v["systems"] = json!(s);
    }
    v.to_string()
}

fn parse_items(s: &str) -> Result<Vec<BatchItem>, String> {
    load_batch_items_from_str(s, &BatchLimits::default())
}

fn gematra_bin() -> std::path::PathBuf {
    if let Ok(p) = std::env::var("CARGO_BIN_EXE_gematra") {
        return std::path::PathBuf::from(p);
    }
    let mut p = std::env::current_exe().expect("current_exe");
    p.pop();
    p.pop();
    p.push("gematra");
    p
}

fn run_cli(args: &[&str], stdin_data: Option<&[u8]>) -> (i32, String, String) {
    let mut cmd = Command::new(gematra_bin());
    cmd.args(args)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    let mut child = cmd.spawn().expect("spawn gematra");
    if let Some(data) = stdin_data {
        // CLI may exit on arg validation before reading stdin (e.g. invalid --norm).
        // BrokenPipe is expected in that case; do not panic the harness.
        if let Some(mut stdin) = child.stdin.take() {
            let _ = stdin.write_all(data);
            drop(stdin);
        }
    }
    let out = child.wait_with_output().expect("wait");
    let code = out.status.code().unwrap_or(-1);
    (
        code,
        String::from_utf8_lossy(&out.stdout).into_owned(),
        String::from_utf8_lossy(&out.stderr).into_owned(),
    )
}

#[test]
fn parse_norm_strict() {
    assert_eq!(parse_norm("nfc").unwrap(), NormalizationForm::Nfc);
    assert_eq!(parse_norm("NFD").unwrap(), NormalizationForm::Nfd);
    assert_eq!(parse_norm("none").unwrap(), NormalizationForm::None);
    assert!(parse_norm("nfkc").is_err());
    assert!(parse_norm("").is_err());
}

#[test]
fn json_ndjson_empty_malformed() {
    let a = item_json(Some("a"), "שלום", None);
    let b = item_json(Some("b"), "abc", Some(vec!["english-ordinal"]));
    assert_eq!(parse_items(&format!("[{a},{b}]")).unwrap().len(), 2);
    assert_eq!(parse_items(&format!("{a}\n{b}")).unwrap().len(), 2);
    assert!(parse_items("").unwrap().is_empty());
    assert!(parse_items("   ").unwrap().is_empty());
    let err = parse_items("[").unwrap_err();
    assert!(err.contains("JSON") || err.contains("parse"), "{err}");
    let err = parse_items("[{}]").unwrap_err();
    assert!(err.contains("parse") || err.contains("missing"), "{err}");
}

#[test]
fn systems_dedupe_selective_omitted_empty() {
    let payload = format!(
        "[{}]",
        item_json(
            None,
            "abc",
            Some(vec!["english-ordinal", "english-ordinal"])
        )
    );
    let items = parse_items(&payload).unwrap();
    assert_eq!(resolve_systems(&items[0]).unwrap().len(), 1);

    let payload = format!(
        "[{}]",
        item_json(
            None,
            "abc",
            Some(vec!["english-ordinal", "english-reduction"])
        )
    );
    let out = run_batch(parse_items(&payload).unwrap(), NormalizationForm::Nfc, true).unwrap();
    let totals = out["results"][0]["totals"].as_object().unwrap();
    assert_eq!(totals.len(), 2);
    assert_eq!(totals["english-ordinal"], 6);

    let payload = format!("[{}]", item_json(None, "α", None));
    let out = run_batch(parse_items(&payload).unwrap(), NormalizationForm::Nfc, true).unwrap();
    assert!(out["results"][0]["totals"]
        .as_object()
        .unwrap()
        .contains_key("greek-isopsephy"));

    let payload = format!("[{}]", item_json(None, "α", Some(vec![])));
    let out = run_batch(parse_items(&payload).unwrap(), NormalizationForm::Nfc, true).unwrap();
    assert!(out["results"][0]["totals"]
        .as_object()
        .unwrap()
        .contains_key("greek-isopsephy"));
}

#[test]
fn totals_only_parity_with_full() {
    let payload = format!(
        "[{}]",
        item_json(None, "abc", Some(vec!["english-ordinal"]))
    );
    let items = parse_items(&payload).unwrap();
    let only = run_batch(items.clone(), NormalizationForm::Nfc, true).unwrap();
    let full = run_batch(items, NormalizationForm::Nfc, false).unwrap();
    assert!(only["results"][0].get("calculations").is_none());
    assert!(full["results"][0].get("calculations").is_some());
    assert_eq!(
        only["results"][0]["totals"]["english-ordinal"],
        full["results"][0]["totals"]["english-ordinal"]
    );
    assert_eq!(full["results"][0]["calculations"][0]["total"], 6);
}

#[test]
fn hebrew_greek_latin_mixed_and_empty() {
    let payload = format!(
        "[{}]",
        item_json(None, "שלום", Some(vec!["hebrew-standard", "hebrew-gadol"]))
    );
    let out = run_batch(parse_items(&payload).unwrap(), NormalizationForm::Nfc, true).unwrap();
    assert_eq!(out["results"][0]["totals"]["hebrew-standard"], 376);
    assert_eq!(out["results"][0]["totals"]["hebrew-gadol"], 936);

    let payload = format!("[{}]", item_json(None, "α", Some(vec!["greek-isopsephy"])));
    let out = run_batch(parse_items(&payload).unwrap(), NormalizationForm::Nfc, true).unwrap();
    assert_eq!(out["results"][0]["totals"]["greek-isopsephy"], 1);

    let payload = format!("[{}]", item_json(None, "shalom שלום", None));
    let out = run_batch(parse_items(&payload).unwrap(), NormalizationForm::Nfc, true).unwrap();
    assert!(!out["results"][0]["totals"].as_object().unwrap().is_empty());

    let payload = format!("[{}]", item_json(None, "", Some(vec!["english-ordinal"])));
    let out = run_batch(parse_items(&payload).unwrap(), NormalizationForm::Nfc, true).unwrap();
    assert_eq!(out["results"][0]["totals"]["english-ordinal"], 0);
    assert_eq!(out["results"][0]["original_input"], "");
}

#[test]
fn unsupported_character_accounting() {
    let payload = format!(
        "[{}]",
        item_json(None, "a b!", Some(vec!["english-ordinal"]))
    );
    let out = run_batch(
        parse_items(&payload).unwrap(),
        NormalizationForm::Nfc,
        false,
    )
    .unwrap();
    assert_eq!(out["results"][0]["totals"]["english-ordinal"], 3);
    assert!(out["results"][0]["unsupported_count"].as_u64().unwrap() >= 1);
}

#[test]
fn limit_boundaries() {
    let lim = BatchLimits {
        max_input_bytes: 500,
        max_items: 2,
        max_text_bytes: 5,
    };
    assert!(load_batch_items_from_str(&" ".repeat(500), &lim).is_ok());
    let err = load_batch_items_from_str(&" ".repeat(501), &lim).unwrap_err();
    assert!(err.contains("max_input_bytes"), "{err}");
    let a = item_json(None, "a", None);
    let b = item_json(None, "b", None);
    let c = item_json(None, "c", None);
    assert!(load_batch_items_from_str(&format!("[{a},{b}]"), &lim).is_ok());
    let err = load_batch_items_from_str(&format!("[{a},{b},{c}]"), &lim).unwrap_err();
    assert!(err.contains("max_items"), "{err}");
    assert!(
        load_batch_items_from_str(&format!("[{}]", item_json(None, "abcde", None)), &lim).is_ok()
    );
    let err = load_batch_items_from_str(&format!("[{}]", item_json(None, "abcdef", None)), &lim)
        .unwrap_err();
    assert!(err.contains("max_text_bytes"), "{err}");
}

#[test]
fn determinism_metadata() {
    let raw = format!(
        "[{},{}]",
        item_json(Some("1"), "שלום", Some(vec!["hebrew-standard"])),
        item_json(Some("2"), "herro prease", Some(vec!["english-ordinal"]))
    );
    let a = run_batch(parse_items(&raw).unwrap(), NormalizationForm::Nfc, true).unwrap();
    let b = run_batch(parse_items(&raw).unwrap(), NormalizationForm::Nfc, true).unwrap();
    assert_eq!(
        serde_json::to_string(&a).unwrap(),
        serde_json::to_string(&b).unwrap()
    );
    assert_eq!(a["engine_version"], ENGINE_VERSION);
    assert!(a["cipher_registry_version"].is_string());
    assert!(a["unicode_policy_version"].is_string());
    assert_eq!(a["results"][0]["original_input"], "שלום");
    assert_eq!(a["results"][1]["totals"]["english-ordinal"], 128);
}

#[test]
fn batch_scale_smoke() {
    let samples = ["שלום", "herro", "λόγος", "abc"];
    let items: Vec<_> = (0..500)
        .map(|i| BatchItem {
            id: Some(i.to_string()),
            text: samples[i % samples.len()].to_string(),
            systems: None,
        })
        .collect();
    let out = run_batch(items, NormalizationForm::Nfc, true).unwrap();
    assert_eq!(out["result_count"], 500);
}

#[test]
fn cli_batch_json_array() {
    let input = json!([
        {"id": "t1", "text": "שלום", "systems": ["hebrew-standard"]},
        {"id": "t2", "text": "herro prease", "systems": ["english-ordinal"]}
    ])
    .to_string();
    let (code, stdout, stderr) = run_cli(&["batch", "--totals-only"], Some(input.as_bytes()));
    assert_eq!(code, 0, "stderr={stderr}");
    let v: serde_json::Value = serde_json::from_str(&stdout).expect("json stdout");
    assert_eq!(v["result_count"], 2);
    assert_eq!(v["results"][0]["totals"]["hebrew-standard"], 376);
    assert_eq!(v["results"][1]["totals"]["english-ordinal"], 128);
}

#[test]
fn cli_batch_ndjson() {
    let line1 = json!({"id":"1","text":"שלום","systems":["hebrew-standard"]}).to_string();
    let line2 = json!({"id":"2","text":"abc","systems":["english-ordinal"]}).to_string();
    let input = format!("{line1}\n{line2}\n");
    let (code, stdout, stderr) = run_cli(&["batch", "--totals-only"], Some(input.as_bytes()));
    assert_eq!(code, 0, "stderr={stderr}");
    let v: serde_json::Value = serde_json::from_str(&stdout).expect("json");
    assert_eq!(v["result_count"], 2);
    assert_eq!(v["results"][0]["totals"]["hebrew-standard"], 376);
    assert_eq!(v["results"][1]["totals"]["english-ordinal"], 6);
}

#[test]
fn cli_invalid_norm_calc_all_batch() {
    let batch_body = json!([{"text": "a"}]).to_string();
    for args in [
        vec!["calc", "--system", "english-ordinal", "--norm", "nfkc", "a"],
        vec!["all", "--norm", "nfkc", "a"],
        vec!["batch", "--norm", "nfkc", "--totals-only"],
    ] {
        let stdin = if args[0] == "batch" {
            Some(batch_body.as_bytes())
        } else {
            None
        };
        let (code, stdout, stderr) = run_cli(&args, stdin);
        assert_ne!(code, 0, "args={args:?} should fail");
        assert!(
            stdout.trim().is_empty(),
            "no partial stdout for {args:?}: {stdout}"
        );
        assert!(
            stderr.contains("invalid normalization"),
            "expected invalid normalization diagnostic, stderr={stderr}"
        );
    }
}

#[test]
fn cli_invalid_system_atomic() {
    let input = json!([{"text": "abc", "systems": ["not-a-system"]}]).to_string();
    let (code, stdout, stderr) = run_cli(&["batch", "--totals-only"], Some(input.as_bytes()));
    assert_ne!(code, 0);
    assert!(stdout.trim().is_empty(), "no partial stdout: {stdout}");
    assert!(
        stderr.contains("invalid system")
            || stderr.contains("unknown")
            || stderr.contains("not-a-system"),
        "expected invalid system diagnostic, stderr={stderr}"
    );
}

#[test]
fn cli_malformed_json_atomic() {
    let (code, stdout, stderr) = run_cli(&["batch", "--totals-only"], Some(b"["));
    assert_ne!(code, 0);
    assert!(stdout.trim().is_empty(), "no partial stdout: {stdout}");
    assert!(
        stderr.contains("JSON") || stderr.contains("parse") || stderr.contains("batch input"),
        "expected parse diagnostic, stderr={stderr}"
    );
}

#[test]
fn cli_invalid_utf8_atomic() {
    let (code, stdout, stderr) = run_cli(&["batch", "--totals-only"], Some(&[0xff, 0xfe, 0xfd]));
    assert_ne!(code, 0);
    assert!(stdout.trim().is_empty(), "no partial stdout: {stdout}");
    assert!(
        stderr.contains("UTF-8") || stderr.contains("utf"),
        "expected UTF-8 diagnostic, stderr={stderr}"
    );
}

#[test]
fn cli_max_text_bytes_atomic() {
    let input = json!([{"text": "abcdef"}]).to_string();
    let (code, stdout, stderr) = run_cli(
        &["batch", "--totals-only", "--max-text-bytes", "5"],
        Some(input.as_bytes()),
    );
    assert_ne!(code, 0);
    assert!(stdout.trim().is_empty(), "no partial stdout: {stdout}");
    assert!(
        stderr.contains("max_text_bytes"),
        "expected max_text_bytes diagnostic, stderr={stderr}"
    );
}

#[test]
fn cli_max_items_atomic() {
    let input = json!([{"text": "a"}, {"text": "b"}, {"text": "c"}]).to_string();
    let (code, stdout, stderr) = run_cli(
        &["batch", "--totals-only", "--max-items", "2"],
        Some(input.as_bytes()),
    );
    assert_ne!(code, 0);
    assert!(stdout.trim().is_empty(), "no partial stdout: {stdout}");
    assert!(
        stderr.contains("max_items"),
        "expected max_items diagnostic, stderr={stderr}"
    );
}

#[test]
fn cli_max_input_bytes_atomic() {
    let big = "x".repeat(60);
    let input = format!(r#"[{{"text":"{big}"}}]"#);
    assert!(input.len() > 50);
    let (code, stdout, stderr) = run_cli(
        &["batch", "--totals-only", "--max-input-bytes", "50"],
        Some(input.as_bytes()),
    );
    assert_ne!(code, 0);
    assert!(stdout.trim().is_empty(), "no partial stdout: {stdout}");
    assert!(
        stderr.contains("max_input_bytes"),
        "expected max_input_bytes diagnostic, stderr={stderr}"
    );
}

#[test]
fn cli_fixtures_still_ok() {
    let (code, stdout, stderr) = run_cli(&["fixtures"], None);
    assert_eq!(code, 0, "stderr={stderr}");
    let v: serde_json::Value = serde_json::from_str(&stdout).expect("json");
    assert_eq!(v["all_ok"], true);
}
