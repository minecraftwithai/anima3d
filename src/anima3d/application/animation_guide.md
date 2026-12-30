# How to animate a mob

You are the animator. The user describes a movement in their own words; you decide the poses, the
tool computes what happens between them, draws it and measures it. There is no list of animation
types and no name is special: anything that can be described can be animated.

## 1. Method

1. **Read the description** and split it: which actions, in which order, how fast, with what mood.
   "Sneezes, loses its balance and falls sitting" is four beats: breathe in, sneeze, wobble, fall.
   Decide yourself what the user did not say, and tell them in one line.
2. **Look at the model** with `describe_model`: names, pivots, sizes, what touches what.
3. **Link the parts.** Models from texture-gen come with every part loose. Usually
   `"parents": {"head": "body", "right_arm": "body", "left_arm": "body"}`. Legs normally stay out,
   so the feet stay on the ground while the body moves. Outer layers go with what they cover
   (`"hat": "head"`, `"jacket": "body"`), and small pieces with what they touch (ears, snout,
   horns: `"head"`; a tail: `"body"`).
4. **Add the pivots that are missing** with `groups`. To move the whole mob (jump, fall, spin,
   lean from the feet), make a group with every part that has no parent:
   `"groups": {"whole": {"origin": [0, 0, 0], "children": ["body", "right_leg", "left_leg"]}}`.
   Put `origin` where the movement turns: the feet to fall over, the middle of the body for a flip.
   Look at the pivot of `body` too: in most humanoids it is at the **neck**, so bending the body
   swings the hips away from the legs. To bow or lean, make a group that turns at the hip and
   carries the body: `"torso": {"origin": [0, 12, 0], "children": ["body"]}`.
5. **Try the key poses** with `preview_pose`: the two or three that carry the idea. A pose that
   does not read as a still image will not read in motion.
6. **Animate**, then look at the filmstrip frame by frame and compare it with **each part of the
   description**. Read the report. Fix the poses and call `animate` again, as many times as
   you still see something wrong.
7. **Tell the user** where the GIF is (they see the movement there) and the animated `.bbmodel`
   (it opens in Blockbench with the animation in it).

When the description and this guide disagree, the description wins.

## 2. Directions

The mob looks to `-z`; `+x` is **its** right side (left of the image in the FRONT view); `y` is up.
Rotations are degrees added to the part at rest.

| Positive | Hanging part (arm, leg, tail down) | Upright part (head, body, whole) |
|---|---|---|
| `x` | swings **forward** | tilts **backward** (a head looks up) |
| `y` | turns to the mob's left | turns to the mob's left |
| `z` | swings to the mob's **right** | tilts to the mob's **left** |

- Kick forward: `right_leg` `[60, 0, 0]`. Bow: `torso` (hip pivot) `[-30, 0, 0]`. Look down: `head` `[-25, 0, 0]`.
- Arms straight ahead (zombie): `[90, 0, 0]`. Arms up: `[180, 0, 0]`.
- Arms open to the sides: `right_arm` `[0, 0, 90]`, `left_arm` `[0, 0, -90]`.
- A raised arm is upright, so its `z` works like a head's. Arms up in a V: `right_arm`
  `[180, 0, -25]`, `left_arm` `[180, 0, 25]`; the other signs cross them over the head.
- Fall on its back: `whole` `[90, 0, 0]`. On its face: `[-90, 0, 0]`. On its right side:
  `[0, 0, -90]`.
- Mirroring a pose: swap left and right, change the sign of `y` and `z` rotations and of `x`
  position.
- `position` is in pixels: `[0, 2, 0]` is 2 up. A forward step of the whole mob is `z` negative.

A child adds its movement to its parent's: if the body bows `-30` and the head should keep
looking ahead, give the head `+30`.

## 3. Time

- The part follows a curve through the poses that name it. **A part that a pose does not name is not
  held there**: it is on its way from its previous pose to its next one. To hold a part, repeat its
  value.
- Each of `rotation`, `position` and `scale` has its own path. A `position` that is only written at
  0.9 s is already moving at 0.1 s: a mob that should stay on the ground until then floats.
