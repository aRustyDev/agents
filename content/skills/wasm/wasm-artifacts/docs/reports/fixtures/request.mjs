export default {
  async test(_controller, env) {
    for (const path of ["/", "/", "/fresh", "/fresh"]) {
      const response = await env.FIXTURE.fetch("http://fixture" + path);
      console.log(JSON.stringify({
        method: "GET", path, status: response.status, body: await response.json(),
      }));
    }
  },
};
