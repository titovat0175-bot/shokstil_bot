import sqlite3
from config import DB_PATH, CATEGORIES


def _connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with _connect() as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                price REAL NOT NULL,
                photo_file_id TEXT
            );

            CREATE TABLE IF NOT EXISTS variants (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                size TEXT NOT NULL,
                color TEXT NOT NULL,
                quantity INTEGER NOT NULL DEFAULT 0,
                UNIQUE(product_id, size, color),
                FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                username TEXT,
                customer_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                address TEXT NOT NULL,
                total REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'new',
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );

            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                product_name TEXT NOT NULL,
                size TEXT NOT NULL,
                color TEXT NOT NULL,
                quantity INTEGER NOT NULL,
                price REAL NOT NULL,
                FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS stock_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_name TEXT NOT NULL,
                size TEXT NOT NULL,
                color TEXT NOT NULL,
                delta INTEGER NOT NULL,
                reason TEXT NOT NULL,
                order_id INTEGER,
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );

            CREATE TABLE IF NOT EXISTS user_profiles (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                customer_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                address TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );

            CREATE TABLE IF NOT EXISTS preorders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                variant_id INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                notified INTEGER NOT NULL DEFAULT 0,
                UNIQUE(user_id, variant_id),
                FOREIGN KEY (variant_id) REFERENCES variants(id) ON DELETE CASCADE
            );
            """
        )
        _migrate(db)
        count = db.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        if count == 0:
            _seed_demo(db)


def _migrate(db: sqlite3.Connection) -> None:
    cols = {row[1] for row in db.execute("PRAGMA table_info(variants)").fetchall()}
    if "expected" not in cols:
        db.execute(
            "ALTER TABLE variants ADD COLUMN expected INTEGER NOT NULL DEFAULT 0"
        )
    if "photo_file_id" not in cols:
        db.execute("ALTER TABLE variants ADD COLUMN photo_file_id TEXT")
    db.commit()


def _collect_restock_subscribers(db: sqlite3.Connection, variant_id: int, old_qty: int, new_qty: int) -> list[int]:
    if old_qty > 0 or new_qty <= 0:
        return []
    rows = db.execute(
        """
        SELECT user_id FROM preorders
        WHERE variant_id = ? AND notified = 0
        """,
        (variant_id,),
    ).fetchall()
    if rows:
        db.execute(
            "UPDATE preorders SET notified = 1 WHERE variant_id = ? AND notified = 0",
            (variant_id,),
        )
    return [row["user_id"] for row in rows]


def _seed_demo(db: sqlite3.Connection) -> None:
    demo = [
        (
            "bags_women",
            "Сумка-клатч Milano",
            "Компактная сумка из экокожи, магнитная застёжка, съёмный ремешок.",
            3490,
            [("One Size", "чёрный", 5), ("One Size", "бежевый", 3)],
        ),
        (
            "shoes_women",
            "Кроссовки Air Step",
            "Лёгкие кроссовки на платформе, дышащий текстиль, резиновая подошва.",
            5290,
            [("36", "белый", 2), ("37", "белый", 4), ("38", "розовый", 3), ("39", "розовый", 2)],
        ),
        (
            "shoes_men",
            "Ботинки Urban Classic",
            "Кожаные ботинки на шнуровке, удобная стелька, подходят для города.",
            6990,
            [("40", "коричневый", 2), ("41", "коричневый", 3), ("42", "чёрный", 4), ("43", "чёрный", 2)],
        ),
    ]
    for category, name, description, price, variants in demo:
        cur = db.execute(
            "INSERT INTO products (category, name, description, price) VALUES (?, ?, ?, ?)",
            (category, name, description, price),
        )
        product_id = cur.lastrowid
        for size, color, qty in variants:
            db.execute(
                "INSERT INTO variants (product_id, size, color, quantity) VALUES (?, ?, ?, ?)",
                (product_id, size, color, qty),
            )
    db.commit()


def get_products_by_category(category: str):
    with _connect() as db:
        return db.execute(
            """
            SELECT p.*,
                   COALESCE(SUM(v.quantity), 0) AS total_stock,
                   COALESCE(SUM(CASE WHEN v.quantity <= 0 AND v.expected = 1 THEN 1 ELSE 0 END), 0) AS expected_count,
                   MAX(CASE WHEN p.photo_file_id IS NOT NULL OR v.photo_file_id IS NOT NULL THEN 1 ELSE 0 END) AS has_photo
            FROM products p
            LEFT JOIN variants v ON v.product_id = p.id
            WHERE p.category = ?
            GROUP BY p.id
            ORDER BY p.id
            """,
            (category,),
        ).fetchall()


def get_product(product_id: int):
    with _connect() as db:
        return db.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()


def get_variants(product_id: int):
    with _connect() as db:
        return db.execute(
            "SELECT * FROM variants WHERE product_id = ? ORDER BY size, color",
            (product_id,),
        ).fetchall()


def get_variant(variant_id: int):
    with _connect() as db:
        return db.execute("SELECT * FROM variants WHERE id = ?", (variant_id,)).fetchone()


def decrease_stock(variant_id: int, amount: int, order_id: int | None = None) -> bool:
    with _connect() as db:
        row = db.execute(
            """
            SELECT v.quantity, v.size, v.color, p.name AS product_name
            FROM variants v
            JOIN products p ON p.id = v.product_id
            WHERE v.id = ?
            """,
            (variant_id,),
        ).fetchone()
        if not row or row["quantity"] < amount:
            return False
        db.execute(
            "UPDATE variants SET quantity = quantity - ? WHERE id = ?",
            (amount, variant_id),
        )
        db.execute(
            """
            INSERT INTO stock_log (product_name, size, color, delta, reason, order_id)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                row["product_name"],
                row["size"],
                row["color"],
                -amount,
                "Продажа",
                order_id,
            ),
        )
        db.commit()
        return True


