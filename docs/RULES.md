# Rules and where the numbers come from

SheetZero checks every design before it builds. **Errors** stop a build: the design cannot be built as written (an opening longer than its wall, a span of minus five metres). **Guidelines** are warnings: the design builds, but a number is outside a usual range.

Read this first:

- These are guidelines for concept work. They are **not legal compliance**. Building rules in India are set by each state and city (development control rules, bye-laws), and they differ by city, plot size, road width and building use. Your local authority's current rules decide.
- The building numbers below were checked against the **2005 text of the National Building Code of India, Part 3**, which I could read in full. On 30 April 2026 the Bureau of Indian Standards withdrew the 2016 edition (SP 7:2016) and put **SP 7:2026, National Building Construction Standards 2026** in its place ([gazette notice, 30 April 2026](https://egazette.gov.in/WriteReadData/2026/272177.pdf)). I have not read the 2016 or the 2026 text: both are sold by BIS. Some of these numbers may have changed.
- Where I found no code source for a number, it is labelled **rule of thumb**.
- I checked all sources on 8 December 2026.

## Sources

| Short name | What it is | Link |
|---|---|---|
| NBC 2005 Part 3 | National Building Code of India 2005, Part 3, Development Control Rules and General Building Requirements. Public copy of the BIS text. | [archive.org text](https://archive.org/stream/gov.in.is.sp.7.1.2005/is.sp.7.1.2005_djvu.txt) |
| IRC:5-2015 | Indian Roads Congress, Standard Specifications and Code of Practice for Road Bridges, Section I, General Features of Design. | [law.resource.org PDF](https://law.resource.org/pub/in/bis/irc/irc.gov.in.005.2015.pdf) |
| Bye-law summary | A 2021 summary of model building bye-laws, Chapter 4. Secondary source; it does not name the year of the bye-laws it summarises. | [advocatetanmoy.com](https://advocatetanmoy.com/general-building-requirements-india-model-building-bye-laws/) |
| Caltrans BDP 6.2 | California Department of Transportation, Bridge Design Practice, Chapter 6.2 Steel Plate Girders, section 6.2.4.1, quoting AASHTO Table 2.5.2.6.3-1. | [dot.ca.gov PDF](https://dot.ca.gov/-/media/dot-media/programs/engineering/documents/bridge-design-practices/202210bdpchapter62steelplategirdersa11y.pdf) |
| Cooper Union notes | Bridge design lecture notes, Cooper Union, quoting AASHTO on truss depth. | [engfac.cooper.edu PDF](https://engfac.cooper.edu/pages/tzavelis/uploads/Bridges1.pdf) |
| Warwick ES196 | University of Warwick, ES196 reading on bridge types. | [warwick.ac.uk PDF](https://warwick.ac.uk/fac/sci/eng/undergraduate/offerholders/tasterday/es196relevant_reading.pdf) |

## Buildings

| Code in the app | Level | Number used | Source |
|---|---|---|---|
| `storey_height` | warn | Clear height (floor to floor minus slab) at least **2.75 m** | NBC 2005 Part 3, 12.2.1: habitable rooms not less than 2.75 m from floor to the lowest point of the ceiling. |
| `plinth` | warn | Plinth at least **0.45 m** | NBC 2005 Part 3, 12.1.1: plinth not less than 450 mm from the surrounding ground level. |
| `room_area` | warn | Habitable room at least **9.5 sq m** clear | NBC 2005 Part 3, 12.2.2. (It allows a second room of 7.5 sq m. The app checks every habitable room against 9.5, so it is stricter for second rooms.) |
| `room_width` | warn | Habitable room at least **2.4 m** wide, clear | NBC 2005 Part 3, 12.2.2. |
| `kitchen_area` | warn | Kitchen at least **5.0 sq m** clear | NBC 2005 Part 3, 12.3.2, for a kitchen with a separate dining area. (4.5 sq m with a separate store, 7.5 sq m if it is also the dining room.) |
| `kitchen_width` | warn | Kitchen at least **1.8 m** wide | NBC 2005 Part 3, 12.3.2. |
| `bath_area` | warn | Bathroom at least **1.8 sq m** clear | NBC 2005 Part 3, 12.4.2. (WC 1.1 sq m, combined bath and WC 2.8 sq m; the app has one "wet" room type and uses 1.8.) |
| `bath_width` | warn | Bathroom at least **1.2 m** wide | NBC 2005 Part 3, 12.4.2. |
| `window_area` | warn | Windows and vents at least **1/10** of the clear floor area of a habitable room, **1/8** for a kitchen | NBC 2005 Part 3, 15.1.2: one-tenth for a dry hot climate, one-sixth wet hot, one-eighth intermediate, one-twelfth cold. The app uses the smallest of the warm-climate figures; Note 3 adds 25 percent for a kitchen. The bye-law summary (4.10.2) also gives 1/10. The app counts the full opening, frame included, so it is a little generous. |
| `parapet` | warn | Parapet **1.0 to 1.2 m** on a flat roof | NBC 2005 Part 3, 12.11: not less than 1.0 m and not more than 1.2 m. The bye-law summary (4.11) says 1.0 to 1.5 m, so sources differ. |
| `stair_width` | warn | Each flight at least **1.0 m** wide | NBC 2005 Part 3, 12.18.1.1 (a): residential buildings (dwellings) 1.0 m; 0.75 m allowed for two-storey row housing. The bye-law summary (4.8.6) gives 0.9 m for low-rise houses and 1.25 m for flats, so sources differ. |
| `stair_riser` | warn | Riser at most **190 mm** | NBC 2005 Part 3, 12.18.1.3: 190 mm for residential buildings. Sources differ: the bye-law summary (4.8.9) gives 19 cm for residential high-rise buildings and 15 cm for other buildings. The app uses 190 mm. If your city follows the 150 mm figure, the default 165 mm riser will need changing. |
| `stair_tread` | warn | Tread at least **250 mm** | NBC 2005 Part 3, 12.18.1.2: 250 mm for residential buildings. |
| `stair_flight` | warn | At most **12 risers** per flight | NBC 2005 Part 3, 12.18.1.3. |
| `door_width` | warn | Main door at least **0.9 m**, other doors at least **0.75 m** | 0.9 m: NBC 2005 Part 3, Annex D, D-3.3.1 (clear width for accessible doors) and the bye-law summary, Table 4.2 (habitable room doors on plots over 50 sq m). 0.75 m for other doors: **rule of thumb** (bathroom doors), no code source found. |
| `door_height` | warn | Doors at least **2.0 m** high | Bye-law summary, Table 4.2: 2.0 m on plots up to 50 sq m, 2.2 m on bigger plots. The app uses 2.0 m. |
| `wall_at_opening` | warn | An interior wall that meets or crosses another wall where a door or window is: its centre line inside the opening, or its face more than **50 mm** into it | **Rule of thumb**, no code source. The partition would stand in front of the opening. 50 mm is the same allowance the app uses for wall beside an opening, so a door frame that sits against a partition is not flagged. Exterior walls are not checked here: they meet at the corners. |
| `stair_top` | warn | A stair on the top storey | Not a code rule. The model cuts the stair hole in the roof slab, which is rarely what you want. |
| `coverage`, `fsi` | warn | Only the limits **you type** | None built in. Coverage and FSI (floor space index, also called FAR) limits differ by city, zone, plot size and road width. NBC 2005 Part 3 Table 3 and Table 4 give model values, but local rules replace them. |
| `setback_*` | error | Building must sit inside the setback lines **you type** | None built in, for the same reason. |

### The look and the elevation kit

Colours are a matter of taste and have no rule beyond their form: a colour must be written `#RRGGBB` (code `colour`, an error). A part name in `finish.colours` must be one the app knows (code `finish`, an error).

The sizes of the elevation kit are kept inside these ranges (code `finish`, an error outside them). None of them comes from a code. They are **rules of thumb** that keep the parts in proportion to a house, chosen for this app.

| Field | Range | Default | Why |
|---|---|---|---|
| `finish.sunshade_depth` | 0.2 to 1.2 m | 0.5 m | **Rule of thumb.** Under 0.2 m a sunshade throws almost no shade; over 1.2 m it is a balcony slab, not a sunshade. |
| `finish.bands.height` | 0.075 to 0.6 m | 0.3 m | **Rule of thumb.** From a thin line to a deep band; deeper than 0.6 m it reads as a wall panel. |
| `finish.bands.projection` | 0.025 to 0.3 m | 0.075 m | **Rule of thumb.** A band that stands out more than 0.3 m reads as a ledge. |
| `finish.canopy.depth` | 0.3 to 3.0 m | 1.2 m | **Rule of thumb.** 3 m covers a car's length of porch; a deeper one needs posts, which the model does not have. |
| `finish.canopy.side_overhang` | 0 to 2.0 m | 0.5 m | **Rule of thumb.** |
| `finish.steps.tread` | 0.25 to 0.45 m | 0.3 m | 0.25 m is the stair tread minimum used above (NBC 2005 Part 3, 12.18.1.2). 0.45 m is a **rule of thumb** for a long, easy outside step. |
| `finish.steps.side_overhang` | 0 to 1.5 m | 0.4 m | **Rule of thumb.** |
| `roof.parapet_height` | 0 to 5 m | 1.0 m | The structure limit the app already had. The guideline `parapet` (1.0 to 1.2 m, NBC 2005 Part 3, 12.11) still warns outside its range; 0 means no parapet and is not warned. |

The defaults are the sizes the engine used before they could be changed, so an older spec builds as it did.

How the app measures:

- Room polygons are drawn on wall centre lines. Areas and widths are checked on the **clear** room, pulled in by half the thickness of each wall the room sits on (115 mm for a 230 mm exterior wall, 57.5 mm for a 115 mm partition). Before version 0.2 the app checked centre-line areas, which overstated every room.
- Clear height is storey height minus slab thickness. There is no finished floor or false ceiling in the model.
- A window counts for a room when its centre sits on one of the room's edges.

Errors (the design cannot be built as written): missing or malformed fields, a colour not written `#RRGGBB`, an elevation kit size outside its range, a footprint that crosses itself, storeys that overlap, two walls with the same id, a wall on a storey that does not exist, exterior walls not in loop order, an opening that does not fit its wall, overlapping openings, a stair outside the footprint, a gable roof on a footprint that is not a rectangle, a building that crosses a setback line, and footprints under 2 m or over 200 m across.

## Bridges

| Code in the app | Level | Number used | Source |
|---|---|---|---|
| `carriageway` | warn | **4.25 m** for one lane, **7.5 m** for two, plus **3.5 m** for each extra lane | IRC:5-2015, 104.3.1. |
| `footpath` | warn | A footpath, when there is one, at least **1.5 m** clear | IRC:5-2015, 104.3.6. |
| `clearance` over a road | warn | At least **5.5 m** | IRC:5-2015, 104.4.2.1: 5.5 m in urban areas, 5.0 m in non-urban areas. The app uses the urban figure. |
| `clearance` over a railway | warn | At least **6.5 m** | **Rule of thumb, no code source confirmed.** Clearance over railway tracks is set by Indian Railways (Schedule of Dimensions and its correction slips) and depends on electrification and stacking. I could not read the current figure. Ask the railway. |
| `clearance` over a river | warn | At least **1.5 m** | IRC:5-2015, 106.8.2 gives 150 mm to 1500 mm **above the highest flood level**, by design discharge; 1.5 m is the top row (over 3000 cumecs). The app has no flood level, so it measures from the ground or river bed. Treat this one as a **placeholder**: real clearance comes from a hydrology study. |
| `girder_depth` | warn | Girder depth at least **0.040 x span** for one span, **0.032 x span** when continuous | Caltrans BDP 6.2, 6.2.4.1 (AASHTO Table 2.5.2.6.3-1): overall depth of slab plus steel girder, 0.04 L simple, 0.032 L continuous. The app compares the girder alone with the overall figure, so it errs on the deep side. These are steel girder figures; concrete girders common in India are proportioned differently. |
| `girder_span` | warn | A span over **45 m** is long for plain girders | **Rule of thumb, no code source found.** |
| `truss_depth` | warn | Truss depth at least **span / 10** | Cooper Union notes, quoting AASHTO: minimum truss depth one-tenth of the span for simple spans. |
| `pylon` | warn | Pylon height (above the deck) **0.20 to 0.25** of the main span. The app warns outside 0.18 to 0.27. | Warwick ES196: pylon height generally 0.2 to 0.25 of the main span. |
| `side_span` | warn | Side spans at least **0.3** of the main span (usual 0.35 to 0.45) | **Rule of thumb, no code source found.** |

Errors: no spans, a span under 3 m or over 1000 m, more than 30 spans, an unknown type, lanes that are not a whole number from 1 to 12, missing girder, truss or cable fields, a truss panel longer than half the span, and a cable-stayed bridge without exactly three spans (side, main, side).

## Changes from version 0.1

| Rule | 0.1 | 0.2 | Why |
|---|---|---|---|
| Parapet | 1.0 to 1.5 m | 1.0 to 1.2 m | NBC 2005 Part 3, 12.11 says at most 1.2 m. |
| Stair width | warned under 0.9 m, message quoted 1.0 m and 1.25 m | warns under 1.0 m, message says 1.0 m | Threshold and message now agree, and follow NBC 2005 Part 3, 12.18.1.1 (a). |
| Room area and width | measured on wall centre lines | measured inside the walls | The code numbers are clear floor sizes. |
| Kitchen width, bath width | not checked | 1.8 m and 1.2 m | NBC 2005 Part 3, 12.3.2 and 12.4.2. |
| Window area | not checked | 1/10 of floor (1/8 kitchen) | NBC 2005 Part 3, 15.1.2. |
| Footpath width | not checked | 1.5 m | IRC:5-2015, 104.3.6. |
| Plot, setbacks, coverage, FSI | not checked | setbacks are errors, typed limits are warnings | New in 0.2. |
| Doors | 0.9 m main, 0.75 m other, 2.0 m high | same numbers | Now sourced where a source exists. One source gives 0.9 by 2.2 m for habitable room doors on bigger plots; the app keeps 2.0 m so that a 2.1 m door, common in India, does not warn. |
