# Project 17 — Traffic Light Detection Vehicle
## Slide-by-Slide Presentation Breakdown

**Format:** 5 minutes per team — **4 min presentation + 1 min Q&A**
**Slide count:** 13 (spec allows 5–20; 13 is the right number for 4 minutes)
**Average pace:** ~18 seconds per slide

> **Why 13 and not 20:** 20 slides in 4 minutes is 12 seconds each. Nobody can
> speak at that pace, and the panel remembers nothing. 13 slides at ~18 seconds
> is a pace you can actually deliver, with the two heaviest slides (architecture
> and methodology) given 30 seconds each because that is where the marks are.

---

## Speaker assignment and running time

| Speaker | Slides | Time |
|---|---|---|
| M1 | 1–3 | 50 s |
| M2 | 4–5 | 60 s |
| M3 | 6–8 | 65 s |
| M4 | 9–13 | 65 s |
| **Total** | **13** | **240 s = 4:00** |

Hand-offs happen at slide boundaries. Rehearse the hand-off sentences — a
fumbled "uh, over to you" costs five seconds every time and there are three of
them.

---

# SLIDE 1 — Title
**Time: 10 s · Speaker: M1**

### On the slide
- **Traffic Light Detection Vehicle**
- Subtitle: *Two-stage vision pipeline with committal-distance junction control*
- Project 17
- Team member names + roll numbers
- Guide: Prof. Dr. Rabinder Henry
- Institution name and logo, date

### Visual
No diagram. One clean photograph or CAD render of the signal-head module,
right-aligned, taking about 40% of the slide. If the physical build does not
exist yet, use the CAD isometric render — it is a stronger opening image than a
stock traffic-light photo because it is *yours*.

### Say
> "Good morning. We're Team [X], and our project is a vehicle that reads a
> traffic light and behaves correctly at a junction — stopping, yielding, or
> going, based only on what its camera sees."

Do not read the names off the slide. The panel can read.

---

# SLIDE 2 — The problem and why it matters
**Time: 20 s · Speaker: M1**

### On the slide
Three short lines, large type:

- Traffic-signal compliance is a **safety-critical** perception task for any
  autonomous or driver-assist vehicle
- The hard part is not seeing the light — it is **deciding what to do** when
  the light changes mid-approach (the *dilemma zone*)
- A wrong decision is either a **rear-end collision** (stopping too late/hard)
  or a **red-light violation** (proceeding when you should stop)

Add one real statistic on red-light-running or signal-related junction
collisions, with the source cited in small type at the bottom.
*(Pull this from a verifiable source — MoRTH "Road Accidents in India" annual
report, or NHTSA/FHWA figures. Cite the year.)*

### Visual
No diagram. One high-contrast photo of a real junction, dimmed, with your three
bullets over it. Or split the slide: left = the perception problem, right = the
decision problem, with a simple arrow between them.

### Say
> "Detecting the colour is the easy half. The hard half is the dilemma zone —
> when the light turns yellow while you're already approaching, you have to
> decide in a fraction of a second whether you can still stop safely or whether
> stopping is now the more dangerous option. That decision is what our project
> is really about."

**This is your hook slide.** It is what separates a project that sounds like a
colour-detection exercise from one that sounds like vehicle engineering.

---

# SLIDE 3 — Objectives and acceptance criteria
**Time: 20 s · Speaker: M1**

### On the slide
Two columns.

**Left — Objectives (4 lines):**
1. Build a programmable model traffic light and a differential-drive vehicle
2. Two-stage perception: signal-head detection → CNN colour classification
3. Junction state machine with a committal-distance yellow rule
4. Validate over 20 randomised junction approaches

**Right — Acceptance criteria (as a small table):**

| Metric | Target |
|---|---|
| CNN accuracy | ≥ 97% |
| Pipeline rate | ≥ 10 FPS |
| Red stop | 100%, within ±5 cm |
| Green departure | < 1 s |
| Unknown state | Always stops |

### Visual
No diagram — the acceptance table *is* the visual. Right-align it in a boxed
panel so it reads as a spec sheet.

