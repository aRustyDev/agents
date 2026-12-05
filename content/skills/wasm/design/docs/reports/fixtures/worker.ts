export default {
  async fetch(request: Request): Promise<Response> {
    if (new URL(request.url).pathname === "/health") return new Response("ready");
    return new Response(null, { status: 404 });
  },
};
