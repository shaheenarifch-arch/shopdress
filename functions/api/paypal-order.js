// POST /api/paypal-order  ->  creates a PayPal order for the cart and returns {id}
// Body: {items:[{id, vid, qty, size, color}], code}  (same as /api/checkout; sent by PayPal's button on the cart page)
// Prices, discount and shipping come from lib/pricing.js, the same as the Stripe checkout.
// Setup help: README.md > "PayPal" · https://developer.paypal.com/docs/api/orders/v2/#orders_create
import { json, priceCart, clean } from "../../lib/pricing.js";
import { paypalReady, paypalToken, paypalApi, usd } from "../../lib/paypal.js";

export async function onRequestPost({ request, env }) {
  if (!paypalReady(env)) return json({ error: "PayPal is not set up yet. Please use Checkout securely." }, 503);

  let body;
  try { body = await request.json(); } catch (e) { return json({ error: "Bad request" }, 400); }
  const origin = new URL(request.url).origin;
  const cart = await priceCart(env, origin, body);
  if (cart.error) return json({ error: cart.error }, cart.status);
  const { lines, subtotalCents, shipCents, promo } = cart;

  const order = {
    intent: "CAPTURE",
    purchase_units: [{
      reference_id: "shopdress",
      description: "ShopDress order",
      soft_descriptor: "SHOPDRESS",
      // read back by functions/api/paypal-capture.js to switch the one-use welcome code off
      custom_id: promo ? `${promo.id}|${promo.code}` : undefined,
      amount: {
        currency_code: "USD",
        value: usd(subtotalCents + shipCents),
        breakdown: {
          item_total: { currency_code: "USD", value: usd(subtotalCents) },
          shipping: { currency_code: "USD", value: usd(shipCents) },
        },
      },
      items: lines.map((l) => ({
        name: clean(l.name, 127),
        description: clean(`Size: ${l.size} · Color: ${l.color}`, 127),
        sku: clean(l.vid ? `${l.id}|${l.vid}` : l.id, 127), // ShopDress id | exact CJ variant id
        quantity: String(l.qty),
        unit_amount: { currency_code: "USD", value: usd(l.cents) },
        category: "PHYSICAL_GOODS",
      })),
    }],
    payment_source: {
      paypal: {
        experience_context: {
          brand_name: "ShopDress",
          shipping_preference: "GET_FROM_FILE", // buyer picks a saved PayPal address; US-only is checked at capture
          user_action: "PAY_NOW",
          return_url: `${origin}/order/success.html`,
          cancel_url: `${origin}/cart.html`,
        },
      },
    },
  };

  try {
    const token = await paypalToken(env);
    const r = await paypalApi(env, token, "/v2/checkout/orders", "POST", order);
    if (!r.ok || !r.data.id) {
      console.log("PayPal create error", r.status, JSON.stringify(r.data).slice(0, 500));
      return json({ error: "PayPal is busy. Please try again or use Checkout securely." }, 502);
    }
    return json({ id: r.data.id });
  } catch (e) {
    console.log("PayPal create failed", e.message);
    return json({ error: "PayPal is busy. Please try again or use Checkout securely." }, 502);
  }
}

export function onRequest() {
  return json({ error: "Use POST" }, 405);
}
