import {
  ArrowLeftRight,
  Eye,
  FileMinus2,
  FileText,
  Images,
  LayoutGrid,
  Merge,
  Minimize2,
  Replace,
  ScanText,
  Scissors,
  Stamp,
} from 'lucide-react';
import type { ToolDefinition } from '../../data/tools';

const ICONS = {
  Replace,
  FileText,
  ScanText,
  FileMinus2,
  Merge,
  Scissors,
  ArrowLeftRight,
  Minimize2,
  LayoutGrid,
  Images,
  Stamp,
  Eye,
} as const;

export function ToolIcon({
  name,
  className = 'h-5 w-5',
}: {
  name: ToolDefinition['iconName'];
  className?: string;
}) {
  const Icon = ICONS[name];
  return <Icon className={className} aria-hidden="true" />;
}
