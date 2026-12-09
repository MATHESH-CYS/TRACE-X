import {
  Activity,
  AlertTriangle,
  Clock,
  Database,
  FileBarChart2,
  FolderKanban,
  GitBranch,
  HardDriveUpload,
  LayoutDashboard,
  Network,
  PlusCircle,
  Search,
  Settings,
} from "lucide-react";

export const NAV_GROUPS = [
  {
    label: "Command Center",
    items: [
      {
        label: "Dashboard",
        to: "/",
        icon: LayoutDashboard,
        end: true,
      },
      {
        label: "Investigations",
        to: "/investigations",
        icon: FolderKanban,
      },
      {
        label: "Create Investigation",
        to: "/investigations/new",
        icon: PlusCircle,
      },
    ],
  },
  {
    label: "Forensic Workspace",
    items: [
      {
        label: "Evidence Management",
        to: "/evidence",
        icon: HardDriveUpload,
      },
      {
        label: "Entity Explorer",
        to: "/entities",
        icon: Search,
      },
      {
        label: "Evidence Correlations",
        to: "/correlations",
        icon: GitBranch,
      },
      {
        label: "Event Timeline",
        to: "/timeline",
        icon: Clock,
      },
      {
        label: "Suspicious Findings",
        to: "/findings",
        icon: AlertTriangle,
      },
      {
        label: "Relationship Graph",
        to: "/graph",
        icon: Network,
      },
      {
        label: "Reports",
        to: "/reports",
        icon: FileBarChart2,
      },
    ],
  },
  {
    label: "Platform",
    items: [
      {
        label: "Datasets & Evaluation",
        to: "/research",
        icon: Database,
      },
      {
        label: "Settings / About",
        to: "/settings",
        icon: Settings,
      },
    ],
  },
];

export const ROUTE_META = {
  "/": { title: "Investigation Dashboard", section: "Command Center" },
  "/investigations": { title: "Investigations", section: "Command Center" },
  "/investigations/new": { title: "Create Investigation", section: "Command Center" },
  "/evidence": { title: "Evidence Management", section: "Forensic Workspace" },
  "/entities": { title: "Entity Explorer", section: "Forensic Workspace" },
  "/correlations": { title: "Evidence Correlations", section: "Forensic Workspace" },
  "/timeline": { title: "Event Timeline", section: "Forensic Workspace" },
  "/findings": { title: "Suspicious Findings", section: "Forensic Workspace" },
  "/graph": { title: "Relationship Graph", section: "Forensic Workspace" },
  "/reports": { title: "Forensic Reports", section: "Forensic Workspace" },
  "/research": { title: "Datasets & Model Evaluation", section: "Platform" },
  "/settings": { title: "Settings & System Info", section: "Platform" },
};

export const HEALTH_BADGE_ICON = Activity;
