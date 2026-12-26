// POST /api/subscribe  ->  adds a newsletter subscriber and emails their 10% welcome code
// Body: {email, src}  (sent by assets/app.js from the signup forms)
//
// 1. Adds the email to your Brevo list (Brevo = the newsletter tool: stores subscribers, handles
//    unsubscribes, sends campaigns). Help: https://developers.brevo.com/reference/createcontact
// 2. Creates a one-use Stripe promotion code (WELCOME-XXXXXX). It works for one order and is switched
//    off by functions/api/stripe-webhook.js once used. Clearance items are never discounted.
// 3. Emails the code from info@shopdress.us through Brevo. Help: https://developers.brevo.com/reference/sendtransacemail
//
// Cloudflare Pages secrets (Settings > Variables and Secrets). Setup help: README.md > "Newsletter (Brevo)".
//   BREVO_API_KEY      - required: Brevo > SMTP & API > API keys
//   BREVO_LIST_ID      - required: number of the Brevo list, e.g. 3 (Brevo > Contacts > Lists)
//   STRIPE_SECRET_KEY  - already set for checkout; without it subscribers still join, just with no code

const WELCOME_COUPON = "SD_WELCOME10";

function json(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", "Cache-Control": "no-store" },
  });
}

const EMAIL_RE = /^[^\s@<>"]{1,64}@[^\s@<>"]{1,180}\.[a-z]{2,}$/i;

async function brevo(env, path, body) {
  return fetch("https://api.brevo.com/v3" + path, {
    method: "POST",
    headers: { "api-key": env.BREVO_API_KEY, "Content-Type": "application/json", accept: "application/json" },
    body: JSON.stringify(body),
  });
}

async function stripe(env, path, params) {
  const res = await fetch("https://api.stripe.com/v1" + path, {
    method: params ? "POST" : "GET",
    headers: { Authorization: `Bearer ${env.STRIPE_SECRET_KEY}`, "Content-Type": "application/x-www-form-urlencoded" },
    body: params ? new URLSearchParams(params) : undefined,
  });
  return { ok: res.ok, status: res.status, data: await res.json() };
}

// One-use 10% code. The coupon is only an anchor for the code; checkout.js works out the discount
// itself so clearance items stay at their already-low price.
async function makeCode(env, email, percent) {
  const c = await stripe(env, `/coupons/${WELCOME_COUPON}`);
  if (!c.ok) {
    const made = await stripe(env, "/coupons", { id: WELCOME_COUPON, percent_off: String(percent), duration: "once", name: `Welcome ${percent}% off` });
    if (!made.ok) throw new Error("coupon " + made.status);
  }
  const rand = [...crypto.getRandomValues(new Uint8Array(6))].map((b) => "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"[b % 32]).join("");
  const code = `WELCOME-${rand}`;
  const p = await stripe(env, "/promotion_codes", {
    coupon: WELCOME_COUPON, code, max_redemptions: "1", "metadata[email]": email, "metadata[sd_welcome]": String(percent),
  });
  if (!p.ok) throw new Error("promo " + p.status);
  return code;
}

function welcomeHtml(origin, code, percent) {
  const btn = "display:inline-block;background:#e63946;color:#fff;padding:12px 22px;border-radius:999px;font-weight:700;text-decoration:none";
  return `<div style="font-family:Arial,Helvetica,sans-serif;color:#14213d;max-width:560px;margin:auto">
<h1 style="font-family:Georgia,serif">Welcome to Shop<span style="color:#e63946">Dress</span></h1>
<p>Thanks for joining! You'll be first to hear about new season collections, clearance drops and members-only deals.</p>
${code ? `<p>Here is <b>${percent}% off your first order</b>:</p>
<p style="font-size:24px;font-weight:700;letter-spacing:2px;background:#f4f5f8;padding:14px;text-align:center;border-radius:10px">${code}</p>
<p style="font-size:13px;color:#5c6475">Enter it in your cart before checkout. One use. Not valid on Clearance items, which are already at our lowest prices.</p>` : ""}
<p><a style="${btn}" href="${origin}/?utm_source=newsletter&utm_medium=email&utm_campaign=welcome">Shop the new collection</a></p>
<p style="font-size:12px;color:#5c6475">Free US shipping on every order · Damaged or wrong item? <a href="${origin}/help/returns.html">Free replacement or refund</a> ·<a href="${origin}/help/faq.html">FAQ</a> · <a href="${origin}/help/contact.html">Contact us</a><br>
You can unsubscribe from any newsletter with one click.</p></div>`;
}

export async function onRequestPost({ request, env }) {
  if (!env.BREVO_API_KEY || !env.BREVO_LIST_ID) {
    return json({ error: "Newsletter signup opens soon. Please check back." }, 503);
  }
  let body;
  try { body = await request.json(); } catch (e) { return json({ error: "Bad request" }, 400); }
  if (body && body.website) return json({ ok: true }); // honeypot: bots fill the hidden field
  const email = String((body && body.email) || "").trim().toLowerCase().slice(0, 254);
  if (!EMAIL_RE.test(email)) return json({ error: "Please enter a valid email address." }, 400);
  const src = String((body && body.src) || "site").replace(/[^a-z0-9_-]/gi, "").slice(0, 30);

  const origin = new URL(request.url).origin;
  let percent = 10;
  try {
    const cat = await (await env.ASSETS.fetch(new Request(origin + "/data/prices.json"))).json();
    percent = (cat.checkout && cat.checkout.welcome_percent) || 0;
  } catch (e) { /* keep default */ }

  const add = await brevo(env, "/contacts", {
    email, listIds: [parseInt(env.BREVO_LIST_ID, 10)], updateEnabled: false, attributes: { SOURCE: src },
  });
  if (!add.ok) {
    const err = await add.json().catch(() => ({}));
    if (err.code === "duplicate_parameter") {
      return json({ ok: true, message: "You're already on the list. Check your inbox for your welcome email." });
    }
    console.log("Brevo contact error", add.status, err.message);
    return json({ error: "Signup is busy. Please try again in a minute." }, 502);
  }

  let code = "";
  if (env.STRIPE_SECRET_KEY && percent > 0) {
    try { code = await makeCode(env, email, percent); } catch (e) { console.log("Welcome code error", e.message); }
  }
  const mail = await brevo(env, "/smtp/email", {
    sender: { name: "ShopDress", email: env.NEWSLETTER_FROM || "info@shopdress.us" },
    to: [{ email }],
    subject: code ? `Welcome to ShopDress: ${percent}% off your first order` : "Welcome to ShopDress",
    htmlContent: welcomeHtml(origin, code, percent),
    tags: ["welcome"],
  });
  if (!mail.ok) console.log("Brevo email error", mail.status, await mail.text());

  return json({ ok: true, message: code ? `You're in! Your ${percent}% code is on its way to ${email}.` : "You're in! Check your inbox." });
}

export function onRequest() {
  return json({ error: "Use POST" }, 405);
}
