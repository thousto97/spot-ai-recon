# Spot — Brand Guidelines

> **Status:** Approved  
> **Last updated:** 2026-11-28  
> **Asset authority:** `assets/brand/` — do not replace without explicit instruction

---

## Product Identity

| Element | Value |
|---|---|
| Product name | **Spot** |
| Descriptor | **The AI-powered accounting companion** |
| Primary tagline | **Spot it. Book it. Close it.** |
| Human-control message | **Spot does the searching. You make the call.** |
| Signature feature — exception queue | **Spotlight** |
| Signature feature — explainability | **Evidence Trail** |

---

## Brand Assets

All approved brand assets live under `assets/brand/`. These files are authoritative and must not be redesigned, regenerated, traced, or replaced without explicit instruction.

| File | Description | Usage |
|---|---|---|
| `assets/brand/spot_logo.svg` | Authoritative scalable Spot logo | **Preferred** in application UI; use this version wherever possible |
| `assets/brand/spot_logo.png` | Raster fallback / reference | Use only where SVG is not supported |
| `assets/brand/spot_palette.png` | Approved visual color-palette reference | Reference only; exact hex values are defined below |
| `assets/brand/spot_loading_chase_second.gif` | Approved animated Spot asset | Selective use during active AI investigation only — see usage rules below |

### Logo

The SVG logo is a single-path shape (viewBox `0 0 409 333`) depicting a dog in an alert play-bow/search posture — front legs extended/lowered, chest low, hindquarters raised, tail up, head forward and alert.

The path is filled with the primary brand color `#173B5E`. The shape is a silhouette — do not recolor it to anything other than the approved brand palette colors or white/near-white for reversed treatments.

When rendering the logo at small sizes, test legibility — the silhouette shape can lose definition below approximately 32px height.

---

## Color Palette

These are the four approved Spot brand colors. Use them as defined. Do not substitute similar colors.

| Name | Hex | Role |
|---|---|---|
| Dark Blue | `#173B5E` | Primary brand color |
| Off-white / Beige | `#F5F1E8` | Primary warm background / surface |
| Light Blue | `#8FB6D8` | Primary accent |
| Blue-gray | `#A8B9C9` | Supporting neutral |

### Dark Blue — `#173B5E`

Primary Spot brand color.

Use for:
- Primary navigation background
- Primary buttons and CTAs
- Important headings
- Active navigation states
- Logo and brand mark treatments
- High-emphasis UI elements

### Off-white / Beige — `#F5F1E8`

Primary warm background and surface color.

Use selectively for:
- Application background
- Secondary surfaces
- Cards or branded sections
- Warmer contrast against white content areas

The application must remain highly readable and suitable for dense financial information. Do not use this as the only background at the expense of legibility.

### Light Blue — `#8FB6D8`

Primary accent color.

Use for:
- Selected states and active highlights
- Progress indicators
- Secondary visual emphasis
- Charts (primary series)
- Spot investigation accents
- Evidence Trail relationship connectors

### Blue-gray — `#A8B9C9`

Supporting neutral.

Use for:
- Secondary UI elements
- Borders and dividers
- Muted surfaces
- Inactive states
- Secondary chart series
- Supporting / lower-emphasis information

### Semantic Colors (outside brand palette)

Do not force the four brand colors into every semantic state. The following semantic roles may use accessible colors outside the brand palette when necessary for immediate comprehension:

| State | Suggested approach |
|---|---|
| Critical / error | Standard accessible red (e.g. `#DC2626` or equivalent) |
| Warning | Standard accessible amber |
| Success / resolved | Standard accessible green |
| Info | May use `#8FB6D8` (Light Blue) if contextually appropriate |

Always ensure sufficient contrast ratios for text on colored backgrounds (WCAG AA minimum).

---

## Animated Asset

`assets/brand/spot_loading_chase_second.gif` is approved for selective use.

**When to use:**
- When Spot is actively performing an AI investigation (the "Spot is following the evidence..." state in the Investigation Workspace)

