use axum::{
    routing::{get, post},
    Json, Router,
    extract::Extension,
    response::IntoResponse,
};
use serde::{Deserialize, Serialize};
use std::net::SocketAddr;
use std::sync::Arc;

#[derive(Serialize)]
struct Status { daemon: &'static str, faculties: Vec<&'static str> }

async fn status(Extension(state): Extension<Arc<AppState>>) -> Json<Status> {
    Json(Status { daemon: "running", faculties: state.faculties.clone() })
}
#[derive(Clone)]
struct AppState { faculties: Vec<&'static str> }

#[tokio::main]
async fn main() {
    let state = Arc::new(AppState { faculties: vec!["sca", "shell‑setup", "vscode‑bridge", "scribe"] });
    let api = Router::new()
        .route("/api/status", get(status))
        .layer(Extension(state));
    let static_files = tower_http::services::ServeDir::new("./static");
    let app = Router::new()
        .nest("/api", api)
        .fallback_service(static_files);
    let addr = SocketAddr::from(([127, 0, 0, 1], 8080));
    println!("🕸️  Guardian Web UI listening on http://{addr}");
    axum::Server::bind(&addr).serve(app.into_make_service()).await.unwrap();
}