### Say
> "These are our four objectives, and on the right are the numbers we're being
> measured against. Every design decision in the next three slides traces back
> to one of these numbers."

Putting hard numbers on slide 3 signals to the panel that this is an
engineering project with defined success criteria, not an open-ended demo.

---

# SLIDE 4 — System architecture (block diagram)
**Time: 30 s · Speaker: M2**

### On the slide
Title: **System Architecture** — and the diagram, nothing else. No bullets.

### Visual — describe this diagram to whoever draws it

A left-to-right block diagram in **three colour-coded bands**:

**Band 1 (left, pink/magenta) — Environment:**
- Block: **Model Traffic Light** *(3-aperture head, ESP32-driven)*
- A **dashed arrow labelled "visual"** goes from it to the Pi Camera block.
  Dashed because it is an optical path, not a wire — this distinction reads
  well and takes zero extra space.

**Band 2 (middle, yellow/amber) — Perception (Raspberry Pi 4):**
- Block: **Pi Camera v2** *(fixed exposure, 15° upward tilt)* → solid arrow → 
- Block: **Raspberry Pi 4** — inside it, two stacked sub-boxes:
  - *Stage 1: Signal-head detection (dark housing + bright blob)*
  - *Stage 2: CNN classifier → RED / YELLOW / GREEN / NONE*
- From the Pi, one solid arrow labelled **"UART @ 15 Hz — $ST,state,conf,dist"**
  going right into the ESP32.

**Band 3 (right, orange/green) — Control (ESP32):**
- Block: **ESP32** — inside it: *Junction FSM · Committal-distance rule ·
  Creep-stop PID*
- Arrow down-left from **Wheel Encoders** block feeding *into* the ESP32,
  labelled **"distance to line"**
- Arrow right from ESP32 → **TB6612FNG Motor Driver** → **2 × DC Gear Motors**
- Arrow up from ESP32 → **SSD1306 OLED** labelled *"detected state + confidence"*

**Bottom, spanning the width (grey):**
- Block: **3S Li-ion 11.1 V → Buck converters (5 V)** with thin arrows going up
  to the Pi, the ESP32, and the motor driver.

**One extra arrow that earns its place:** a **red dashed arrow** from the ESP32
back to itself labelled **"watchdog: no frame 300 ms → RED"**. It is the
detail that shows you thought about failure.

### Say
> "The camera feeds the Pi, which does perception only — two stages, detection
> then classification — and sends a state over UART fifteen times a second. The
> ESP32 does every safety-critical decision and every motor command. We split it
> that way deliberately: Linux timing isn't deterministic, and you can't brake
> to five-centimetre accuracy on a process that might stall. If the Pi ever goes
> quiet, the watchdog on the ESP32 stops the vehicle."

That last sentence is the single highest-value line in the whole presentation.

---

# SLIDE 5 — Methodology (control & perception flow)
**Time: 30 s · Speaker: M2**

### On the slide
Title: **Methodology — Perception & Decision Loop** — plus the flowchart.

### Visual — describe this flowchart

A vertical flowchart, top to bottom, with **decision diamonds in yellow** and
**the stop action in red**:

1. **Oval (green), top:** *Start — load CNN, cruise toward junction*
2. **Rectangle:** *Capture frame → find signal-head candidates (dark box + bright blob)*
3. **Diamond:** *Candidate found?* → **No** loops back up to step 2
4. **Rectangle:** *CNN classify: RED / YELLOW / GREEN / NONE*
5. **Diamond:** *Same state 3 consecutive frames?* → **No** loops back to step 2
6. **Diamond: State?** — three branches out:
   - **RED** → goes to step 8
   - **YELLOW** → goes to step 7
   - **GREEN** → goes to step 10
7. **Diamond:** *Past committal distance Dc?*
   - **No** (still room to stop) → step 8
   - **Yes** (committed) → step 10
8. **Rectangle (RED FILL):** *Decelerate; creep-stop PID onto stop line*
9. **Rectangle:** *Hold; keep classifying* → **Diamond:** *Green detected?* →
   **No** loops back to hold, **Yes** → step 10
