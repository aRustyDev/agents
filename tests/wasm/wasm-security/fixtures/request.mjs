export default {
  async test(_controller, env) {
    const response = await env.ARITHMETIC.fetch("http://arithmetic/");
    console.log(JSON.stringify({ status: response.status, body: await response.text() }));
  },
};
