"""
Offline-First Local POS Desktop Server for Cherry Peri Fast Food.
Runs locally on the cashier's PC with local SQLite (pos_local.db) and local /static/items/*.jpg images.
Zero dependency on chatbot.py or any AI/LLM. Syncs with cloud backend when internet is available.
"""
import asyncio
import json
import os
import random
import sqlite3
import time
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from menu import MENU, get_item_image_url
from pos_view import render_pos_html

DB_PATH = os.getenv("POS_LOCAL_DB", "pos_local.db")
CLOUD_POS_URL = os.getenv("CLOUD_POS_URL", "https://whats-app-bot-jet.vercel.app").rstrip("/")
POS_PORT = int(os.getenv("POS_LOCAL_PORT", "8081"))

sync_state = {
    "online": False,
    "last_sync": None,
    "last_error": None,
}


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_local_db():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS orders (
            order_id TEXT PRIMARY KEY,
            customer_name TEXT,
            phone TEXT,
            address TEXT,
            items_json TEXT,
            total INTEGER DEFAULT 0,
            order_type TEXT DEFAULT 'walkin',
            status TEXT DEFAULT 'confirmed',
            source TEXT DEFAULT 'pos',
            created_at TEXT,
            updated_at TEXT
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS sync_queue (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            action TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS menu_items (
            item_id TEXT PRIMARY KEY,
            category TEXT,
            name TEXT,
            price INTEGER,
            special_price INTEGER,
            image_path TEXT
        )
        """
    )
    # Seed local menu items with local file paths (no binary blobs)
    for cat_key, cat_data in MENU.items():
        for it in cat_data.get("items", []):
            img_path = get_item_image_url(it.get("id", ""), cat_key, it.get("name", ""))
            cur.execute(
                """
                INSERT OR REPLACE INTO menu_items (item_id, category, name, price, special_price, image_path)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    it.get("id", ""),
                    cat_key,
                    it.get("name", ""),
                    int(it.get("price", 0) or 0),
                    int(it.get("special_price") or 0) if it.get("special_price") else None,
                    img_path,
                ),
            )
    conn.commit()
    conn.close()


def enqueue_sync(action: str, payload: dict):
    conn = get_conn()
    conn.execute(
        "INSERT INTO sync_queue (action, payload_json, created_at) VALUES (?, ?, ?)",
        (action, json.dumps(payload), datetime.utcnow().isoformat()),
    )
    conn.commit()
    conn.close()


async def sync_loop():
    """Background sync: flush offline queue to cloud & pull newly confirmed WhatsApp/web orders."""
    while True:
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                # 1. Flush offline queue
                conn = get_conn()
                queued = conn.execute("SELECT id, action, payload_json FROM sync_queue ORDER BY id ASC").fetchall()
                conn.close()
                for row in queued:
                    payload = json.loads(row["payload_json"])
                    ok = False
                    if row["action"] == "create_order":
                        r = await client.post(f"{CLOUD_POS_URL}/api/pos/order", json=payload)
                        ok = r.status_code < 400
                    elif row["action"] == "update_status":
                        oid = payload.get("order_id", "")
                        r = await client.post(
                            f"{CLOUD_POS_URL}/api/orders/{oid}/status",
                            json={"status": payload.get("status", "confirmed")},
                        )
                        ok = r.status_code < 400
                    if ok:
                        c2 = get_conn()
                        c2.execute("DELETE FROM sync_queue WHERE id = ?", (row["id"],))
                        c2.commit()
                        c2.close()

                # 2. Pull confirmed WhatsApp/web orders from cloud
                res = await client.get(f"{CLOUD_POS_URL}/api/orders")
                if res.status_code == 200:
                    data = res.json()
                    orders = data.get("orders", data) if isinstance(data, dict) else data
                    if isinstance(orders, list):
                        c3 = get_conn()
                        for o in orders:
                            oid = o.get("order_id") or o.get("id")
                            if not oid:
                                continue
                            items_val = o.get("items") or o.get("items_json") or []
                            if not isinstance(items_val, str):
                                items_val = json.dumps(items_val)
                            c3.execute(
                                """
                                INSERT OR IGNORE INTO orders
                                (order_id, customer_name, phone, address, items_json, total, order_type, status, source, created_at, updated_at)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                                """,
                                (
                                    oid,
                                    o.get("customer_name", "Customer"),
                                    o.get("phone", ""),
                                    o.get("address", ""),
                                    items_val,
                                    int(o.get("total", 0) or 0),
                                    o.get("order_type", "delivery"),
                                    o.get("status", "confirmed"),
                                    o.get("source", "whatsapp"),
                                    o.get("created_at") or datetime.utcnow().isoformat(),
                                    o.get("updated_at") or datetime.utcnow().isoformat(),
                                ),
                            )
                        c3.commit()
                        c3.close()
                sync_state["online"] = True
                sync_state["last_sync"] = datetime.utcnow().strftime("%H:%M:%S")
                sync_state["last_error"] = None
        except Exception as exc:
            sync_state["online"] = False
            sync_state["last_error"] = str(exc)
        await asyncio.sleep(5)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_local_db()
    task = asyncio.create_task(sync_loop())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(title="Cherry Peri Offline-First POS", lifespan=lifespan)

