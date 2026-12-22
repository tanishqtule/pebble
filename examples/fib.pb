# Recursive Fibonacci: the classic interpreter benchmark.
fn fib(n) {
  if n < 2 { return n; }
  return fib(n - 1) + fib(n - 2);
}

let start = clock();
print("fib(22) =", fib(22));
print("took", floor((clock() - start) * 1000), "ms");
