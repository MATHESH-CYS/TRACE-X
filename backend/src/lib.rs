pub mod ai;
pub mod config;
pub mod correlation;
pub mod db;
pub mod errors;
pub mod extraction;
pub mod forensics;
pub mod graph;
pub mod parsers;
pub mod reports;
pub mod routes;
pub mod security;
pub mod services;
pub mod timeline;

use axum::http::{HeaderValue, Method};
use axum::Router;
use sqlx::PgPool;
use tower_http::cors::CorsLayer;
use tower_http::trace::TraceLayer;

use crate::config::AppConfig;

#[derive(Clone)]
pub struct AppState {
    pub pool: PgPool,
    pub config: AppConfig,
}

pub fn create_router(state: AppState) -> Router {
    let origins: Vec<HeaderValue> = state
        .config
        .cors_origins
        .iter()
        .filter_map(|o| HeaderValue::from_str(o).ok())
        .collect();

    let cors = CorsLayer::new()
        .allow_origin(origins)
        .allow_methods([Method::GET, Method::POST, Method::PATCH, Method::PUT, Method::OPTIONS])
        .allow_headers([
            axum::http::header::CONTENT_TYPE,
            axum::http::header::ACCEPT,
            axum::http::header::AUTHORIZATION,
        ]);

    let api_v1 = Router::new()
        .merge(routes::health::router())
        .merge(routes::auth::router())
        .merge(routes::cases::router())
        .merge(routes::evidence::router())
        .merge(routes::analysis::router())
        .merge(correlation::router())
        .merge(timeline::router())
        .merge(forensics::router())
        .merge(graph::router())
        .merge(reports::router())
        .merge(ai::router());

    Router::new()
        .nest(&state.config.api_v1_prefix, api_v1)
        .layer(cors)
        .layer(TraceLayer::new_for_http())
        .with_state(state)
}
