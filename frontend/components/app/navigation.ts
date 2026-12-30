import { BookOpenText, Boxes, CircleDot, ClipboardCheck, FolderGit2, History, GitPullRequest, LayoutDashboard, MessageSquareText, Rocket, ScrollText, Settings, Wrench, type LucideIcon } from "lucide-react";

export type NavItem = { href: string; label: string; icon: LucideIcon; about: string };

export const NAVIGATION: { title: string; items: NavItem[] }[] = [
  {
    title: "Repository",
    items: [
      { href: "/", label: "Overview", icon: LayoutDashboard, about: "Health, priorities and activity" },
      { href: "/chat", label: "Ask RHD", icon: MessageSquareText, about: "Questions answered with sources" },
      { href: "/issues", label: "Issues", icon: CircleDot, about: "Triage and investigations" },
      { href: "/pull-requests", label: "Pull requests", icon: GitPullRequest, about: "Risk and affected files" },
      { href: "/releases", label: "Releases", icon: Rocket, about: "Release readiness" },
      { href: "/architecture", label: "Code", icon: Boxes, about: "Architecture and maintenance" },
      { href: "/brief", label: "Weekly brief", icon: BookOpenText, about: "What changed in seven days" }
    ]
  },
  {
    title: "Workspace",
    items: [
      { href: "/history", label: "History", icon: History, about: "Saved, exported and imported reports" },
      { href: "/fixes", label: "Fixes", icon: Wrench, about: "Findings sent to HDR" },
      { href: "/review-queue", label: "Approvals", icon: ClipboardCheck, about: "Actions waiting for your decision" },
      { href: "/audit-log", label: "Audit log", icon: ScrollText, about: "Everything RepoGuardian did" },
      { href: "/repositories", label: "Repositories", icon: FolderGit2, about: "Connect, refresh or remove" },
      { href: "/settings", label: "Settings", icon: Settings, about: "Status, providers and policy" }
    ]
  }
];
