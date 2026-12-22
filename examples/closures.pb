# Closures: functions that remember the variables around them.

fn make_counter(start) {
  let n = start;
  fn next() {
    n = n + 1;
    return n;
  }
  return next;
}

let tickets = make_counter(100);
let orders = make_counter(0);
print(tickets(), tickets(), orders(), tickets());   # 101 102 1 103

# Functions that build functions.
fn multiplier(k) {
  fn times(x) { return x * k; }
  return times;
}

fn map(xs, f) {
  let out = [];
  let i = 0;
  while i < len(xs) {
    push(out, f(xs[i]));
    i = i + 1;
  }
  return out;
}

print(map([1, 2, 3, 4], multiplier(10)));          # [10, 20, 30, 40]

# break and continue: first three odd squares above 10.
let found = [];
let k = 0;
while true {
  k = k + 1;
  if k % 2 == 0 { continue; }
  if k * k <= 10 { continue; }
  push(found, k * k);
  if len(found) == 3 { break; }
}
print(found);                                       # [25, 49, 81]