def create_order(user_id, username, name, phone, address, items, total):
    with _connect() as db:
        cur = db.execute(
            """
            INSERT INTO orders (user_id, username, customer_name, phone, address, total)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (user_id, username, name, phone, address, total),
        )
        order_id = cur.lastrowid
        for item in items:
            db.execute(
                """
                INSERT INTO order_items
                (order_id, product_name, size, color, quantity, price)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    order_id,
                    item["product_name"],
                    item["size"],
                    item["color"],
                    item["quantity"],
                    item["price"],
                ),
            )
        db.commit()
        return order_id


def get_all_products():
    with _connect() as db:
        return db.execute(
            """
            SELECT p.*, COALESCE(SUM(v.quantity), 0) AS total_stock
            FROM products p
            LEFT JOIN variants v ON v.product_id = p.id
            GROUP BY p.id
            ORDER BY p.category, p.id
            """
        ).fetchall()


def add_product(category, name, description, price):
    with _connect() as db:
        cur = db.execute(
            "INSERT INTO products (category, name, description, price) VALUES (?, ?, ?, ?)",
            (category, name, description, price),
        )
        db.commit()
        return cur.lastrowid


def update_product_price(product_id: int, price: float):
    with _connect() as db:
        db.execute("UPDATE products SET price = ? WHERE id = ?", (price, product_id))
        db.commit()


def get_unique_sizes(product_id: int) -> list[str]:
    with _connect() as db:
        rows = db.execute(
            """
            SELECT DISTINCT size FROM variants
            WHERE product_id = ?
            ORDER BY size
            """,
            (product_id,),
        ).fetchall()
    return [row["size"] for row in rows]


def set_variant_photo(variant_id: int, photo_file_id: str) -> None:
    with _connect() as db:
        db.execute(
            "UPDATE variants SET photo_file_id = ? WHERE id = ?",
            (photo_file_id, variant_id),
        )
        db.commit()


def count_variant_photos(product_id: int) -> int:
    with _connect() as db:
        row = db.execute(
            """
            SELECT COUNT(*) AS cnt FROM variants
            WHERE product_id = ? AND photo_file_id IS NOT NULL
            """,
            (product_id,),
        ).fetchone()
    return row["cnt"] if row else 0


def resolve_product_photo(product_id: int) -> str | None:
    product = get_product(product_id)
    if not product:
        return None
    if product["photo_file_id"]:
        return product["photo_file_id"]
    with _connect() as db:
        row = db.execute(
            """
            SELECT photo_file_id FROM variants
            WHERE product_id = ? AND photo_file_id IS NOT NULL
            LIMIT 1
            """,
            (product_id,),
        ).fetchone()
    return row["photo_file_id"] if row else None


