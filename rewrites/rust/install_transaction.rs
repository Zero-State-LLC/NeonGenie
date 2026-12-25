//! Rust port of scripts/install_transaction.py
//! Stdlib only. Temp-dir installs only in verification; never a real home.

use std::env;
use std::fs;
use std::io;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::{SystemTime, UNIX_EPOCH};

fn usage() {
    eprintln!("usage: install_transaction.py [-h] [--skip-checks] [--rollback] source target {{neon-genie,sigil-forge,hyperlex}}");
}

fn sha256_hex(data: &[u8]) -> String {
    // Use sha256sum for a portable digest without extra crates.
    let tmp = env::temp_dir().join(format!("ng-sha-{}", std::process::id()));
    fs::write(&tmp, data).ok();
    let out = Command::new("sha256sum").arg(&tmp).output();
    let _ = fs::remove_file(&tmp);
    match out {
        Ok(o) => {
            let s = String::from_utf8_lossy(&o.stdout);
            s.split_whitespace().next().unwrap_or("").to_string()
        }
        Err(_) => String::new(),
    }
}

fn is_symlink(path: &Path) -> bool {
    fs::symlink_metadata(path)
        .map(|m| m.file_type().is_symlink())
        .unwrap_or(false)
}

fn any_symlink_in_chain(path: &Path) -> bool {
    let abs = if path.is_absolute() {
        path.to_path_buf()
    } else {
        env::current_dir().unwrap_or_else(|_| PathBuf::from(".")).join(path)
    };
    let mut cur = PathBuf::new();
    for comp in abs.components() {
        cur.push(comp);
        if is_symlink(&cur) {
            return true;
        }
    }
    false
}

fn resolve(path: &Path) -> PathBuf {
    fs::canonicalize(path).unwrap_or_else(|_| {
        if path.is_absolute() {
            path.to_path_buf()
        } else {
            env::current_dir().unwrap_or_else(|_| PathBuf::from(".")).join(path)
        }
    })
}

fn home_dir() -> PathBuf {
    env::var_os("HOME")
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("/"))
}

fn hermes_home() -> PathBuf {
    env::var_os("HERMES_HOME")
        .map(PathBuf::from)
        .unwrap_or_else(|| home_dir().join(".hermes"))
}

fn ignored(name: &str) -> bool {
    matches!(
        name,
        ".git" | "skills" | "out" | ".venv" | "__pycache__" | ".pytest_cache" | ".mypy_cache"
            | ".ruff_cache" | ".worktrees" | "graft" | ".env" | ".hermes" | ".superpowers"
            | "superpowers"
    ) || name.ends_with(".pyc")
        || name.ends_with(".pem")
        || name.ends_with(".key")
        || name.starts_with(".env.")
}

fn copy_tree(src: &Path, dst: &Path) -> io::Result<()> {
    fs::create_dir_all(dst)?;
    for entry in fs::read_dir(src)? {
        let entry = entry?;
        let name = entry.file_name();
        let name_s = name.to_string_lossy();
        if ignored(&name_s) {
            continue;
        }
        let from = entry.path();
        let to = dst.join(&name);
        let meta = fs::symlink_metadata(&from)?;
        if meta.file_type().is_symlink() {
            return Err(io::Error::new(
                io::ErrorKind::InvalidInput,
                format!("source payload symlink is not portable: {}", name_s),
            ));
        }
        if meta.is_dir() {
            copy_tree(&from, &to)?;
        } else {
            fs::copy(&from, &to)?;
        }
    }
    Ok(())
}

fn copy_tree_symlinks(src: &Path, dst: &Path) -> io::Result<()> {
    fs::create_dir_all(dst)?;
    for entry in fs::read_dir(src)? {
        let entry = entry?;
        let from = entry.path();
        let to = dst.join(entry.file_name());
        let meta = fs::symlink_metadata(&from)?;
        if meta.file_type().is_symlink() {
            let target = fs::read_link(&from)?;
            std::os::unix::fs::symlink(target, &to)?;
        } else if meta.is_dir() {
            copy_tree_symlinks(&from, &to)?;
        } else {
            fs::copy(&from, &to)?;
        }
    }
    Ok(())
}

fn checks_for(kind: &str) -> Vec<Vec<String>> {
    match kind {
        "neon-genie" => vec![
            vec!["validate_hermes_skill.py".into()],
            vec!["neon_genie.py".into(), "do".into(), "check".into()],
        ],
        "sigil-forge" => vec![
            vec!["validate_hermes_skill.py".into()],
            vec!["sigil_forge.py".into(), "check".into()],
        ],
        "hyperlex" => vec![
            vec!["hyperlex.py".into(), "check".into()],
            vec!["hyperlex.py".into(), "smoke".into()],
        ],
        _ => vec![],
    }
}

