use serde_json::json;
use worker::{Request, Response, Result, RouteContext, console_error};

fn identity(context: &RouteContext<()>) -> Option<(String, String)> {
    let release = context.var("REHEARSAL_RELEASE").ok()?.to_string();
    if let Some(compiled) = option_env!("WASM_REHEARSAL_BUILD") {
        if release != compiled {
            return None;
        }
    }
    let hash = context.var("REHEARSAL_WASM_SHA256").ok()?.to_string();
    ((release == "A" || release == "B") && hash.len() == 64).then_some((release, hash))
}

pub fn version(_request: Request, context: RouteContext<()>) -> Result<Response> {
    let Some((release, wasm_sha256)) = identity(&context) else {
        return Response::error("rehearsal disabled", 404);
    };
    Response::from_json(&json!({ "release": release, "wasm_sha256": wasm_sha256 }))
}

pub fn workload(request: Request, context: RouteContext<()>) -> Result<Response> {
    let Some((release, wasm_sha256)) = identity(&context) else {
        return Response::error("rehearsal disabled", 404);
    };
    let Some(request_id) = request.headers().get("x-request-id")? else {
        return Response::error("request ID required", 400);
    };
    if request_id.is_empty() || request_id.len() > 40
        || !request_id.bytes().all(|byte| byte.is_ascii_alphanumeric() || byte == b'-')
    {
        return Response::error("invalid request ID", 400);
    }
    let input = if release == "A" { "42" } else { "fixture-error" };
    match input.parse::<u32>() {
        Ok(value) => Response::from_json(&json!({ "value": value, "request_id": request_id })),
        Err(_) => {
            let event = json!({
                "event": "wasm_guest_error",
                "request_id": request_id,
                "release": release,
                "wasm_sha256": wasm_sha256,
                "stage": "guest_execution",
                "error_code": "fixture_parse_error",
            });
            console_error!("WASM_RELEASE_EVENT {}", event);
            Ok(Response::from_json(&json!({
                "request_id": request_id, "error": "fixture_parse_error"
            }))?.with_status(500))
        }
    }
}
