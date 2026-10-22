# Clubs UI design spec

Source of truth for the Clubs home, the club page and the Manage tab. The pictures in `screens/` show what it should look like; this file says how it should behave and which project tokens to use. The files in `html/` are the same mockups as static pages, handy for reading exact sizes and colors. They are a visual reference only. Do not copy their markup into Django templates.

## How to build from this (Group B and their agent)

1. View the PNG for your screen before writing any template. Claude Code can open images with the Read tool.
2. Build with the project's own CSS variables (`static/css/site.css`, `static/css/map.css`), never raw hex values. The dark theme in Phase 11 then works for free.
3. Reuse existing components (buttons, cards, chips, the nav). Extend them, do not fork them.
4. Before finishing, screenshot the page at 390x844 and 1280x800 (Playwright is installed) and compare it with the PNG by eye. Differences that are not listed under "Known differences" are bugs.
5. Real data will not match the mockup numbers (14 clubs, 64 members). Layout and behavior matter, not the sample values.

## Screens

| Screen | Reference image | Story |
|---|---|---|
| Clubs home, desktop, signed out | `screens/clubs-home-featured-desktop.png` | X.1, X.5 |
| Clubs home, phone | `screens/clubs-home-featured-phone.png` | X.1, X.5 |
| All clubs (card grid) | `screens/clubs-home-list-a-card-grid.png` | X.1 |
| Interest tiles (alternate home layout, tiles only) | `screens/clubs-home-list-d-interest-tiles.png` | X.1 |
| Club page, desktop | `screens/club-page-desktop.png` | X.2 |
| Club page, phone | `screens/club-page-phone.png` | X.2 |
| Manage tab, officer view | `screens/club-manage-officer-desktop.png` | X.6 |

## Tokens

| Mockup color | Project variable | Use |
|---|---|---|
| `#005035` | `--accent` (`--uncc-green`) | header strip, primary buttons, active tab |
| `#a49665` | `--uncc-gold` | club logo tile |
| `#f7f7f4` | `--bg` | page background |
| `#ffffff` | `--surface` | cards, nav |
| `#efefea` | `--surface-2` | neutral pills |
| `#deded7` | `--line` | card borders |
| `#c4c4bb` | `--line-strong` | inputs, carousel buttons |
| `#1b1c1a` | `--ink` | body text |
| `#55564f` | `--ink-2` | secondary text |
| `#85867e` | `--ink-3` | hints |
| `#e2ede8` | `--accent-bg` | active nav item, category pill |
| `#a4442b` | `--warn` | unread badge, cancel links |

Carousel card headers use `--accent` by default. The mockup shows other hues to demonstrate variety; use one fixed hue per category from a small `CATEGORY_HUES` map (white text, contrast at least 4.5:1), not a color per club.

Radius 12 to 14 on cards, 8 on buttons and inputs. Page padding 24px on desktop, 16px on phone. Gap 12. Every tap target is at least 44px tall (the mockup shows a few 40px buttons; use 44).

## Navigation

Five items in this order: Resources (was Explore; Phase 20f), Clubs, Events, Saved, Profile. Clubs sits right after Resources and has the people icon (Tabler `users`). Desktop: top bar. Phone: bottom bar, 64px. The active item has the `--accent-bg` pill and bold label.

## Clubs home

Top to bottom: title "Find your people" and a one-line subtitle, search field, "Featured this week" carousel, "Browse by interest" tiles, and for signed-out visitors a sign-in strip.

**Featured this week.** One card per approved club that has an active event starting in the next 7 days (including events earlier today), showing that club's soonest event. Sorted by soonest event, at most 8 cards, section hidden if none. Visible when signed out. Card: green strip with the logo tile and an event badge (`THU 6:00PM`), club name, category pill, event title and place, spots left or "Open to everyone", then a View club button. Desktop shows about 2.5 cards with prev/next buttons beside the heading and dots below; phone swipes. No autoplay. Build it with CSS scroll-snap plus buttons that call `scrollBy`; no carousel library. The region has `aria-roledescription="carousel"` and a label; cards are focusable links; the buttons have labels.

