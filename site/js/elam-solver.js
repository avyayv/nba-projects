// Exact Elam-ending win probabilities (same method as src/nbaprojects/elam.py).
// W[x][y] = chance the team WITH the ball wins, holding x points against y.

export const OT_POSSESSION = [0.505, 0.031, 0.325, 0.137, 0.002];

export function shotMix(threeRate, base = OT_POSSESSION) {
  const p1 = base[1], p4 = base[4];
  const p2 = 0.5 * (1 - threeRate) * (1 - p1 - p4);
  const p3 = 0.35 * threeRate * (1 - p1 - p4);
  return [1 - p1 - p2 - p3 - p4, p1, p2, p3, p4];
}

// Returns A where A[x][y] = P(team A wins | A has the ball, A has x, B has y).
// pa: team A's possession distribution, pb: team B's.
export function winTable(T, pa = OT_POSSESSION, pb = pa) {
  const A = Array.from({ length: T }, () => new Float64Array(T));
  const B = Array.from({ length: T }, () => new Float64Array(T));
  for (let total = 2 * T - 2; total >= 0; total--) {
    for (let x = Math.max(0, total - T + 1); x <= Math.min(T - 1, total); x++) {
      const y = total - x;
      let ra = 0, rb = 0;
      for (let k = 1; k <= 4; k++) {
        ra += pa[k] * (x + k >= T ? 1 : B[x + k][y]);
        rb += pb[k] * (y + k >= T ? 0 : A[x][y + k]);
      }
      const denom = 1 - pa[0] * pb[0];
      A[x][y] = (pa[0] * rb + ra) / denom;
      B[x][y] = pb[0] * A[x][y] + rb;
    }
  }
  return A;
}

// P(team A wins) when B has the ball, from the same pair of tables.
export function winTableDefending(T, pa = OT_POSSESSION, pb = pa) {
  // By symmetry: B with the ball, B holds y vs x -> winTable with roles swapped.
  const Bt = winTable(T, pb, pa); // Bt[y][x] = P(B wins | B has ball)
  return (x, y) => 1 - Bt[y][x];
}
