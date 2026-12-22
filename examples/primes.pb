# Sieve of Eratosthenes: lists, while loops, index assignment.
fn sieve(limit) {
  let is_prime = [];
  let i = 0;
  while i <= limit {
    push(is_prime, true);
    i = i + 1;
  }
  is_prime[0] = false;
  is_prime[1] = false;

  let p = 2;
  while p * p <= limit {
    if is_prime[p] {
      let m = p * p;
      while m <= limit {
        is_prime[m] = false;
        m = m + p;
      }
    }
    p = p + 1;
  }

  let primes = [];
  let n = 0;
  while n <= limit {
    if is_prime[n] { push(primes, n); }
    n = n + 1;
  }
  return primes;
}

let found = sieve(100);
print(len(found), "primes below 100:");
print(found);