def resolve_variant_photo(variant, product) -> str | None:
    if variant and variant["photo_file_id"]:
        return variant["photo_file_id"]
    if product and product["photo_file_id"]:
        return product["photo_file_id"]
    return None


def update_product_photo(product_id: int, photo_file_id: str):
    with _connect() as db:
        db.execute(
            "UPDATE products SET photo_file_id = ? WHERE id = ?",
            (photo_file_id, product_id),
        )
        db.commit()


def add_variant(product_id: int, size: str, color: str, quantity: int) -> tuple[int | None, list[int]]:
    notify_users: list[int] = []
    variant_id = None
    with _connect() as db:
        product = db.execute(
            "SELECT name FROM products WHERE id = ?", (product_id,)
        ).fetchone()
        existing = db.execute(
            "SELECT id, quantity FROM variants WHERE product_id = ? AND size = ? AND color = ?",
            (product_id, size, color),
        ).fetchone()
        old_qty = existing["quantity"] if existing else 0
        db.execute(
            """
            INSERT INTO variants (product_id, size, color, quantity)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(product_id, size, color)
            DO UPDATE SET quantity = excluded.quantity
            """,
            (product_id, size, color, quantity),
        )
        variant_row = db.execute(
            "SELECT id FROM variants WHERE product_id = ? AND size = ? AND color = ?",
            (product_id, size, color),
        ).fetchone()
        if product:
            if existing:
                delta = quantity - old_qty
                reason = "Корректировка остатка"
            else:
                delta = quantity
                reason = "Поступление"
            if delta != 0:
                db.execute(
                    """
                    INSERT INTO stock_log (product_name, size, color, delta, reason)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (product["name"], size, color, delta, reason),
                )
        if variant_row:
            variant_id = variant_row["id"]
            notify_users = _collect_restock_subscribers(db, variant_id, old_qty, quantity)
        db.commit()
    return variant_id, notify_users


def add_variants_bulk(product_id: int, variants: list[tuple[str, str, int]]) -> list[tuple[int, list[int]]]:
    restocks: list[tuple[int, list[int]]] = []
    for size, color, qty in variants:
        variant_id, users = add_variant(product_id, size, color, qty)
        if users and variant_id:
            restocks.append((variant_id, users))
    return restocks


def add_variants_bulk_new_product(product_id: int, variants: list[tuple[str, str, int]]):
    """Поступление при создании новой модели — отдельная причина в журнале."""
    with _connect() as db:
        product = db.execute("SELECT name FROM products WHERE id = ?", (product_id,)).fetchone()
        if not product:
            return
        for size, color, qty in variants:
            db.execute(
                """
                INSERT INTO variants (product_id, size, color, quantity)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(product_id, size, color)
                DO UPDATE SET quantity = excluded.quantity
                """,
                (product_id, size, color, qty),
            )
            if qty > 0:
                db.execute(
                    """
                    INSERT INTO stock_log (product_name, size, color, delta, reason)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (product["name"], size, color, qty, "Новая модель"),
                )
        db.commit()


