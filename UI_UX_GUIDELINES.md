# UI/UX Guidelines — MailPilot

## 1. Design direction

**Warm Editorial Operations**: a calm, human, trustworthy support workspace. It should feel like a carefully designed productivity product, not a generic AI dashboard or a default admin template.

### Strict colour rule
**Do not use blue as a brand, primary, accent, gradient, sidebar, button, or chart colour.** Avoid purple neon, glassmorphism, excessive gradients, glowing borders, and the familiar generic AI-dashboard look.

## 2. Colour palette

Use these tokens consistently. Do not invent a second palette page by page.

| Token | Hex | Use |
|---|---|---|
| `canvas` | `#F4EFE5` | Main warm ivory page background |
| `surface` | `#FFFEFA` | Cards, panels, menus |
| `surface-muted` | `#EAE4D8` | Secondary panels and table headers |
| `ink` | `#292B26` | Main text, dark navigation |
| `ink-muted` | `#77766D` | Secondary text |
| `forest` | `#526B52` | Primary action, selected nav, positive action |
| `forest-dark` | `#3E5540` | Hover/pressed primary action |
| `sage` | `#DCE4D5` | Soft selected backgrounds |
| `terracotta` | `#C56B4A` | Critical attention and destructive warnings |
| `terracotta-soft` | `#F3DED4` | Critical alert background |
| `gold` | `#D6A84F` | SLA approaching / attention warning |
| `gold-soft` | `#F5EACB` | Warning background |
| `line` | `#DED8CC` | Borders and dividers |
| `white` | `#FFFFFF` | High-contrast content surfaces |

Do not communicate status by colour alone. Always include a text label or icon.

## 3. Semantic status mapping

- Critical: terracotta + explicit “Critical” label.
- High: darker warm orange/terracotta variant + “High”.
- Medium: muted gold + “Medium”.
- Low: sage/forest + “Low”.
- SLA approaching: gold + “Approaching deadline”.
- SLA overdue: terracotta + “Overdue”.
- Resolved: forest/sage + “Resolved”.
- Neutral: warm grey.

Check text/background contrast. Avoid pale text on pale backgrounds.

## 4. Typography

Use a readable modern sans-serif for application UI (e.g. Inter, Geist, or system sans). Use weight and size hierarchy rather than decorative fonts.

- Page title: clear and confident.
- Section title: smaller, semibold.
- Body: comfortable 14–16px equivalent.
- Metadata: compact but readable; do not make essential ticket information tiny.
- Numbers: use tabular numerals for counts and timers if available.

## 5. Layout and navigation

Desktop:
- Persistent dark charcoal sidebar with restrained forest-green active state.
- Main content on warm ivory canvas.
- Top bar with page context, search, notifications, and profile.
- Consistent content width and spacing.
- Use cards only where they clarify grouping; avoid a wall of identical cards.

Navigation:
1. Overview
2. Smart Inbox
3. Action Board
4. Analytics
5. Settings

Mobile:
- Sidebar becomes a usable drawer or compact navigation.
- Tables become stacked rows/cards with key fields retained.
- Board columns must remain usable; allow horizontal scrolling or a mobile list view.

## 6. Required page experiences

### Overview
Show real backend metrics: total emails, open tickets, critical tickets, overdue tickets, resolved tickets, and average resolution time. Include useful charts, recent activity, and urgent work. Never hardcode numbers.

### Smart Inbox
Make ingestion obvious and fast:
- Tabs or clearly separated modes for Paste Email, Upload CSV/JSON, and Sample Inbox.
- Label required fields.
- Validate before submission.
- Show progress, success, partial failure, and duplicate outcomes.
- Provide search and filters.
- Each email row should expose sender, subject, received time, category, urgency, and processing outcome.

### Action Board
Four workflow lanes:
- New
- Draft Ready
- Ticket Created
- Resolved

Ticket cards show ticket ID, customer, subject, category, urgency, sentiment, SLA state/countdown, and follow-up count. Provide an accessible status-change action. Drag-and-drop is optional; a clear menu/button workflow is acceptable and more reliable for the MVP.

### Ticket details
Make the conversation the centre of the page. Show:
- Customer and issue summary.
- Category, urgency, sentiment.
- Extracted identifiers.
- Full chronological email thread.
- SLA deadline and status.
- Editable reply draft.
- Internal notes/activity.
- Status and resolve/reopen controls.

### Analytics
Charts must use API data. Include category, urgency, email volume, resolved/open, SLA compliance, duplicates prevented, and merged follow-ups. Provide empty/loading/error states.

### Settings
Expose only settings that genuinely affect backend behaviour: SLA durations, warning threshold, and thread similarity threshold. Explain each setting in plain language.

## 7. Interaction rules

- Every button must do something real or be visibly disabled with an explanation.
- Use confirmation for destructive actions.
- Show success/error feedback after API operations.
- Preserve form input if a request fails.
- Provide empty states with a clear next action.
- Provide skeleton/loading states for data fetches.
- Use consistent date/time formatting and show timezone where useful.
- Do not use fake charts, fake notifications, or sample metrics after real data is available.
- Avoid excessive animation; motion should clarify state changes.
- Keyboard focus must be visible. Forms need labels and accessible errors.

## 8. Component consistency

Create reusable components for:
- AppSidebar
- Topbar
- PageHeader
- MetricCard
- StatusBadge
- UrgencyBadge
- SentimentBadge
- SLACountdown
- EmptyState
- LoadingState
- ErrorState
- ConfirmDialog
- Toast/notification
- EmailRow
- TicketCard
- ConversationMessage

Do not duplicate styling logic across pages. Use shared design tokens.

## 9. Visual quality checklist

Before declaring a page complete, verify:
- No blue or purple has slipped into the theme.
- Palette matches this file.
- Alignment, spacing, and typography are consistent.
- Page works at desktop and mobile widths.
- Long subjects and email addresses wrap safely.
- Critical/overdue states are obvious and labelled.
- Loading, empty, success, and error states exist.
- Buttons and filters work.
- No placeholder content is presented as real data.
