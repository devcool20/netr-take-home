---
name: Executive Bento Brief
colors:
  surface: '#faf8fe'
  surface-dim: '#dbd9df'
  surface-bright: '#faf8fe'
  surface-container-lowest: '#ffffff'
  surface-container-low: '#f4f3f8'
  surface-container: '#efedf3'
  surface-container-high: '#e9e7ed'
  surface-container-highest: '#e3e2e7'
  on-surface: '#1a1b1f'
  on-surface-variant: '#414755'
  inverse-surface: '#2f3034'
  inverse-on-surface: '#f1f0f6'
  outline: '#717786'
  outline-variant: '#c1c6d7'
  surface-tint: '#005bc1'
  primary: '#0058bc'
  on-primary: '#ffffff'
  primary-container: '#0070eb'
  on-primary-container: '#fefcff'
  inverse-primary: '#adc6ff'
  secondary: '#006e28'
  on-secondary: '#ffffff'
  secondary-container: '#6ffb85'
  on-secondary-container: '#00732a'
  tertiary: '#845000'
  on-tertiary: '#ffffff'
  tertiary-container: '#a66600'
  on-tertiary-container: '#fffbff'
  error: '#ba1a1a'
  on-error: '#ffffff'
  error-container: '#ffdad6'
  on-error-container: '#93000a'
  primary-fixed: '#d8e2ff'
  primary-fixed-dim: '#adc6ff'
  on-primary-fixed: '#001a41'
  on-primary-fixed-variant: '#004493'
  secondary-fixed: '#72fe88'
  secondary-fixed-dim: '#53e16f'
  on-secondary-fixed: '#002107'
  on-secondary-fixed-variant: '#00531c'
  tertiary-fixed: '#ffddbb'
  tertiary-fixed-dim: '#ffb868'
  on-tertiary-fixed: '#2b1700'
  on-tertiary-fixed-variant: '#673d00'
  background: '#faf8fe'
  on-background: '#1a1b1f'
  surface-variant: '#e3e2e7'
  canvas-background: '#F5F5F7'
  surface-card: '#FFFFFF'
  surface-frosted: rgba(255, 255, 255, 0.78)
  text-primary: '#1D1D1F'
  text-secondary: '#6E6E73'
  text-tertiary: '#86868B'
  system-red: '#FF3B30'
  system-blue: '#007AFF'
  system-green: '#34C759'
  system-orange: '#FF9F0A'
  card-stroke: rgba(0, 0, 0, 0.06)
typography:
  display-hero:
    fontFamily: Inter
    fontSize: 40px
    fontWeight: '700'
    lineHeight: 48px
    letterSpacing: -0.03em
  headline-lg:
    fontFamily: Inter
    fontSize: 28px
    fontWeight: '600'
    lineHeight: 34px
    letterSpacing: -0.025em
  headline-md:
    fontFamily: Inter
    fontSize: 22px
    fontWeight: '600'
    lineHeight: 28px
    letterSpacing: -0.02em
  headline-sm:
    fontFamily: Inter
    fontSize: 17px
    fontWeight: '600'
    lineHeight: 22px
    letterSpacing: -0.015em
  metric-stat:
    fontFamily: Inter
    fontSize: 32px
    fontWeight: '700'
    lineHeight: 38px
    letterSpacing: -0.03em
  body-lg:
    fontFamily: Inter
    fontSize: 17px
    fontWeight: '400'
    lineHeight: 24px
    letterSpacing: -0.01em
  body-md:
    fontFamily: Inter
    fontSize: 15px
    fontWeight: '400'
    lineHeight: 20px
    letterSpacing: -0.008em
  body-sm:
    fontFamily: Inter
    fontSize: 13px
    fontWeight: '400'
    lineHeight: 18px
    letterSpacing: -0.005em
  label-capsule:
    fontFamily: Inter
    fontSize: 12px
    fontWeight: '600'
    lineHeight: 16px
    letterSpacing: 0.01em
  caption:
    fontFamily: Inter
    fontSize: 11px
    fontWeight: '500'
    lineHeight: 14px
    letterSpacing: 0.02em