fn git(source: &Path, args: &[&str]) -> Option<String> {
    let mut cmd = Command::new("git");
    cmd.arg("-C").arg(source);
    for a in args {
        cmd.arg(a);
    }
    for (k, _) in env::vars() {
        if k.starts_with("GIT_") {
            cmd.env_remove(k);
        }
    }
    match cmd.output() {
        Ok(o) if o.status.success() => Some(String::from_utf8_lossy(&o.stdout).trim().to_string()),
        _ => None,
    }
}

fn uuid_hex() -> String {
    fs::read_to_string("/proc/sys/kernel/random/uuid")
        .unwrap_or_else(|_| format!("{:x}", SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos()))
        .trim()
        .replace('-', "")
}

fn json_escape(s: &str) -> String {
    let mut o = String::from("\"");
    for c in s.chars() {
        match c {
            '"' => o.push_str("\\\""),
            '\\' => o.push_str("\\\\"),
            '\n' => o.push_str("\\n"),
            '\r' => o.push_str("\\r"),
            '\t' => o.push_str("\\t"),
            c if (c as u32) < 32 => o.push_str(&format!("\\u{:04x}", c as u32)),
            c => o.push(c),
        }
    }
    o.push('"');
    o
}

fn install(source: &Path, target: &Path, kind: &str, skip_checks: bool) -> Result<(), String> {
    if any_symlink_in_chain(target) {
        return Err("refusing symlink target".into());
    }
    let source_r = resolve(source);
    let target_r = resolve(target);
    if source_r == target_r || target_r.starts_with(&source_r) || source_r.starts_with(&target_r) {
        return Err("source and target must not overlap".into());
    }
    let home = resolve(&hermes_home());
    let user_home = resolve(&home_dir());
    if target_r == Path::new("/")
        || target_r == user_home
        || target_r == home
        || target_r == home.join("skills")
    {
        return Err("refusing installation root".into());
    }
    if target_r.exists() && !target_r.is_dir() {
        return Err("target must be a directory".into());
    }
    let key = {
        let h = sha256_hex(target_r.to_string_lossy().as_bytes());
        h.chars().take(20).collect::<String>()
    };
    let backups = home.join("backups").join(kind).join(&key);
    if target_r == backups || backups.starts_with(&target_r) || target_r.starts_with(&backups) {
        return Err("backup and target must not overlap".into());
    }

    // reject payload symlinks
    fn walk_links(dir: &Path) -> Result<(), String> {
        for entry in fs::read_dir(dir).map_err(|e| e.to_string())? {
            let entry = entry.map_err(|e| e.to_string())?;
            let name = entry.file_name();
            let name_s = name.to_string_lossy();
            if ignored(&name_s) {
                continue;
            }
            let p = entry.path();
            if is_symlink(&p) {
                return Err(format!("source payload symlink is not portable: {}", name_s));
            }
            if p.is_dir() {
                walk_links(&p)?;
            }
        }
        Ok(())
    }
    walk_links(&source_r)?;

    if let Some(parent) = target_r.parent() {
        fs::create_dir_all(parent).map_err(|e| e.to_string())?;
    }
    let lock = target_r
        .parent()
        .unwrap_or(Path::new("."))
        .join(format!(".{}.install-lock", target_r.file_name().unwrap().to_string_lossy()));
    if fs::create_dir(&lock).is_err() {
        return Err(format!(
            "Install lock exists: {}. Do not reclaim automatically. Stop launchers and confirm no installer or runtime writer is active; inspect the target, sibling stage/recovery directories and backups. Only after resolving recovery, use rmdir on this exact empty lock (never recursive removal), then retry. See references/source-and-upgrades.md.",
            lock.display()
        ));
    }

    let result = (|| -> Result<(), String> {
        let workspace = target_r.parent().unwrap_or(Path::new(".")).join(format!(
            ".{}-stage-{}",
            kind,
            uuid_hex()
        ));
        fs::create_dir_all(&workspace).map_err(|e| e.to_string())?;
        let stage = workspace.join("package");
        copy_tree(&source_r, &stage).map_err(|e| e.to_string())?;
        let check_home = workspace.join("check-home");
        fs::create_dir_all(&check_home).map_err(|e| e.to_string())?;

        if !skip_checks {
            for command in checks_for(kind) {
                let script = stage.join("scripts").join(&command[0]);
                let mut cmd = Command::new("python3");
                cmd.arg(&script);
                for a in command.iter().skip(1) {
                    cmd.arg(a);
                }
                cmd.current_dir(&check_home);
                cmd.env("HOME", &check_home);
                cmd.env("HERMES_HOME", check_home.join(".hermes"));
                cmd.env("HERMES_SKILL_DIR", &stage);
                cmd.env("SIGIL_FORGE_STATE_DIR", check_home.join("state"));
                cmd.env("PYTHONDONTWRITEBYTECODE", "1");
                for (k, _) in env::vars() {
                    if k.starts_with("HYPERLEX_") || k.starts_with("SIGIL_FORGE_") {
                        cmd.env_remove(k);
                    }
                }
                let status = cmd.status().map_err(|e| e.to_string())?;
                if !status.success() {
                    let _ = fs::remove_dir_all(&workspace);
                    return Err(format!("Command {:?} returned non-zero exit status {}", command, status.code().unwrap_or(1)));
                }
            }
        }

        let stage_out = stage.join("out");
        if stage_out.exists() {
            let _ = fs::remove_dir_all(&stage_out);
        }
        let old_out = target_r.join("out");
        if is_symlink(&old_out) {
            let link = fs::read_link(&old_out).map_err(|e| e.to_string())?;
            std::os::unix::fs::symlink(link, &stage_out).map_err(|e| e.to_string())?;
        } else if old_out.exists() {
            copy_tree_symlinks(&old_out, &stage_out).map_err(|e| e.to_string())?;
        }

        let top = git(&source_r, &["rev-parse", "--show-toplevel"]);
        let repo_root = top.as_ref().map(|t| resolve(Path::new(t)));
        let mut own_checkout = repo_root.as_ref().map(|r| r == &source_r).unwrap_or(false);
        let mut subtree = if own_checkout { Some(".") } else { None };
        if let Some(repo) = &repo_root {
            if kind == "neon-genie" && source_r == repo.join("skills/neon-genie") {
                own_checkout = true;
                subtree = Some("skills/neon-genie");
            }
        }
        let dirty = if own_checkout {
            git(&source_r, &["status", "--porcelain"])
        } else {
            None
        };
        let version = fs::read_to_string(source_r.join("VERSION"))
            .unwrap_or_default()
            .trim()
            .to_string();
        let receipt = format!(
            "{{\n  \"source\": {},\n  \"source_repository_root\": {},\n  \"source_subdirectory\": {},\n  \"repository\": {},\n  \"source_commit\": {},\n  \"source_dirty\": {},\n  \"version\": {},\n  \"destination\": {},\n  \"status\": {},\n  \"checks_skipped\": {},\n  \"validation\": \"staged runtime; activated contract/version read-back\"\n}}\n",
            json_escape(&source_r.to_string_lossy()),
            if own_checkout {
                json_escape(&repo_root.as_ref().unwrap().to_string_lossy())
            } else {
                "null".into()
            },
            match subtree {
                Some(s) => json_escape(s),
                None => "null".into(),
            },
            if own_checkout {
                git(&source_r, &["remote", "get-url", "origin"])
                    .map(|s| json_escape(&s))
                    .unwrap_or_else(|| "null".into())
            } else {
                "null".into()
            },
            if own_checkout {
                git(&source_r, &["rev-parse", "HEAD"])
                    .map(|s| json_escape(&s))
                    .unwrap_or_else(|| "null".into())
            } else {
                "null".into()
            },
            match dirty {
                Some(d) => {
                    if d.is_empty() {
                        String::from("false")
                    } else {
                        String::from("true")
                    }
                }
                None => String::from("null"),
            },
            json_escape(&version),
            json_escape(&target_r.to_string_lossy()),
            json_escape(if skip_checks { "UNVERIFIED" } else { "VALIDATED" }),
            if skip_checks { "[[\"validate_hermes_skill.py\"], [\"neon_genie.py\", \"do\", \"check\"]]" } else { "[]" },
        );
        fs::write(stage.join(".install-provenance.json"), receipt.as_bytes()).map_err(|e| e.to_string())?;
        let expected_skill = fs::read(stage.join("SKILL.md")).unwrap_or_default();
        let expected_ver = fs::read(stage.join("VERSION")).unwrap_or_default();
        let expected_prov = fs::read(stage.join(".install-provenance.json")).unwrap_or_default();

        let mut backup: Option<PathBuf> = None;
        if target_r.exists() {
            fs::create_dir_all(&backups).map_err(|e| e.to_string())?;
            let b = backups.join(uuid_hex());
            let pending_parent = backups.parent().unwrap();
            let pending = pending_parent.join(format!(".backup-incomplete-{}", uuid_hex()));
            fs::create_dir_all(&pending).map_err(|e| e.to_string())?;
            let payload = pending.join("backup-payload");
            copy_tree_symlinks(&target_r, &payload).map_err(|e| e.to_string())?;
            let marker = payload.join(".backup-target.json");
            let _ = fs::remove_file(&marker);
            fs::write(
                &marker,
                format!("{{\"destination\": {}}}\n", json_escape(&target_r.to_string_lossy())),
            )
            .map_err(|e| e.to_string())?;
            fs::rename(&payload, &b).map_err(|e| e.to_string())?;
            let _ = fs::remove_dir_all(&pending);
            backup = Some(b);
        }

        let displaced = workspace.join("previous");
        if any_symlink_in_chain(target) {
            let _ = fs::remove_dir_all(&workspace);
            return Err("target became a symlink during staging".into());
        }
        let activate = (|| -> Result<(), String> {
            if target_r.exists() {
                fs::rename(&target_r, &displaced).map_err(|e| e.to_string())?;
            }
            fs::rename(&stage, &target_r).map_err(|e| e.to_string())?;
            if fs::read(target_r.join("SKILL.md")).unwrap_or_default() != expected_skill {
                return Err("activation read-back mismatch: SKILL.md".into());
            }
            if fs::read(target_r.join("VERSION")).unwrap_or_default() != expected_ver {
                return Err("activation read-back mismatch: VERSION".into());
            }
            if fs::read(target_r.join(".install-provenance.json")).unwrap_or_default() != expected_prov {
                return Err("activation read-back mismatch: .install-provenance.json".into());
            }
            Ok(())
        })();
        if let Err(original) = activate {
            if !stage.exists() && target_r.exists() {
                let _ = fs::rename(&target_r, workspace.join("failed-package"));
            }
            if displaced.exists() {
                let _ = fs::rename(&displaced, &target_r);
            }
            let _ = fs::remove_dir_all(&workspace);
            return Err(original);
        }
        println!(
            "Installed {}: {} ({})",
            kind,
            target_r.display(),
            if skip_checks { "UNVERIFIED" } else { "VALIDATED" }
        );
        if let Some(b) = backup {
            println!("Backup: {}", b.display());
        }
        let _ = fs::remove_dir_all(&workspace);
        Ok(())
    })();

    let _ = fs::remove_dir(&lock);
    result
}