- A part without a value at time 0 starts at rest there. If it only acts at second 2, write its
  rest value (`"rotation": [0, 0, 0]`) just before it starts, or it will drift from the beginning.
- `ease` says how the movement **leaves** a pose:
  - `smooth` (default): a curve through the poses. Good for almost everything that is alive. It can
    pass a little beyond a pose; when it must not (a foot on the ground), use another one.
  - `ease_in`: starts slow and speeds up. Falls, strikes, the way down of a jump.
  - `ease_out`: starts fast and slows down. The way up of a jump, a landing, a recoil.
  - `linear`: constant speed. Spinning, machines.
  - `step`: stay still, then jump to the next pose. Blinks, robots, glitches.
- `loop`: `loop` closes by itself (do not repeat the first pose at the end). `once` plays and goes
  back to rest: end near the rest pose. `hold` stays in the last pose: a death, sitting down.
- `mirror_half: true` writes the second half with the sides swapped: for walking, running, swaying.
  Name both sides in each pose.

Typical lengths, to start from: walk 1.0 s, run 0.5, breathing 2 to 4, attack 0.4 to 0.7, a jump
0.8, a death 1.0 to 1.5.

## 4. What makes it feel alive

- **Prepare, act, settle.** Before a strike the arm goes back; before a jump the body goes down;
  after a landing it sinks and comes back. The preparation is slower than the action.
- **Not everything at once.** The body leads, the head and the arms follow a little later (0.05 to
  0.15 s); a tail later still.
- **Weight.** Heavy mobs move slowly, with little height and long pauses; light ones are quick and
  bounce.
- **Contrast of time.** Hold the important pose for a moment (0.1 to 0.3 s, repeating its values).
- **Feet.** A turned leg lifts its foot a little: about 1 px at 35° for a leg of 12 x 4 px (the foot
  is flat, so its edge stays lower than its middle). Lower the whole mob by that much at that
  moment with a group that carries body and legs, and bring it back when the legs are straight.
- **Small movements are lost.** Below 5° or 1 px nobody notices in the game.

## 5. The usual Minecraft look

When the user does not ask for anything else: rigid parts, few poses, clear silhouettes. Legs swing
25 to 45° when walking, arms a bit less and opposite to the legs, the body turns 3 to 6°, the head is
steady. Exaggeration, dances and impossible movements are right when they were asked for.

Parts do not bend: an arm made of one box has no elbow. If the description needs one, say so, and
suggest a model with the arm in two parts.

## 6. Complete examples

They use a mob with `head`, `body`, two arms and two legs. They show how to build a movement, not
which movements exist: start from the user's description, not from the closest example.

A walk, written by halves:

```json
{
  "model": "MODEL",
  "parents": {"head": "body", "right_arm": "body", "left_arm": "body"},
  "groups": {"whole": {"origin": [0, 0, 0], "children": ["body", "right_leg", "left_leg"]}},
  "animations": [{
    "name": "walk", "length": 1.0, "loop": "loop", "mirror_half": true,
    "poses": [
      {"time": 0, "label": "contact", "bones": {
        "whole": {"position": [0, -0.7, 0]},
        "body": {"rotation": [0, 5, 0]}, "head": {"rotation": [0, -5, 0]},
        "right_leg": {"rotation": [32, 0, 0]}, "left_leg": {"rotation": [-32, 0, 0]},
        "right_arm": {"rotation": [-28, 0, 0]}, "left_arm": {"rotation": [28, 0, 0]}}},
      {"time": 0.25, "label": "passing", "bones": {"whole": {"position": [0, 0, 0]}}}
    ]
  }]
}
```

Standing and breathing:

