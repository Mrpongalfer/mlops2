use clap::{Parser, Subcommand};
use std::process::Command;
use std::path::Path;

#[derive(Parser)]
#[command(name = "guardianctl", version = "0.1.0")]
struct Cli {
    #[command(subcommand)]
    cmd: Commands,
}
#[derive(Subcommand)]
enum Commands {
    List,
    Install { name: String },
    Uninstall { name: String },
    Status { name: String },
    Web,
}
fn main() {
    let args = Cli::parse();
    match args.cmd {
        Commands::List => {
            // read manifests
            let out = Command::new("sh")
                .arg("-c")
                .arg("grep -h '^name:' /etc/guardian.d/charm-store/*.yaml | cut -d' ' -f2")
                .output()
                .expect("list failed");
            println!("{}", String::from_utf8_lossy(&out.stdout));
        }
        Commands::Install { name } => {
            // copy manifest into /etc/guardian.d/charm-store/
            let src = format!("faculties/{}/manifest.yaml", name);
            Command::new("sudo")
                .args(&["cp", &src, "/etc/guardian.d/charm-store/"])
                .status()
                .expect("install failed");
            Command::new("sudo")
                .args(&["systemctl", "restart", "guardian"])
                .status()
                .expect("restart failed");
        }
        Commands::Uninstall { name } => {
            Command::new("sudo")
                .args(&["rm", "-f", &format!("/etc/guardian.d/charm-store/{}.yaml", name)])
                .status()
                .expect("uninstall failed");
            Command::new("sudo")
                .args(&["systemctl", "restart", "guardian"])
                .status()
                .expect("restart failed");
        }
        Commands::Status { name } => {
            let out = Command::new("systemctl")
                .args(&["status", &format!("guardian-faculty-{}", name)])
                .output()
                .expect("status failed");
            println!("{}", String::from_utf8_lossy(&out.stdout));
        }
        Commands::Web => {
            // open the web UI in the default browser
            #[cfg(target_os = "linux")]
            let _ = Command::new("xdg-open")
                .arg("http://localhost:8080")
                .status();
            #[cfg(target_os = "macos")]
            let _ = Command::new("open")
                .arg("http://localhost:8080")
                .status();
        }
    }
}
