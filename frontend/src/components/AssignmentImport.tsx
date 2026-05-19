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
import { uploadAssignmentImage, batchImportAssignments } from "@/lib/api";
import type { AssignmentImportItem } from "@/lib/types";

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

function emptyRow(): AssignmentImportItem {
  return { course_name: "", title: "", due_date: "", description: "" };
}

export function AssignmentImport({ open, onOpenChange }: Props) {
  const queryClient = useQueryClient();
  const fileRef = useRef<HTMLInputElement>(null);
  const [dragOver, setDragOver] = useState(false);
  const [assignments, setAssignments] = useState<AssignmentImportItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const parseMutation = useMutation({
    mutationFn: (file: File) => uploadAssignmentImage(file),
    onSuccess: (data) => {
      setAssignments(data.assignments?.length ? data.assignments : [emptyRow()]);
      setError(null);
    },
    onError: (e: Error) => {
      setError(e.message);
      setAssignments(null);
    },
  });

  const batchMutation = useMutation({
    mutationFn: (items: AssignmentImportItem[]) => batchImportAssignments({ assignments: items }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["assignments"] });
      onOpenChange(false);
    },
  });

  const handleFile = useCallback(
    (file: File | null) => {
      if (!file) return;
      setError(null);
      setAssignments(null);
      parseMutation.mutate(file);
    },
    [parseMutation],
  );

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(false);
    handleFile(e.dataTransfer.files?.[0] ?? null);
  };

  const updateRow = (idx: number, field: keyof AssignmentImportItem, value: string) => {
    if (!assignments) return;
    const next = assignments.map((a, i) => (i === idx ? { ...a, [field]: value } : a));
    setAssignments(next);
  };

  const deleteRow = (idx: number) => {
    if (!assignments) return;
    setAssignments(assignments.filter((_, i) => i !== idx));
  };

  const addRow = () => setAssignments((prev) => [...(prev ?? []), emptyRow()]);

  const handleClose = (open: boolean) => {
    onOpenChange(open);
    if (!open) {
      setAssignments(null);
      setError(null);
      parseMutation.reset();
      batchMutation.reset();
    }
  };

  const hasResult = assignments !== null;

  return (
    <Dialog open={open} onOpenChange={handleClose}>
      <DialogContent className="max-w-3xl max-h-[85vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Image className="size-5" />
            智能导入作业
          </DialogTitle>
          <DialogDescription>
            上传作业截图或照片，AI 自动识别作业信息。确认后可批量导入。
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
          {assignments && assignments.length > 0 && (
            <div className="space-y-3">
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b text-left text-muted-foreground">
                      <th className="pb-2 pr-1">课程名</th>
                      <th className="pb-2 px-1">作业标题</th>
                      <th className="pb-2 px-1 w-32">截止日期</th>
                      <th className="pb-2 px-1">备注</th>
                      <th className="pb-2 pl-1 w-10" />
                    </tr>
                  </thead>
                  <tbody>
                    {assignments.map((a, idx) => (
                      <tr key={idx} className="border-b last:border-0">
                        <td className="py-1 pr-1">
                          <Input
                            value={a.course_name}
                            onChange={(e) => updateRow(idx, "course_name", e.target.value)}
                            className="h-8 text-sm"
                          />
                        </td>
                        <td className="py-1 px-1">
                          <Input
                            value={a.title}
                            onChange={(e) => updateRow(idx, "title", e.target.value)}
                            className="h-8 text-sm"
                          />
                        </td>
                        <td className="py-1 px-1">
                          <Input
                            type="date"
                            value={a.due_date ?? ""}
                            onChange={(e) => updateRow(idx, "due_date", e.target.value)}
                            className="h-8 text-sm w-32"
                          />
                        </td>
                        <td className="py-1 px-1">
                          <Input
                            value={a.description ?? ""}
                            onChange={(e) => updateRow(idx, "description", e.target.value)}
                            className="h-8 text-sm"
                            placeholder="可选"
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
                  共 {assignments.length} 项作业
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
            onClick={() => assignments && batchMutation.mutate(assignments)}
            disabled={!assignments || assignments.length === 0 || batchMutation.isPending}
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
