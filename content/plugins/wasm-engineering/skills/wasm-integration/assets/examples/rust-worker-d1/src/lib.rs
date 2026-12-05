mod release;

use serde::{Deserialize, Serialize};
use wasm_bindgen::JsValue;
use worker::{Context, Env, Request, Response, Result, RouteContext, Router, event};

#[derive(Deserialize, Serialize)]
struct Record {
    value: String,
}

fn record_key(context: &RouteContext<()>) -> Option<&str> {
    context.param("key").map(String::as_str).filter(|key| {
        !key.is_empty()
            && key.len() <= 40
            && key.bytes().all(|byte| byte.is_ascii_alphanumeric() || byte == b'-')
    })
}

async fn read_record(_request: Request, context: RouteContext<()>) -> Result<Response> {
    let Some(key) = record_key(&context) else {
        return Response::error("invalid key", 400);
    };
    let record = context
        .d1("DB")?
        .prepare("SELECT value FROM records WHERE key = ?1")
        .bind(&[JsValue::from_str(key)])?
        .first::<Record>(None)
        .await?;
    match record {
        Some(record) => Response::from_json(&record),
        None => Response::error("record not found", 404),
    }
}

async fn write_record(mut request: Request, context: RouteContext<()>) -> Result<Response> {
    let Some(key) = record_key(&context) else {
        return Response::error("invalid key", 400);
    };
    let record: Record = match request.json::<Record>().await {
        Ok(record) if !record.value.is_empty() && record.value.len() <= 256 => record,
        _ => return Response::error("invalid record", 400),
    };
    let sql = match option_env!("WASM_REHEARSAL_BUILD") {
        Some("B") => "INSERT INTO records (key, value, writer) VALUES (?1, ?2, 'B')
                      ON CONFLICT(key) DO UPDATE SET value = excluded.value, writer = excluded.writer",
        _ => "INSERT INTO records (key, value) VALUES (?1, ?2)
              ON CONFLICT(key) DO UPDATE SET value = excluded.value",
    };
    let result = context
        .d1("DB")?
        .prepare(sql)
        .bind(&[JsValue::from_str(key), JsValue::from_str(&record.value)])?
        .run()
        .await?;
    if !result.success() {
        return Response::error("write failed", 500);
    }
    Response::from_json(&record)
}

#[event(fetch)]
pub async fn fetch(request: Request, env: Env, _context: Context) -> Result<Response> {
    Router::new()
        .get("/health", |_, _| Response::ok("ready"))
        .get("/version", release::version)
        .get("/rehearsal/workload", release::workload)
        .get_async("/records/:key", read_record)
        .put_async("/records/:key", write_record)
        .run(request, env)
        .await
}