10. **Rectangle:** *Proceed at cruise speed* → arrow loops back up to step 2

**Add a callout box off to the side**, pointing at step 7, containing the
formula in large type:

> **Dc = v · t_react + v² / (2a)**
> t_react = 0.25 s (3-frame debounce + link + actuation)
> a = 0.60 m/s² (measured, not assumed)

### Say
> "Every frame we look for candidates, classify, and require three consecutive
> agreeing frames before we act — that debouncing is what stops a single noisy
> frame from slamming the brakes. On yellow we compute the committal distance
> from our actual measured braking deceleration: if there's still room to stop,
> we stop; if we're past it, stopping would be the more dangerous choice, so we
> proceed. And anything we can't classify is treated as red."

### Speaker note
Do **not** walk the panel through all ten boxes. Point at the three branches
out of the State diamond and the callout formula. That is the whole story.

---

# SLIDE 6 — Literature review: Themes 1 & 2
**Time: 25 s · Speaker: M3**

> **Structural advice for the whole lit-review section:** you have 25–30 papers
> and roughly 65 seconds. One slide per paper is impossible and one slide
> listing 30 citations is unreadable. **Group into four themes, one synthesis
> table row per paper, two themes per slide.** Show 4–6 representative rows per
> theme on screen and put the complete list in a backup slide after the Q&A
> slide. If some papers aren't reviewed yet, show what you have and put
> "*n* of 30 reviewed" honestly in the corner — a panel respects that far more
> than padding.

### On the slide
Title: **Literature Review — Detection & Classification**

Two stacked mini-tables, four columns each:
`Author (Year) | Method | Key finding | Relevance to us`

**Theme 1 — Signal-head detection & candidate proposal** (4 rows)
Cover: colour-threshold and blob methods, HSV/Lab colour-space approaches,
spot-light detection, and one modern single-shot detector paper.

**Theme 2 — CNN-based state classification** (4 rows)
Cover: small-CNN classifiers on cropped signal heads, benchmark datasets, and
one paper on classification under saturation/low-light.

### Visual
No diagram. Tables only. **10 pt minimum font — if it doesn't fit, cut rows,
never shrink type.**

### Seed references to verify before citing
These are well-known works in the area and a reasonable starting point — **look
each one up and confirm the exact title, venue and year yourself** rather than
copying from here:

- Behrendt et al. (2017) — Bosch Small Traffic Lights Dataset (ICRA)
- Jensen et al. (2016) — LISA Traffic Light Dataset / survey of TL detection (IEEE T-ITS)
- Fregin et al. (2018) — DriveU Traffic Light Dataset (ITSC)
- Redmon et al. (2016) — YOLO, single-shot detection (CVPR)
- LeCun et al. (1998) — LeNet-5, gradient-based learning (Proc. IEEE)

Search IEEE Xplore and Scopus for: *"traffic light recognition"*, *"traffic
signal state classification"*, *"dilemma zone"*, *"embedded real-time traffic
light detection"*.

### Say
> "We grouped our review into four themes. The first two cover perception:
> classical colour-and-blob detection, which is fast but brittle, and CNN
> classification, which is accurate but needs the candidate crop handed to it.
> That split is exactly why we chose a two-stage pipeline rather than either
> alone."

---

# SLIDE 7 — Literature review: Themes 3 & 4
**Time: 25 s · Speaker: M3**

### On the slide
Title: **Literature Review — Decision Logic & Embedded Deployment**

Same two-table format.

**Theme 3 — Dilemma zone & stopping decision** (4 rows)
Cover: the classical dilemma-zone formulation, driver stop/go behaviour models,
and yellow-interval design. *(The foundational work here is Gazis, Herman &
Maradudin (1960), "The Problem of the Amber Signal Light in Traffic Flow" —
verify the citation.)*

**Theme 4 — Embedded / edge deployment** (4 rows)
Cover: real-time inference on Raspberry Pi–class hardware, TFLite/quantisation,
and latency-vs-accuracy trade-offs.

### Visual
Tables only, same as slide 6.

