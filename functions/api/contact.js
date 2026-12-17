// POST /api/contact  ->  emails a shopper's help or return request to customer service
// Body: {name, email, order, topic, message, website, ms}  (sent by assets/app.js from /help/contact.html)
// website = hidden field only robots fill in; ms = how long the page was open (robots send at once).
//
// 1. Sends the message to SUPPORT_EMAIL through Brevo. "Reply" goes straight to the shopper.
// 2. Sends the shopper a short "we got your message" email (it never repeats their text, so the form can't be
//    used to send someone else's words to a stranger).
// If the message can't be sent, the page says so and offers a ready-filled email instead.
//
// Cloudflare Pages secrets (Settings > Variables and Secrets). Setup help: README.md > "Contact form".
//   BREVO_API_KEY   - required, already used by the newsletter (functions/api/subscribe.js)
//   SUPPORT_EMAIL   - optional: where messages go (default info@shopdress.us)
//   NEWSLETTER_FROM - optional, same as the newsletter: verified Brevo sender (default info@shopdress.us)
// Help: https://developers.brevo.com/reference/sendtransacemail

const STORE_EMAIL = "info@shopdress.us";
export const TOPICS = {
  order: "Where is my order?",
  return: "Return or refund request",
  wrong: "Damaged or wrong item",
  size: "Size or product question",
  payment: "Payment question",
  other: "Something else",
};
const EMAIL_RE = /^[^\s@<>"]{1,64}@[^\s@<>"]{1,180}\.[a-z]{2,}$/i;
const MIN_MS = 3000;

function json(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", "Cache-Control": "no-store" },
  });
}

const line = (v, n) => String(v ?? "").replace(/[\u0000-\u001f\u007f]+/g, " ").trim().slice(0, n);
const text = (v, n) => String(v ?? "").replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/g, "").trim().slice(0, n);

async function send(env, mail) {
  const res = await fetch("https://api.brevo.com/v3/smtp/email", {
    method: "POST",
    headers: { "api-key": env.BREVO_API_KEY, "Content-Type": "application/json", accept: "application/json" },
    body: JSON.stringify({ sender: { name: "ShopDress", email: env.NEWSLETTER_FROM || STORE_EMAIL }, ...mail }),
  });
  if (!res.ok) console.log("Brevo contact email error", res.status);
  return res.ok;
}

export async function onRequestPost({ request, env }) {
  if ((Number(request.headers.get("content-length")) || 0) > 20000) return json({ error: "That message is too long." }, 413);
  let body;
  try { body = await request.json(); } catch (e) { return json({ error: "Bad request" }, 400); }
  if (!body || typeof body !== "object") return json({ error: "Bad request" }, 400);
  if (body.website) return json({ ok: true }); // honeypot: bots fill the hidden field
  if ((Number(body.ms) || 0) < MIN_MS) return json({ error: "That was quick! Please wait a moment and press Send again." }, 400);

  const m = {
    name: line(body.name, 120),
    email: line(body.email, 254),
    order: line(body.order, 60),
    topic: Object.hasOwn(TOPICS, body.topic) ? body.topic : "other",
    message: text(body.message, 5000),
  };
  if (m.name.length < 2) return json({ error: "Please enter your name.", field: "name" }, 400);
  if (!EMAIL_RE.test(m.email)) return json({ error: "Please enter a valid email address.", field: "email" }, 400);
  if (m.message.length < 10) return json({ error: "Please tell us a little more (at least 10 characters).", field: "message" }, 400);
  if (!env.BREVO_API_KEY) return json({ error: "We couldn't send your message.", fallback: true }, 503);

  const support = env.SUPPORT_EMAIL || STORE_EMAIL;
  const topic = TOPICS[m.topic];
  let sent = false;
  try {
    sent = await send(env, {
      to: [{ email: support, name: "ShopDress customer service" }],
      replyTo: { email: m.email, name: m.name },
      subject: `[ShopDress] ${topic}${m.order ? " · order " + m.order : ""} · ${m.name}`,
      textContent: `${topic}\nName: ${m.name}\nEmail: ${m.email}\nOrder: ${m.order || "not given"}\n\n${m.message}`,
      tags: ["contact"],
    });
  } catch (e) { console.log("Contact form error", e.message); }
  if (!sent) return json({ error: "We couldn't send your message.", fallback: true }, 502);

  // The shopper's confirmation. Not fatal if it fails: customer service already has the message.
  await send(env, {
    to: [{ email: m.email }],
    replyTo: { email: support, name: "ShopDress customer service" },
    subject: "We got your message · ShopDress",
    textContent: "Thanks for contacting ShopDress. We answer every message within 1 business day.\n\n" +
      "Is your item damaged or wrong? Reply to this email with a photo of the item, and of the label if it's the wrong item.\n\n" +
      "Returns policy: https://shopdress.us/help/returns.html\nShopDress customer service",
    tags: ["contact-copy"],
  }).catch(() => false);
  return json({ ok: true, message: `Thanks! We got your message and will reply to ${m.email} within 1 business day.` });
}

export function onRequest() {
  return json({ error: "Use POST" }, 405);
}
