# CyberTrace AI — Frontend Design Specification

## 1. Aesthetic & Visual Direction

CyberTrace AI is designed as a clinical, high-trust **digital-forensics investigation console**—inspired by dark SOC workbenches and forensic suite UIs.

- **Palette**:
  - Primary Canvas (Deep Navy): `#080D1A`
  - Surface / Sidebar / Cards (Slate Charcoal): `#0F172A` / `#131C2E`
  - Elevated Surface / Inputs: `#1E293B`
  - Subtle Borders: `#1F2D45` / `#334155`
  - Primary Forensic Accent (Teal / Cyan): `#14B8A6` / `#06B6D4`
  - Secondary Accent (Forensic Blue): `#3B82F6`
  - Semantic Statuses:
    - Open / Info: `#38BDF8`
    - Active / Healthy: `#10B981`
    - Medium / Review: `#F59E0B`
    - High / Critical / Error: `#EF4444`
- **Typography**: Clean sans-serif UI (`Inter`, system-ui) paired with monospace (`JetBrains Mono`, `ui-monospace`) for UUIDs, case numbers, timestamps, hashes, and API endpoints.
- **Accessibility & Craft**: High-contrast text (`#F8FAFC` primary, `#94A3B8` secondary), consistent `8px` spacing scale, crisp `rounded-lg` / `rounded-xl` corners, minimal functional transitions (no distracting animations).

## 2. Application Layout Shell

Every route shares a consistent `AppLayout` shell (`frontend/src/layouts/AppLayout.jsx`):
1. **Sidebar Navigation**: Collapsible/responsive left rail grouped by workflow (`Overview`, `Case Workspace`, `Analysis Modules`, `System`) with active route highlighting.
2. **Top Header Bar**: Mobile menu toggle, active **Case Context Indicator** (shows selected case number/title or "No Active Case" + quick clear/switch), and live backend health status indicator.
3. **Page Header & Breadcrumbs**: Consistent `PageHeader` component displaying breadcrumbs, page title, subtitle, and contextual actions.
4. **Main Content Area**: Scrollable forensic workspace container.

## 3. Initial Routes & Pages (Milestone 1)

| Route | Page | Milestone 1 Behavior |
| :--- | :--- | :--- |
| `/` | `Dashboard` | Shows live case count from backend when reachable, zeroed/unimplemented module metrics clearly marked as pending backend modules (never fabricated live stats). |
| `/investigations` | `Investigations` | Live integration with `GET /api/v1/cases` & `POST /api/v1/cases`; search/filter, loading/error states, create modal/panel, select active case. |
| `/investigations/new` | `Create Investigation` | Dedicated creation form backed by `POST /api/v1/cases` with validation, loading state, error feedback, and navigation to created case. |
| `/cases/:caseId` | `Case Details` | Live fetch via `GET /api/v1/cases/{caseId}`, sets active case context, shows metadata and module readiness placeholders. |
| `/evidence` | `Evidence Management` | Template with `FileUploadArea` (explicitly disabled/marked "Planned for Milestone 2") and `EmptyState`. |
| `/entities` | `Entity Explorer` | Template with filter bar scaffold and `EmptyState` for Milestone 3. |
| `/correlations` | `Evidence Correlations` | Template with `EmptyState` for Milestone 4. |
| `/timeline` | `Event Timeline` | Template with `EmptyState` for Milestone 4. |
| `/findings` | `Suspicious Findings` | Template with `EmptyState` for Milestone 4. |
| `/graph` | `Relationship Graph` | Template referencing React Flow readiness and `EmptyState` for Milestone 5. |
| `/reports` | `Reports` | Template with `EmptyState` for Milestone 6. |
| `/settings` | `Settings / About` | Displays API base URL, live backend `/health` probe, architecture & stack details. |

## 4. Reusable Components

- `Sidebar`
- `Header`
- `PageHeader`
- `StatCard`
- `DataTable`
- `StatusBadge`
- `LoadingState`
- `EmptyState`
- `ErrorState`
- `ConfirmationDialog`
- `FileUploadArea`
- `Notification` (toast/banner system via context/provider)

## 5. UI Honesty Rules

- Never invent live investigation counts, fake evidence numbers, or fake threat scores.
- Unimplemented module actions must be visibly disabled with clear milestone badges/tooltips—never make a dead button look clickable and functional.
