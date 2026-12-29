# Kirana shop, realistic

A small Indian neighbourhood grocery with real shop proportions, built from code for Three.js. A more detailed take on [kirana-shop](../kirana-shop/). Original design, no real brands.

```js
import * as THREE from 'three';
import { createModel } from './createModel.js';
scene.add(createModel(THREE));
```

Y up, front +Z, centred, 1.60 x 1.90 x 1.50, 48,510 triangles, 35 meshes. The units are not real metres.

| Name | What | Pivot |
|---|---|---|
| `shop` | Base, walls, frame, shelves, sign board, sack, crate | Ground, middle of the shop |
| `awning` | Cloth, scallops and metal arms | Where it meets the wall |
| `rupeeSign` | Big sign and its plinth | Its foot |
| `counter` | White counter | Ground |
| `paymentMachine` | Card machine | Where it stands on the counter |
| `receipt` | Paper, a child of `paymentMachine` so it travels with it | The slot |
| `coin1`, `coin2`, `coin3` | Floating coins | Their centres |

Nine shared `MeshStandardMaterial`s: white, navy, dark, cream, peach, orange, metal, screen and glass (see-through).

`preview.html` opens on its own. After changing `createModel.js` or `preview.src.html`, run `node make_preview.mjs`.