### Say
> "The second two themes are why our project isn't just a classifier. Theme
> three is the traffic-engineering literature on the dilemma zone, which is
> where our committal-distance rule comes from. Theme four is what's achievable
> on a Raspberry Pi in real time, which is what constrained us to a small CNN on
> a thirty-two-pixel crop rather than a full-frame detector."

---

# SLIDE 8 — Synthesis and research gap
**Time: 15 s · Speaker: M3**

### On the slide
Title: **What the Literature Tells Us**

Three findings and one gap:

- Classical colour methods are **fast but fail under saturation and varying illumination**
- CNNs solve classification but **need a candidate proposal stage** to run in real time on edge hardware
- Dilemma-zone models are well established in traffic engineering but are **rarely implemented in small-scale autonomous platforms**

> **Gap we address:** an end-to-end small-scale platform that couples a real-time
> two-stage perception pipeline to a *measured*, vehicle-specific committal-distance
> rule — and validates it over a randomised, ground-truth-logged trial protocol.

Bottom corner, small: *"[n] of 30 papers reviewed; full bibliography in report."*

### Visual
No diagram. Optionally a 2×2 quadrant (x-axis: *classical → learned*, y-axis:
*perception only → perception + decision*) with your project plotted alone in
the top-right quadrant. Cheap to draw, very effective.

### Say
> "Putting it together: the perception techniques are mature, the decision
> theory is mature, but they're rarely combined and validated on a physical
> small-scale platform. That's the gap we're working in."

**This slide is what turns a survey into a literature review.** If time runs
short elsewhere, protect this slide — do not cut it.

---

# SLIDE 9 — CAD: Signal-head module, assembly & exploded view
**Time: 25 s · Speaker: M4**

### On the slide
Title: **Module CAD — Programmable Signal Head**

### Visual — describe these two renders side by side

**Left — Isometric assembly render:** the complete signal light standing on its
base plate. Mast, three-aperture head at the top, ESP32 enclosure at the mast
base. Shaded, matte-black head, single light source, plain background.

**Right — Exploded view along the assembly axis**, with **balloon callouts
(1–8)** and a small parts table beside it:

| # | Part | Material |
|---|---|---|
| 1 | Head housing, 40 × 100 × 30 mm | PLA, matte black |
| 2 | Aperture visors (×3), 12 mm, 15° rake | PLA |
| 3 | Diffuser discs (×3), Ø14 × 3 mm | Frosted acrylic |
| 4 | LEDs (×3), Ø5 mm R/Y/G | — |
| 5 | Mast, Ø8 × 350 mm | Aluminium tube |
| 6 | Mast collar / pinch clamp | PLA + M3 |
| 7 | Base plate, 120 × 120 × 8 mm | PLA + ballast |
| 8 | ESP32 enclosure, 70 × 45 × 25 mm | PLA, snap lid |

### Say
> "Our CAD module is the programmable signal head. It's a three-aperture housing
> — red, yellow and green stacked vertically — on a three-hundred-fifty-millimetre
> mast, with the ESP32 that sequences it enclosed in the base."

---

# SLIDE 10 — CAD: Drawing views & design rationale
**Time: 15 s · Speaker: M4**

### On the slide
Title: **Signal Head — Drawings & Design Rationale**

### Visual — describe this layout

**Left half:** a proper orthographic drawing sheet — **front, top and right
views** in third-angle projection, dimensioned: overall 40 × 100 × 30 mm head,
Ø12 mm apertures at 30 mm pitch, 350 mm mast height, 120 × 120 mm base. Title
block bottom-right with part name, material, scale, drawn-by, date.

**Right half:** a **section view (A–A) cut vertically through one aperture**,
showing the LED seated in its blind bore, the frosted diffuser press-fit in
front of it, and the visor projecting over it. Annotate the three parts.

### On the slide, right column — three rationale lines
- **Three discrete apertures, not one RGB LED** → vertical position becomes a
  second cue that survives colour saturation
- **Matte-black housing** → *is* the "dark rectangle" our stage-1 detector looks for
- **Diffusers + ~5 mA drive current** → prevents white-clipping at 0.5 m range

