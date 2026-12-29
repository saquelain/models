# Stopwatch

Metres, Z up, dial facing -Y with its centre at the origin. Made in Blender 5.0. No lights, camera or animation.

| Object | What | Origin |
|---|---|---|
| `BODY` | Case, side buttons, ring, glass, dial, 100 ticks | Dial centre |
| `BUTTON` | Top button. Pressed = move it down 0.03 (Z) | Its lower edge |
| `HAND` | Sweep hand, points up at rest, reaches 0.472 | Dial centre |
| `CAP` | Cap over the pivot | Dial centre |

| Size (m) | |
|---|---|
| Dial | 1.0 wide |
| Whole watch | 1.47 wide, 1.715 high, 0.27 deep |
| Digit window | centred 0.18 below the middle, 0.54 x 0.15 blank |
| Ticks | one per 0.01 turn, a wide one every 0.1, a pair at the top |

Materials are all Principled BSDF. `BODY` slot 0 is `ACCENT_Ring`: change its Base Color per look. Its Emission Color
is green with Strength 0. To light it, set Strength to about 1.6 and also turn the Base Color dark green, or the old
colour mixes in.

## Rendering it in layers

- Straight-on camera on the dial axis, with the dial centre in the middle of the picture, so the hand can be turned in 2D.
- Layer order: `BODY` + `BUTTON`, `HAND`, `CAP`, then the digits.
- Metal needs something to reflect: use large soft lights and a grey world, not a black one.
- The Standard view transform keeps the ring colour strong; AgX makes it paler.
- Outline the digits: the white hand passes behind them.

Rebuild: `python make_stopwatch.py stopwatch.blend`
