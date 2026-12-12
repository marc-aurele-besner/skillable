# Conversion constants and sources

Use exact defined values where a definition exists, and cite the source in the code comment and on the page. Primary references:

- BIPM, *The International System of Units (SI Brochure)*, 9th edition: https://www.bipm.org/en/publications/si-brochure
- NIST Special Publication 811, *Guide for the Use of the International System of Units*: https://www.nist.gov/pml/special-publication-811
- NIST Handbook 44, Appendix C, *General Tables of Units of Measurement*: https://www.nist.gov/pml/owm/nist-handbook-44-current-edition
- IEC 80000-13 for binary prefixes (KiB, MiB); ISO 216 for paper sizes.

Re-check any value against the source before shipping; this table is a starting point, not the citation.

## Exact by definition

| Quantity | Definition | Note |
|----------|------------|------|
| inch | 0.0254 m | International yard and pound agreement (1959) |
| foot | 0.3048 m | |
| yard | 0.9144 m | |
| mile (international) | 1609.344 m | US survey mile differs slightly and is deprecated |
| pound (avoirdupois) | 0.45359237 kg | |
| ounce (avoirdupois) | 28.349523125 g | 1/16 lb |
| US liquid gallon | 231 in³ = 3.785411784 L | |
| US fluid ounce | 29.5735295625 mL | 1/128 US gallon |
| imperial gallon | 4.54609 L | |
| litre | 0.001 m³ | |
| standard atmosphere | 101325 Pa | |
| bar | 100000 Pa | |
| pound-force | 4.4482216152605 N | so 1 psi ≈ 6894.757 Pa (derived, round for display) |
| kilowatt-hour | 3.6 MJ | 1 Wh = 3600 J |
| thermochemical calorie | 4.184 J | the IT calorie is 4.1868 J: say which one the page uses |
| kelvin from celsius | K = °C + 273.15 | affine, not a factor |
| fahrenheit from celsius | °F = °C × 9/5 + 32 | affine, not a factor |
| milliampere-hour to coulomb | 1 mAh = 3.6 C | |
| kilobyte (SI) | 1000 B | kibibyte (IEC) is 1024 B: show both when the domain is ambiguous |

## Conversions that need an extra input

These are not unit conversions on their own. The converter must ask for, or take from data, the missing quantity and show it as an assumption.

| From → to | Needs | Formula |
|-----------|-------|---------|
| mAh → Wh | voltage (nominal) | Wh = mAh × V / 1000 |
| W → A | voltage (and power factor for AC) | A = W / V (DC) |
| mass → volume | density | V = m / ρ |
| cups → grams | density of the ingredient | grams = cups × mL per cup × ρ (US cup = 236.5882365 mL; metric cup = 250 mL) |
| AWG → diameter | the AWG formula | d(mm) = 0.127 × 92^((36 − n) / 39) |

## Not standardized: treat as lookup data, not math

Clothing and shoe sizes, ring sizes by country, tyre and battery cross-references between brands, paper weights between systems. These come from a cited chart or the site's own data, row by row, with the source on the page. Never interpolate between rows.

## Test vectors to include

- Each factor round-trips: `convert(convert(x, a, b), b, a) ≈ x` within tolerance.
- One known value per pair from the source (1 in = 25.4 mm, 0 °C = 32 °F, −40 °C = −40 °F, 100 °C = 373.15 K, 1 US gal = 3.785411784 L).
- Incompatible dimensions are refused (mm to kg returns an error, not a number).
