// PayPal REST helpers for the PayPal checkout (functions/api/paypal-*.js).
// Stripe can't take PayPal for US businesses, so ShopDress connects to PayPal directly (Orders API v2).
// Cloudflare Pages > shopdress > Settings > Variables and Secrets:
//   PAYPAL_CLIENT_ID  - REST app Client ID   (PayPal Developer > Apps & Credentials)
//   PAYPAL_SECRET     - REST app Secret      (type: Secret)
//   PAYPAL_ENV        - "sandbox" to test, "live" for real money (default: sandbox)
// Help: https://developer.paypal.com/docs/checkout/standard/integrate/
//       https://developer.paypal.com/docs/api/orders/v2/

export function paypalBase(env) {
  return env.PAYPAL_ENV === "live" ? "https://api-m.paypal.com" : "https://api-m.sandbox.paypal.com";
}

export function paypalReady(env) {
  return !!(env.PAYPAL_CLIENT_ID && env.PAYPAL_SECRET);
}

export async function paypalToken(env) {
  const res = await fetch(paypalBase(env) + "/v1/oauth2/token", {
    method: "POST",
    headers: {
      Authorization: "Basic " + btoa(`${env.PAYPAL_CLIENT_ID}:${env.PAYPAL_SECRET}`),
      "Content-Type": "application/x-www-form-urlencoded",
    },
    body: "grant_type=client_credentials",
  });
  if (!res.ok) throw new Error("PayPal token " + res.status);
  return (await res.json()).access_token;
}

export async function paypalApi(env, token, path, method = "GET", body) {
  const res = await fetch(paypalBase(env) + path, {
    method,
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
      Prefer: "return=representation",
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  let data = {};
  try { data = await res.json(); } catch (e) {}
  return { ok: res.ok, status: res.status, data };
}

export const usd = (cents) => (cents / 100).toFixed(2);
