// GET /api/paypal-config -> {clientId, env}  (the Client ID is public; the cart page uses it to load PayPal's button)
// Returns {clientId: ""} when PayPal isn't set up yet, and the cart then shows only the card checkout.
// Setup help: README.md > "PayPal"
import { paypalReady } from "../../lib/paypal.js";
import { json } from "../../lib/pricing.js";

export function onRequestGet({ env }) {
  return json({ clientId: paypalReady(env) ? env.PAYPAL_CLIENT_ID : "", env: env.PAYPAL_ENV === "live" ? "live" : "sandbox" });
}
