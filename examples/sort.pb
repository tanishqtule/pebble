# Quicksort on a list, using recursion and helper functions.
fn concat3(a, b, c) { return a + b + c; }

fn quicksort(xs) {
  if len(xs) <= 1 { return xs; }
  let pivot = xs[floor(len(xs) / 2)];
  let less = [];
  let same = [];
  let more = [];
  let i = 0;
  while i < len(xs) {
    let x = xs[i];
    if x < pivot { push(less, x); }
    else if x > pivot { push(more, x); }
    else { push(same, x); }
    i = i + 1;
  }
  return concat3(quicksort(less), same, quicksort(more));
}

print(quicksort([38, 27, 43, 3, 9, 82, 10, 3]));
print(quicksort(["pune", "milan", "turin", "bologna", "padua"]));
