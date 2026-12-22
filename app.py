from __future__ import annotations

import json
import os
import sqlite3
from collections import defaultdict, deque
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "data.sqlite3"
SCHEMA_PATH = ROOT / "schema.sql"


def connect(db_path: Path | str = DB_PATH) -> sqlite3.Connection:
    db = sqlite3.connect(db_path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def calculate_fifo(receipts: list[dict], sales: list[dict]):
    """Return FIFO allocations and remaining lots, ordered by product and event date."""
    lots: dict[int, deque] = defaultdict(deque)
    allocations = []
    receipt_rows = sorted(receipts, key=lambda x: (x["date"], x["id"]))
    sale_rows = sorted(sales, key=lambda x: (x["date"], x["id"]))
    receipt_index = 0

    for sale in sale_rows:
        while receipt_index < len(receipt_rows) and receipt_rows[receipt_index]["date"] <= sale["date"]:
            receipt = receipt_rows[receipt_index]
            lots[receipt["product_id"]].append({
                "receipt_id": receipt["id"],
                "quantity": int(receipt["quantity"]),
                "unit_cost": int(receipt["unit_cost"]),
            })
            receipt_index += 1

        product_lots = lots[sale["product_id"]]
        required = int(sale["quantity"])
        available = sum(lot["quantity"] for lot in product_lots)
        if available < required:
            raise ValueError(
                f"Недостаточно остатка для продажи #{sale['id']}: "
                f"нужно {required}, доступно {available} шт. на {sale['date']}"
            )
        while required:
            lot = product_lots[0]
            taken = min(required, lot["quantity"])
            allocations.append({
                "sale_id": sale["id"],
                "receipt_id": lot["receipt_id"],
                "quantity": taken,
                "unit_cost": lot["unit_cost"],
            })
            lot["quantity"] -= taken
            required -= taken
            if lot["quantity"] == 0:
                product_lots.popleft()

    remaining = {product_id: list(product_lots) for product_id, product_lots in lots.items()}
    # Add lots received after the final sale.
    for receipt in receipt_rows[receipt_index:]:
        remaining.setdefault(receipt["product_id"], []).append({
            "receipt_id": receipt["id"],
            "quantity": int(receipt["quantity"]),
            "unit_cost": int(receipt["unit_cost"]),
        })
    return allocations, remaining


def rebuild_fifo(db: sqlite3.Connection):
    receipts = [dict(row) for row in db.execute("SELECT id, product_id, date, quantity, unit_cost FROM receipts ORDER BY date, id")]
    sales = [dict(row) for row in db.execute("SELECT id, product_id, date, quantity FROM sales ORDER BY date, id")]
    allocations, _ = calculate_fifo(receipts, sales)
    db.execute("DELETE FROM fifo_allocations")
    db.executemany(
        "INSERT INTO fifo_allocations(sale_id, receipt_id, quantity, unit_cost) VALUES (:sale_id, :receipt_id, :quantity, :unit_cost)",
        allocations,
    )
    return allocations


def seed_database(db: sqlite3.Connection):
    if db.execute("SELECT COUNT(*) FROM products").fetchone()[0]:
        return
    db.execute("INSERT INTO products(name, sku) VALUES ('Товар А', 'SKU-A'), ('Товар Б', 'SKU-B')")
    db.execute("INSERT INTO marketplaces(name) VALUES ('Ozon'), ('Wildberries')")
    db.execute("INSERT INTO marketplace_listings(product_id, marketplace_id, external_sku) VALUES (1, 1, 'OZN-A-001'), (1, 2, 'WB-A-001'), (2, 1, 'OZN-B-001')")
    db.executemany(
        "INSERT INTO receipts(date, product_id, quantity, unit_cost, supplier) VALUES (?, ?, ?, ?, ?)",
        [("2026-12-01", 1, 1, 800, "Поставщик 1"), ("2026-12-03", 1, 3, 1000, "Поставщик 1"), ("2026-12-04", 2, 5, 600, "Поставщик 2")],
    )
    sales = [
        ("2026-12-05", 1, 1, 2, 1500),
        ("2026-12-06", 1, 2, 1, 1500),
        ("2026-12-07", 2, 1, 2, 1200),
    ]
    for sale_date, product_id, marketplace_id, quantity, unit_price in sales:
        cur = db.execute(
            "INSERT INTO sales(date, product_id, marketplace_id, quantity, unit_price, external_id) VALUES (?, ?, ?, ?, ?, ?)",
            (sale_date, product_id, marketplace_id, quantity, unit_price, f"DEMO-{sale_date}-{product_id}-{marketplace_id}"),
        )
        sale_id = cur.lastrowid
        expenses = {
            (1, 1): (300, 100, 150),
            (1, 2): (150, 50, 100),
            (2, 1): (240, 120, 80),
        }[(product_id, marketplace_id)]
        db.execute(
            "INSERT INTO sale_expenses(sale_id, commission, logistics, advertising) VALUES (?, ?, ?, ?)",
            (sale_id, *expenses),
        )
    rebuild_fifo(db)
    db.commit()


def init_db(db_path: Path | str = DB_PATH):
    db = connect(db_path)
    db.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    seed_database(db)
    db.close()


def _rows(db, sql, params=()):
    return [dict(row) for row in db.execute(sql, params).fetchall()]


def get_dashboard_data(db: sqlite3.Connection, date_from="2026-12-01", date_to="2026-12-31"):
    if date_from > date_to:
        raise ValueError("Начало периода не может быть позже окончания")
    all_receipts = _rows(db, "SELECT * FROM receipts ORDER BY date, id")
    all_sales = _rows(db, "SELECT * FROM sales ORDER BY date, id")
    all_allocations, _ = calculate_fifo(all_receipts, all_sales)
    cost_by_sale = defaultdict(int)
    for item in all_allocations:
        cost_by_sale[item["sale_id"]] += item["quantity"] * item["unit_cost"]

    products = {r["id"]: r["name"] for r in _rows(db, "SELECT id, name FROM products")}
    marketplaces = {r["id"]: r["name"] for r in _rows(db, "SELECT id, name FROM marketplaces")}
    period_sales = [s for s in all_sales if date_from <= s["date"] <= date_to]
    expenses = _rows(db, "SELECT e.*, s.date, s.product_id, s.marketplace_id FROM sale_expenses e JOIN sales s ON s.id=e.sale_id WHERE s.date BETWEEN ? AND ?", (date_from, date_to))
    revenue = sum(s["quantity"] * s["unit_price"] for s in period_sales)
    cogs = sum(cost_by_sale[s["id"]] for s in period_sales)
    commission = sum(e["commission"] for e in expenses)
    logistics = sum(e["logistics"] for e in expenses)
    advertising = sum(e["advertising"] for e in expenses)
    total_expenses = commission + logistics + advertising
    profit = revenue - cogs - total_expenses

    # Stock is valued as of the selected period end, after all sales on that date.
    receipts_until = [r for r in all_receipts if r["date"] <= date_to]
    sales_until = [s for s in all_sales if s["date"] <= date_to]
    _, remaining = calculate_fifo(receipts_until, sales_until)
    stock = []
    for product_id, lots in remaining.items():
        qty = sum(l["quantity"] for l in lots)
        value = sum(l["quantity"] * l["unit_cost"] for l in lots)
        stock.append({"product": products.get(product_id, "?"), "product_id": product_id, "quantity": qty, "value": value, "lots": lots})
    stock.sort(key=lambda x: x["product_id"])

    by_product = {}
    for s in period_sales:
        p = by_product.setdefault(s["product_id"], {"product": products[s["product_id"]], "revenue": 0, "cogs": 0, "expenses": 0, "profit": 0, "units": 0})
        p["revenue"] += s["quantity"] * s["unit_price"]
        p["cogs"] += cost_by_sale[s["id"]]
        p["units"] += s["quantity"]
    for e in expenses:
        by_product[e["product_id"]]["expenses"] += e["commission"] + e["logistics"] + e["advertising"]
    for p in by_product.values():
        p["profit"] = p["revenue"] - p["cogs"] - p["expenses"]
        p["margin"] = round(p["profit"] / p["revenue"] * 100, 1) if p["revenue"] else 0

    by_marketplace = {}
    for s in period_sales:
        m = by_marketplace.setdefault(s["marketplace_id"], {"marketplace": marketplaces[s["marketplace_id"]], "revenue": 0, "cogs": 0, "expenses": 0, "profit": 0, "units": 0})
        m["revenue"] += s["quantity"] * s["unit_price"]
        m["cogs"] += cost_by_sale[s["id"]]
        m["units"] += s["quantity"]
    for e in expenses:
        by_marketplace[e["marketplace_id"]]["expenses"] += e["commission"] + e["logistics"] + e["advertising"]
    for m in by_marketplace.values():
        m["profit"] = m["revenue"] - m["cogs"] - m["expenses"]
        m["margin"] = round(m["profit"] / m["revenue"] * 100, 1) if m["revenue"] else 0

    daily = defaultdict(int)
    for s in period_sales:
        daily[s["date"]] += s["quantity"] * s["unit_price"]
    receipt_by_id = {r["id"]: r for r in all_receipts}
    fifo_by_sale = defaultdict(list)
    for allocation in all_allocations:
        receipt = receipt_by_id[allocation["receipt_id"]]
        fifo_by_sale[allocation["sale_id"]].append({**allocation, "receipt_date": receipt["date"]})
    sale_details = []
    for s in period_sales:
        exp = next((e for e in expenses if e["sale_id"] == s["id"]), {"commission": 0, "logistics": 0, "advertising": 0})
        sale_details.append({
            **s,
            "product": products[s["product_id"]],
            "marketplace": marketplaces[s["marketplace_id"]],
            "revenue": s["quantity"] * s["unit_price"],
            "cogs": cost_by_sale[s["id"]],
            "commission": exp["commission"],
            "logistics": exp["logistics"],
            "advertising": exp["advertising"],
            "profit": s["quantity"] * s["unit_price"] - cost_by_sale[s["id"]] - exp["commission"] - exp["logistics"] - exp["advertising"],
            "fifo_allocations": fifo_by_sale[s["id"]],
        })
    receipt_details = _rows(db, "SELECT r.*, p.name AS product FROM receipts r JOIN products p ON p.id=r.product_id WHERE r.date BETWEEN ? AND ? ORDER BY r.date DESC, r.id DESC", (date_from, date_to))
    return {
        "period": {"from": date_from, "to": date_to},
        "kpis": {"revenue": revenue, "cogs": cogs, "expenses": total_expenses, "commission": commission, "logistics": logistics, "advertising": advertising, "profit": profit, "margin": round(profit / revenue * 100, 1) if revenue else 0, "units": sum(s["quantity"] for s in period_sales), "stock_value": sum(s["value"] for s in stock), "stock_units": sum(s["quantity"] for s in stock)},
        "stock": stock,
        "products": list(by_product.values()),
        "marketplaces": list(by_marketplace.values()),
        "daily": [{"date": k, "revenue": v} for k, v in sorted(daily.items())],
        "sales": sale_details,
        "receipts": receipt_details,
    }


class Handler(BaseHTTPRequestHandler):
    def _json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        return json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"{}")

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/health":
            self._json({"status": "ok"})
            return
        if parsed.path == "/api/dashboard":
            q = parse_qs(parsed.query)
            start = q.get("from", ["2026-12-01"])[0]
            end = q.get("to", ["2026-12-31"])[0]
            db = connect()
            try:
                self._json(get_dashboard_data(db, start, end))
            except Exception as exc:
                self._json({"error": str(exc)}, 400)
            finally:
                db.close()
            return
        if parsed.path == "/api/meta":
            db = connect()
            self._json({"products": _rows(db, "SELECT id, name FROM products ORDER BY id"), "marketplaces": _rows(db, "SELECT id, name FROM marketplaces ORDER BY id")})
            db.close()
            return
        if parsed.path.startswith("/api/"):
            self._json({"error": "Маршрут не найден"}, 404)
            return
        rel = "index.html" if parsed.path in ("/", "") else parsed.path.lstrip("/")
        static_root = (ROOT / "static").resolve()
        target = (static_root / rel).resolve()
        if static_root not in target.parents or not target.is_file():
            self.send_error(404)
            return
        content = target.read_bytes()
        mime = "text/html; charset=utf-8" if target.suffix == ".html" else "text/css; charset=utf-8" if target.suffix == ".css" else "application/javascript; charset=utf-8" if target.suffix == ".js" else "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_POST(self):
        if os.environ.get("DEMO_READ_ONLY", "0") == "1":
            self._json({"error": "Публичная демонстрация доступна только для чтения"}, 403)
            return
        if self.path not in ("/api/receipts", "/api/sales"):
            self._json({"error": "Маршрут не найден"}, 404)
            return
        payload = self._body()
        db = connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            if self.path == "/api/receipts":
                quantity, unit_cost = int(payload["quantity"]), int(payload["unit_cost"])
                if quantity <= 0 or unit_cost < 0:
                    raise ValueError("Количество должно быть положительным, цена не может быть отрицательной")
                db.execute("INSERT INTO receipts(date, product_id, quantity, unit_cost, supplier) VALUES (?, ?, ?, ?, ?)", (payload["date"], int(payload["product_id"]), quantity, unit_cost, payload.get("supplier", "")))
            else:
                quantity, unit_price = int(payload["quantity"]), int(payload["unit_price"])
                if quantity <= 0 or unit_price < 0:
                    raise ValueError("Количество должно быть положительным, цена не может быть отрицательной")
                cur = db.execute("INSERT INTO sales(date, product_id, marketplace_id, quantity, unit_price, external_id) VALUES (?, ?, ?, ?, ?, ?)", (payload["date"], int(payload["product_id"]), int(payload["marketplace_id"]), quantity, unit_price, None))
                sale_id = cur.lastrowid
                db.execute("INSERT INTO sale_expenses(sale_id, commission, logistics, advertising) VALUES (?, ?, ?, ?)", (sale_id, int(payload.get("commission", 0)), int(payload.get("logistics", 0)), int(payload.get("advertising", 0))))
            rebuild_fifo(db)
            db.commit()
            self._json({"ok": True})
        except (ValueError, KeyError, TypeError, sqlite3.IntegrityError) as exc:
            db.rollback()
            self._json({"error": str(exc)}, 400)
        finally:
            db.close()

    def log_message(self, fmt, *args):
        print(f"[{self.log_date_time_string()}] {fmt % args}")


def main():
    init_db()
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8765"))
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"EXPIM Analytics: http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
