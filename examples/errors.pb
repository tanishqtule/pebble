# Run this to see a runtime error with a traceback.
fn average(xs) {
  return total(xs) / len(xs);
}

fn total(xs) {
  let sum = 0;
  let i = 0;
  while i < len(xs) {
    sum = sum + xs[i];
    i = i + 1;
  }
  return sum;
}

print(average([1, 2, 3]));
print(average([1, "two", 3]));
