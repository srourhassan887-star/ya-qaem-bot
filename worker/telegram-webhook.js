// Cloudflare Worker: Telegram webhook -> instantly triggers the GitHub "handle-buttons" workflow.
// Secrets (set in the Cloudflare dashboard, never in the repo):
//   TG_BOT_TOKEN, GH_TOKEN (fine-grained PAT, Actions: write on ya-qaem-bot only), WEBHOOK_SECRET, OWNER_CHAT_ID
const REPO = "srourhassan887-star/ya-qaem-bot";

export default {
  async fetch(req, env) {
    if (req.method !== "POST") return new Response("ok");
    if (req.headers.get("X-Telegram-Bot-Api-Secret-Token") !== env.WEBHOOK_SECRET) return new Response("no", { status: 403 });
    const update = await req.json();
    const msg = update.callback_query ? update.callback_query.message : update.message;
    if (!msg || String(msg.chat.id) !== String(env.OWNER_CHAT_ID)) return new Response("ok");
    if (update.callback_query) {
      await fetch(`https://api.telegram.org/bot${env.TG_BOT_TOKEN}/answerCallbackQuery`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ callback_query_id: update.callback_query.id, text: "⏳ جاري التنفيذ..." }),
      });
    }
    const r = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/handle.yml/dispatches`, {
      method: "POST",
      headers: { Authorization: `Bearer ${env.GH_TOKEN}`, Accept: "application/vnd.github+json", "User-Agent": "ya-qaem-worker", "Content-Type": "application/json" },
      body: JSON.stringify({ ref: "main", inputs: { update: JSON.stringify(update) } }),
    });
    return new Response(r.ok ? "ok" : "gh " + r.status);
  },
};
