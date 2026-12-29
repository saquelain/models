# 3D models

Models built from Python scripts with Blender's `bpy` module. Every model has a script, GLB files, a parts list and preview renders, and all but the kirana shops, the wallet and the kite (made in Three.js) have a Blender file.

`index.html` is a gallery of every model in 3D. It reads `catalog.json`, so a new entry there appears by itself.

| Model | Preview | Width x height x depth (m) | Files |
|---|---|---|---|
| [Gaming PC](gaming-pc/) | <img src="gaming-pc/renders/hero.png" width="220"> | 0.231 x 0.507 x 0.462 | [web GLB](gaming-pc/gaming_pc.web.glb), [full GLB](gaming-pc/gaming_pc.glb), [.blend](gaming-pc/gaming_pc.blend) |
| [Captain Drizzle](captain-drizzle/) | <img src="captain-drizzle/renders/front.png" width="220"> | 0.868 x 1.41 x 0.706 | [web GLB](captain-drizzle/captain_drizzle.web.glb), [full GLB](captain-drizzle/captain_drizzle.glb), [.blend](captain-drizzle/captain_drizzle.blend) |
| [Stopwatch](stopwatch/) | <img src="stopwatch/renders/front.png" width="220"> | 1.47 x 1.715 x 0.27 | [web GLB](stopwatch/stopwatch.web.glb), [full GLB](stopwatch/stopwatch.glb), [.blend](stopwatch/stopwatch.blend) |
| [Kirana shop](kirana-shop/) | <img src="kirana-shop/renders/front.png" width="220"> | 1.59 x 1.9 x 1.4 (not real metres) | [web GLB](kirana-shop/kirana_shop.web.glb), [full GLB](kirana-shop/kirana_shop.glb), [Three.js module](kirana-shop/createModel.js) |
| [Kirana shop, realistic](kirana-shop-real/) | <img src="kirana-shop-real/renders/front.png" width="220"> | 1.6 x 1.9 x 1.5 (not real metres) | [web GLB](kirana-shop-real/kirana_shop_real.web.glb), [full GLB](kirana-shop-real/kirana_shop_real.glb), [Three.js module](kirana-shop-real/createModel.js) |
| [Rupee wallet](rupee-wallet/) | <img src="rupee-wallet/renders/front.png" width="220"> | 1.42 x 1.86 x 0.5 (not real metres) | [web GLB](rupee-wallet/rupee_wallet.web.glb), [full GLB](rupee-wallet/rupee_wallet.glb), [Three.js module](rupee-wallet/createModel.js) |
| [Patang kite](patang-kite/) | <img src="patang-kite/renders/front.png" width="220"> | 1.84 x 1.78 x 0.66 (not real metres) | [web GLB](patang-kite/patang_kite.web.glb), [full GLB](patang-kite/patang_kite.glb), [Three.js module](patang-kite/createModel.js) |

## For AI assistants

1. Read [`catalog.json`](catalog.json). It lists every model with tags, size, orientation, triangle count, file paths and notes.
2. Look at the preview images to check that a model fits.
3. Download with `raw_base_url` + the file path, for example:
   `https://raw.githubusercontent.com/saquelain/models/main/captain-drizzle/captain_drizzle.web.glb`

Which file to use:

- **`*.web.glb`**: websites and games. Small, but the loader needs meshopt support.
- **`*.glb`**: other tools. Same model without geometry compression.
- **`*.blend`**: editing and rendering in Blender (made with 5.3; the stopwatch with 5.0).
- **`build_*.py`**: changing the model itself.

In three.js:

```js
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';

const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
const { scene: model } = await loader.loadAsync('captain_drizzle.web.glb');
```

## Rebuild a model

```bash
pip install bpy numpy scikit-image
python captain-drizzle/build_hero.py --render front,face --samples 64 --scale 1
python gaming-pc/build_pc.py --render hero,inside,rear
python stopwatch/make_stopwatch.py stopwatch/stopwatch.blend
```

Add `--glb` to export the full GLB. The `.web.glb` files are that export, compressed with glTF Transform (meshopt).

## Add a model

Make a folder named after its id with the same kinds of files, then add an entry to `catalog.json` and a row to the table above.

The gallery also needs `files.thumb` (a 640 x 480 picture) and, if you like, `stage`, `yaw`, `light` and `motion`
(explained in `gallery_fields`). In the web GLB, give each mesh its own child node before compressing: the compressor moves
the node that holds the mesh, which would shift the pivot of moving parts.
