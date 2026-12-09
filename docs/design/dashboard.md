# Dashboard design

## Brief

- **Subject:** a live counter for people and vehicles crossing a line on a camera or video.
- **Audience:** an operator watching a feed, or someone trying the demo.
- **Primary job:** see the annotated video and read how many went in and out, at a glance.

## Identity

The visual language comes from road counting itself, not from a dashboard template.

| Token | Light | Dark | Role |
|---|---|---|---|
| `canvas` | `#E9ECEF` concrete | `#1B1F24` asphalt | page background |
| `surface` | `#F7F8F9` | `#22272D` | panels that hold controls |
| `sunken` | `#DDE1E5` | `#121519` | inputs, chart plot area |
| `ink` | `#16191D` | `#ECEEF0` | text |
| `ink-muted` | `#4E5761` | `#A2ABB5` | secondary text (≥ 4.5:1 on canvas) |
| `rule` | `#C9CED4` | `#353C44` | dividers |
| `signal` | `#FFD23F` | `#FFD23F` | road-marking yellow: primary action, the counting line |
| `monitor` | `#15191D` | `#15191D` | the video frame, dark in both themes |
| `series-in` | `#257DE0` | `#338CED` | "in" in counters and chart |
| `series-out` | `#F47230` | `#E76624` | "out" in counters and chart |

Status colours (`ok`, `warn`, `danger`) are reserved for state and always come with an icon and words.

**Type:** Overpass (modelled on US highway signage lettering) for everything, with tabular figures for numbers; Overpass Mono only for IDs. Scale: 12 / 14 / 16 / 18 / 24 / 36 / 60 px.

**The one bold element:** the tally readout. Large In and Out numbers split by a yellow rule that mirrors the line drawn on the video. Everything around it stays quiet.

**Motion:** only in answer to something. A counter nudges when it changes, toasts slide in, panels fade. 150–250 ms, and none of it with `prefers-reduced-motion`.

## Screen: dashboard (single page)

Desktop (≥ 1024 px): video and readout on the left, controls in a column on the right.

```
┌──────────────────────────────────────────────────────────────────────┐
│ ▬ Line counter                       ● Live            ◐ theme       │
├────────────────────────────────────────────────┬─────────────────────┤
│ ┌────────────────────────────────────────────┐ │ Video source        │
│ │                                            │ │ (o) Sample  ( ) File│
│ │          annotated video (16:9)            │ │ ( ) Camera  ( ) Link│
│ │                                            │ │                     │
│ └────────────────────────────────────────────┘ │ What to count       │
│   In            ┃  Out            In view  4   │ [x] Person [x] Car  │
│   12            ┃  3              FPS  7.1    │ [ ] Bicycle ...     │
│                                                │                     │
│ Crossings over time         ─ In  ─ Out  table │ Detection confidence│
│ ┌────────────────────────────────────────────┐ │ ──────●──── 35 %    │
│ │ stepped lines                              │ │                     │
│ └────────────────────────────────────────────┘ │ [ Start counting ]  │
│                                                │ [ Stop ]            │
│                                                │ Recent crossings    │
│                                                │ Car #12 out  0:42   │
│                                                │ Download CSV        │
└────────────────────────────────────────────────┴─────────────────────┘
```

Tablet (768 px): the same, with the controls column narrower. Mobile (375 px): one column, in this order: header, video, readout, controls, chart, recent crossings.

## States

| State | Video panel | Readout and chart | Controls |
|---|---|---|---|
| Server unreachable | "Can't reach the server" + Retry | hidden | disabled |
| Model loading | "Getting the detector ready…" (checks every 3 s) | skeleton | Start disabled |
| Idle | how to start, in one sentence | zeros, empty chart message | enabled |
| Uploading | progress bar with percent | skeleton | Cancel |
| Starting | skeleton shimmer | skeleton | Stop |
| Running | live MJPEG | live | Stop |
| Finished | last frame, "Finished" | final numbers | Start again, Download CSV |
| Failed | the server's message + Try again | last numbers | enabled |
| Connection lost | stream kept, "Reconnecting…" banner | frozen | Stop |

Errors say what happened and what to do next. Crossings are announced to screen readers through a polite live region, at most once every two seconds.
