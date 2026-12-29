# Global Art Direction & Design System — Warcraft III (2002 / 1.31.1)

Technical and aesthetic reference for upscaling Warcraft III Classic textures, UI elements, and icons with **Nano Banana**.

---

## 1. Indicative Color Palettes (Hex)

### Factions
| Faction | Primary (Team / Identity) | Secondary (Materials) | Dominant Shadow | Light Accent |
| :--- | :--- | :--- | :--- | :--- |
| **Humans (Alliance)** | `#1E56A0` (Royal blue) | `#8A9099` (Steel) / `#C99A3B` (Aged gold) | `#232A34` (Slate) | `#F5B951` (Torch/window) |
| **Orcs (Horde)** | `#A82424` (Blood red) | `#5A4A3C` (Leather/wood) / `#4A4D52` (Raw iron) | `#1F1815` (Warm soot) | `#E86F24` (Brazier) |
| **Night Elves** | `#2C8CA6` (Lunar cyan) | `#5E5470` (Violet bark) / `#B8C2CC` (Silver) | `#1C1F38` (Indigo) | `#5CE1E6` (Wisp glow) |
| **Undead (Scourge)** | `#5D3B82` (Dark violet) | `#4F5459` (Basalt) / `#BFB59E` (Yellowed bone) | `#1A1721` (Purplish black) | `#5CFF4D` (Fel/Blight) |

### Key Biomes
| Biome | Primary Ground | Rock / Transition | Shadow / Fog | Accent |
| :--- | :--- | :--- | :--- | :--- |
| **Lordaeron (Summer)** | `#4F6F36` (Grass) | `#7D6A52` (Dirt) | `#2C3B24` | `#8E9599` (Cobblestones) |
| **Dalaran** | `#B8B5C2` (Light marble) | `#6E6385` (Arcane tiles) | `#312B42` | `#C79E4A` (Gold) |
| **Quel'Thalas** | `#6B8C3B` (Golden grass) | `#B86A2E` (Copper leaves) | `#4A3222` | `#E3C16F` (Sunlight) |
| **Durotar / Barrens** | `#B87B4B` (Ochre earth) | `#8A452D` (Red rock) | `#42261E` | `#C9A962` (Dry grass) |
| **Ashenvale** | `#2D4F40` (Moss) | `#4A4557` (Forest floor) | `#16242B` | `#4BC7C9` (Glow) |
| **Felwood** | `#3B3B31` (Ashen mud) | `#262326` (Dark rock) | `#171C14` | `#6CE83A` (Corruption) |
| **Northrend** | `#B8CADB` (Snow) | `#4A5666` (Frosted basalt) | `#2A3E59` | `#6ED4F5` (Ice) |
| **Broken Isles (Sunken Ruins)** | `#C9B27E` (Wet sand) | `#6A7A68` (Mossy stone) | `#1C404A` | `#3EB8B0` (Lagoon) |

---

## 2. UI Framing Style by Race

- **Humans**: Beveled **gray dressed stone** blocks, **riveted iron** borders, corners adorned with metallic scrollwork, **deep blue** button/panel backgrounds with matte fabric/stone texture.
- **Orcs**: Frames of **dark debarked timber logs**, leather bindings, **bleached bones and iron spikes** at the corners, coarse rivets, **burgundy red** inlays.
- **Night Elves**: Sinuous **ancient bark** intertwined with **dark green leaves**, **silver moonstone** inlays and crescent motifs, subtle cyan gems at intersections.
- **Undead**: **Cracked Gothic stone** in granite/black slate tones, **carved skulls and rusted chains**, sharp oxidized-iron scrollwork, violet/greenish **Blight** streaks in recesses.

---

## 3. Icon Readability at RTS Zoom (64×64 Native → Upscaled)

- **Composition**: Single central subject filling **70–85%** of the frame, silhouette immediately recognizable in peripheral vision.
- **Contrast**: Clearly separate the subject from the background (subtle halo, dark vignette, or complementary backdrop). Avoid busy backgrounds.
- **Shape weight**: Favor bold shapes, high-contrast painted edges (*chunky highlights*), and decisive shadows; micro-details (< 2 px at 64×64 scale) vanish in-game and create visual noise.
- **Border consistency**: Preserve standard Warcraft III borders (`BTN`, `DISBTN`, `PASBTN`, `ATT`) **without distorting or cropping them**. `DISBTN` remains uniformly darkened and desaturated.

---

## 4. *Hand-Painted* Style: Do vs. Don't

### Do (Warcraft III Classic 2002 Target)
- Controlled visible brush strokes, smooth painted gradients with emphasized edges.
- Light **baked overhead lighting** and soft ambient occlusion painted into recesses.
- Stylized wear (broad scratches, graphic cracks, crisp stone chips).
- Slightly saturated, high-contrast palette to remain readable at RTS camera distance.

### Strictly Avoid
- Modern photorealism, high-frequency noise (*film grain*, micro-pores, tiny gravel).
- Aggressive PBR effects (harsh specular reflections, plastic look, or mirror-chrome metal).
- Reinventing the original design (do not add new straps, patterns, faces, or runes absent from the source BLP).
- Soft focus or "AI plastic" smoothing that erases edges and brush strokes.

---

## 5. Mandatory BLP / UV Technical Constraints

- **Exact UV layout**: No shifting, zooming, cropping, or reorganizing UV islands. Every upscaled texture must align pixel-for-pixel (at N× scale) with the original.
- **Power-of-Two dimensions**: Strictly adhere to `64`, `128`, `256`, `512`, `1024`, `2048` px (rectangular ratios allowed, e.g. `512×256`, but always powers of 2).
- **Alpha & *Team Color***:
  - **Units / Buildings**: The alpha channel often defines **team color** zones (transparent = player-colored) or cutout masking. **Never let the AI model regenerate, smooth, or drop the alpha channel.** Always cleanly reinject the upscaled original alpha mask.
  - **UI / Icons / Effects**: Verify the alpha mode (true opacity vs. *team color*).
- **Mipmaps & Compression**: Regenerate a full **mipmap** chain (without black bleeding in transparent areas) before converting back to **BLP1** (Paletted or JPEG compatible with 1.31.1). Verify rendering remains clean at maximum RTS zoom-out.
- **Terrain textures (*Tilesets*)**: Verify **seamless** continuity (left/right and top/bottom edges) after upscaling to avoid visible grid seams on the map.
