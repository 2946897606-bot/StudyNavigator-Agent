"use client";

import { Calendar, Pencil, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import type { Task } from "@/lib/types";

const statusConfig = {
  todo: { label: "待办", variant: "secondary" as const },
  in_progress: { label: "进行中", variant: "default" as const },
  completed: { label: "已完成", variant: "outline" as const },
};

const priorityConfig = {
  low: { label: "低", variant: "outline" as const },
  medium: { label: "中", variant: "secondary" as const },
  high: { label: "高", variant: "destructive" as const },
};

interface TaskCardProps {
  task: Task;
  onEdit: (task: Task) => void;
  onDelete: (id: string) => void;
  onStatusChange: (id: string, status: Task["status"]) => void;
}

export function TaskCard({ task, onEdit, onDelete, onStatusChange }: TaskCardProps) {
  const status = statusConfig[task.status];
  const priority = priorityConfig[task.priority];

  const nextStatus: Record<string, Task["status"]> = {
    todo: "in_progress",
    in_progress: "completed",
    completed: "todo",
  };

  return (
    <Card className="w-full">
      <CardHeader>
        <div className="flex items-start justify-between gap-2">
          <div className="flex-1 min-w-0">
            <CardTitle className="text-lg truncate">{task.title}</CardTitle>
            {task.description && (
              <CardDescription className="mt-1 line-clamp-2">
                {task.description}
              </CardDescription>
            )}
          </div>
          <Button
            variant="ghost"
            size="icon"
            onClick={() => onDelete(task.id)}
            className="text-muted-foreground hover:text-destructive shrink-0"
          >
            <Trash2 className="size-4" />
          </Button>
        </div>
      </CardHeader>
      <CardContent>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => onStatusChange(task.id, nextStatus[task.status])}
            className="cursor-pointer"
          >
            <Badge variant={status.variant}>{status.label}</Badge>
          </button>
          <Badge variant={priority.variant}>{priority.label}</Badge>
          {task.due_date && (
            <span className="flex items-center gap-1 text-xs text-muted-foreground">
              <Calendar className="size-3" />
              {new Date(task.due_date).toLocaleDateString("zh-CN")}
            </span>
          )}
        </div>
      </CardContent>
      <CardFooter>
        <Button
          variant="ghost"
          size="sm"
          onClick={() => onEdit(task)}
          className="ml-auto"
        >
          <Pencil className="size-3.5" />
          编辑
        </Button>
      </CardFooter>
    </Card>
  );
}
