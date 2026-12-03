// node --experimental-strip-types web/src/lib/engine.test.ts
import assert from "node:assert/strict";
import { guessOffence, tokens } from "./engine.ts";

assert.equal(guessOffence("Car 16 was pushed off the track at Turn 4 by Car 1 while overtaking"), "forcing_off");
assert.equal(guessOffence("Car 1 forced Car 4 off at Turn 4"), "forcing_off");
assert.equal(guessOffence("He hit him at turn 1 and spun him"), "collision");
assert.equal(guessOffence("Slow car on the racing line impeded a fast lap"), "impeding");
assert.equal(guessOffence("Pit lane speeding 82 km/h"), "pit_lane_speeding");
assert.equal(guessOffence("Overtook off the track and kept the place"), "track_limits_advantage");
assert.equal(guessOffence("nothing recognisable"), null);
// scikit-learn's default token pattern drops one-character tokens
assert.deepEqual(tokens("Car 4 hit T1, Car 16!"), ["car", "hit", "t1", "car", "16"]);
console.log("engine ok");