rounded:
  sm: 0.5rem
  DEFAULT: 1rem
  md: 1.5rem
  lg: 2rem
  xl: 3rem
  full: 9999px
spacing:
  gutter: 1.25rem
  margin: 2rem
  space-xs: 0.25rem
  space-sm: 0.5rem
  space-md: 1rem
  space-lg: 1.5rem
  space-xl: 2rem
---

## Brand & Style

This design system delivers an executive-tier, hyper-legible morning intelligence dashboard tailored for fast-paced quick-commerce leadership. Inspired directly by the visual craft of macOS Sequoia and iOS 18, it marries Scandinavian functional clarity with precision Apple Bento ergonomics. 

The aesthetic sits at the intersection of **Minimalism** and **Refined Glassmorphism**:
- **Tone:** Authoritative, high-trust, frictionless, and calm. It filters high-velocity operational noise into decisive signal.
- **Visual Tenets:** Generous breathing room, structural hierarchy mediated through nested bento geometry, translucent frosted glass overlays, and hyper-precise hairline micro-borders. High-saturation system status accents provide immediate orientation without cluttering the holistic view.

## Colors

The palette is engineered around Apple's signature warm-gray canvas (`#F5F5F7`) paired with crisp white card surfaces (`#FFFFFF`). High-contrast typography anchors executive reading speed, while semantic accents denote operational health at a glance.

### Application Rules
- **Canvas Base:** `#F5F5F7` provides a low-strain, warm background against which pure `#FFFFFF` Bento cards float.
- **Text Layers:** Primary labels, key operational metrics, and headers use `#1D1D1F`. Contextual subtitles and axis metadata use `#6E6E73`. Tertiary timestamps, inactive states, and footnotes use `#86868B`.
- **System Accents:** 
  - **Primary (`#007AFF`):** Primary interactions, selected segmented segments, and Peakfuel brand identifiers.
  - **Positive / Verified (`#34C759`):** Growth indicators, SLA adherence, and healthy operational nodes.
  - **Alert / Sponsored (`#FF9F0A`):** Bottlenecks, sponsored placements, and cautionary thresholds.
  - **Negative / Out-of-Stock (`#FF3B30`):** Critical alerts, stockouts, SLA breaches, and urgent delivery exceptions.

## Typography

The type system is powered by **Inter** with tailored letter-spacing and strict optical tracking to replicate the geometric clarity of SF Pro Display and SF Pro Text.

### Key Rules
- **Tabular Figures:** Always apply `font-feature-settings: "tnum" 1` to all metrics, table data, delivery countdowns, currency values, and stat widgets to ensure uniform digit stacking without baseline jitter.
- **Tight Kerning:** Large headlines and metric values must maintain tight negative letter spacing (`-0.02em` to `-0.03em`) for a solid, cohesive editorial feel.
- **Hierarchy Separation:** Pair bold, prominent numbers directly with `body-sm` or `label-capsule` uppercase descriptive micro-copy in `#86868B`.

## Layout & Spacing

The layout is built around a structured, fluid Bento grid accommodating executive multi-window scanning across desktop, tablet, and mobile views.

### Bento Model & Breakpoints
- **Desktop (>= 1280px):** 12-column layout with 2rem margins and 1.25rem (20px) gutters. Cards span modular coordinates (e.g., 3-column quick KPI cards, 6-column trend graphs, 12-column supply chain status boards).
- **Tablet (768px - 1279px):** 8-column layout with 1.5rem margins and 1rem gutters.
- **Mobile (< 768px):** 4-column layout with 1rem margin and 0.75rem gutters. Cards reflow into vertical, glanceable full-width stack blocks.

