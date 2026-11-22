/* ShopDress: read the real color list (and each color's photo) of every CJ product.
   How to run (no CJ API key needed):
   1. Open any product page on https://cjdropshipping.com in Chrome.
   2. Open DevTools (F12) > Console, paste this whole file, then run:  sdColors(["CJ_ID_1","CJ_ID_2", ...])
      Tip: get the ID list with  python3 scripts/merge_colors.py --ids
   3. When it finishes, Chrome downloads cj-colors.json. Then run:
      python3 scripts/merge_colors.py cj-colors.json
   Help: README.md > "Color buttons". */
function sdExtract(raw) {
  const h = raw.split('\\"').join('"').split('\\u002F').join('/');
  const re = /"variantKey":"([^"]*)"/g;
  let m, keys = [], label = null;
  const imgOf = {};
  while ((m = re.exec(h))) {
    const k = m[1];
    // the first variantKey is the product's option label, e.g. "Color-Size" (often in Chinese: 颜色-尺码)
    if (label === null && !keys.length && /颜色|尺码|尺寸|规格|款式|Color|Size/i.test(k) && !/\d/.test(k)) { label = k; continue; }
    const im = h.slice(m.index, m.index + 3500).match(/"image":"(https:[^"?]+)"/);
    keys.push(k);
    if (im && !imgOf[k]) imgOf[k] = im[1];
  }
  keys = [...new Set(keys)];
  let ci = label ? label.split('-').findIndex(p => /颜色|色|color|colou?r/i.test(p)) : -1;
  const SZ = /^(XXS|XS|S|M|L|XL|XXL|XXXL|\d?XL|\d+X|One ?size|Free ?size|\d+(\.\d+)?(cm|CM|T|Y|M)?|\d+-\d+[A-Za-z]*|[0-9]+[A-Za-z]{0,3})$/i;
  if (ci < 0) { // no label: the color part is the one that isn't a size
    const n = keys[0] ? keys[0].split('-').length : 0;
    for (let j = 0; j < n; j++) if (keys.some(k => !SZ.test((k.split('-')[j] || '').trim()))) { ci = j; break; }
  }
  const col = {};
  if (ci >= 0) keys.forEach(k => { const c = (k.split('-')[ci] || '').trim(); if (c && !(c in col)) col[c] = imgOf[k] || ''; });
  return { label, colors: Object.entries(col) };
}

async function sdColors(ids, workers = 3) {
  const out = {};
  let i = 0;
  async function run() {
    while (i < ids.length) {
      const id = ids[i++];
      for (let t = 0; t < 2; t++) {
        try {
          const r = await fetch('/product/a-p-' + id + '.html');
          const o = sdExtract(await r.text());
          out[id] = { status: r.status, label: o.label, colors: o.colors };
          break;
        } catch (e) { out[id] = { status: 'error' }; await new Promise(z => setTimeout(z, 1500)); }
      }
      if (Object.keys(out).length % 50 === 0) console.log('ShopDress colors:', Object.keys(out).length, 'of', ids.length);
      await new Promise(z => setTimeout(z, 250)); // be gentle with CJ
    }
  }
  await Promise.all(Array.from({ length: workers }, run));
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(out)], { type: 'application/json' }));
  a.download = 'cj-colors.json';
  a.click();
  console.log('ShopDress colors: done,', Object.values(out).filter(x => x.colors && x.colors.length).length, 'products have colors');
  return out;
}
