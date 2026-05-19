"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, useRef, useCallback } from "react";
import { Image, Trash2, Upload } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { cn } from "@/lib/utils";
import { uploadScheduleImage, batchImportSchedules } from "@/lib/api";
import type { ScheduleImportItem } from "@/lib/types";

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

const DAYS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"];

function emptyRow(): ScheduleImportItem {
  return { course_name: "", day_of_week: 1, start_time: "", end_time: "", weeks: "1-16", classroom: "" };
}

export function ScheduleImport({ open, onOpenChange }: Props) {
  const queryClient = useQueryClient();
  const fileRef = useRef<HTMLInputElement>(null);
  const [dragOver, setDragOver] = useState(false);
  const [courses, setCourses] = useState<ScheduleImportItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const parseMutation = useMutation({
    mutationFn: (file: File) => uploadScheduleImage(file),
    onSuccess: (data) => {
      setCourses(data.courses?.length ? data.courses : [emptyRow()]);
      setError(null);
    },
    onError: (e: Error) => {
      setError(e.message);
      setCourses(null);
    },
  });

  const batchMutation = useMutation({
    mutationFn: (items: ScheduleImportItem[]) => batchImportSchedules({ courses: items }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["schedules"] });
      onOpenChange(false);
    },
  });

  const handleFile = useCallback(
    (file: File | null) => {
      if (!file) return;
      setError(null);
      setCourses(null);
      parseMutation.mutate(file);
    },
    [parseMutation],
  );

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(false);
    handleFile(e.dataTransfer.files?.[0] ?? null);
  };

  const updateRow = (idx: number, field: keyof ScheduleImportItem, value: string | number) => {
    if (!courses) return;
    const next = courses.map((c, i) => (i === idx ? { ...c, [field]: value } : c));
    setCourses(next);
  };

  const deleteRow = (idx: number) => {
    if (!courses) return;
    setCourses(courses.filter((_, i) => i !== idx));
  };

  const addRow = () => setCourses((prev) => [...(prev ?? []), emptyRow()]);

  const handleClose = (open: boolean) => {
    onOpenChange(open);
    if (!open) {
      setCourses(null);
      setError(null);
      parseMutation.reset();
      batchMutation.reset();
    }
  };

  const hasResult = courses !== null;

  return (
    <Dialog open={open} onOpenChange={handleClose}>
      <DialogContent className="max-w-3xl max-h-[85vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Image className="size-5" />
            智能导入课表
          </DialogTitle>
          <DialogDescription>
            上传课表截图或照片，AI 自动识别课程信息。确认后可批量导入。
          </DialogDescription>
        </DialogHeader>

        {/* Upload area — hidden after parsing */}
        <div className={cn(hasResult && "hidden")}>
          <div
            className={cn(
              "relative flex flex-col items-center justify-center rounded-lg border-2 border-dashed p-12 transition-colors cursor-pointer",
              dragOver ? "border-primary bg-primary/5" : "border-muted-foreground/25",
            )}
            onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
            onDragLeave={() => setDragOver(false)}
            onDrop={handleDrop}
            onClick={() => fileRef.current?.click()}
          >
            <Upload className="size-10 text-muted-foreground mb-3" />
            <p className="text-sm font-medium">点击或拖拽图片到此处</p>
            <p className="text-xs text-muted-foreground mt-1">支持 PNG、JPG，大小不超过 5MB</p>
            <input
              ref={fileRef}
              type="file"
              accept="image/png,image/jpeg"
              className="hidden"
              onChange={(e) => handleFile(e.target.files?.[0] ?? null)}
            />
            {parseMutation.isPending && (
              <div className="mt-4 flex items-center gap-2 text-sm text-muted-foreground">
                <div className="size-4 animate-spin rounded-full border-2 border-current border-t-transparent" />
                AI 识别中...
              </div>
            )}
            {error && (
              <p className="mt-4 text-sm text-destructive">{error}</p>
            )}
          </div>
        </div>

        {/* Editable table — visible after parsing */}
        <div className={cn(!hasResult && "hidden")}>
          {courses && courses.length > 0 && (
            <div className="space-y-3">
              {courses.some((c) => c.classroom?.includes("时间待确认")) && (
                <div className="flex items-center gap-2 rounded-md bg-amber-50 dark:bg-amber-950/20 border border-amber-200 dark:border-amber-800 px-3 py-2 text-sm text-amber-700 dark:text-amber-400">
                  <span>⚠️</span>
                  <span>部分课程时间未识别，已标记为"时间待确认"，请手动修改黄色高亮行。</span>
                </div>
              )}
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b text-left text-muted-foreground">
                      <th className="pb-2 pr-1">课程名</th>
                      <th className="pb-2 px-1 w-20">星期</th>
                      <th className="pb-2 px-1 w-20">开始</th>
                      <th className="pb-2 px-1 w-20">结束</th>
                      <th className="pb-2 px-1 w-18">周次</th>
                      <th className="pb-2 px-1 w-24">教室</th>
                      <th className="pb-2 pl-1 w-10" />
                    </tr>
                  </thead>
                  <tbody>
                    {courses.map((c, idx) => (
                      <tr
                        key={idx}
                        className={cn(
                          "border-b last:border-0",
                          c.classroom?.includes("时间待确认") && "bg-amber-50 dark:bg-amber-950/20",
                        )}
                      >
                        <td className="py-1 pr-1">
                          <Input
                            value={c.course_name}
                            onChange={(e) => updateRow(idx, "course_name", e.target.value)}
                            className="h-8 text-sm"
                          />
                        </td>
                        <td className="py-1 px-1">
                          <select
                            value={c.day_of_week}
                            onChange={(e) => updateRow(idx, "day_of_week", Number(e.target.value))}
                            className="h-8 w-full rounded-md border text-sm bg-background px-1"
                          >
                            {DAYS.map((d, i) => (
                              <option key={i} value={i + 1}>{d}</option>
                            ))}
                          </select>
                        </td>
                        <td className="py-1 px-1">
                          <Input
                            value={c.start_time}
                            onChange={(e) => updateRow(idx, "start_time", e.target.value)}
                            className="h-8 text-sm w-20"
                            placeholder="08:00"
                          />
                        </td>
                        <td className="py-1 px-1">
                          <Input
                            value={c.end_time}
                            onChange={(e) => updateRow(idx, "end_time", e.target.value)}
                            className="h-8 text-sm w-20"
                            placeholder="09:40"
                          />
                        </td>
                        <td className="py-1 px-1">
                          <Input
                            value={c.weeks}
                            onChange={(e) => updateRow(idx, "weeks", e.target.value)}
                            className="h-8 text-sm w-18"
                          />
                        </td>
                        <td className="py-1 px-1">
                          <Input
                            value={c.classroom ?? ""}
                            onChange={(e) => updateRow(idx, "classroom", e.target.value)}
                            className="h-8 text-sm w-24"
                          />
                        </td>
                        <td className="py-1 pl-1">
                          <Button
                            variant="ghost"
                            size="icon"
                            className="size-8"
                            onClick={() => deleteRow(idx)}
                          >
                            <Trash2 className="size-3.5" />
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="flex items-center gap-2">
                <Button variant="outline" size="sm" onClick={addRow}>
                  添加一行
                </Button>
                <p className="text-xs text-muted-foreground">
                  共 {courses.length} 门课程
                </p>
              </div>

              {batchMutation.isError && (
                <p className="text-sm text-destructive">
                  {(batchMutation.error as Error).message}
                </p>
              )}
            </div>
          )}
        </div>

        <DialogFooter className="gap-2">
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            取消
          </Button>
          <Button
            onClick={() => courses && batchMutation.mutate(courses)}
            disabled={!courses || courses.length === 0 || batchMutation.isPending}
            className={cn(!hasResult && "hidden")}
          >
            <span className="inline-flex items-center gap-2">
              <div
                className={cn(
                  "size-4 animate-spin rounded-full border-2 border-current border-t-transparent",
                  !batchMutation.isPending && "hidden",
                )}
              />
              {batchMutation.isPending ? "导入中..." : "确认导入"}
            </span>
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