### Say
> "One design decision worth flagging: we're using three separate LEDs in three
> apertures rather than a single RGB LED. At half a metre a bright LED saturates
> all three camera channels and every state looks the same washed-out white.
> Position survives that; hue doesn't. And the matte-black housing isn't
> cosmetic — it's the dark rectangle our detector searches for."

**This is your strongest technical slide.** A design decision, with a physical
failure mode behind it, and a reason. If the panel asks one question, this is
what you want them to ask about.

---

# SLIDE 11 — Online certification
**Time: 10 s · Speaker: M4**

### On the slide
Title: **Certification — Robotics & Embedded Systems**

A table, one row per member:

| Member | Course / Platform | Status | Maps to project module |
|---|---|---|---|
| M1 | [Robotics course name] | ✅ Certified | Signal-head build, ESP32 firmware |
| M2 | [Course name] | ✅ Certified | Chassis, drive, power |
| M3 | [Course name] | ✅ Certified | Raspberry Pi, camera, vision |
| M4 | [Course name] | ✅ Certified | Arduino/ESP32 control, PID |

Bottom line: *"All certificates obtained; copies attached in the project report."*

### Visual
No diagram. Optionally 2–3 small certificate thumbnails along the bottom edge —
thumbnails only, they are proof, not reading material.

### Say
> "All four of us have completed robotics certifications covering embedded
> hardware, Raspberry Pi and Arduino, and the fourth column maps each one to the
> module that person owns on this project. Certificates are in the report."

Since your certificates are **already completed**, say "completed" clearly and
move on — this is a compliance slide, not a content slide. Do not spend 30
seconds on it. The one thing that makes it worth its place is the fourth
column: it shows the certification isn't decorative, it maps to who does what.

---

# SLIDE 12 — Work plan and current status
**Time: 10 s · Speaker: M4**

### On the slide
Title: **16-Week Plan — Where We Are**

### Visual — describe this
A horizontal **Gantt-style bar chart**, weeks 1–16 on the x-axis, six bars:

| Bar | Weeks | Fill |
|---|---|---|
| Literature review & requirements | 1–2 | in progress |
| CAD & mechanical design | 3–4 | in progress |
| Fabrication & wiring | 5–8 | not started |
| Dataset & CNN training | 9–12 | not started |
| Control tuning & integration | 13–14 | not started |
| Validation, report & viva | 15–16 | not started |

Draw a **vertical red "TODAY" line** at your current week. Completed portions
solid, upcoming portions hatched or lighter.

### Say
> "We're in week [n]. Literature review and CAD are running in parallel now, and
> our BOM freezes at the end of week four."

Add one line about critical path if you have a spare beat:
> "We're building the signal light before the vehicle, deliberately — dataset
> capture can't start until the light exists, and that's on our critical path."

---

# SLIDE 13 — Close and questions
**Time: 5 s · Speaker: M4, then all four step forward**

### On the slide
- **Thank you — Questions?**
- Three one-line takeaways (this is what stays on screen during your entire Q&A minute, so make it work):
  - Two-stage perception: detection → CNN, ≥ 10 FPS on a Raspberry Pi
  - Yellow handled by a **measured** committal distance, not a fixed threshold
  - Fail-safe by architecture: unknown state, or lost link, always stops
- Team names + guide name, small
- Optional: repo QR code

### Visual
Keep the signal-head render from slide 1 in the corner — visual bookend.

### Say
> "Thank you — we're happy to take questions."

---

# Q&A preparation (the 1 minute that decides the grade)

You will get 1–3 questions. Answer in **two sentences**, then stop. Rambling in
Q&A is what turns a good presentation into an average one.

