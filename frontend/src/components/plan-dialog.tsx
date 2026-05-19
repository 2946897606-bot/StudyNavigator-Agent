"use client";

import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { CalendarDays, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import { generatePlan } from "@/lib/api";
import type { Task, PlanResponse } from "@/lib/types";

interface Props {
  tasks: Task[];
}

export function PlanDialog({ tasks }: Props) {
  const [open, setOpen] = useState(false);
  const [preferences, setPreferences] = useState("");
  const [result, setResult] = useState<PlanResponse | null>(null);

  const mutation = useMutation({
    mutationFn: () =>
      generatePlan({
        tasks: tasks.map((t) => ({
          id: t.id,
          title: t.title,
          status: t.status,
          priority: t.priority,
          due_date: t.due_date,
        })),
        preferences: preferences || null,
      }),
    onSuccess: (data) => setResult(data),
  });

  const handleOpenChange = (open: boolean) => {
    setOpen(open);
    if (!open) {
      setResult(null);
      setPreferences("");
      mutation.reset();
    }
  };

  const plan = result?.plan;
  const schedule = plan?.daily_schedule ?? [];
  const hasResult = !!result;

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogTrigger asChild>
        <Button variant="outline" disabled={tasks.length === 0}>
          <Sparkles className="size-4" />
          生成计划
        </Button>
      </DialogTrigger>
      <DialogContent className="max-w-2xl max-h-[85vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Sparkles className="size-5" />
            AI学习计划生成器
          </DialogTitle>
          <DialogDescription>
            {tasks.length === 0
              ? "请先创建任务，然后再回来。"
              : `使用 ${tasks.length} 个任务生成个性化学习计划。`}
          </DialogDescription>
        </DialogHeader>

        {/* Form section — hidden when results shown */}
        <div className={cn(hasResult && "hidden")}>
          <div className="grid gap-3 py-4">
            <div className="grid gap-1">
              <Label htmlFor="preferences">偏好设置（可选）</Label>
              <Textarea
                id="preferences"
                placeholder="例如：重点复习数学，每天最多2小时，偏好早上学习..."
                value={preferences}
                onChange={(e) => setPreferences(e.target.value)}
                rows={3}
              />
            </div>

            <div className="rounded-md border bg-muted/40 p-3">
              <p className="text-sm font-medium mb-2">任务摘要</p>
              <ul className="text-sm text-muted-foreground space-y-1">
                {tasks.map((t) => (
                  <li key={t.id} className="flex items-center gap-2">
                    <Badge variant="outline" className="text-xs">
                      {t.priority}
                    </Badge>
                    <span>{t.title}</span>
                    {t.due_date && (
                      <span className="text-xs text-muted-foreground">
                        due {new Date(t.due_date).toLocaleDateString("zh-CN")}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          </div>

          <DialogFooter>
            <Button
              onClick={() => mutation.mutate()}
              disabled={mutation.isPending || tasks.length === 0}
            >
              <span className="inline-flex items-center gap-2">
                <Sparkles
                  className={cn("size-4", mutation.isPending && "hidden")}
                />
                <div
                  className={cn(
                    "size-4 animate-spin rounded-full border-2 border-current border-t-transparent",
                    !mutation.isPending && "hidden",
                  )}
                />
                {mutation.isPending ? "生成中..." : "生成计划"}
              </span>
            </Button>
          </DialogFooter>
        </div>

        {/* Results section — visible when results exist */}
        <div className={cn(!hasResult && "hidden")}>
          <div className="py-4 space-y-4">
            {plan?.plan_name && (
              <div>
                <h3 className="text-lg font-semibold">{plan.plan_name}</h3>
                {plan?.summary && (
                  <p className="text-sm text-muted-foreground mt-1">{plan.summary}</p>
                )}
              </div>
            )}

            {schedule.length > 0 && (
              <div className="space-y-3">
                <h4 className="font-medium flex items-center gap-2">
                  <CalendarDays className="size-4" />
                  Daily Schedule
                </h4>
                {schedule.map((day) => (
                  <Card key={day.date}>
                    <CardHeader className="pb-2">
                      <CardTitle className="text-sm font-medium">
                        {new Date(day.date + "T00:00:00").toLocaleDateString("zh-CN", {
                          weekday: "long",
                          month: "short",
                          day: "numeric",
                        })}
                      </CardTitle>
                    </CardHeader>
                    <CardContent>
                      <ul className="space-y-2">
                        {day.tasks.map((dt, i) => (
                          <li
                            key={`${dt.task_id}-${i}`}
                            className="flex items-center justify-between text-sm"
                          >
                            <div className="flex items-center gap-2">
                              <Badge variant="secondary" className="text-xs font-mono">
                                {dt.time_block}
                              </Badge>
                              <span>{dt.title}</span>
                            </div>
                            <span className="text-xs text-muted-foreground">
                              {dt.estimated_minutes}分钟
                            </span>
                          </li>
                        ))}
                      </ul>
                    </CardContent>
                  </Card>
                ))}
              </div>
            )}

            {result && (
              <p className="text-xs text-muted-foreground">
                Generated at {new Date(result.generated_at).toLocaleString("zh-CN")}
              </p>
            )}
          </div>

          <DialogFooter className="gap-2">
            <Button
              variant="outline"
              onClick={() => mutation.mutate()}
              disabled={mutation.isPending}
            >
              <span className="inline-flex items-center gap-2">
                <div
                  className={cn(
                    "size-4 animate-spin rounded-full border-2 border-current border-t-transparent",
                    !mutation.isPending && "hidden",
                  )}
                />
                {mutation.isPending ? "重新生成中..." : "重新生成"}
              </span>
            </Button>
            <Button variant="secondary" onClick={() => handleOpenChange(false)}>
              关闭
            </Button>
          </DialogFooter>
        </div>

        {mutation.isError && (
          <p className="text-sm text-destructive mt-2">
            {(mutation.error as Error).message || "生成计划失败"}
          </p>
        )}
      </DialogContent>
    </Dialog>
  );
}
