# Rupee wallet

A thick navy wallet with seven rupee coins flying out, built from code for Three.js. Original design, no real brands.

```js
import * as THREE from 'three';
import { createModel } from './createModel.js';
scene.add(createModel(THREE));
```

Y up, front +Z, centred, 1.42 x 1.86 x 0.50, 45,110 triangles, 31 meshes. The units are not real metres.

| Name | What | Pivot |
|---|---|---|
| `wallet` | Covers, fold, lining, stitching and the big sign, tilted 15 degrees | Its middle |
| `clasp` | Strap and button, a child of `wallet` | The right edge |
| `card1`, `card2` | White card, peach card, children of `wallet` | The bottom edge of the card |
| `coin1` to `coin7` | From the opening (small) to the top (large) | Their centres |

Moving `wallet` takes the clasp and cards with it. The coins are separate.

`preview.html` opens on its own. After changing `createModel.js` or `preview.src.html`, run `node make_preview.mjs`.
