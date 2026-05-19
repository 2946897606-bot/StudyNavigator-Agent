"use client";

import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import {
  AlertTriangle,
  ArrowDownUp,
  BarChart3,
  CheckCircle2,
  Clock,
  Gauge,
  Loader2,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { analyzeSchedule } from "@/lib/api";
import type { ScheduleResponse } from "@/lib/types";

const RISK_COLORS: Record<string, string> = {
  critical: "destructive",
  high: "destructive",
  medium: "default",
  low: "secondary",
};

const RISK_LABELS: Record<string, string> = {
  critical: "严重",
  high: "高",
  medium: "中",
  low: "低",
};

const HEALTH_COLORS: Record<string, string> = {
  CRITICAL: "text-destructive",
  AT_RISK: "text-yellow-500",
  HEALTHY: "text-green-500",
};

const HEALTH_LABELS: Record<string, string> = {
  CRITICAL: "严重",
  AT_RISK: "有风险",
  HEALTHY: "健康",
};

const ACTION_ICONS: Record<string, React.ReactNode> = {
  IMMEDIATE: <AlertTriangle className="size-4 text-destructive" />,
  FOCUS: <Gauge className="size-4 text-yellow-500" />,
  PLAN: <Clock className="size-4 text-blue-500" />,
  MAINTAIN: <CheckCircle2 className="size-4 text-green-500" />,
};

const ACTION_LABELS: Record<string, string> = {
  IMMEDIATE: "立即处理",
  FOCUS: "重点关注",
  PLAN: "提前规划",
  MAINTAIN: "保持",
};

const PRIORITY_LABELS: Record<string, string> = {
  high: "高",
  medium: "中",
  low: "低",
};

export function ScheduleAnalysis() {
  const [open, setOpen] = useState(false);
  const [result, setResult] = useState<ScheduleResponse | null>(null);

  const mutation = useMutation({
    mutationFn: () => analyzeSchedule({ regenerate_plan: false }),
    onSuccess: (data) => setResult(data),
  });

  const handleOpenChange = (open: boolean) => {
    setOpen(open);
    if (!open) {
      setResult(null);
      mutation.reset();
    }
  };

  const maxUrgency =
    result && result.reordered_tasks.length > 0
      ? Math.max(...result.reordered_tasks.map((t) => t.urgency_score), 1)
      : 1;

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogTrigger asChild>
        <Button variant="outline" onClick={() => mutation.mutate()}>
          <BarChart3 className="size-4" />
          分析
        </Button>
      </DialogTrigger>
      <DialogContent className="max-w-2xl max-h-[85vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <BarChart3 className="size-5" />
            日程分析
          </DialogTitle>
          <DialogDescription>
            基于截止日期和状态的风险评估与任务优先级排序。
          </DialogDescription>
        </DialogHeader>

        {mutation.isPending && (
          <div className="flex items-center justify-center py-12">
            <Loader2 className="size-8 animate-spin text-muted-foreground" />
          </div>
        )}

        {result && (
          <div className="py-4 space-y-6">
            {/* Health Overview */}
            <div className="grid grid-cols-3 gap-3">
              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="text-xs text-muted-foreground uppercase">
                    健康状况
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <span className={`text-lg font-bold ${HEALTH_COLORS[result.overall_health] || ""}`}>
                    {HEALTH_LABELS[result.overall_health] || result.overall_health}
                  </span>
                </CardContent>
              </Card>
              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="text-xs text-muted-foreground uppercase">
                    任务总数
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <span className="text-lg font-bold">{result.total_tasks}</span>
                </CardContent>
              </Card>
              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="text-xs text-muted-foreground uppercase">
                    风险分布
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="flex gap-2 flex-wrap">
                    {Object.entries(result.risk_summary).map(([level, count]) =>
                      count > 0 ? (
                        <Badge key={level} variant={RISK_COLORS[level] as "default" | "destructive" | "secondary"}>
                          {RISK_LABELS[level] || level}: {count}
                        </Badge>
                      ) : null
                    )}
                  </div>
                </CardContent>
              </Card>
            </div>

            {/* Per-Task Risk */}
            <div>
              <h4 className="font-medium mb-3 flex items-center gap-2">
                <Gauge className="size-4" />
                任务风险评估
              </h4>
              <div className="space-y-2">
                {result.tasks.map((t) => (
                  <div
                    key={t.task_id}
                    className="flex items-center justify-between rounded-md border px-4 py-3"
                  >
                    <div className="flex items-center gap-3 min-w-0">
                      {ACTION_ICONS[t.recommended_action]}
                      <span className="text-sm truncate">{t.title}</span>
                    </div>
                    <div className="flex items-center gap-3 shrink-0 ml-4">
                      {t.hours_remaining !== null && (
                        <span className="text-xs text-muted-foreground">
                          {t.hours_remaining < 0
                            ? `${Math.abs(Math.round(t.hours_remaining))}小时超期`
                            : `${Math.round(t.hours_remaining)}小时剩余`}
                        </span>
                      )}
                      <Badge variant={RISK_COLORS[t.risk_level] as "default" | "destructive" | "secondary"}>
                        {RISK_LABELS[t.risk_level] || t.risk_level}
                      </Badge>
                      <span className="text-xs font-mono font-bold text-muted-foreground w-8 text-right">
                        {Math.round(t.risk_score)}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Reordered Tasks */}
            <div>
              <h4 className="font-medium mb-3 flex items-center gap-2">
                <ArrowDownUp className="size-4" />
                推荐优先级排序
              </h4>
              <div className="space-y-2">
                {result.reordered_tasks.map((t) => (
                  <div
                    key={t.task_id}
                    className="flex items-center justify-between rounded-md border px-4 py-3"
                  >
                    <div className="flex items-center gap-3 min-w-0">
                      <Badge variant="outline" className="text-xs font-mono w-6 justify-center">
                        #{t.rank}
                      </Badge>
                      <span className="text-sm truncate">{t.title}</span>
                    </div>
                    <div className="flex items-center gap-3 shrink-0 ml-4">
                      <Badge
                        variant={
                          t.recommended_priority === "high"
                            ? "destructive"
                            : t.recommended_priority === "medium"
                            ? "default"
                            : "secondary"
                        }
                      >
                        {PRIORITY_LABELS[t.recommended_priority] || t.recommended_priority}
                      </Badge>
                      {/* urgency gauge */}
                      <div className="w-16 h-1.5 bg-muted rounded-full overflow-hidden">
                        <div
                          className="h-full bg-primary rounded-full transition-all"
                          style={{
                            width: `${Math.min((t.urgency_score / maxUrgency) * 100, 100)}%`,
                          }}
                        />
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <p className="text-xs text-muted-foreground">
              Analyzed at {new Date(result.analysis_time).toLocaleString("zh-CN")}
            </p>
          </div>
        )}

        {mutation.isError && (
          <p className="text-sm text-destructive">
            {(mutation.error as Error).message || "分析失败"}
          </p>
        )}

        {result && (
          <div className="flex justify-end gap-2">
            <Button
              variant="outline"
              onClick={() => mutation.mutate()}
              disabled={mutation.isPending}
            >
              {mutation.isPending ? (
                <span className="inline-flex items-center gap-2">
                  <Loader2 className="size-4 animate-spin" />
                  加载中...
                </span>
              ) : (
                "刷新"
              )}
            </Button>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