**When not to use:**
- Ordinary application loading
- Page navigation transitions
- Generic API requests
- Any context where it would appear repeatedly or routinely

**Evaluation rule:** If the animation looks polished and unobtrusive in context, use it. If it appears visually distracting or undermines the professional character of the interface, prefer the static Spot logo mark with a conventional spinner or skeleton loader.

The animation is a brand asset, not a utility component. Reserve it for the moment that best communicates Spot actively working.

---

## Visual Character

### Application Feel

Spot must feel like **modern enterprise accounting software powered by AI** — not a chatbot, not a toy, not a consumer app.

Design direction:
- Light mode first
- Clean neutral/warm background
- Strong, legible typography
- Restrained brand accent
- Clear semantic status and risk colors
- Substantial whitespace
- Polished financial tables
- Modern but conservative cards

### Logo / Mascot Usage

The dog identity should be used subtly and professionally.

**Acceptable:**
- Logo mark in navigation/header
- Logo mark on the loading/investigation animation state
- Subtle use in empty states or zero-data screens
- Logo in marketing / competition materials

**Not acceptable:**
- Paw-print decorations
- Cartoon dog illustrations
- Barking / dog-pun language in the UI
- Excessive mascot repetition across pages
- Any styling that reduces financial-software credibility

### Personality in UX Copy

Use Spot's voice sparingly. When used, it should feel like a capable, professional assistant — not a pet.

**Appropriate:**
- "Spot is following the evidence..."
- "Spot found 4 related records."
- "Spot couldn't establish a reliable explanation. This exception requires human review."
- "Spot does the searching. You make the call."

**Inappropriate:**
- Dog puns
- Overly casual or cute language
- Exclamation-heavy copy that undercuts seriousness

---

## Tailwind CSS Configuration

When implementing the design system in Tailwind, extend the config with these exact values:

```js
// tailwind.config.js — colors extension
colors: {
  spot: {
    navy:      '#173B5E',  // primary brand / dark blue
    cream:     '#F5F1E8',  // off-white / beige background
    blue:      '#8FB6D8',  // light blue accent
    slate:     '#A8B9C9',  // blue-gray neutral
  }
}
```

This gives you utility classes such as:
- `bg-spot-navy`, `text-spot-navy` — primary brand
- `bg-spot-cream` — application background / warm surfaces
- `bg-spot-blue`, `text-spot-blue` — accent / investigation
- `bg-spot-slate`, `border-spot-slate` — neutral / supporting

---

## Component Reference

| Component | Brand application |
|---|---|
| Navigation sidebar / header | `bg-spot-navy`, white text, `bg-spot-blue` for active state |
| Primary buttons | `bg-spot-navy`, white text |
| Application background | `bg-spot-cream` or white, depending on content density |
| Cards / surfaces | White or `bg-spot-cream` with `border-spot-slate` |
| Confidence badge | `bg-spot-blue` text or border treatment |
| Risk badge (HIGH/CRITICAL) | Semantic red — not brand palette |
| Risk badge (MEDIUM) | Semantic amber — not brand palette |
| Risk badge (LOW) | Semantic green or `bg-spot-blue` |
| Evidence Trail connectors | `bg-spot-blue` or `bg-spot-slate` |
| Spot logo in nav | `assets/brand/spot_logo.svg`, white fill or standard navy fill |
| Investigation loading state | `spot_loading_chase_second.gif` with "Spot is following the evidence..." caption |
| Mock data banner | Distinct but non-alarming — amber or blue-gray treatment, clearly labeled |

---

## Brand Hierarchy Summary

```
SPOT
The AI-powered accounting companion

Spot it. Book it. Close it.

  Spot it.    — identify and investigate the exception (Spotlight + Investigation Workspace)
  Book it.    — recommend the accounting treatment (Recommended Resolution + Proposed JE)
  Close it.   — human approves, resolution recorded, close moves forward (Resolutions + Audit Trail)

Spot does the searching. You make the call.

Signature features:
  Spotlight      — the prioritized reconciliation exception queue
  Evidence Trail — the financial records and relationships supporting Spot's finding
```
