// DEV ONLY. Fixed targets: this Worker cannot dispatch PROD.
// Configure a DEV-only Actions-write token as a Worker secret named GITHUB_TOKEN.
// No HTTP dispatch route. Add a cron trigger only during controlled DEV testing.
const DEV_MANIFEST = 'https://anyjj-opens-live-dev.anynejiujitsu.workers.dev/manifest.json';
const DEV_DISPATCH = 'https://api.github.com/repos/anyjiujitsu/anyjiujitsudev.github.io/actions/workflows/opens-refresh.yml/dispatches';

export default {
  async fetch() {
    return new Response(null, {status: 404});
  },
  async scheduled(controller, env) {
    const status = await fetch(DEV_MANIFEST, {headers: {Accept: 'application/json'}});
    if (!status.ok) throw new Error('DEV live manifest unavailable: HTTP ' + status.status);
    const manifest = await status.json();
    if (manifest.schema !== 1 || typeof manifest.config?.enabled !== 'boolean') {
      throw new Error('Invalid DEV live configuration');
    }
    if (!manifest.config.enabled) {
      console.log('DEV tracking paused; skipping workflow dispatch.');
      return;
    }
    if (!env.GITHUB_TOKEN) throw new Error('DEV scheduler token is missing.');
    const response = await fetch(DEV_DISPATCH, {
      method: 'POST',
      headers: {
        Accept: 'application/vnd.github+json',
        Authorization: 'Bearer ' + env.GITHUB_TOKEN,
        'User-Agent': 'ANYJJ-DEV-OPENS-Scheduler',
        'Content-Type': 'application/json',
        'X-GitHub-Api-Version': '2022-11-28'
      },
      body: JSON.stringify({ref: 'main', inputs: {mode: 'refresh', force: 'false'}})
    });
    if (![200, 204].includes(response.status)) {
      throw new Error('DEV GitHub workflow dispatch failed: HTTP ' + response.status);
    }
    console.log('DEV OPENS refresh workflow dispatched.');
  }
};
