import {
  Bell,
  Brain,
  LayoutDashboard,
  ListChecks,
  Map,
  MapPinPlus,
  RadioTower,
  ScrollText,
  Settings,
  Tags,
  Users,
  type LucideIcon,
} from 'lucide-react'

export const roles = ['citizen', 'officer', 'admin']

type NavigationItem = { to: string; label: string; icon: LucideIcon; roles?: string[] }

export const navigation: NavigationItem[] = [
  { to: '/app', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/app/report', label: 'Report a problem', icon: MapPinPlus },
  { to: '/app/complaints', label: 'Complaints', icon: ListChecks },
  { to: '/app/map', label: 'Map', icon: Map },
  { to: '/app/sensors', label: 'City sensors', icon: RadioTower },
  { to: '/app/model', label: 'How predictions work', icon: Brain },
  { to: '/app/categories', label: 'Categories', icon: Tags, roles: ['admin'] },
  { to: '/app/users', label: 'Users', icon: Users, roles: ['admin'] },
  { to: '/app/audit', label: 'Audit log', icon: ScrollText, roles: ['admin'] },
  { to: '/app/notifications', label: 'Notifications', icon: Bell },
  { to: '/app/settings', label: 'Settings', icon: Settings },
]
