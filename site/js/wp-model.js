// Evaluate the win probability tables from data/winprob.json (see src/nbaprojects/winprob.py).

// Rebuilt model: regulation keyed by seconds left; overtime by -1 - seconds left in that OT.
export function sliceKey(t) {
  if (t >= 0) return t;
  const elapsed = (-t) % 300;
  const left = elapsed === 0 ? 0 : 300 - elapsed;
  return -1 - left;
}

function nearest(keys, k) {
  let lo = 0, hi = keys.length - 1;
  if (k <= keys[0]) return 0;
  if (k >= keys[hi]) return hi;
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (keys[mid] <= k) lo = mid; else hi = mid; }
  return Math.abs(keys[hi] - k) < Math.abs(keys[lo] - k) ? hi : lo;
}

const logistic = (z) => 1 / (1 + Math.exp(-z));

export function prob(tab, t, margin, ball) {
  const i = nearest(tab.t, sliceKey(t));
  return logistic(tab.b0[i] + tab.bm[i] * margin + tab.bb[i] * ball);
}

// 2020 model: overtime folded onto the last five minutes of regulation, as it was trained.
export function legacyProb(tab, t, margin, ball) {
  const k = t < 0 ? (((t % 300) + 300) % 300) : t;
  let i = tab.t.findIndex((x) => x >= k);
  if (i < 0) i = tab.t.length - 1;
  return logistic(tab.b0[i] + tab.bm[i] * margin + tab.bb[i] * ball);
}
