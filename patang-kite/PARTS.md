# Patang kite

A traditional Indian fighter kite in flight, built from code for Three.js. Original design, no real brands.

```js
import * as THREE from 'three';
import { createModel } from './createModel.js';
scene.add(createModel(THREE));
```

Y up, front +Z, centred, 1.84 x 1.78 x 0.66, 30,552 triangles, 12 meshes. The units are not real metres.

| Name | What | Pivot |
|---|---|---|
| `mainKite` | Paper, rupee sign, sticks and bridle, tilted 25 degrees | Middle of the kite |
| `fin` | Peach fin, a child of `mainKite` | Bottom tip of the kite |
| `string` | The long line | Where it is tied to the bridle |
| `smallKite1`, `smallKite2` | White kite, navy kite | Their middles |

To animate the string, keep its top at `stringKnot` (an empty object inside `mainKite`) and move its points using the geometry attribute `along`, which runs from 0 at the kite to 1 at the free end. `idle()` in `preview.src.html` shows how.

`preview.html` opens on its own. After changing `createModel.js` or `preview.src.html`, run `node make_preview.mjs`.