| Likely question | Two-sentence answer |
|---|---|
| **Why a CNN? Couldn't you just threshold the colour?** | We're building both — a colour-histogram + SVM baseline and the CNN — and comparing them in the report. We expect the classical method to hold up at mid-range and fail at 0.5 m where the LED saturates and hue information is lost. |
| **What happens when the LED is too bright to see the colour?** | That's exactly why the head has three separate apertures instead of one RGB LED — vertical position identifies the state even when colour clips. The CNN learns both cues, so it degrades gracefully instead of failing. |
| **What if the Raspberry Pi crashes mid-approach?** | The ESP32 has a 300 ms watchdog on the serial link; no valid frame means UNKNOWN, and UNKNOWN is treated as red. The vehicle stops rather than continues — the fail-safe is structural, not a special case in code. |
| **How do you stop within ±5 cm when the line leaves the camera's view?** | The line disappears under the chassis about 15 cm out, so we blend vision with wheel-encoder odometry and hand over entirely to encoders for that last stretch. Dead-reckoning error over 15 cm is well under a centimetre. |
| **How did you pick the committal distance?** | We compute it as reaction distance plus braking distance, and we *measure* the braking deceleration on our own vehicle rather than assuming a value. The FSM recomputes it from live speed every cycle, so it stays correct at any approach speed. |
| **Why only three frames of debouncing?** | Three frames at 15 FPS is 200 ms of latency, which we budget directly into the committal-distance reaction time. More frames would be more robust but would push the committal distance out and make the yellow decision worse. |
| **How are you labelling 1,600 images?** | The traffic light's own ESP32 broadcasts timestamped ground truth over serial, so labels come from a timestamp join rather than manual annotation. It also means our validation trials are scored against logged truth, not someone watching. |
| **Why is your CAD the signal light and not the vehicle?** | The signal head is a self-contained module we designed from scratch, and its geometry is functional, not cosmetic — the dark housing and aperture spacing are what our detection stage keys on. The chassis CAD is in the report as well. |
| **What's novel here?** | The individual techniques aren't novel; the combination is what we found missing in the literature — a physical small-scale platform that couples real-time two-stage perception to a measured, vehicle-specific dilemma-zone rule and validates it over a randomised, ground-truth-logged protocol. |

**If you don't know an answer:** "We haven't characterised that yet — it's in
our week [n] test plan." That is a completely acceptable answer at this stage
and far better than guessing.

---

# Slide design rules

- **Minimum font 20 pt** for body, 28 pt+ for titles. If content doesn't fit, cut it — never shrink below 20 pt (lit-review tables are the one exception, minimum 10 pt).
- **Max ~25 words of body text per slide.** The panel either reads your slide or listens to you; it cannot do both.
- **One idea per slide.** Slides 4, 5 and 10 carry the technical weight — everything else supports them.
- **Dark text on light background** — projectors wash out dark themes badly.
- **Number your slides.** Panels say "go back to slide 9", and hunting for it costs you Q&A time.
- **Consistent colour code across every diagram:** environment = pink, perception = yellow, control = orange, power = grey. Use it on slide 4 and slide 5 identically so the panel learns it once.
- **No animations, no transitions, no clip art.**
- Export to **PDF** and present from that. PowerPoint reflows fonts on an unfamiliar machine and destroys layouts.

---

# Rehearsal checklist

- [ ] Full run-through with a stopwatch — must land **under 3:50**, not 4:00 exactly
- [ ] Second run-through with the projector and the actual presentation laptop
- [ ] Each speaker rehearses their **hand-off sentence** to the next
- [ ] One person on the clicker for the whole talk — never pass the clicker mid-talk
- [ ] Each member can answer any question in the Q&A table, not just their own slides
- [ ] Backup slides prepared and placed *after* slide 13: full bibliography, full BOM, wiring diagram, chassis CAD
- [ ] PDF on the laptop, on a pen drive, and in email/cloud
- [ ] Practise the opening 15 seconds until it needs no notes — that's where nerves show

---

# Content readiness

| Section | Status | Action needed |
|---|---|---|
| Slides 1–5 | Ready to build now | All content is in `ROADMAP.md` |
| Slides 6–8 | **Blocked on lit review** | Finish papers, fill synthesis tables |
| Slides 9–10 | **Blocked on CAD** | Model to dimensions in `ROADMAP.md` §3.3, export views |
| Slide 11 | Ready — certificates already obtained | Fill member names, course titles, map to modules |
| Slides 12–13 | Ready to build now | Set the "TODAY" line to your current week |
