export default {
  fetch(): Response {
    return new Response("Worker wiring pending", { status: 501 });
  },
};