def set_variant_quantity(variant_id: int, quantity: int) -> list[int]:
    notify_users: list[int] = []
    with _connect() as db:
        row = db.execute(
            """
            SELECT v.quantity, v.size, v.color, p.name AS product_name
            FROM variants v
            JOIN products p ON p.id = v.product_id
            WHERE v.id = ?
            """,
            (variant_id,),
        ).fetchone()
        if row:
            old_qty = row["quantity"]
            delta = quantity - old_qty
            if delta != 0:
                db.execute(
                    """
                    INSERT INTO stock_log (product_name, size, color, delta, reason)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        row["product_name"],
                        row["size"],
                        row["color"],
                        delta,
                        "Корректировка остатка",
                    ),
                )
            db.execute(
                "UPDATE variants SET quantity = ? WHERE id = ?",
                (quantity, variant_id),
            )
            notify_users = _collect_restock_subscribers(db, variant_id, old_qty, quantity)
        db.commit()
    return notify_users


def toggle_variant_expected(variant_id: int) -> int:
    with _connect() as db:
        row = db.execute("SELECT expected FROM variants WHERE id = ?", (variant_id,)).fetchone()
        if not row:
            return 0
        new_val = 0 if row["expected"] else 1
        db.execute("UPDATE variants SET expected = ? WHERE id = ?", (new_val, variant_id))
        db.commit()
        return new_val


def add_preorder(user_id: int, variant_id: int) -> bool:
    with _connect() as db:
        try:
            db.execute(
                """
                INSERT INTO preorders (user_id, variant_id, notified)
                VALUES (?, ?, 0)
                ON CONFLICT(user_id, variant_id) DO UPDATE SET
                    notified = 0,
                    created_at = datetime('now', 'localtime')
                """,
                (user_id, variant_id),
            )
            db.commit()
            return True
        except sqlite3.Error:
            return False


def has_preorder(user_id: int, variant_id: int) -> bool:
    with _connect() as db:
        row = db.execute(
            """
            SELECT 1 FROM preorders
            WHERE user_id = ? AND variant_id = ? AND notified = 0
            """,
            (user_id, variant_id),
        ).fetchone()
        return row is not None


def count_preorders(variant_id: int) -> int:
    with _connect() as db:
        return db.execute(
            "SELECT COUNT(*) FROM preorders WHERE variant_id = ? AND notified = 0",
            (variant_id,),
        ).fetchone()[0]


def count_user_preorders(user_id: int) -> int:
    with _connect() as db:
        return db.execute(
            """
            SELECT COUNT(*) FROM preorders
            WHERE user_id = ? AND notified = 0
            """,
            (user_id,),
        ).fetchone()[0]


def get_user_preorders(user_id: int):
    with _connect() as db:
        return db.execute(
            """
            SELECT po.variant_id, po.created_at,
                   v.size, v.color, v.quantity, v.expected,
                   p.id AS product_id, p.name AS product_name, p.price
            FROM preorders po
            JOIN variants v ON v.id = po.variant_id
            JOIN products p ON p.id = v.product_id
            WHERE po.user_id = ? AND po.notified = 0
            ORDER BY po.created_at DESC
            """,
            (user_id,),
        ).fetchall()


def count_all_preorders() -> int:
    with _connect() as db:
        return db.execute(
            "SELECT COUNT(*) FROM preorders WHERE notified = 0",
        ).fetchone()[0]


def get_all_active_preorders(limit: int = 30):
    with _connect() as db:
        return db.execute(
            """
            SELECT po.user_id, po.variant_id, po.created_at,
                   v.size, v.color, v.quantity, v.expected,
                   p.id AS product_id, p.name AS product_name, p.price,
                   up.username, up.customer_name, up.phone
            FROM preorders po
            JOIN variants v ON v.id = po.variant_id
            JOIN products p ON p.id = v.product_id
            LEFT JOIN user_profiles up ON up.user_id = po.user_id
            WHERE po.notified = 0
            ORDER BY po.created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()


def get_preorder_detail(user_id: int, variant_id: int):
    with _connect() as db:
        return db.execute(
            """
            SELECT po.user_id, po.variant_id, po.created_at,
                   v.size, v.color, v.quantity, v.expected,
                   p.id AS product_id, p.name AS product_name, p.price,
                   up.username, up.customer_name, up.phone, up.address
            FROM preorders po
            JOIN variants v ON v.id = po.variant_id
            JOIN products p ON p.id = v.product_id
            LEFT JOIN user_profiles up ON up.user_id = po.user_id
            WHERE po.user_id = ? AND po.variant_id = ? AND po.notified = 0
            """,
            (user_id, variant_id),
        ).fetchone()


def get_variant_preorders(variant_id: int):
    with _connect() as db:
        return db.execute(
            """
            SELECT po.user_id, po.created_at,
                   up.username, up.customer_name, up.phone
            FROM preorders po
            LEFT JOIN user_profiles up ON up.user_id = po.user_id
            WHERE po.variant_id = ? AND po.notified = 0
            ORDER BY po.created_at DESC
            """,
            (variant_id,),
        ).fetchall()


def count_product_preorders(product_id: int) -> int:
    with _connect() as db:
        return db.execute(
            """
            SELECT COUNT(*) FROM preorders po
            JOIN variants v ON v.id = po.variant_id
            WHERE v.product_id = ? AND po.notified = 0
            """,
            (product_id,),
        ).fetchone()[0]


def remove_preorder(user_id: int, variant_id: int) -> bool:
    with _connect() as db:
        cur = db.execute(
            """
            DELETE FROM preorders
            WHERE user_id = ? AND variant_id = ? AND notified = 0
            """,
            (user_id, variant_id),
        )
        db.commit()
        return cur.rowcount > 0


def delete_variant(variant_id: int):
    with _connect() as db:
        row = db.execute(
            """
            SELECT v.quantity, v.size, v.color, p.name AS product_name
            FROM variants v
            JOIN products p ON p.id = v.product_id
            WHERE v.id = ?
            """,
            (variant_id,),
        ).fetchone()
        if row and row["quantity"] > 0:
            db.execute(
                """
                INSERT INTO stock_log (product_name, size, color, delta, reason)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    row["product_name"],
                    row["size"],
                    row["color"],
                    -row["quantity"],
                    "Удаление позиции",
                ),
            )
        db.execute("DELETE FROM variants WHERE id = ?", (variant_id,))
        db.commit()


def delete_product(product_id: int):
    with _connect() as db:
        product = db.execute("SELECT name FROM products WHERE id = ?", (product_id,)).fetchone()
        if not product:
            return
        variants = db.execute(
            "SELECT size, color, quantity FROM variants WHERE product_id = ?",
            (product_id,),
        ).fetchall()
        for v in variants:
            if v["quantity"] > 0:
                db.execute(
                    """
                    INSERT INTO stock_log (product_name, size, color, delta, reason)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        product["name"],
                        v["size"],
                        v["color"],
                        -v["quantity"],
                        "Удаление товара",
                    ),
                )
        db.execute("DELETE FROM products WHERE id = ?", (product_id,))
        db.commit()