**Browse by interest.** One tile per category with its club count, plus "All clubs". Counts only include approved clubs. A tile opens the card grid filtered to that category; "All clubs" opens the grid unfiltered.

**All clubs (card grid).** Search, category chips, 12 per page. Signed-in members see "My clubs" first. Pending and rejected clubs never appear.

## Club page

Green strip with logo tile (first letter), category in small caps, club name, meta line (members, meeting time) and one primary action that depends on state: Request to join, Request pending, or Member (with Leave in the menu). Under it, tabs: Overview, Events (count), Members (count), Announcements (badge for unread), and Manage at the far right only if the viewer holds at least one management flag.

Desktop: a 250px left sidebar that stays in place (Quick facts, Officers, Members preview with View all) and the active tab's content on the right. Overview shows the pinned announcement, upcoming events with a Register or Join waitlist button, and About.

Phone: no sidebar. It becomes a collapsible "Club info" row above the content. Tabs scroll horizontally. Nothing scrolls sideways at 360px.

## Manage tab

Each section appears only if the viewer's role allows it. Hide, do not grey out. A short line in the sidebar says why other sections are missing. The server checks every action regardless of what the page shows.

| Section | Flag | Default roles |
|---|---|---|
| Club info (description, category, contact email, meeting info) | `can_edit_club_info` | President, Vice President, Officer, Treasurer |
| Events (create, edit, cancel, see registrations) | `can_post_events` | President, Vice President, Officer |
| Members (remove, change role) | `can_manage_members` | President, Vice President |
| Join requests (approve, decline) | `can_approve_members` | President, Vice President |
| Announcements | `can_post_announcements` (Phase 17) | President, Vice President, Officer |
| Danger zone (transfer presidency, archive club) | President only | President |

Phone: sections become a stacked list that opens one at a time.

## States to build

Empty carousel (hide the section); no search results ("No clubs match. Clear filters."); club with no events (Overview says "No upcoming events"); full event (Join waitlist); cancelled event (strike-through title and a Cancelled badge, no button); past event (no button); pending club page, visible only to its submitter, with a banner; loading is server-rendered, so no spinners are needed.

## Copy

Title: Find your people. Carousel heading: Featured this week. Hint: Clubs hosting an event in the next 7 days. Buttons: View club, Request to join, Join waitlist, Register, Save changes, New event. Role note: "You can edit club info and post events. Member tools need a Vice President or the President." Hidden-sections note: "Members, join requests and the danger zone are hidden because your role does not include them."

## Data bindings

| UI | Source |
|---|---|
| Category pill, tile counts | `Club.category` |
| Description, contact, meeting line | `Club.description`, `Club.contact_email`, `Club.meeting_info` |
| Carousel event | soonest active `Event` for the club with `start_time` in the next 7 days |
| Spots left | `Event.capacity` minus registered count; "Open to everyone" when capacity is null |
| Event place | `Event.resource` name if set, else building and `location_detail` |
| Contact link | `mailto:` of the email (no email is sent by the app) |

## Known differences from the mockups

The mockups use illustrative counts and times. The carousel arrows sit in the heading row on desktop. Icons in the mockups are approximations; use the project's icon set.

## Accessibility checklist

Visible focus on every control. Color is never the only signal (badges have text). Carousel can be driven by keyboard. Respect `prefers-reduced-motion` (no smooth scrolling for those users). Text contrast at least 4.5:1 in light and dark themes.

## Prompt snippet for the agent

> Before writing templates, read `docs/design/clubs/design-spec.md` and open the PNGs listed in its Screens table for this task. Use the existing CSS variables and components. When done, take screenshots at 390x844 and 1280x800 and compare them with the reference PNGs; list any differences in your report.