fn rollback(target: &Path, kind: &str, skip_checks: bool) -> Result<(), String> {
    if any_symlink_in_chain(target) {
        return Err("refusing symlink target".into());
    }
    let target_r = resolve(target);
    let home = resolve(&hermes_home());
    let key = {
        let h = sha256_hex(target_r.to_string_lossy().as_bytes());
        h.chars().take(20).collect::<String>()
    };
    let backups = home.join("backups").join(kind).join(&key);
    let mut candidates: Vec<PathBuf> = Vec::new();
    if backups.is_dir() {
        for entry in fs::read_dir(&backups).map_err(|e| e.to_string())? {
            let entry = entry.map_err(|e| e.to_string())?;
            candidates.push(entry.path());
        }
    }
    candidates.sort_by_key(|p| {
        fs::symlink_metadata(p)
            .and_then(|m| m.modified())
            .ok()
            .and_then(|t| t.duration_since(UNIX_EPOCH).ok())
            .map(|d| d.as_nanos())
            .unwrap_or(0)
    });
    candidates.reverse();
    let mut backup = None;
    for candidate in candidates {
        let marker = candidate.join(".backup-target.json");
        if is_symlink(&candidate) || !candidate.is_dir() || is_symlink(&marker) {
            continue;
        }
        if let Ok(text) = fs::read_to_string(&marker) {
            let needle = format!("\"destination\": {}", json_escape(&target_r.to_string_lossy()));
            if text.contains(&needle) {
                backup = Some(candidate);
                break;
            }
        }
    }
    let backup = backup.ok_or_else(|| {
        format!(
            "no target-bound backup for {}; legacy backups require manual review",
            target_r.display()
        )
    })?;
    install(&backup, target, kind, skip_checks)
}

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.iter().any(|a| a == "-h" || a == "--help") {
        usage();
        return;
    }
    let mut skip = false;
    let mut roll = false;
    let mut positional: Vec<String> = Vec::new();
    for a in args.iter().skip(1) {
        if a == "--skip-checks" {
            skip = true;
        } else if a == "--rollback" {
            roll = true;
        } else if a.starts_with('-') {
            usage();
            std::process::exit(2);
        } else {
            positional.push(a.clone());
        }
    }
    if positional.len() != 3 {
        usage();
        std::process::exit(2);
    }
    let source = PathBuf::from(&positional[0]);
    let target = positional[1].clone();
    let kind = positional[2].clone();
    if !matches!(kind.as_str(), "neon-genie" | "sigil-forge" | "hyperlex") {
        usage();
        std::process::exit(2);
    }
    if target.trim().is_empty() {
        eprintln!("Installation failed: empty target");
        std::process::exit(1);
    }
    let outcome = if roll {
        rollback(Path::new(&target), &kind, skip)
    } else {
        install(&source, Path::new(&target), &kind, skip)
    };
    if let Err(e) = outcome {
        eprintln!("Installation failed: {}", e);
        std::process::exit(1);
    }
}