def get_stock_log(limit: int = 30, reason_filter: str | None = None):
    with _connect() as db:
        if reason_filter == "sale":
            where = "WHERE reason = 'Продажа'"
        elif reason_filter == "in":
            where = "WHERE reason IN ('Поступление', 'Новая модель')"
        elif reason_filter == "adj":
            where = "WHERE reason IN ('Корректировка остатка', 'Удаление позиции', 'Удаление товара')"
        else:
            where = ""
        return db.execute(
            f"""
            SELECT * FROM stock_log
            {where}
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()


def get_stock_summary():
    with _connect() as db:
        rows = db.execute(
            """
            SELECT reason, COUNT(*) AS cnt, COALESCE(SUM(delta), 0) AS total_delta
            FROM stock_log
            GROUP BY reason
            ORDER BY cnt DESC
            """
        ).fetchall()
        return rows


def get_recent_orders(limit: int = 15):
    with _connect() as db:
        return db.execute(
            """
            SELECT * FROM orders
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()


def get_order_items(order_id: int):
    with _connect() as db:
        return db.execute(
            "SELECT * FROM order_items WHERE order_id = ? ORDER BY id",
            (order_id,),
        ).fetchall()


def get_order(order_id: int):
    with _connect() as db:
        return db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()


def update_order_status(order_id: int, status: str):
    with _connect() as db:
        db.execute("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))
        db.commit()


def get_user_profile(user_id: int):
    with _connect() as db:
        return db.execute(
            "SELECT * FROM user_profiles WHERE user_id = ?", (user_id,)
        ).fetchone()


def save_user_profile(user_id: int, username, name: str, phone: str, address: str):
    with _connect() as db:
        db.execute(
            """
            INSERT INTO user_profiles (user_id, username, customer_name, phone, address, updated_at)
            VALUES (?, ?, ?, ?, ?, datetime('now', 'localtime'))
            ON CONFLICT(user_id) DO UPDATE SET
                username = excluded.username,
                customer_name = excluded.customer_name,
                phone = excluded.phone,
                address = excluded.address,
                updated_at = datetime('now', 'localtime')
            """,
            (user_id, username, name, phone, address),
        )
        db.commit()


def profile_is_complete(profile) -> bool:
    return bool(
        profile
        and profile["customer_name"]
        and profile["phone"]
        and profile["address"]
    )