```json
{
  "model": "MODEL",
  "parents": {"head": "body", "right_arm": "body", "left_arm": "body"},
  "animations": [{
    "name": "idle", "length": 3.0, "loop": "loop",
    "poses": [
      {"time": 0, "bones": {
        "body": {"scale": 1}, "head": {"rotation": [0, 0, 0]},
        "right_arm": {"rotation": [0, 0, 2]}, "left_arm": {"rotation": [0, 0, -2]}}},
      {"time": 1.4, "label": "in", "bones": {
        "body": {"scale": [1.04, 1.0, 1.08]}, "head": {"rotation": [4, 0, 0]},
        "right_arm": {"rotation": [0, 0, 6]}, "left_arm": {"rotation": [0, 0, -6]}}},
      {"time": 2.2, "bones": {"head": {"rotation": [1, 14, 0]}}}
    ]
  }]
}
```

A strike with the right arm: slow preparation, fast blow, short stop, return:

```json
{
  "model": "MODEL",
  "parents": {"head": "body", "right_arm": "body", "left_arm": "body"},
  "groups": {"torso": {"origin": [0, 12, 0], "children": ["body"]}},
  "animations": [{
    "name": "attack", "length": 0.7, "loop": "once",
    "poses": [
      {"time": 0, "ease": "ease_out", "bones": {
        "torso": {"rotation": [0, 0, 0]}, "right_arm": {"rotation": [0, 0, 0]},
        "left_arm": {"rotation": [0, 0, 0]}, "head": {"rotation": [0, 0, 0]}}},
      {"time": 0.28, "label": "ready", "ease": "ease_in", "bones": {
        "torso": {"rotation": [4, -18, 0]}, "right_arm": {"rotation": [155, 0, 12]},
        "left_arm": {"rotation": [25, 0, -8]}, "head": {"rotation": [0, 18, 0]}}},
      {"time": 0.4, "label": "hit", "ease": "linear", "bones": {
        "torso": {"rotation": [-14, 20, 0]}, "right_arm": {"rotation": [45, 0, -10]},
        "left_arm": {"rotation": [-30, 0, -8]}, "head": {"rotation": [10, -20, 0]}}},
      {"time": 0.48, "ease": "smooth", "bones": {
        "torso": {"rotation": [-14, 20, 0]}, "right_arm": {"rotation": [40, 0, -10]}}},
      {"time": 0.7, "bones": {
        "torso": {"rotation": [0, 0, 0]}, "right_arm": {"rotation": [0, 0, 0]},
        "left_arm": {"rotation": [0, 0, 0]}, "head": {"rotation": [0, 0, 0]}}}
    ]
  }]
}
```

A death: hit, knees give way, falls on its right side and stays:

```json
{
  "model": "MODEL",
  "parents": {"head": "body", "right_arm": "body", "left_arm": "body"},
  "groups": {
    "torso": {"origin": [0, 12, 0], "children": ["body"]},
    "whole": {"origin": [4, 0, 0], "children": ["torso", "right_leg", "left_leg"]}},
  "animations": [{
    "name": "death", "length": 1.2, "loop": "hold",
    "poses": [
      {"time": 0, "ease": "ease_out", "bones": {
        "whole": {"rotation": [0, 0, 0], "position": [0, 0, 0]},
        "torso": {"rotation": [0, 0, 0]}, "head": {"rotation": [0, 0, 0]},
        "right_arm": {"rotation": [0, 0, 0]}, "left_arm": {"rotation": [0, 0, 0]}}},
      {"time": 0.2, "label": "hit", "bones": {
        "torso": {"rotation": [14, 0, 6]}, "head": {"rotation": [20, 0, 10]},
        "right_arm": {"rotation": [-20, 0, 25]}, "left_arm": {"rotation": [-20, 0, -25]}}},
      {"time": 0.4, "ease": "ease_in", "bones": {
        "whole": {"rotation": [0, 0, 0], "position": [0, 0, 0]},
        "torso": {"rotation": [6, 0, -6]}}},
      {"time": 0.9, "label": "ground", "ease": "ease_out", "bones": {
        "whole": {"rotation": [0, 0, -90], "position": [0, 4, 0]},
        "torso": {"rotation": [0, 0, 0]},
        "head": {"rotation": [0, 0, 12]}, "right_arm": {"rotation": [30, 0, 0]},
        "left_arm": {"rotation": [40, 0, 10]}}},
      {"time": 1.2, "label": "still", "bones": {
        "head": {"rotation": [0, 0, 0]}, "left_arm": {"rotation": [15, 0, 0]}}}
    ]
  }]
}
```