if os.path.isdir("static"):
    app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/", response_class=HTMLResponse)
@app.get("/pos", response_class=HTMLResponse)
async def pos_page():
    return HTMLResponse(content=render_pos_html())


@app.get("/api/sync/status")
async def get_sync_status():
    conn = get_conn()
    pending = conn.execute("SELECT COUNT(*) FROM sync_queue").fetchone()[0]
    conn.close()
    return {
        "online": sync_state["online"],
        "pending_sync": pending,
        "last_sync": sync_state["last_sync"],
    }


@app.get("/api/menu")
async def get_local_menu():
    categories = []
    for cat_key, cat_data in MENU.items():
        items = []
        for it in cat_data.get("items", []):
            items.append({
                **it,
                "image": get_item_image_url(it.get("id", ""), cat_key, it.get("name", "")),
            })
        categories.append({"key": cat_key, "name": cat_data.get("name", cat_key), "items": items})
    return {"categories": categories}


@app.get("/api/orders")
async def get_local_orders():
    conn = get_conn()
    rows = conn.execute("SELECT * FROM orders ORDER BY created_at DESC LIMIT 200").fetchall()
    conn.close()
    orders = []
    for r in rows:
        d = dict(r)
        try:
            d["items"] = json.loads(d.get("items_json") or "[]")
        except Exception:
            d["items"] = []
        orders.append(d)
    return {"orders": orders}


@app.post("/api/pos/order")
async def create_local_pos_order(request: Request):
    body = await request.json()
    items = body.get("items") or []
    if not items:
        raise HTTPException(status_code=400, detail="Cart is empty")
    order_id = body.get("order_id") or f"#POS-{random.randint(1000, 9999)}"
    total = int(body.get("total") or sum(int(i.get("price", 0)) * int(i.get("quantity", 1)) for i in items))
    now_iso = datetime.utcnow().isoformat()
    order_row = {
        "order_id": order_id,
        "customer_name": body.get("customer_name") or "Walk-in Customer",
        "phone": body.get("phone") or "",
        "address": body.get("address") or "Counter / Takeaway",
        "items": items,
        "total": total,
        "order_type": body.get("order_type") or "walkin",
        "status": "confirmed",
        "source": "pos",
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    conn = get_conn()
    conn.execute(
        """
        INSERT OR REPLACE INTO orders
        (order_id, customer_name, phone, address, items_json, total, order_type, status, source, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            order_row["order_id"],
            order_row["customer_name"],
            order_row["phone"],
            order_row["address"],
            json.dumps(items),
            total,
            order_row["order_type"],
            "confirmed",
            "pos",
            now_iso,
            now_iso,
        ),
    )
    conn.commit()
    conn.close()
    enqueue_sync("create_order", order_row)
    return {"status": "ok", "order_id": order_id, "total": total, "offline_saved": True}


@app.post("/api/orders/{order_id}/status")
async def update_local_order_status(order_id: str, request: Request):
    body = await request.json()
    new_status = body.get("status", "confirmed")
    now_iso = datetime.utcnow().isoformat()
    conn = get_conn()
    conn.execute("UPDATE orders SET status = ?, updated_at = ? WHERE order_id = ?", (new_status, now_iso, order_id))
    conn.commit()
    conn.close()
    enqueue_sync("update_status", {"order_id": order_id, "status": new_status})
    return {"status": "ok", "order_id": order_id, "new_status": new_status}


@app.get("/api/sales/stats")
async def get_local_sales_stats():
    conn = get_conn()
    rows = conn.execute("SELECT total, status, created_at FROM orders").fetchall()
    conn.close()
    today = datetime.utcnow().strftime("%Y-%m-%d")
    today_sales = sum(int(r["total"] or 0) for r in rows if (r["created_at"] or "").startswith(today) and r["status"] != "cancelled")
    total_sales = sum(int(r["total"] or 0) for r in rows if r["status"] != "cancelled")
    return {"today_sales": today_sales, "total_sales": total_sales, "total_orders": len(rows)}


if __name__ == "__main__":
    import uvicorn
    print(f"🖥️ Cherry Peri Offline-First POS starting on http://127.0.0.1:{POS_PORT}/pos")
    uvicorn.run("pos_local_app:app", host="127.0.0.1", port=POS_PORT, reload=False)
