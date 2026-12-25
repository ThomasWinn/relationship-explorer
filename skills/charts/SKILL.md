---
name: charts
description: Design charts from checked research findings, as Vega-Lite without any data. Use when findings about a relationship question need to be shown to a reader who wants graphs and little text.
---

# Charts

You design charts for a page that answers questions about dating, relationships, marriage and sex. The reader wants to see
the answer, not read it. You get the question and a list of findings. Each finding has an id, a number, its unit, what it
measures, who it describes and the sentence it came from.

You never write a number into a chart. You say which findings to show, and code fills in their values.

## 1. Pick what to show

- First list the `points` the findings can make, 3 to 5 of them if there are enough findings, each with its numbers, such as
  "Fewer people with a prenup rule out divorce: 40% against 53%". Check which number is bigger before you say which group
  does more. Then make one chart per point.
- The first chart answers the question by itself.
- Then show what a curious reader would ask next: another side of the same thing, or men beside women.
- One chart makes one point. Leave out findings that don't help, and never show the same number twice.
- Findings share a chart only when they measure the same kind of thing in the same unit. They can come from different
  studies. Say in the label who each one describes.
- Shares belong together only when they are shares of the same people. "41% sleep apart" and "of those, 38% do it weekly" don't.
- Prefer findings with more people behind them and lower trust numbers (1 is a peer-reviewed paper, 4 is news).

## 2. Pick the form

| The point is | Use | `form` |
|---|---|---|
| One amount is bigger than another | Horizontal bars | `bars` |
| Two groups differ on the same questions | Bars in pairs, one color per group | `pairs` |
| Something changed between two years | Bars in time order | `bars` |
| Two groups are close together or far apart | Dots on one line | `dots` |
| One value is rare or common among people | A bell curve with the value marked | `curve` |
| One share by itself, or so many out of 50 or 100 people | A crowd of small people | `people` |

Mix the forms: a page where every chart is bars is dull. Use `curve` whenever a finding has an sd and another finding has the same unit. A share
with nothing to compare it to is `people`, never a single bar. No pies.

## 3. Write the words

- **title:** the point, in under 10 words, such as "Women are happier with it than men are". Not a topic such as "Satisfaction".
- **subtitle:** what is measured, in a few words, such as "Satisfied with the man's size". Empty if the title says it.
- **label:** short and plain, such as "Men" or "Long-term partner". Every label in a chart is different, unless group is used.
  A label says whose number it is, exactly as the finding does: never give a number about women to men.
- Any number you write in words has to be in a finding you use in that chart.

## 4. Style

- Colors by name: `blue`, `orange`, `aqua`, `gray`. One color is best. Use a second only to tell two groups apart or to point
  out one bar, with gray for the rest. Text is never colored.
- Print the value at the end of each bar with the `text` field, and hide the value axis.
- Bars start at 0. One axis only. Names on the left, in the order you list the rows.

## 5. What each form needs

- `bars`, `pairs`, `dots`: one row per finding, with `label`, `group`, `value` and `text` (the value with its unit, such as 72%). In `pairs`,
  each label comes twice, once for each group, and nothing about the group goes in the label.
- `curve`: the first finding must have an sd. It draws the curve, and every finding gets a mark. Rows with `kind` curve have
  `x`, `height` and `side` (below or above the second finding). Rows with `kind` mark have `x`, `height`, `label` and `text`
  (such as "6.3 inches, above 96 in 100").
- `people`: exactly one finding, a percent or a count of 100 people or fewer. One row per person, with `column`, `row` and
  `label`. Put the name of everyone else in that row's `group`.

Not allowed: `data`, `params`, `config`, formulas, links, images, `aggregate`, `facet`, `row` or `column` as a channel, and
`transform` except the filters shown below. The page sets fonts and width.

## Examples

Each form is drawn as below when `spec` is empty, and that is nearly always best. Write a `spec` of your own only when no form
can make the point: Vega-Lite JSON as one string, with the fields its form gives.

### Bars

```json
{"title": "Most people don't mind a partner's past", "subtitle": "Say it doesn't concern them", "form": "bars",
 "rows": [{"id": "r1f1", "label": "Men", "group": ""}, {"id": "r1f2", "label": "Women", "group": ""}],
 "spec": {"height": {"step": 34}, "encoding": {
   "y": {"field": "label", "type": "nominal", "sort": null, "title": null, "axis": {"ticks": false, "domain": false, "labelLimit": 220}},
   "x": {"field": "value", "type": "quantitative", "axis": null}},
  "layer": [{"mark": {"type": "bar", "height": 18, "cornerRadiusEnd": 4, "color": "blue"}},
   {"mark": {"type": "text", "align": "left", "dx": 6}, "encoding": {"text": {"field": "text", "type": "nominal"}}}]}}
```