Something nobody named: "crouches, jumps with a full turn in the air, lands and celebrates":

```json
{
  "model": "MODEL",
  "parents": {"head": "body", "right_arm": "body", "left_arm": "body"},
  "groups": {
    "torso": {"origin": [0, 12, 0], "children": ["body"]},
    "whole": {"origin": [0, 0, 0], "children": ["torso", "right_leg", "left_leg"]}},
  "animations": [{
    "name": "spin_jump_and_cheer", "length": 2.0, "loop": "once",
    "poses": [
      {"time": 0, "ease": "ease_out", "bones": {
        "whole": {"position": [0, 0, 0], "rotation": [0, 0, 0], "scale": 1},
        "torso": {"rotation": [0, 0, 0]},
        "right_arm": {"rotation": [0, 0, 0]}, "left_arm": {"rotation": [0, 0, 0]}}},
      {"time": 0.35, "label": "crouch", "ease": "ease_out", "bones": {
        "whole": {"position": [0, 0, 0], "rotation": [0, 0, 0], "scale": [1.08, 0.85, 1.08]},
        "torso": {"rotation": [-20, 0, 0]},
        "right_arm": {"rotation": [-45, 0, 0]}, "left_arm": {"rotation": [-45, 0, 0]}}},
      {"time": 0.7, "label": "top", "ease": "ease_in", "bones": {
        "whole": {"position": [0, 18, 0], "rotation": [0, 200, 0], "scale": [0.95, 1.08, 0.95]},
        "torso": {"rotation": [0, 0, 0]},
        "right_arm": {"rotation": [0, 0, 80]}, "left_arm": {"rotation": [0, 0, -80]}}},
      {"time": 1.0, "label": "land", "ease": "ease_out", "bones": {
        "whole": {"position": [0, 0, 0], "rotation": [0, 360, 0], "scale": [1.1, 0.82, 1.1]},
        "torso": {"rotation": [-15, 0, 0]},
        "right_arm": {"rotation": [30, 0, 30]}, "left_arm": {"rotation": [30, 0, -30]}}},
      {"time": 1.25, "label": "cheer", "bones": {
        "whole": {"scale": 1}, "torso": {"rotation": [8, 0, 0]},
        "right_arm": {"rotation": [180, 0, -15]}, "left_arm": {"rotation": [180, 0, 15]}}},
      {"time": 1.45, "bones": {
        "right_arm": {"rotation": [180, 0, -45]}, "left_arm": {"rotation": [180, 0, 45]}}},
      {"time": 1.65, "bones": {
        "torso": {"rotation": [8, 0, 0]},
        "right_arm": {"rotation": [180, 0, -15]}, "left_arm": {"rotation": [180, 0, 15]}}},
      {"time": 2.0, "bones": {
        "whole": {"rotation": [0, 360, 0]}, "torso": {"rotation": [0, 0, 0]},
        "right_arm": {"rotation": [0, 0, 0]}, "left_arm": {"rotation": [0, 0, 0]}}}
    ]
  }]
}
```

## 7. Reading the report

Nothing in it stops the animation: decide with the description in hand.

| Code | Usually | It is fine when |
|---|---|---|
| `BELOW_GROUND` | a mistake: raise the mob or bend less | it digs, sinks or dives |
| `FLOATING` | a mistake in walks: lower the mob | it flies, swims or hangs |
| `LOOP_JUMP` | a mistake: remove the pose at the end | the jump is the effect (a glitch) |
| `LOOP_HITCH` | add a pose near the end that leads to the first | the loop restarts with a blow |
| `DETACHED` | a mistake: less `position` on that part | the part comes off on purpose |
| `UNLINKED` | a mistake: add it to `parents` | the parts are really separate |
| `BARELY_MOVES` | use larger values | a very calm breath |
| `FAST_SPIN` | check the sign or add a pose in between | a spin |
