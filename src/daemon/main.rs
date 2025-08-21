use anyhow::{Context, Result};
use log::{error, info};
use serde::{Deserialize, Serialize};
use std::{collections::HashMap, fs, path::PathBuf, process::Command, time::Duration};
use systemd_journal_logger::JournalLog;
use tokio::{fs::File, io::AsyncReadExt, time};

#[derive(Debug, Deserialize, Serialize, Clone)]
struct Config {
    version: u8,
    system: System,
    firewall: Option<Firewall>,
    dns: Option<Dns>,
    privacy: Option<Privacy>,
    git: Option<Git>,
    ssh: Option<Ssh>,
    dotfiles: Option<Dotfiles>,
    tailscale: Option<Tailscale>,
    faculties: Option<Vec<Faculty>>,
}
#[derive(Debug, Deserialize, Serialize, Clone)]
struct System { hostname: String, timezone: String, locale: String, packages: Vec<String> }
#[derive(Debug, Deserialize, Serialize, Clone)] struct Firewall { enabled: bool, default_incoming: String, default_outgoing: String, allow: Vec<String>, deny: Vec<String> }
#[derive(Debug, Deserialize, Serialize, Clone)] struct Dns { provider: String, blocklists: Vec<String>, cache_size: String }
#[derive(Debug, Deserialize, Serialize, Clone)] struct Privacy { telemetry: HashMap<String, bool>, browsers: HashMap<String, Browser> }
#[derive(Debug, Deserialize, Serialize, Clone)] struct Browser { profile: String, prefs: Vec<String> }
#[derive(Debug, Deserialize, Serialize, Clone)] struct Git { user: User, signing: Signing, hooks: HashMap<String, String> }
#[derive(Debug, Deserialize, Serialize, Clone)] struct User { name: String, email: String }
#[derive(Debug, Deserialize, Serialize, Clone)] struct Signing { gpg_key: String, commit: bool, tag: bool }
#[derive(Debug, Deserialize, Serialize, Clone)] struct Ssh { enforce_key_auth: bool, allowed_keys: Vec<String>, two_factor: bool }
#[derive(Debug, Deserialize, Serialize, Clone)] struct Dotfiles { repo: String, branch: String, post_apply: String }
#[derive(Debug, Deserialize, Serialize, Clone)] struct Tailscale { auth_key: String, hostname: String, enable_ssh: bool, exit_node: bool, advertised_ports: Vec<String>, magic_dns: bool, acl: Option<String> }
#[derive(Debug, Deserialize, Serialize, Clone)] struct Faculty { name: String, exec: String, restart: Option<String>, sandbox: Option<Sandbox> }
#[derive(Debug, Deserialize, Serialize, Clone)] struct Sandbox { namespaces: Vec<String>, seccomp_profile: Option<String> }

async fn load_config() -> Result<Config> {
    let mut f = File::open("/etc/guardian.d/guardian.yaml").await?;
    let mut buf = String::new();
    f.read_to_string(&mut buf).await?;
    let cfg: Config = serde_yaml::from_str(&buf)?;
    Ok(cfg)
}

/* ----------------------- PACKAGE RECONCILIATION ----------------------- */
async fn reconcile_packages(packages: &[String]) -> Result<()> {
    for pkg in packages {
        // Use the system package manager (apt, dnf, pacman, brew) – auto‑detect
        if cfg!(target_os = "linux") {
            if Command::new("sh")
                .arg("-c")
                .arg(format!("dpkg -s {} >/dev/null 2>&1 || sudo apt-get install -y {}", pkg, pkg))
                .status()?
                .success()
            {}
        } else if cfg!(target_os = "macos") {
            Command::new("brew").args(&["install", pkg]).status()?;
        }
    }
    Ok(())
}

/* ----------------------- FACULTY MANAGEMENT -------------------------- */
fn start_faculty(fac: &Faculty) -> anyhow::Result<()> {
    // systemd‑run sandboxed process
    let mut cmd = Command::new("systemd-run");
    cmd.arg("--scope")
        .arg("--unit")
        .arg(format!("guardian-faculty-{}", fac.name))
        .arg("--property=ProtectSystem=full")
        .arg("--property=PrivateTmp=true")
        .arg("--property=NoNewPrivileges=true")
        .arg("--property=CapabilityBoundingSet=CAP_NET_BIND_SERVICE")
        .arg("--property=DynamicUser=yes")
        .arg("--property=User=guardian")
        .arg("--property=Group=guardian")
        .arg("--property=ReadWritePaths=/var/lib/guardian")
        .arg("--property=Environment=HMAC_SECRET=/var/lib/guardian/secret.key")
        .arg(&fac.exec);
    if let Some(ref sb) = fac.sandbox {
        for ns in &sb.namespaces {
            cmd.arg(format!("--property=Namespace={}", ns));
        }
        if let Some(ref sp) = sb.seccomp_profile {
            cmd.arg(format!("--property=SecureBits={}", sp));
        }
    }
    let status = cmd.status()?;
    if !status.success() {
        anyhow::bail!("Failed to start faculty {}", fac.name);
    }
    Ok(())
}

/* ----------------------- MAIN LOOP --------------------------------- */
#[tokio::main]
async fn main() -> anyhow::Result<()> {
    JournalLog::default().install().unwrap();
    info!("Guardian daemon starting");
    let mut cfg = load_config().await?;
    reconcile_packages(&cfg.system.packages).await?;
    // start faculties
    if let Some(ref facs) = cfg.faculties {
        for f in facs {
            start_faculty(f)?;
        }
    }
    // periodic reconcile (30 s)
    let mut ticker = time::interval(Duration::from_secs(30));
    loop {
        ticker.tick().await;
        cfg = load_config().await?;
        reconcile_packages(&cfg.system.packages).await?;
        // TODO: add firewall/DNS reconcilers here
    }
}
