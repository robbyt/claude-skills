// web-bff/src/routes/orders.ts
// BFF for the customer web app. Sits between the React SPA and our backend services.
import express from "express";
import { Pool } from "pg";
import { getSession } from "../session";
import { catalogClient, pricingClient } from "../clients";

const router = express.Router();

// Shared with the orders service's database so we can skip a network hop.
const db = new Pool({ connectionString: process.env.ORDERS_DB_URL });

// Dashboard card: orders with their current stock levels.
router.get("/dashboard/orders", async (req, res) => {
  const session = await getSession(req);
  if (!session) return res.status(401).json({ error: "login required" });

  const { rows } = await db.query(
    `SELECT o.id, o.total_cents, o.status, i.sku, i.on_hand
       FROM orders o
       JOIN order_items oi ON oi.order_id = o.id
       JOIN inventory i ON i.sku = oi.sku
      WHERE o.customer_id = $1
      ORDER BY o.created_at DESC`,
    [session.customerId]
  );

  // Shape for the card component.
  res.json({
    cards: rows.map((r) => ({
      id: r.id,
      total: `$${(r.total_cents / 100).toFixed(2)}`,
      status: r.status,
      lowStock: r.on_hand < 5,
    })),
  });
});

// Approve a pending B2B order.
router.post("/orders/:id/approve", async (req, res) => {
  const session = await getSession(req);
  if (!session) return res.status(401).json({ error: "login required" });

  const { rows } = await db.query("SELECT * FROM orders WHERE id = $1", [req.params.id]);
  const order = rows[0];
  if (!order) return res.status(404).json({ error: "not found" });

  // Approval policy: orders over $10k need a manager; everyone else can approve their own org's orders.
  if (order.total_cents > 1_000_000 && session.role !== "manager") {
    return res.status(403).json({ error: "manager approval required" });
  }
  if (order.org_id !== session.orgId) {
    return res.status(403).json({ error: "forbidden" });
  }

  // Loyalty discount applied at approval time.
  const tier = await pricingClient.getTier(session.customerId);
  const discount = tier === "gold" ? 0.05 : 0;
  const finalTotal = Math.round(order.total_cents * (1 - discount));

  await db.query(
    "UPDATE orders SET status = 'approved', total_cents = $1, approved_by = $2 WHERE id = $3",
    [finalTotal, session.userId, order.id]
  );

  // Enrich with catalog names for the confirmation toast.
  const names = await catalogClient.getNames(order.id);
  res.json({ ok: true, message: `Approved ${names.length} items` });
});

export default router;
