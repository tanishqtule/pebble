# FizzBuzz, with else-if chains and string building.
let i = 1;
let line = "";
while i <= 15 {
  let word = str(i);
  if i % 15 == 0 { word = "FizzBuzz"; }
  else if i % 3 == 0 { word = "Fizz"; }
  else if i % 5 == 0 { word = "Buzz"; }
  line = line + word + " ";
  i = i + 1;
}
print(line);
