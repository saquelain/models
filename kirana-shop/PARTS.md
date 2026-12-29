# Kirana shop

A toy-like Indian neighbourhood grocery, built from code for Three.js. Original design, no real brands.

```js
import * as THREE from 'three';
import { createModel } from './createModel.js';
scene.add(createModel(THREE));
```

Y up, front +Z, centred, 1.59 x 1.90 x 1.40, 45,706 triangles, 30 meshes. The units are not real metres.

| Name | What | Pivot |
|---|---|---|
| `shop` | Base, walls, frame, shelves, sign board, sack, crate | Ground, middle of the shop |
| `awning` | Stripes and scallops | Where it meets the wall |
| `rupeeSign` | Big sign and its plinth | Its foot |
| `counter` | White counter | Ground |
| `paymentMachine` | Card machine | Where it stands on the counter |
| `receipt` | Paper, a child of `paymentMachine` so it travels with it | The slot |
| `coin1`, `coin2`, `coin3` | Floating coins | Their centres |

Six shared `MeshStandardMaterial`s named after their colours: white, navy, dark, cream, peach, orange.

`preview.html` opens on its own. After changing `createModel.js` or `preview.src.html`, run `node make_preview.mjs`.