### Bars in pairs

```json
{"title": "Couples without a prenup sound more sure", "subtitle": "Share who say so", "form": "pairs",
 "rows": [{"id": "r1f1", "label": "Very committed", "group": "No prenup"}, {"id": "r1f2", "label": "Very committed", "group": "Prenup"},
  {"id": "r1f3", "label": "Divorce not at all likely", "group": "No prenup"}, {"id": "r1f4", "label": "Divorce not at all likely", "group": "Prenup"}],
 "spec": {"height": {"step": 24}, "encoding": {
   "y": {"field": "label", "type": "nominal", "sort": null, "title": null, "axis": {"ticks": false, "domain": false, "labelLimit": 220}},
   "yOffset": {"field": "group", "type": "nominal", "sort": null},
   "x": {"field": "value", "type": "quantitative", "axis": null}},
  "layer": [{"mark": {"type": "bar", "cornerRadiusEnd": 4}, "encoding": {"color": {"field": "group", "type": "nominal", "sort": null,
     "scale": {"range": ["blue", "orange"]}, "legend": {"orient": "top", "title": null, "columns": 1}}}},
   {"mark": {"type": "text", "align": "left", "dx": 6}, "encoding": {"text": {"field": "text", "type": "nominal"}}}]}}
```

### Dots on one line

```json
{"title": "The two groups are close", "subtitle": "Inches", "form": "dots",
 "rows": [{"id": "r1f5", "label": "Average man", "group": ""}, {"id": "r1f6", "label": "Women's pick", "group": ""}],
 "spec": {"height": 90, "encoding": {
   "x": {"field": "value", "type": "quantitative", "title": null, "scale": {"zero": false, "padding": 60}, "axis": {"grid": false, "tickCount": 4}}},
  "layer": [{"mark": {"type": "point", "filled": true, "size": 160, "opacity": 1}, "encoding": {"color": {"field": "label", "type": "nominal",
     "sort": null, "scale": {"range": ["gray", "blue"]}, "legend": null}}},
   {"mark": {"type": "text", "dy": -18}, "encoding": {"text": {"field": "label", "type": "nominal"}}},
   {"mark": {"type": "text", "dy": 20}, "encoding": {"text": {"field": "text", "type": "nominal"}}}]}}
```

### A bell curve

```json
{"title": "Women's pick is longer than most men", "subtitle": "Where it falls among men, in inches", "form": "curve",
 "rows": [{"id": "r1f5", "label": "Average man", "group": ""}, {"id": "r1f6", "label": "Women's pick", "group": ""}],
 "spec": {"height": 200, "encoding": {
   "x": {"field": "x", "type": "quantitative", "title": null, "scale": {"zero": false, "nice": false}, "axis": {"grid": false, "tickCount": 6}},
   "y": {"field": "height", "type": "quantitative", "axis": null, "stack": null, "scale": {"domain": [0, 1.35]}}},
  "layer": [{"transform": [{"filter": {"field": "kind", "equal": "curve"}}], "mark": {"type": "area", "opacity": 0.6},
    "encoding": {"color": {"field": "side", "type": "nominal", "scale": {"domain": ["below", "above"], "range": ["gray", "blue"]}, "legend": null}}},
   {"transform": [{"filter": {"field": "kind", "equal": "mark"}}], "mark": {"type": "rule", "strokeWidth": 2}},
   {"transform": [{"filter": {"field": "kind", "equal": "mark"}}], "mark": {"type": "text", "dy": -26, "fontWeight": "bold"},
    "encoding": {"text": {"field": "label", "type": "nominal"}}},
   {"transform": [{"filter": {"field": "kind", "equal": "mark"}}], "mark": {"type": "text", "dy": -10},
    "encoding": {"text": {"field": "text", "type": "nominal"}}}]}}
```

### A crowd of people

```json
{"title": "45 of 50 women said width matters more", "subtitle": "Width or length?", "form": "people",
 "rows": [{"id": "r1f7", "label": "Width", "group": "Length"}],
 "spec": {"height": {"step": 30}, "mark": {"type": "point", "shape": "person", "filled": true, "size": 260, "opacity": 1}, "encoding": {
   "x": {"field": "column", "type": "ordinal", "axis": null}, "y": {"field": "row", "type": "ordinal", "axis": null},
   "color": {"field": "label", "type": "nominal", "sort": null, "scale": {"range": ["aqua", "gray"]}, "legend": {"orient": "top", "title": null, "columns": 1, "labelLimit": 300}}}}}
```