### Internal Spacing Rhythm
- **Primary Bento Cards:** Use `space-lg` (24px) internal padding.
- **Nested Sub-Cards & Tiles:** Use `space-md` (16px) internal padding.
- **Micro-Containers & Badges:** Use `space-xs` (4px) to `space-sm` (8px) gaps between icon and text.

## Elevation & Depth

Visual depth is achieved through ambient diffuse lighting, translucent physical layering, and structural hairline boundaries rather than high-contrast shadow steps.

### Depth Mechanics
1. **Base Cards:** Solid `#FFFFFF` background bound by a 1px border of `rgba(0, 0, 0, 0.06)`. Elevated with an ambient shadow: `box-shadow: 0 4px 24px rgba(0, 0, 0, 0.04)`.
2. **Nested Sub-Cards:** Set on a subtle neutral wash (`rgba(0, 0, 0, 0.02)` or pure `#F5F5F7`) inside the card to delineate data zones without additional shadow.
3. **Frosted Glass Floating Panels:** Used for sticky navigation headers, persistent filter bars, and modal sheets:
   - `background: rgba(255, 255, 255, 0.78)`
   - `backdrop-filter: blur(20px) saturate(180%)`
   - `border: 1px solid rgba(255, 255, 255, 0.4)`
4. **Hover & Active Feedback:** Hovering interactive Bento cards causes a smooth transition to `box-shadow: 0 8px 32px rgba(0, 0, 0, 0.07)` and an imperceptible `translateY(-1px)`.

## Shapes

The design system implements a cohesive hierarchy of roundedness designed to evoke native Apple OS surfaces:

- **Primary Bento Cards:** `26px` radius (`rounded-[26px]`).
- **Nested Interior Cards & Metric Tiles:** `18px` radius (`rounded-[18px]`).
- **Interactive Elements & Micro-Surfaces:** `9999px` (`rounded-full`) full capsule pills applied to all action buttons, status badges, segmented controllers, and category chips.

## Components

### 1. Buttons
- **Primary Action Button:** Full pill shape (`rounded-full`), `#007AFF` fill, pure white text (`#FFFFFF`), `font-weight: 600`, 0 2px 8px `rgba(0, 122, 255, 0.25)` drop shadow.
- **Secondary / Ghost Pill:** Full pill shape (`rounded-full`), `background: rgba(0, 0, 0, 0.04)`, `#1D1D1F` text. Active state uses `rgba(0, 0, 0, 0.08)`.

### 2. Segmented Controls
- Encased in a single capsule background (`rgba(0, 0, 0, 0.05)`, 4px inner padding).
- The active segment is a pure `#FFFFFF` pill card with `box-shadow: 0 2px 8px rgba(0, 0, 0, 0.08)`, giving it a physical floating toggle appearance.

### 3. Status Badges & Chips
- Strict pill silhouette (`rounded-full`), height `24px` to `28px`, padding `4px 12px`.
- High-legibility tinted pastels paired with solid system accents:
  - *Healthy / In Stock:* `rgba(52, 199, 89, 0.12)` background with `#248A3D` or `#34C759` label.
  - *Alert / Delay:* `rgba(255, 159, 10, 0.12)` background with `#C97800` or `#FF9F0A` label.
  - *Critical / Out-of-Stock:* `rgba(255, 59, 48, 0.12)` background with `#D70015` or `#FF3B30` label.

### 4. Input Fields
- Capsule or `14px` soft rounded inputs with `background: rgba(0, 0, 0, 0.03)` and a 1px border of `rgba(0, 0, 0, 0.06)`. Focus transitions to a crisp `#007AFF` 2px ring with zero canvas distortion.

### 5. Bento Cards
- Standard layout block featuring a distinct visual header: category pill badge on top left, contextual timestamp or action icon on top right, large data metric or sparkline graph in the body, and comparative deltas (`+14.2% vs yesterday`) in the footer.
- Surface: `#FFFFFF`, 1px `rgba(0,0,0,0.06)` perimeter border, 26px radius.