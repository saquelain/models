# Gaming PC: real parts, sizes (metres) and how they hold together

Axes: X = width (glass side is -X), Y = depth (front is -Y, rear is +Y), Z = up. Floor at Z = 0.

| Part | Size W x D x H (m) | Real material | Held by |
|---|---|---|---|
| Case body | 0.230 x 0.450 x 0.487 (0.505 with feet) | 1 mm powder-coated steel | Riveted and folded sheet |
| Feet (4) | 0.030 x 0.060 x 0.018 | ABS with rubber pad | Screwed to the floor pan |
| Front panel | 0.230 x 0.020 x 0.487 | ABS frame, perforated steel mesh (6 mm pitch) | Push clips into the steel front |
| Side panel, left | 0.004 x 0.410 x 0.470 | Tempered glass, black printed border | Hooks at the front, 2 thumbscrews at the rear |
| Side panel, right | 0.001 x 0.410 x 0.470 | Powder-coated steel | Same as the glass |
| Motherboard tray | 0.001 thick, at X = +0.085 | Powder-coated steel | Riveted to the floor and rear panel |
| PSU shroud | 0.100 high, full depth | Powder-coated steel | Riveted to the tray |
| Motherboard (ATX) | 0.244 x 0.305 x 0.0016 | FR4 with black solder mask | 9 brass standoffs (6.5 mm) and M3 screws |
| CPU pump block | dia 0.070 x 0.052 | Copper base, anodised aluminium ring, acrylic cap | 4 spring screws into the socket backplate |
| Radiator (240) | 0.277 x 0.120 x 0.027 | Painted aluminium fins and tanks | 8 screws through the roof |
| Coolant tubes (2) | dia 0.012 | Rubber in a nylon braid | Barbed swivel fittings with collars |
| Fans (6) | 0.120 x 0.120 x 0.025 | PBT frame, frosted blades, acrylic light ring | 4 self-tapping screws each: 3 front, 2 radiator, 1 rear |
| RAM (4 sticks) | 0.133 x 0.0075 x 0.044 | FR4, brushed aluminium, acrylic light bar | Pressed into DIMM slots, end latches |
| Graphics card | 0.320 x 0.137 x 0.058 | ABS shroud, aluminium backplate and fins, copper heatpipes | x16 slot plus 2 screws through the steel bracket |
| Power supply (ATX) | 0.150 x 0.150 x 0.086 | Powder-coated steel | 4 screws (6-32) through the rear panel |
| M.2 and chipset heatsinks | 0.080 x 0.024 x 0.010 | Brushed aluminium | M2 screws |
| SSD (2.5 inch) | 0.070 x 0.100 x 0.007 | Aluminium shell, foil label | 4 M2 screws into a steel sled on the tray |
| Cables: 24-pin, 8-pin CPU, 12V-2x6 GPU | strand dia 0.0036 | Woven sleeve | Latching connectors, combs, rubber grommets |
| Screws | M3 head dia 0.006, thumbscrew dia 0.012 | Nickel-plated steel | |

Fit checks, measured on the finished model by `check_fit.py`: GPU to front fans 80 mm, pump to glass 138 mm,
cables to glass 14 mm, coolant tubes to RAM 11 mm, radiator fans to motherboard 14 mm, and nothing cuts into the glass.
