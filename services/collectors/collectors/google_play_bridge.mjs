// Public Google Play pages; no credentials, proxies, or access-control workarounds.
import gplay from 'google-play-scraper';
import { readFileSync } from 'node:fs';
const { action, ...params } = JSON.parse(readFileSync(0, 'utf8'));
let requests = 0;
const opts = { lang: 'en', country: 'us', ...params, fullDetail: false, throttle: 1,
  requestOptions: { timeout: { request: 20000 }, retry: { limit: 0 },
    hooks: { beforeRequest: [() => { requests++; }] } } };
try {
  let data;
  if (action === 'app') data = await gplay.app(opts);
  else if (action === 'search') data = await gplay.search(opts);
  else if (action === 'suggest') data = await gplay.suggest(opts);
  else if (action === 'similar') data = await gplay.similar(opts);
  else if (action === 'developer') data = await gplay.developer(opts);
  else if (action === 'reviews') data = (await gplay.reviews({ ...opts, sort: gplay.sort.NEWEST })).data;
  else if (action === 'list') {
    opts.collection = { free: gplay.collection.TOP_FREE, paid: gplay.collection.TOP_PAID, grossing: gplay.collection.GROSSING }[params.chart];
    if (!opts.collection) throw new Error('Unsupported chart');
    data = await gplay.list(opts);
  } else throw new Error('Unsupported Google Play action');
  console.log(JSON.stringify({ data, requests }));
} catch (err) {
  console.log(JSON.stringify({ error: err.message, status: err.status, requests }));
  process.exitCode = 1;
}
