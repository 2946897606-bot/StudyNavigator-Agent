"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, useCallback } from "react";
import { Plus, Mail } from "lucide-react";
import { Button } from "@/components/ui/button";
import { CreateTaskDialog } from "@/components/create-task-dialog";
import { PlanDialog } from "@/components/plan-dialog";
import { ScheduleAnalysis } from "@/components/schedule-analysis";
import { ScheduleCard } from "@/components/schedule-card";
import { AssignmentCard } from "@/components/assignment-card";
import { TaskCard } from "@/components/task-card";
import { AgentChat } from "@/components/AgentChat";
import { SendPlanEmailDialog } from "@/components/SendPlanEmailDialog";
import { cn } from "@/lib/utils";
import { api } from "@/lib/api";
import type { Task, TaskCreate, TaskStatus } from "@/lib/types";

interface Toast {
  message: string;
  variant: "success" | "error";
}

const FILTERS: { label: string; value: TaskStatus | "all" }[] = [
  { label: "全部", value: "all" },
  { label: "待办", value: "todo" },
  { label: "进行中", value: "in_progress" },
  { label: "已完成", value: "completed" },
];

export default function Home() {
  const queryClient = useQueryClient();
  const [dialogOpen, setDialogOpen] = useState(false);
  const [editingTask, setEditingTask] = useState<Task | null>(null);
  const [filter, setFilter] = useState<TaskStatus | "all">("all");
  const [emailDialogOpen, setEmailDialogOpen] = useState(false);
  const [toast, setToast] = useState<Toast | null>(null);

  const showToast = useCallback((message: string, variant: "success" | "error") => {
    setToast({ message, variant });
    setTimeout(() => setToast(null), 3500);
  }, []);

  const statusParam = filter === "all" ? undefined : filter;

  const { data: tasks = [], isLoading } = useQuery({
    queryKey: ["tasks", statusParam],
    queryFn: () =>
      api.get<Task[]>("/tasks", statusParam ? { params: { status: statusParam } } : undefined),
  });

  const createMutation = useMutation({
    mutationFn: (data: TaskCreate) => api.post<Task>("/tasks", data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["tasks"] });
      setDialogOpen(false);
    },
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, data }: { id: string; data: Partial<TaskCreate> }) =>
      api.patch<Task>(`/tasks/${id}`, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["tasks"] });
      setDialogOpen(false);
      setEditingTask(null);
    },
  });

  const statusMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: TaskStatus }) =>
      api.patch<Task>(`/tasks/${id}/status`, { status }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["tasks"] }),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => api.delete(`/tasks/${id}`),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["tasks"] }),
  });

  const handleCreate = (data: TaskCreate) => {
    if (editingTask) {
      updateMutation.mutate({ id: editingTask.id, data });
    } else {
      createMutation.mutate(data);
    }
  };

  const handleEdit = (task: Task) => {
    setEditingTask(task);
    setDialogOpen(true);
  };

  const handleDialogChange = (open: boolean) => {
    setDialogOpen(open);
    if (!open) setEditingTask(null);
  };

  return (
    <main className="mx-auto max-w-3xl px-4 py-12">
      {/* Toast notification */}
      {toast && (
        <div
          className={cn(
            "fixed top-4 left-1/2 -translate-x-1/2 z-[60] rounded-lg px-4 py-3 text-sm font-medium shadow-lg animate-in fade-in slide-in-from-top-2",
            toast.variant === "success"
              ? "bg-emerald-600 text-white"
              : "bg-destructive text-white",
          )}
        >
          {toast.message}
        </div>
      )}

      {/* Email dialog */}
      <SendPlanEmailDialog
        open={emailDialogOpen}
        onOpenChange={setEmailDialogOpen}
        onToast={showToast}
      />

      <div className="mb-8 flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">学习领航员 · Navigator</h1>
          <p className="text-muted-foreground mt-1">掌控你的学习航向</p>
        </div>
        <div className="flex items-center gap-2">
          <PlanDialog tasks={tasks} />
          <ScheduleAnalysis />
          <Button
            variant="outline"
            size="sm"
            onClick={() => setEmailDialogOpen(true)}
          >
            <Mail className="size-4" />
            发送计划邮件
          </Button>
          <Button onClick={() => setDialogOpen(true)}>
            <Plus className="size-4" />
            新建任务
          </Button>
        </div>
      </div>

      <div className="mb-6 flex gap-2">
        {FILTERS.map((f) => (
          <Button
            key={f.value}
            variant={filter === f.value ? "default" : "outline"}
            size="sm"
            onClick={() => setFilter(f.value)}
          >
            {f.label}
          </Button>
        ))}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-6">
        <ScheduleCard />
        <AssignmentCard />
      </div>

      <div className="space-y-3">
        {isLoading && (
          <p className="text-center text-muted-foreground py-12">加载中...</p>
        )}
        {!isLoading && tasks.length === 0 && (
          <div className="text-center py-12">
            <p className="text-muted-foreground">暂无任务。</p>
            <Button
              variant="link"
              onClick={() => setDialogOpen(true)}
              className="mt-2"
            >
              创建第一个任务
            </Button>
          </div>
        )}
        {tasks.map((task) => (
          <TaskCard
            key={task.id}
            task={task}
            onEdit={handleEdit}
            onDelete={(id) => deleteMutation.mutate(id)}
            onStatusChange={(id, status) => statusMutation.mutate({ id, status })}
          />
        ))}
      </div>

      <CreateTaskDialog
        open={dialogOpen}
        onOpenChange={handleDialogChange}
        onSubmit={handleCreate}
        task={editingTask}
        isPending={createMutation.isPending || updateMutation.isPending}
      />

      <AgentChat />
    </main>
  );
}
