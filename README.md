<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/hero-dark.svg">
  <img src="assets/hero-light.svg" width="100%" alt="Arpan Singh. I build Android apps, from the UI down to the engine. 8 apps on Google Play, 50K+ installs.">
</picture>

I build Android apps from the UI down to the engine. Flutter or Jetpack Compose on top. Underneath: background isolates, SQLite, and Rust when Dart or Kotlin is not fast enough. I measure on real phones before I claim anything, and when a library I depend on is wrong, I fix it upstream.

## How I build

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/plate-lattice-dark.svg">
  <img src="assets/plate-lattice-light.svg" width="100%" alt="Drawing: a wrought-iron lattice tower seen from beside one of its feet, looking up.">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/arch-pdf-dark.svg">
  <img src="assets/arch-pdf-light.svg" width="100%" alt="PDF reader architecture: Compose feature modules on an engine-neutral Kotlin interface, a JNI bridge with a generation-checked handle registry, and a Rust core on hayro crates and vello_cpu. Checked by benchmarks against PDFium on a real phone, SSIM fidelity scoring, fuzzing and strict lints.">
</picture>

<sub>Upstream fixes to hayro: <a href="https://github.com/LaurenzV/hayro/pull/1901">#1901</a> and <a href="https://github.com/LaurenzV/hayro/pull/1902">#1902</a> merged, <a href="https://github.com/LaurenzV/hayro/pull/1909">#1909</a> open.</sub>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/arch-csv-dark.svg">
  <img src="assets/arch-csv-light.svg" width="100%" alt="CSVLab architecture: an import isolate streams the file into SQLite in 5,000-row transactions; a DB worker isolate serves paged, sorted and filtered queries; the UI isolate draws a virtualized grid and never blocks. Small files stay in memory, with a cut-off that scales with the phone's RAM.">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/arch-rag-dark.svg">
  <img src="assets/arch-rag-light.svg" width="100%" alt="PolicyLens architecture: React front end, Node and Express API with JWT auth, and a FastAPI RAG engine: PyMuPDF parsing, chunking, Jina v3 embeddings, pgvector search, BGE reranking and a streamed answer from Kimi, on Supabase.">
</picture>

<sub><a href="https://github.com/arpanz/policylens">PolicyLens on GitHub</a></sub>

## Shipped on Google Play

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/plate-arena-dark.svg">
  <img src="assets/plate-arena-light.svg" width="100%" alt="Drawing: an elliptical stone amphitheatre with arcaded walls and tiered seating, seen from the air among city blocks.">
</picture>

<p align="center">
  <a href="https://play.google.com/store/apps/details?id=com.livinlabs.csvforge"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/app-csv-dark.svg"><img src="assets/app-csv-light.svg" width="270" alt="CSVLab: streams huge files into SQLite on a background isolate. 10K+ installs."></picture></a>
  <a href="https://play.google.com/store/apps/details?id=com.livinlabs.jsonforge"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/app-json-dark.svg"><img src="assets/app-json-light.svg" width="270" alt="JSONLab: parses, validates and searches off the UI thread. 10K+ installs."></picture></a>
  <a href="https://play.google.com/store/apps/details?id=com.kampus.vibes"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/app-kampusvibes-dark.svg"><img src="assets/app-kampusvibes-light.svg" width="270" alt="Kampus Vibes: campus app for KIIT, a full timetable from a roll number. 1K+ installs."></picture></a>
</p>

<p align="center"><a href="https://play.google.com/store/apps/developer?id=LivinLabs">All 8 apps on Google Play →</a></p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/city-dark.svg">
  <img src="assets/city-light.svg" width="100%" alt="Commit city: my last year of GitHub contributions as a 3D city block, one building per day, taller on busier days.">
</picture>

## Open source

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/plate-dome-dark.svg">
  <img src="assets/plate-dome-light.svg" width="100%" alt="Drawing: a white domed mausoleum with four minarets on a raised plinth beside a river, seen from the air.">
</picture>

| Project | What it is | Built with |
| --- | --- | --- |
| [PolicyLens](https://github.com/arpanz/policylens) | Ask an insurance or mortgage policy PDF questions in plain English. The RAG pipeline is drawn above. | React, Node.js, FastAPI |
| [Sprintur](https://github.com/arpanz/sprintur) | Sprint timer for short reps, where GPS is too slow. Drift database, home screen widgets, a live session on the iOS lock screen, CI builds on every push. | Flutter, Drift |
| [AntigravityBar](https://github.com/arpanz/AntigravityBar) | Native macOS menu bar app that tracks Google Antigravity quota and projects when a limit runs out. | Swift |
| [Invoice Maker Pro](https://github.com/arpanz/invoice) | Offline invoices and estimates with GST. Payments are a history; status and overdue are derived, never stored. | Flutter |
| [TidyFlow](https://github.com/DEVJHAWAR11/Tidyflow) | Desktop app that reads a messy folder and sorts it into a library. Lead contributor. | Python, TypeScript |

## What I write

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/languages-dark.svg">
  <img src="assets/languages-light.svg" width="100%" alt="Share of code by language: Dart 70%, TypeScript 10%, Python 6%, Kotlin 6%, Rust 5%, JavaScript 3%, Swift 1%.">
</picture>

<sub>Share of code by size across my own repos, public and private. Notebooks, markup, generated platform code and vendored code are left out.</sub>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/toolbox-dark.svg">
  <img src="assets/toolbox-light.svg" width="100%" alt="Also in the toolbox: Flutter, Android, Firebase, Supabase, React, Node.js, FastAPI, SQLite, GitHub Actions, Cloudflare.">
</picture>

## How I got here

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/plate-pagoda-dark.svg">
  <img src="assets/plate-pagoda-light.svg" width="100%" alt="Drawing: a five-storey pagoda with wide curved eaves, a snow-capped volcano far behind it.">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/timeline-dark.svg">
  <img src="assets/timeline-light.svg" width="100%" alt="2020: joined GitHub. 2022: first repos in HTML and JavaScript. 2025: Flutter, first apps with real users. Early 2026: LivinLabs tools ship on Google Play. September 2026: native macOS apps in Swift. November 2026: PDF reader on a Rust engine, PRs upstream.">
</picture>

## Contact

[connect.livinlabs@gmail.com](mailto:connect.livinlabs@gmail.com) · [LivinLabs on Google Play](https://play.google.com/store/apps/developer?id=LivinLabs)

<sub>The images here are SVGs drawn by <a href="scripts/build.py">scripts/build.py</a>. A daily GitHub Action rebuilds the city.</sub>
